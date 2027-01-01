# © 2026 Eric G. Suchanek, PhD — Flux-Frontiers · SPDX-License-Identifier: Elastic-2.0
"""Build the on-device corpus packs the native app searches locally.

Phase 0 of ``analysis/APP_ARCHITECTURE.md``: turn ``bundles/gutenberg-all/``
— a 2.9 GB DocKG ``graph.sqlite`` plus a 1.1 GB vector store plus four diary
KGs — into three SQLite files small enough to sit on a phone, carrying exactly
what the query path reads and nothing else.

Layout produced
---------------
::

    <out>/
      manifest.json      pack versions, checksums, the embedder the packs require
      core.pack          catalog: genres, books, the Browse entry points
      gutenberg.pack     passages + FTS5 for the 241 books
      gutenberg.vectors  their embeddings, row-major, memory-mappable
      diaries.pack       the same, for the four diaries, with timestamps
      diaries.vectors
      golden.json        reference top-k per query — the Swift parity gate

What is dropped, and why it is safe
-----------------------------------
The served query path (``serve/handler.py:_semantic_search``) is a dense kNN
plus an FTS5/BM25 query plus RRF over ``kind IN ('chunk','section')``, with
content hydrated from SQLite afterwards. It never hops the graph. So the packs
carry chunk and section nodes only: the 324 K topic/entity/keyword nodes, every
edge, and the structured *embed-text* duplicate of each passage all stay behind.
Vectors are re-encoded from fp32 to int8, which is where most of the remaining
size goes.

Why the vectors sit beside the pack, not inside it
--------------------------------------------------
A ``vec0`` virtual table cannot be read without the sqlite-vec C extension
compiled into the reader, and iOS ships stock SQLite — so a pack built that way
would not open on the device it was built for. Vendoring ten thousand lines of C
would buy nothing either: vec0's search is exhaustive, and so is the dot product
the app does instead over a memory-mapped file, with SIMD and no allocation.

The sidecar is therefore a 32-byte header (magic, dtype, dim, count) followed by
row-major vectors. ``passages.vector_index`` is a *dense* row number into it, so
a passage whose vector the source store lacks leaves no hole in the file. The
header lets a reader reject a truncated download instead of interpreting
whatever bytes it finds as embeddings.

Schema notes
------------
Two title columns are deliberate: ``title`` is the *work's* title, which the
hit cards show, while ``node_title`` is the node's own — a section's chapter
name, which the Browse tab lists. Collapsing them loses the chapter list.

The FTS5 index is rebuilt here over *clean* passage text rather than copied,
because the worker's ``nodes_fts`` indexes the embed-text form. Lexical results
will therefore not match the worker's token for token — which is why
``golden.json`` is generated from the pack itself. It is the contract the Swift
engine must reproduce, not a record of what the worker happened to return.

Reading the source
------------------
Column sets differ across the fleet's stores (a diary carries ``timestamp``, a
book carries ``chapter``), and they change as KGs are rebuilt, so every read
here is driven by ``PRAGMA table_info`` rather than a hardcoded ``SELECT``.
Missing columns become ``NULL`` in the pack; they never become a crash three
hundred thousand rows into an export.

Usage
-----
::

    gutenkg export-swift                       # bundles/gutenberg-all → bundles/gutenberg-all/swift
    gutenkg export-swift --dtype float         # fp32 vectors, ~3x larger, exact
    gutenkg export-swift --verify              # measure int8 recall against the source
"""

from __future__ import annotations

import bisect
import hashlib
import json
import math
import sqlite3
import time
from collections.abc import Hashable, Iterator, Sequence
from dataclasses import dataclass, field
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

from gutenberg_kg.author_voices import VOICES_PATH, read_voices, voice_for
from gutenberg_kg.diary.notes import STORE_NOTES_NAME, notes_searched, place_notes, read_notes
from gutenberg_kg.labeled_queries import LABELED_QUERIES, LabeledQuery
from gutenberg_kg.pack_coverage import MAX_GAP_CHARS, check_packs
from gutenberg_kg.serve.chapter_text import without_verse_numbers
from gutenberg_kg.serve.fusion import RESCUE_TOLERANCE, merge_by_rank

__all__ = [
    "GOLDEN_QUERIES",
    "LABELED_QUERIES",
    "BundlePaths",
    "DiarySource",
    "ExportError",
    "ExportOptions",
    "ExportReport",
    "PackStats",
    "export_swift",
    "load_catalog",
    "locate_bundle",
    "resolve_catalog_selectors",
]

# --------------------------------------------------------------------------
# Constants — every one of these mirrors something the worker already does.
# --------------------------------------------------------------------------

PACK_VERSION = 1
DEFAULT_BUNDLE = Path("bundles/gutenberg-all")
#: The Markdown the bundle was built from; read only to record chunk gaps.
CORPUS_ROOT = Path(__file__).resolve().parents[2] / "corpus"
EMBED_MODEL = "BAAI/bge-small-en-v1.5"
EMBED_DIM = 384

#: The node kinds ``_semantic_search`` ranks. Nothing else is searchable, so
#: nothing else is shipped.
SEARCHED_KINDS = ("chunk", "section")

#: A section longer than this is past the scale of any chapter a reader sits
#: down with, so Browse splits it. Sized against the corpus itself: a real
#: chapter here runs to a median of 3,276 characters and a 75th percentile of
#: 10,370, so 12,000 leaves genuine chapters whole — without a trigger this
#: high, windowing shatters books that were already right (War and Peace's 370
#: chapters became 1,118 fragments at a flat 3,500 ceiling).
BROWSE_WINDOW_TRIGGER_CHARS = 12_000

#: What a split section's parts aim for, close to the corpus's own median
#: chapter. Only sections past :data:`BROWSE_WINDOW_TRIGGER_CHARS` are cut.
BROWSE_WINDOW_PART_CHARS = 3_500

#: Reciprocal-rank-fusion constant. Must match ``handler._RRF_K`` and doc_kg's
#: ``_fused_seeds`` or the packs rank differently from the worker.
RRF_K = 60

#: Golden queries for the parity gate — genre coverage plus the known-hard
#: cases (a name the embedder buries, a term that only BM25 finds).
#: ``benchmarks/bench_sqlite_vec.py`` imports this list so the two cannot drift.
GOLDEN_QUERIES: tuple[str, ...] = (
    "pillar of salt",
    "circles of Hell",
    "What does Confucius say about filial piety?",
    "the whiteness of the whale",
    "descriptions of the Great Fire of London",
    "the categorical imperative and moral duty",
    "a monster assembled from dead body parts",
    "time travel to the distant future",
    "the fall of the House of Usher",
    "how to wire an electric bell",
    "shipwreck on a desert island",
    "a dinner party with too much wine in a London diary",
)

#: Magic for the vector sidecar. The app refuses a file that does not start
#: with this, rather than reading whatever bytes it finds as embeddings.
VECTOR_MAGIC = b"GKGVEC01"

#: Header bytes before the vector rows. 32 keeps the data 16-byte aligned, so
#: the device can mmap it and hand it straight to SIMD.
VECTOR_HEADER_BYTES = 32

_DTYPE_CODES = {"int8": 0, "float": 1}
_DTYPE_ITEMSIZE = {"int8": 1, "float": 4}

_CORE_SCHEMA = """
CREATE TABLE pack_meta (key TEXT PRIMARY KEY, value TEXT);

CREATE TABLE genres (
  genre      TEXT PRIMARY KEY,
  book_count INTEGER NOT NULL
);

CREATE TABLE books (
  key       TEXT PRIMARY KEY,   -- "<genre>/<book>", the catalog.json key
  genre     TEXT NOT NULL,
  book      TEXT NOT NULL,      -- directory name; the list_books "book" field
  title     TEXT,
  author    TEXT,
  ebook_id  INTEGER,
  file_path TEXT,               -- the content document's node file_path
  gender    TEXT,               -- the author's voice, from voices.json: "male", "female" or NULL
  accent    TEXT                -- a BCP 47 tag such as "en-GB", or NULL (a translated author)
);
CREATE INDEX idx_books_genre ON books(genre);

CREATE TABLE corpus_stats (
  books       INTEGER,
  genres      INTEGER,
  diaries     INTEGER,
  nodes       INTEGER,
  edges       INTEGER,
  embed_model TEXT
);
"""

_PASSAGE_SCHEMA = """
CREATE TABLE pack_meta (key TEXT PRIMARY KEY, value TEXT);

CREATE TABLE passages (
  id         TEXT PRIMARY KEY,  -- "<kg_name>:<node_id>"; diary node ids repeat across books
  kg_name    TEXT NOT NULL,     -- "gutenberg", or a diary slug
  kg_kind    TEXT NOT NULL,     -- the hit's kg_kind, verbatim from the worker
  kind       TEXT NOT NULL,     -- chunk | section
  name       TEXT,
  title      TEXT,             -- the work's title, for hit cards
  node_title TEXT,             -- this node's own title; a section's chapter name
  author     TEXT,
  genre      TEXT,
  book       TEXT,
  file_path  TEXT,
  char_start INTEGER,           -- chapter reconstruction (Browse)
  chapter    INTEGER,           -- verse-chunked genres with no section nodes
  timestamp  TEXT,              -- diaries only
  vector_index INTEGER,         -- dense row in the .vectors sidecar; NULL if none
  gap_after  TEXT,              -- the source's whitespace between this chunk and the next:
                                --   spaces verbatim, else one newline or two; NULL when they
                                --   overlap, other text sits between, or the source was not read
  editor_note INTEGER NOT NULL DEFAULT 0,  -- 1: an editor's note in a diary. Read, not searched:
                                --   it has no vector and no row in passages_fts
  content    TEXT NOT NULL
);
CREATE INDEX idx_passages_scope ON passages(genre, kind);
CREATE INDEX idx_passages_vec   ON passages(vector_index);
CREATE INDEX idx_passages_read  ON passages(file_path, kind, char_start);
CREATE INDEX idx_passages_kg    ON passages(kg_name);
"""

_FTS_SCHEMA = """
CREATE VIRTUAL TABLE passages_fts USING fts5(
  content,
  content='passages',
  content_rowid='rowid',
  tokenize='porter unicode61 remove_diacritics 2'
);
"""


class ExportError(RuntimeError):
    """A bundle could not be read, or a required dependency is missing."""


# --------------------------------------------------------------------------
# Locating the bundle
# --------------------------------------------------------------------------


@dataclass(frozen=True)
class DiarySource:
    """One DiaryKG inside the bundle."""

    slug: str
    graph: Path
    vectors: Path | None


@dataclass(frozen=True)
class BundlePaths:
    """Everything the export reads, resolved and checked to exist."""

    root: Path
    graph: Path
    catalog: Path | None
    vectors: Path | None
    diaries: tuple[DiarySource, ...] = ()

    @property
    def has_vectors(self) -> bool:
        return self.vectors is not None


def _resolve_vectors_path(store_dir: Path) -> Path | None:
    """Return a store directory's ``vectors.sqlite``, if it exists.

    Mirrors :func:`gutenberg_kg.vector_store.resolve_vectors_path`, inlined so
    this module keeps stdlib-only imports at module scope and stays importable
    (and testable) without the rest of the package. A ``lancedb/`` directory is
    not read: LanceDB support was removed fleet-wide in 0.29.0.

    :param store_dir: A ``.dockg`` / ``.diarykg`` directory.
    :returns: The ``vectors.sqlite`` path, or ``None``.
    """
    vectors = store_dir / "vectors.sqlite"
    return vectors if vectors.exists() else None


def locate_bundle(root: Path) -> BundlePaths:
    """Resolve a bundle directory into the files the export reads.

    :param root: Bundle root, e.g. ``bundles/gutenberg-all``.
    :returns: Resolved paths, with diaries discovered under ``diaries/``.
    :raises ExportError: If the root or its consolidated ``graph.sqlite`` is
        missing — the one failure worth reporting before any work starts.
    """
    root = Path(root)
    if not root.is_dir():
        raise ExportError(
            f"bundle not found: {root}\nBuild one first with `make build-corpus`, or pass --bundle."
        )
    dockg = root / ".dockg"
    graph = dockg / "graph.sqlite"
    if not graph.exists():
        raise ExportError(f"no consolidated DocKG at {graph} — is {root} a bundle root?")

    vectors = _resolve_vectors_path(dockg)
    catalog = dockg / "catalog.json"

    diaries: list[DiarySource] = []
    diaries_root = root / "diaries"
    if diaries_root.is_dir():
        for directory in sorted(p for p in diaries_root.iterdir() if p.is_dir()):
            store = directory / ".diarykg"
            diary_graph = store / "graph.sqlite"
            if not diary_graph.exists():
                continue
            diaries.append(
                DiarySource(
                    slug=_diary_slug(directory.name),
                    graph=diary_graph,
                    vectors=_resolve_vectors_path(store),
                )
            )

    return BundlePaths(
        root=root,
        graph=graph,
        catalog=catalog if catalog.exists() else None,
        vectors=vectors,
        diaries=tuple(diaries),
    )


def _diary_slug(directory_name: str) -> str:
    """Slug for a diary directory, deferring to the package's own rule.

    Falls back to a local copy when the package is not importable, so the
    exporter still runs from a checkout without its dependencies installed.

    :param directory_name: Diary directory name.
    :returns: Kebab-case slug, matching the worker's ``kg_name`` for that diary.
    """
    try:
        from gutenberg_kg.diary_meta import diary_slug  # noqa: PLC0415

        return diary_slug(directory_name)
    except Exception:  # noqa: BLE001 — the fallback is the same transformation
        return (
            directory_name.lower()
            .replace("the diary of ", "")
            .replace("the journal of a tour to the hebrides with ", "")
            .replace("samuel pepys", "pepys")
            .replace("john evelyn", "evelyn")
            .replace("samuel johnson", "johnson")
            .replace("—", "")
            .replace("  ", " ")
            .strip()
            .replace(" ", "-")
        )


def _diary_meta() -> dict[str, dict]:
    """Static author/title/genre per diary slug, or ``{}`` when unavailable."""
    try:
        from gutenberg_kg.diary_meta import DIARY_META  # noqa: PLC0415

        return dict(DIARY_META)
    except Exception:  # noqa: BLE001
        return {}


# --------------------------------------------------------------------------
# Reading source nodes
# --------------------------------------------------------------------------


def table_columns(con: sqlite3.Connection, table: str) -> set[str]:
    """Column names present on *table*.

    Every read in this module is shaped by this rather than by a hardcoded
    column list: DocKG and DiaryKG differ, and both change as they are rebuilt.

    :param con: An open connection.
    :param table: Table name.
    :returns: The column names, or an empty set when the table is absent.
    """
    try:
        return {row[1] for row in con.execute(f"PRAGMA table_info({table})")}
    except sqlite3.Error:
        return set()


#: Columns pulled from ``nodes`` when present. ``text`` is the clean passage.
_WANTED_NODE_COLUMNS = (
    "id",
    "kind",
    "name",
    "title",
    "file_path",
    "text",
    "char_start",
    "chapter",
    "timestamp",
)


def iter_source_passages(
    graph: Path,
    *,
    max_chars: int = 0,
    allowed_keys: frozenset[str] | None = None,
) -> Iterator[dict]:
    """Yield searchable passages from a ``graph.sqlite``.

    Applies the worker's own scope — ``kind IN ('chunk','section')``, and never
    a book's ``reference.md`` metadata sheet — so the pack holds the same set
    the served query ranks.

    Empty chunks are dropped. Empty *sections* are not: they carry no prose but
    they are the chapter markers ``get_chapters`` lists and ``get_chapter``
    slices between, so dropping them would take the Browse tab with them.

    :param graph: Path to a DocKG/DiaryKG ``graph.sqlite``.
    :param max_chars: Truncate ``content`` to this many characters, at a word
        boundary; 0 keeps the passage whole.
    :param allowed_keys: Restrict to nodes whose ``file_path`` starts with one
        of these ``"<genre>/<book>"`` keys. ``None`` keeps every book —
        callers pass this for a book-filtered bundle export, never for a
        diary source (diaries are scoped by which sources are passed in at
        all, not by this filter).
    :yields: Row dicts keyed by the columns in :data:`_WANTED_NODE_COLUMNS`,
        with absent columns set to ``None``.
    """
    con = sqlite3.connect(f"file:{graph}?mode=ro", uri=True)
    try:
        present = table_columns(con, "nodes")
        if not present:
            raise ExportError(f"{graph} has no `nodes` table")
        if "text" not in present:
            raise ExportError(
                f"{graph} has no `nodes.text` column — this store predates the "
                "clean-content schema and cannot be exported."
            )
        selected = [c for c in _WANTED_NODE_COLUMNS if c in present]

        kinds = ", ".join("?" for _ in SEARCHED_KINDS)
        sql = f"SELECT {', '.join(selected)} FROM nodes WHERE kind IN ({kinds})"
        params: list[object] = list(SEARCHED_KINDS)
        if "file_path" in present:
            sql += " AND (file_path IS NULL OR file_path NOT LIKE '%reference.md')"
            if allowed_keys is not None:
                scope_sql, scope_params = _file_path_scope(allowed_keys)
                sql += f" AND {scope_sql}"
                params.extend(scope_params)
        sql += " ORDER BY rowid"

        con.row_factory = sqlite3.Row
        for row in con.execute(sql, params):
            record = {column: None for column in _WANTED_NODE_COLUMNS}
            for column in selected:
                record[column] = row[column]
            content = (record["text"] or "").strip()
            # A chunk with no text is nothing; a section with no text is still
            # a chapter marker, and Browse builds its chapter list from those.
            if not content and record["kind"] != "section":
                continue
            record["text"] = _truncate(content, max_chars) if max_chars else content
            yield record
    finally:
        con.close()


def _truncate(text: str, limit: int) -> str:
    """Cut *text* to *limit* characters at the last word boundary.

    :param text: Passage text.
    :param limit: Maximum characters; values <= 0 return the text unchanged.
    :returns: The passage, possibly shortened with an ellipsis.
    """
    if limit <= 0 or len(text) <= limit:
        return text
    cut = text[:limit]
    space = cut.rfind(" ")
    return (cut[:space] if space > 0 else cut).rstrip() + "…"


def load_catalog(path: Path | None) -> dict[str, dict]:
    """Load ``catalog.json``: ``"<genre>/<book>" -> {genre, title, author, ...}``.

    :param path: Path to the catalog, or None.
    :returns: The catalog, or ``{}`` when it is missing or unreadable.
    """
    if path is None or not path.exists():
        return {}
    try:
        with open(path, encoding="utf-8") as handle:
            data = json.load(handle)
        return data if isinstance(data, dict) else {}
    except (OSError, json.JSONDecodeError):
        return {}


def resolve_catalog_selectors(
    *, books: Sequence[str], genres: Sequence[str], catalog: dict[str, dict]
) -> tuple[frozenset[str], tuple[str, ...]]:
    """Resolve ``--book``/``--genre`` selectors against a *built* bundle's catalog.

    A sibling to ``bundle_spec.resolve_selection``, deliberately not shared
    with it: that resolver reads ``corpus/<genre>/<book>/reference.md`` from
    the source tree used to *build* a bundle, while ``export-swift --book``
    filters a bundle that may be all that is present — a downloaded bundle
    with no ``corpus/`` beside it still has to work. Both apply the same
    three rules in the same order (explicit key, ebook_id, unique bare name),
    just against different data.

    :param books: Raw ``--book`` values.
    :param genres: Raw ``--genre`` values.
    :param catalog: Parsed ``catalog.json``.
    :returns: ``(catalog_keys, missing)`` — ``missing`` holds every selector
        that did not resolve to exactly one book or a non-empty genre.
    """
    keys: set[str] = set()
    missing: list[str] = []

    for genre in genres:
        matched = [
            key
            for key, meta in catalog.items()
            if (meta.get("genre") or key.split("/", 1)[0]) == genre
        ]
        if not matched:
            missing.append(genre)
        keys.update(matched)

    for selector in books:
        if selector in catalog:
            keys.add(selector)
            continue
        if selector.isdigit():
            ebook_id = int(selector)
            found = [key for key, meta in catalog.items() if meta.get("ebook_id") == ebook_id]
        else:
            found = [key for key in catalog if key.split("/", 1)[-1] == selector]
        if len(found) == 1:
            keys.add(found[0])
        else:
            missing.append(selector)

    return frozenset(keys), tuple(missing)


def split_source_path(file_path: str | None) -> tuple[str | None, str | None]:
    """Split a node ``file_path`` into ``(genre, book)``.

    Paths are ``"<genre>/<book>/<document>.md"``. This is the same split
    ``handler._enrich_catalog`` does to key into the catalog.

    :param file_path: A node's file path, or None.
    :returns: ``(genre, book)``; either may be None for an unexpected shape.
    """
    if not file_path:
        return None, None
    parts = file_path.split("/")
    if len(parts) < 2:
        return None, None
    return parts[0], parts[1]


def _file_path_scope(
    allowed_keys: frozenset[str] | None, *, column: str = "file_path"
) -> tuple[str, list[str]]:
    """A SQL predicate restricting *column* to a set of ``"<genre>/<book>"`` keys.

    Used identically by :func:`iter_source_passages` and
    :func:`iter_source_vectors` -- a selective export's per-book filter has to
    apply at both, or the vector sidecar streams the full store while the
    passage table holds only a subset (the thing "Phase 2 required" in the
    design guards against: a three-book export must not still scan ~731 K
    vector rows).

    :param allowed_keys: Keys to allow, or ``None`` for no restriction at all.
    :param column: The column name to filter on, qualified if needed
        (``"vec_meta.file_path"`` in a join).
    :returns: ``("1", [])`` when unrestricted; ``("0", [])`` when
        *allowed_keys* is given but empty, so the query matches nothing rather
        than every ``OR``-less clause degenerating into "match everything";
        otherwise an ``OR``-chain of prefix predicates plus their params.
    """
    if allowed_keys is None:
        return "1", []
    if not allowed_keys:
        return "0", []
    clauses = " OR ".join(f"{column} LIKE ?" for _ in allowed_keys)
    params = [f"{key}/%" for key in sorted(allowed_keys)]
    return f"({clauses})", params


# --------------------------------------------------------------------------
# Vectors
# --------------------------------------------------------------------------


def _load_numpy():
    """Import numpy, with an actionable message when it is absent."""
    try:
        import numpy  # noqa: PLC0415

        return numpy
    except ImportError as exc:  # pragma: no cover — environment-dependent
        raise ExportError("vector export needs numpy: `poetry install` in the repo root.") from exc


def _connect_with_vec(path: Path, *, read_only: bool = False) -> sqlite3.Connection:
    """Open *path* with the sqlite-vec extension loaded.

    :param path: SQLite file.
    :param read_only: Open the file read-only.
    :returns: A connection with ``vec0`` available.
    :raises ExportError: If sqlite-vec is missing, or this Python's sqlite3 was
        built without extension loading — the two failures that look identical
        from the outside and have completely different fixes.
    """
    try:
        import sqlite_vec  # noqa: PLC0415
    except ImportError as exc:  # pragma: no cover — environment-dependent
        raise ExportError(
            "sqlite-vec is required to read and write vector stores: "
            "`poetry install` (it ships with kgmodule-utils[sqlite-vec])."
        ) from exc

    uri = f"file:{path}?mode=ro" if read_only else str(path)
    con = sqlite3.connect(uri, uri=read_only)
    try:
        con.enable_load_extension(True)
    except AttributeError as exc:  # pragma: no cover — stock system Python
        con.close()
        raise ExportError(
            "this Python's sqlite3 was built without extension loading, which "
            "sqlite-vec needs. A Poetry/pyenv-built interpreter works."
        ) from exc
    sqlite_vec.load(con)
    con.enable_load_extension(False)
    return con


def iter_source_vectors(
    vectors: Path | None,
    *,
    allowed_keys: frozenset[str] | None = None,
) -> Iterator[tuple[str, object]]:
    """Stream ``(node_id, vector)`` from the bundle's sqlite-vec store.

    Streams rather than materialising: the consolidated store holds 688 K
    vectors, and only the ~364 K searchable ones end up in the pack.

    :param vectors: The ``vectors.sqlite`` store, or None.
    :param allowed_keys: Restrict to ``vec_meta`` rows whose ``file_path``
        starts with one of these ``"<genre>/<book>"`` keys, applied alongside
        ``kind IN ('chunk','section')`` so enrichment-kind rows (topic,
        entity, keyword, document) never reach the scan either.
    :yields: ``(id, numpy float32 array)`` pairs.
    :raises ExportError: If there is no store.
    """
    numpy = _load_numpy()
    if vectors is not None:
        con = _connect_with_vec(vectors, read_only=True)
        try:
            scope_sql, scope_params = _file_path_scope(allowed_keys, column="vec_meta.file_path")
            kinds = ", ".join(f"'{kind}'" for kind in SEARCHED_KINDS)
            sql = (
                "SELECT vec_meta.id, vec_nodes.embedding "
                "FROM vec_nodes JOIN vec_meta ON vec_meta.rowid = vec_nodes.rowid "
                f"WHERE vec_meta.kind IN ({kinds}) AND {scope_sql}"
                if allowed_keys is not None
                else "SELECT vec_meta.id, vec_nodes.embedding "
                "FROM vec_nodes JOIN vec_meta ON vec_meta.rowid = vec_nodes.rowid"
            )
            rows = con.execute(sql, scope_params if allowed_keys is not None else [])
            for node_id, blob in rows:
                yield node_id, numpy.frombuffer(blob, dtype=numpy.float32)
        finally:
            con.close()
        return

    raise ExportError(
        "no vector store found in the bundle (.dockg/vectors.sqlite); a lancedb/ "
        "store is no longer read -- rebuild it with `gutenkg build-corpus`"
    )


def encode_vector(vector, dtype: str) -> bytes:
    """Encode one vector for a ``vec0`` column.

    Vectors are L2-normalised before int8 quantisation. Cosine distance is
    scale-invariant, so this changes no ranking — but it does guarantee the
    ``* 127`` scaling lands inside int8 range instead of clipping whatever the
    embedder happened to emit.

    :param vector: A numpy float32 array.
    :param dtype: ``"float"`` or ``"int8"``.
    :returns: The packed bytes for the column.
    """
    numpy = _load_numpy()
    array = numpy.asarray(vector, dtype=numpy.float32)
    if dtype == "float":
        return array.tobytes()
    norm = float(numpy.linalg.norm(array))
    if norm > 0:
        array = array / norm
    return numpy.clip(numpy.round(array * 127.0), -128, 127).astype(numpy.int8).tobytes()


# --------------------------------------------------------------------------
# Pack construction
# --------------------------------------------------------------------------


@dataclass
class PackStats:
    """What a finished pack contains."""

    path: Path
    passages: int = 0
    vectors: int = 0
    missing_vectors: int = 0
    #: Diary passages that are an editor's note: in the pack, not searched.
    editor_notes: int = 0
    bytes: int = 0
    sha256: str = ""
    #: The ``.vectors`` sidecar, when this pack has one.
    sidecar: Path | None = None
    sidecar_bytes: int = 0
    sidecar_sha256: str = ""

    @property
    def name(self) -> str:
        return self.path.name

    @property
    def total_bytes(self) -> int:
        """Pack plus sidecar — what actually has to reach the device."""
        return self.bytes + self.sidecar_bytes


def _fresh_db(path: Path, schema: str) -> sqlite3.Connection:
    """Create *path* from scratch with *schema* applied.

    :param path: Destination file; replaced if it exists.
    :param schema: DDL to execute.
    :returns: An open connection with fast bulk-write pragmas set.
    """
    path.parent.mkdir(parents=True, exist_ok=True)
    path.unlink(missing_ok=True)
    con = sqlite3.connect(str(path))
    con.executescript("PRAGMA journal_mode=OFF; PRAGMA synchronous=OFF;")
    con.executescript(schema)
    return con


def _stamp(con: sqlite3.Connection, entries: dict[str, object]) -> None:
    """Write ``pack_meta`` rows. Every pack says what it is and what built it."""
    con.executemany(
        "INSERT OR REPLACE INTO pack_meta(key, value) VALUES (?, ?)",
        [(key, str(value)) for key, value in entries.items()],
    )


def _finalise(path: Path, stats: PackStats) -> PackStats:
    """Vacuum, then record the pack's size and checksum.

    :param path: The pack file.
    :param stats: Stats to fill in.
    :returns: *stats*, with ``bytes`` and ``sha256`` set.
    """
    con = sqlite3.connect(str(path))
    try:
        con.execute("VACUUM")
    finally:
        con.close()
    stats.bytes = path.stat().st_size
    stats.sha256 = _sha256(path)
    return stats


def _sha256(path: Path) -> str:
    """Streamed SHA-256 of a file, so a 1 GB pack is not read into memory."""
    digest = hashlib.sha256()
    with open(path, "rb") as handle:
        for block in iter(lambda: handle.read(1 << 20), b""):
            digest.update(block)
    return digest.hexdigest()


def build_core_pack(
    dest: Path,
    *,
    bundle: BundlePaths,
    catalog: dict[str, dict],
    diary_count: int,
    catalog_keys: frozenset[str] | None = None,
    voices: dict[str, dict] | None = None,
) -> PackStats:
    """Write ``core.pack`` — the catalog the Browse tab and the scope picker read.

    :param dest: Output path.
    :param bundle: Resolved bundle paths.
    :param catalog: Parsed ``catalog.json``.
    :param diary_count: Diaries included in this export.
    :param catalog_keys: Restrict to these ``"<genre>/<book>"`` keys; ``None``
        keeps every book in ``catalog``.
    :param voices: The author voice table (``corpus/authors/voices.json``),
        for each book's ``gender`` and ``accent``; ``None`` leaves both NULL.
    :returns: Stats for the finished pack.
    """
    if catalog_keys is not None:
        catalog = {key: meta for key, meta in catalog.items() if key in catalog_keys}
    con = _fresh_db(dest, _CORE_SCHEMA)
    try:
        file_paths = _document_paths(bundle.graph)
        rows = []
        genre_counts: dict[str, int] = {}
        for key, meta in sorted(catalog.items()):
            genre = meta.get("genre") or key.split("/")[0]
            book = meta.get("book") or key.split("/")[-1]
            genre_counts[genre] = genre_counts.get(genre, 0) + 1
            voice = voice_for(meta.get("author") or "", voices or {})
            rows.append(
                (
                    key,
                    genre,
                    book,
                    meta.get("title"),
                    meta.get("author"),
                    meta.get("ebook_id"),
                    file_paths.get(key),
                    voice["gender"],
                    voice["accent"],
                )
            )
        con.executemany(
            "INSERT OR REPLACE INTO books"
            "(key, genre, book, title, author, ebook_id, file_path, gender, accent) "
            "VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)",
            rows,
        )
        con.executemany(
            "INSERT OR REPLACE INTO genres(genre, book_count) VALUES (?, ?)",
            sorted(genre_counts.items()),
        )

        nodes, edges = _graph_totals(bundle.graph)
        con.execute(
            "INSERT INTO corpus_stats(books, genres, diaries, nodes, edges, embed_model) "
            "VALUES (?, ?, ?, ?, ?, ?)",
            (len(rows), len(genre_counts), diary_count, nodes, edges, EMBED_MODEL),
        )
        _stamp(
            con,
            {
                "pack": "core",
                "pack_version": PACK_VERSION,
                "generated": datetime.now(UTC).isoformat(timespec="seconds"),
                "embed_model": EMBED_MODEL,
            },
        )
        con.commit()
    finally:
        con.close()
    return _finalise(dest, PackStats(path=dest, passages=len(catalog)))


def _document_paths(graph: Path) -> dict[str, str]:
    """Map ``"<genre>/<book>"`` to its content document's ``file_path``.

    The Browse tab needs this to reach a book's chapters; it is the pack's
    equivalent of ``handler._resolve_book_file_path``.

    :param graph: The consolidated ``graph.sqlite``.
    :returns: Catalog key → document file path.
    """
    out: dict[str, str] = {}
    con = sqlite3.connect(f"file:{graph}?mode=ro", uri=True)
    try:
        if "file_path" not in table_columns(con, "nodes"):
            return out
        rows = con.execute(
            "SELECT file_path FROM nodes WHERE kind='document' "
            "AND file_path IS NOT NULL AND file_path NOT LIKE '%reference.md'"
        )
        for (file_path,) in rows:
            genre, book = split_source_path(file_path)
            if genre and book:
                out.setdefault(f"{genre}/{book}", file_path)
    except sqlite3.Error:
        return out
    finally:
        con.close()
    return out


def _graph_totals(graph: Path) -> tuple[int, int]:
    """Node and edge counts, for the header caption. Zeros when unreadable."""
    con = sqlite3.connect(f"file:{graph}?mode=ro", uri=True)
    try:
        nodes = con.execute("SELECT COUNT(*) FROM nodes").fetchone()[0]
        try:
            edges = con.execute("SELECT COUNT(*) FROM edges").fetchone()[0]
        except sqlite3.Error:
            edges = 0
        return int(nodes), int(edges)
    except sqlite3.Error:
        return 0, 0
    finally:
        con.close()


@dataclass(frozen=True)
class _PassageSource:
    """One KG feeding a passage pack."""

    graph: Path
    kg_name: str
    kg_kind: str
    vectors: Path | None
    #: Fixed title/author/genre for a whole KG (diaries), or None to take them
    #: from the catalog per book.
    fixed_meta: dict | None = None
    #: Book-level filter for a selective export; None for no filtering. Never
    #: set for a diary source — diaries are scoped by which sources are
    #: passed to :func:`build_passage_pack` at all, not by this.
    allowed_keys: frozenset[str] | None = None


#: Marks a synthetic Browse-only section id: "<parent id>#part3".
_PART_MARKER = "#part"


def window_oversized_sections(
    con: sqlite3.Connection,
    *,
    trigger_chars: int,
    part_chars: int = BROWSE_WINDOW_PART_CHARS,
) -> int:
    """Split sections too long to read as one chapter into synthetic parts.

    Browse lists ``kind='section'`` rows by ``char_start`` and slices the chunks
    between consecutive markers, so a book whose whole text sits under one
    heading renders as a single scroll — 373 K characters for Franklin's
    Autobiography, 1.2 M for Boswell's *Johnson*. Works like those have no
    divisions the converter can find, so the markers have to be manufactured
    here.

    Only sections past *trigger_chars* are touched, and those are divided into
    equal parts of roughly *part_chars*, cut at chunk boundaries. The two
    numbers have to differ: cutting everything down to part size fragments the
    real chapters of books that were already correct, which is a worse result
    than the monolith it fixes.

    Measuring in characters rather than chunks keeps a part the same length to
    read across genres, since chunk sizes vary (a tenth are under 268
    characters, a tenth over 510) and the verse chunker's are smaller again.

    The extra rows carry no content and get no vector, which keeps this to the
    Browse tab: retrieval ranks chunks, and a marker with no text and no
    embedding can never be a hit. The parent section keeps its id, so anything
    holding one still resolves.

    :param con: Open connection to a passage pack.
    :param trigger_chars: Only sections longer than this are split. Values
        <= 0 disable windowing.
    :param part_chars: Length each part aims for.
    :returns: Number of synthetic sections inserted.
    """
    if trigger_chars <= 0 or part_chars <= 0:
        return 0

    chunks: dict[str, list[tuple[int, int]]] = {}
    for file_path, char_start, length in con.execute(
        "SELECT file_path, char_start, length(content) FROM passages "
        "WHERE kind = 'chunk' AND file_path IS NOT NULL AND char_start IS NOT NULL "
        "ORDER BY file_path, char_start"
    ):
        chunks.setdefault(file_path, []).append((char_start, length or 0))

    sections: dict[str, list[sqlite3.Row]] = {}
    con.row_factory = sqlite3.Row
    for row in con.execute(
        "SELECT rowid, id, kg_name, kg_kind, name, title, node_title, author, genre, "
        "       book, file_path, char_start "
        "  FROM passages "
        " WHERE kind = 'section' AND file_path IS NOT NULL AND char_start IS NOT NULL "
        " ORDER BY file_path, char_start"
    ):
        sections.setdefault(row["file_path"], []).append(row)
    con.row_factory = None

    insert = (
        "INSERT INTO passages"
        "(id, kg_name, kg_kind, kind, name, title, node_title, author, genre, "
        " book, file_path, char_start, chapter, timestamp, content) "
        "VALUES (?, ?, ?, 'section', ?, ?, ?, ?, ?, ?, ?, ?, NULL, NULL, '')"
    )
    added: list[tuple] = []
    retitled: list[tuple[str, int]] = []

    for file_path, rows in sections.items():
        spans = chunks.get(file_path)
        if not spans:
            continue
        starts = [start for start, _length in spans]
        for index, row in enumerate(rows):
            begin = bisect.bisect_left(starts, row["char_start"])
            if index + 1 < len(rows):
                stop = bisect.bisect_left(starts, rows[index + 1]["char_start"])
            else:
                stop = len(starts)
            if stop - begin < 2:
                continue
            total = sum(length for _start, length in spans[begin:stop])
            if total <= trigger_chars:
                continue

            parts = math.ceil(total / part_chars)
            target = total / parts
            base = row["node_title"] or row["name"] or row["book"] or "Untitled"

            # Cut where the running length crosses each part's share, so parts
            # come out even rather than leaving a stub at the end.
            boundaries: list[int] = []
            running = 0
            wanted = 1
            for offset in range(begin, stop):
                running += spans[offset][1]
                if wanted < parts and running >= target * wanted:
                    boundaries.append(offset + 1)
                    wanted += 1
            boundaries = [b for b in boundaries if begin < b < stop][: parts - 1]
            if not boundaries:
                continue

            parts = len(boundaries) + 1
            retitled.append((f"{base} (Part 1 of {parts})", row["rowid"]))
            for number, offset in enumerate(boundaries, start=2):
                added.append(
                    (
                        f"{row['id']}{_PART_MARKER}{number}",
                        row["kg_name"],
                        row["kg_kind"],
                        row["name"],
                        row["title"],
                        f"{base} (Part {number} of {parts})",
                        row["author"],
                        row["genre"],
                        row["book"],
                        file_path,
                        starts[offset],
                    )
                )

    if retitled:
        con.executemany("UPDATE passages SET node_title = ? WHERE rowid = ?", retitled)
    if added:
        con.executemany(insert, added)
    con.commit()
    return len(added)


def chunk_gap(source: str, end: int, next_start: int) -> str | None:
    """Classify the source text between one chunk's end and the next's start.

    Browse rebuilds a chapter from its chunks, and a chunk carries none of the
    whitespace around it. Without this the reader has to guess, and a blank
    line between every pair of chunks split paragraphs mid-sentence ("And
    choke their art." / "The merciless Macdonwald" is one line of *Macbeth*).

    :param source: The document's text.
    :param end: Offset just past the first chunk.
    :param next_start: Offset of the next chunk.
    :returns: Spaces within a line, verbatim; ``"\\n"`` at a line end and
        ``"\\n\\n"`` at a paragraph break, whatever spaces sit around them,
        since the reader splits paragraphs on exactly ``"\\n\\n"``. ``None``
        when the chunks overlap or the gap holds text (a heading).
    """
    if next_start < end:
        return None
    gap = source[end:next_start]
    if gap.strip():
        return None
    return gap if "\n" not in gap else "\n" * min(2, gap.count("\n"))


#: A bracket shorter than this is a word the editor supplied, "[he]", or a
#: place, "[Sidenote: LONDON]". It is part of the diarist's sentence.
EDITOR_NOTE_MIN_CHARS = 40

#: A passage is an editor's note when no more than this share of it is the
#: diarist's. At 0.1 the four diaries keep all but about 500 letters of their
#: own text searchable; at 0.5 they would lose 40,000 (2026-12-23).
EDITOR_NOTE_MAX_OWN = 0.1


def editor_note_passages(entry: Sequence[str]) -> list[bool]:
    """Which passages of one diary entry are an editor's note.

    Notes stand in square brackets, and a long one runs over several passages
    with no bracket in the middle ones, so the entry is read as a whole.
    Modern questions match the notes, which are in modern words, before the
    diary: "the coronation of Charles II" found 14 notes in its first 20
    passages.

    :param entry: The entry's passages, in reading order.
    :returns: One flag per passage. All ``False`` when the entry's brackets
        do not pair up, since nothing then says where a note ends.
    """
    noted = [0] * len(entry)
    spans: list[tuple[int, int]] = []
    opened: list[int] = []
    starts: list[int] = []
    position = 0
    for text in entry:
        starts.append(position)
        for character in text:
            if character == "[":
                opened.append(position)
            elif character == "]":
                if not opened:
                    return [False] * len(entry)
                start = opened.pop()
                if not opened and position - start + 1 >= EDITOR_NOTE_MIN_CHARS:
                    spans.append((start, position + 1))
            position += 1
    if opened:
        return [False] * len(entry)
    for start, end in spans:
        for index, text in enumerate(entry):
            low, high = max(start, starts[index]), min(end, starts[index] + len(text))
            noted[index] += max(0, high - low)
    return [
        bool(text) and len(text) - inside <= EDITOR_NOTE_MAX_OWN * len(text)
        for text, inside in zip(entry, noted, strict=True)
    ]


def mark_editor_notes(con: sqlite3.Connection, kg_name: str) -> int:
    """Set ``editor_note`` on the note passages of one diary.

    Only dated chunks are read, so a book, which has brackets of its own, is
    never marked.

    :param con: The open passage pack.
    :param kg_name: The diary whose entries to read.
    :returns: How many passages were marked.
    """
    # Parts are named chunk_9, chunk_10: shorter names first, or 10 precedes 2.
    rows = con.execute(
        "SELECT rowid, timestamp, content FROM passages "
        " WHERE kg_name = ? AND kind = 'chunk' AND timestamp IS NOT NULL AND editor_note = 0 "
        " ORDER BY timestamp, length(file_path), file_path, char_start, rowid",
        (kg_name,),
    ).fetchall()
    marked: list[tuple[int]] = []
    start = 0
    for end in range(1, len(rows) + 1):
        if end < len(rows) and rows[end][1] == rows[start][1]:
            continue
        flags = editor_note_passages([row[2] for row in rows[start:end]])
        marked += [(row[0],) for row, flag in zip(rows[start:end], flags, strict=True) if flag]
        start = end
    con.executemany("UPDATE passages SET editor_note = 1 WHERE rowid = ?", marked)
    con.commit()
    return len(marked)


def insert_notes(
    con: sqlite3.Connection, kg_name: str, notes: dict[str, list[dict[str, str]]]
) -> tuple[int, int]:
    """Give each note cut from a diary a passage of its own, read but not searched.

    A note takes its passage's ``file_path`` and the next ``char_start``, so a
    reader that orders a day by those columns shows it right after.

    :param con: The open passage pack.
    :param kg_name: The diary the notes belong to.
    :param notes: The diary's notes by day, from
        :func:`gutenberg_kg.diary.notes.read_notes`.
    :returns: How many notes were inserted, and how many of those were placed
        by guess because their context was not found in the day's passages.
    """
    columns = (
        "kg_name, kg_kind, kind, name, title, node_title, author, genre, book, "
        "file_path, chapter, timestamp"
    )
    inserted = guessed = 0
    for day, day_notes in notes.items():
        rows = con.execute(
            "SELECT rowid, id, char_start, content FROM passages "
            " WHERE kg_name = ? AND kind = 'chunk' AND timestamp = ? "
            " ORDER BY length(file_path), file_path, char_start, rowid",
            (kg_name, day),
        ).fetchall()
        if not rows:
            continue
        places, unplaced = place_notes([row[3] for row in rows], day_notes)
        guessed += unplaced
        after: dict[int, int] = {}
        for number, (place, note) in enumerate(zip(places, day_notes, strict=True)):
            rowid, passage_id, char_start, _ = rows[place]
            after[place] = after.get(place, 0) + 1
            con.execute(
                f"INSERT INTO passages (id, {columns}, char_start, editor_note, content) "  # noqa: S608
                f"SELECT ?, {columns}, ?, 1, ? FROM passages WHERE rowid = ?",
                (
                    f"{passage_id}:note{number}",
                    (char_start or 0) + after[place],
                    note["text"],
                    rowid,
                ),
            )
            inserted += 1
    con.commit()
    return inserted, guessed


def chunk_gaps(
    rows: Sequence[tuple[Any, str, int, str]], corpus_root: Path
) -> list[tuple[str, Any]]:
    """What the source has after each chunk that is followed by another.

    A chunk whose text is not its source slice at ``char_start`` (a truncated
    passage, or a corpus edited since the build) is left out.

    :param rows: ``(key, file_path, char_start, text)``, ordered by file and offset.
    :param corpus_root: Directory the chunks' ``file_path`` is relative to.
    :returns: ``(gap, key)`` for each chunk with a known gap.
    """
    gaps: list[tuple[str, Any]] = []
    source: str | None = None
    source_path: str | None = None
    for (key, file_path, start, content), following in zip(rows, rows[1:]):
        if following[1] != file_path:
            continue
        if file_path != source_path:
            path = corpus_root / file_path
            source = path.read_text(encoding="utf-8") if path.is_file() else None
            source_path = file_path
        if source is None or source[start : start + len(content)] != content:
            continue
        next_start, next_content = following[2], following[3]
        if source[next_start : next_start + len(next_content)] != next_content:
            continue
        gap = chunk_gap(source, start + len(content), next_start)
        if gap is not None:
            gaps.append((gap, key))
    return gaps


def fill_chunk_gaps(con: sqlite3.Connection, kg_name: str, corpus_root: Path) -> int:
    """Set ``gap_after`` on each chunk of *kg_name* from its source document.

    A chunk whose text is not its source slice at ``char_start`` (a truncated
    passage, or a corpus edited since the build) gets no gap, and the reader
    falls back to a blank line, as it did before this column existed.

    :param con: The open passage pack.
    :param kg_name: The source whose chunks to fill.
    :param corpus_root: Directory the chunks' ``file_path`` is relative to.
    :returns: How many chunks got a gap.
    """
    rows = con.execute(
        "SELECT rowid, file_path, char_start, content FROM passages "
        " WHERE kg_name = ? AND kind = 'chunk' AND file_path IS NOT NULL "
        "   AND char_start IS NOT NULL ORDER BY file_path, char_start",
        (kg_name,),
    ).fetchall()
    updates = chunk_gaps(rows, corpus_root)
    con.executemany("UPDATE passages SET gap_after = ? WHERE rowid = ?", updates)
    con.commit()
    return len(updates)


def build_passage_pack(
    dest: Path,
    sources: Sequence[_PassageSource],
    *,
    catalog: dict[str, dict],
    dtype: str = "int8",
    max_chars: int = 0,
    with_vectors: bool = True,
    browse_window: int = BROWSE_WINDOW_TRIGGER_CHARS,
    corpus_root: Path | None = None,
    progress=None,
) -> PackStats:
    """Write a passage pack: content, an FTS5 index over it, and the vectors.

    Passages are written first so SQLite assigns their rowids; vectors are then
    streamed in against those same rowids. A passage whose vector is missing
    from the source store is kept — it stays findable lexically and readable in
    Browse — and counted in ``missing_vectors`` so a partial store is visible
    rather than silent.

    The pack id is ``<kg_name>:<node_id>``, not the source node id verbatim.
    Diary node ids (``chunk:entry_0000_chunk_0.md:0000``) name the entry file
    within a book but not the book, and every diary numbers its entries from
    ``entry_0000`` — so merging four diaries into one table keyed by the raw
    id silently dropped every later diary's colliding rows (4,601 of 27,462
    passages, found 2026-09-01). The prefix restores uniqueness while keeping
    the id an opaque string, which is all the search code here and the Swift
    engine ever treat it as. The insert is a plain INSERT, so any residual
    collision fails the export instead of shrinking the pack.

    :param dest: Output path.
    :param sources: KGs to merge into this pack (one for books, four for diaries).
    :param catalog: Parsed ``catalog.json``, for per-book title/author.
    :param dtype: ``"int8"`` (default, ~3x smaller) or ``"float"``.
    :param max_chars: Per-passage truncation; 0 keeps passages whole.
    :param with_vectors: Skip the vector stage entirely when False.
    :param corpus_root: Source documents, for :func:`fill_chunk_gaps`. ``None``
        leaves ``gap_after`` empty (diaries, or a bundle without its corpus).
    :param progress: Optional ``callable(str)`` for status lines.
    :returns: Stats for the finished pack.
    """
    say = progress or (lambda _message: None)
    diary_meta = _diary_meta()

    con = _fresh_db(dest, _PASSAGE_SCHEMA)
    rowid_by_id: dict[str, int] = {}
    stats = PackStats(path=dest)
    try:
        insert = (
            "INSERT INTO passages"
            "(id, kg_name, kg_kind, kind, name, title, node_title, author, genre, "
            " book, file_path, char_start, chapter, timestamp, content) "
            "VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)"
        )
        for source in sources:
            fixed = source.fixed_meta or diary_meta.get(source.kg_name)
            written = 0
            batch: list[tuple] = []
            for record in iter_source_passages(
                source.graph, max_chars=max_chars, allowed_keys=source.allowed_keys
            ):
                genre, book = split_source_path(record["file_path"])
                meta = catalog.get(f"{genre}/{book}", {}) if genre and book else {}
                batch.append(
                    (
                        f"{source.kg_name}:{record['id']}",
                        source.kg_name,
                        source.kg_kind,
                        record["kind"],
                        record["name"],
                        (fixed or {}).get("title") or meta.get("title") or book,
                        record["title"],
                        (fixed or {}).get("author") or meta.get("author"),
                        (fixed or {}).get("genre") or meta.get("genre") or genre,
                        book,
                        record["file_path"],
                        record["char_start"],
                        record["chapter"],
                        record["timestamp"],
                        record["text"],
                    )
                )
                if len(batch) >= 2000:
                    con.executemany(insert, batch)
                    written += len(batch)
                    batch = []
            if batch:
                con.executemany(insert, batch)
                written += len(batch)
            con.commit()
            stats.passages += written
            say(f"  {source.kg_name}: {written:,} passages")
            cut, guessed = insert_notes(con, source.kg_name, read_notes(source.graph.parent))
            if cut:
                stats.passages += cut
                stats.editor_notes += cut
                say(f"  {source.kg_name}: {cut:,} editor's notes, read but not searched")
            if guessed:
                say(f"  [!] {source.kg_name}: {guessed:,} notes placed by guess")
            # Notes are cut before the diary is split; this finds what was missed.
            # A diary split with ``--search-notes`` keeps them searchable on purpose.
            searched = notes_searched(source.graph.parent / STORE_NOTES_NAME)
            notes = 0 if searched else mark_editor_notes(con, source.kg_name)
            if notes:
                stats.editor_notes += notes
                say(f"  [!] {source.kg_name}: {notes:,} passages still read as notes")
            if corpus_root is not None:
                gaps = fill_chunk_gaps(con, source.kg_name, corpus_root)
                say(f"  {source.kg_name}: {gaps:,} chunk gaps from the source")

        windowed = window_oversized_sections(con, trigger_chars=browse_window)
        if windowed:
            stats.passages += windowed
            say(f"  {windowed:,} synthetic Browse sections (split over {browse_window:,} chars)")

        # Synthetic sections are deliberately excluded: they have no source
        # vector, and counting them would report thousands of phantom misses.
        # So are editor's notes, which are not searched.
        for node_id, rowid in con.execute(
            "SELECT id, rowid FROM passages WHERE id NOT LIKE ? AND editor_note = 0",
            (f"%{_PART_MARKER}%",),
        ):
            rowid_by_id[node_id] = rowid

        say("  building the FTS5 index over clean passage text…")
        con.executescript(_FTS_SCHEMA)
        # Not 'rebuild', which indexes every row: the notes stay out.
        # Nor verse numbers, which would split a phrase that runs across two
        # verses. Only verse chunks have a chapter.
        con.create_function("without_verse_numbers", 1, without_verse_numbers, deterministic=True)
        con.execute(
            "INSERT INTO passages_fts(rowid, content) "
            "SELECT rowid, CASE WHEN chapter IS NULL THEN content "
            "ELSE without_verse_numbers(content) END FROM passages WHERE editor_note = 0"
        )
        from gutenberg_kg.library_check import verses_indexed_with_numbers  # noqa: PLC0415

        verses = con.execute(
            "SELECT rowid, content FROM passages "
            "WHERE kind = 'chunk' AND chapter IS NOT NULL AND editor_note = 0"
        ).fetchall()
        numbered = verses_indexed_with_numbers(con, "passages_fts", verses)
        if numbered:
            raise ExportError(f"{numbered:,} verse chunks have verse numbers in the word index")
        con.commit()
        _stamp(
            con,
            {
                "pack": dest.stem,
                "pack_version": PACK_VERSION,
                "generated": datetime.now(UTC).isoformat(timespec="seconds"),
                "embed_model": EMBED_MODEL,
                "embed_dim": EMBED_DIM,
                "vector_dtype": dtype if with_vectors else "none",
                "rrf_k": RRF_K,
                "kgs": ",".join(s.kg_name for s in sources),
            },
        )
        con.commit()
    finally:
        con.close()

    if with_vectors:
        stats.sidecar, stats.vectors, stats.missing_vectors = write_vector_sidecar(
            dest, sources, rowid_by_id, dtype=dtype, progress=say
        )
        if stats.sidecar is not None:
            stats.sidecar_bytes = stats.sidecar.stat().st_size
            stats.sidecar_sha256 = _sha256(stats.sidecar)

    return _finalise(dest, stats)


def write_vector_sidecar(
    pack: Path,
    sources: Sequence[_PassageSource],
    rowid_by_id: dict[str, int],
    *,
    dtype: str,
    progress,
) -> tuple[Path | None, int, int]:
    """Write ``<pack>.vectors`` and point each passage at its row.

    The sidecar is a header plus row-major vectors — nothing else. The device
    memory-maps it and multiplies straight out of the mapping, so a query never
    allocates and the OS pages in only the part it touches. That is also why
    the vectors do not live in the pack as a ``vec0`` table: reading one needs
    the sqlite-vec C extension compiled into the app, and vec0's search is
    brute force regardless, so the extension would buy nothing.

    ``passages.vector_index`` is dense (0..N-1) rather than the passage rowid,
    because a passage whose vector the source store lacks must not leave a hole
    in the file.

    :param pack: The pack whose passages were just written.
    :param sources: KGs whose vector stores to stream.
    :param rowid_by_id: Node id → the rowid its passage got.
    :param dtype: ``"int8"`` or ``"float"``.
    :param progress: Status callable.
    :returns: ``(sidecar_path, vectors_written, passages_without_a_vector)``.
    """
    _load_numpy()  # fail before writing a partial file, not halfway through one
    sidecar = pack.with_suffix(".vectors")
    itemsize = _DTYPE_ITEMSIZE[dtype]

    con = sqlite3.connect(str(pack))
    written = 0
    try:
        con.executescript("PRAGMA journal_mode=OFF; PRAGMA synchronous=OFF;")
        with open(sidecar, "wb") as handle:
            handle.write(b"\0" * VECTOR_HEADER_BYTES)  # backfilled once count is known
            seen: set[int] = set()
            assignments: list[tuple[int, int]] = []
            for source in sources:
                if source.vectors is None:
                    progress(f"  {source.kg_name}: no vector store — lexical search only")
                    continue
                source_start = written
                for node_id, vector in iter_source_vectors(
                    source.vectors, allowed_keys=source.allowed_keys
                ):
                    # The pack id is namespaced by kg_name, so a vector can only
                    # ever land on a row from its own KG — a diary's vector
                    # cannot claim another diary's colliding node id.
                    rowid = rowid_by_id.get(f"{source.kg_name}:{node_id}")
                    if rowid is None or rowid in seen:
                        continue
                    seen.add(rowid)
                    encoded = encode_vector(vector, dtype)
                    if len(encoded) != EMBED_DIM * itemsize:
                        raise ExportError(
                            f"{node_id} has {len(encoded) // itemsize} dimensions, "
                            f"expected {EMBED_DIM}"
                        )
                    handle.write(encoded)
                    assignments.append((written, rowid))
                    written += 1
                progress(
                    f"  {source.kg_name}: {written - source_start:,} vectors written ({dtype})"
                )

            handle.flush()
            handle.seek(0)
            handle.write(_vector_header(dtype, EMBED_DIM, written))

        with con:
            con.executemany("UPDATE passages SET vector_index = ? WHERE rowid = ?", assignments)
    finally:
        con.close()

    if written == 0:
        sidecar.unlink(missing_ok=True)
        return None, 0, len(rowid_by_id)
    return sidecar, written, len(rowid_by_id) - written


def _vector_header(dtype: str, dim: int, count: int) -> bytes:
    """Build the sidecar's fixed 32-byte header.

    :param dtype: ``"int8"`` or ``"float"``.
    :param dim: Embedding dimensionality.
    :param count: Vectors in the file.
    :returns: Exactly :data:`VECTOR_HEADER_BYTES` bytes.
    """
    header = bytearray(VECTOR_HEADER_BYTES)
    header[0:8] = VECTOR_MAGIC
    header[8] = _DTYPE_CODES[dtype]
    header[12:16] = int(dim).to_bytes(4, "little")
    header[16:24] = int(count).to_bytes(8, "little")
    return bytes(header)


def read_vector_sidecar(sidecar: Path):
    """Memory-map a sidecar and return ``(matrix, dtype)``.

    :param sidecar: A ``.vectors`` file.
    :returns: An ``(count, dim)`` numpy array viewing the file, and its dtype
        name.
    :raises ExportError: If the magic, dimension or length do not agree — a
        truncated download is the failure this catches.
    """
    numpy = _load_numpy()
    with open(sidecar, "rb") as handle:
        header = handle.read(VECTOR_HEADER_BYTES)
    if len(header) < VECTOR_HEADER_BYTES or header[0:8] != VECTOR_MAGIC:
        raise ExportError(f"{sidecar} is not a GutenbergKG vector sidecar")
    codes = {code: name for name, code in _DTYPE_CODES.items()}
    dtype = codes.get(header[8])
    if dtype is None:
        raise ExportError(f"{sidecar} has an unknown vector dtype ({header[8]})")
    dim = int.from_bytes(header[12:16], "little")
    count = int.from_bytes(header[16:24], "little")
    expected = VECTOR_HEADER_BYTES + count * dim * _DTYPE_ITEMSIZE[dtype]
    actual = sidecar.stat().st_size
    if actual != expected:
        raise ExportError(
            f"{sidecar} is {actual} bytes, expected {expected} for "
            f"{count} x {dim} {dtype} — truncated?"
        )
    numpy_dtype = numpy.int8 if dtype == "int8" else numpy.float32
    matrix = numpy.memmap(
        sidecar, dtype=numpy_dtype, mode="r", offset=VECTOR_HEADER_BYTES, shape=(count, dim)
    )
    return matrix, dtype


# --------------------------------------------------------------------------
# Reference retrieval over a finished pack
#
# This is the specification the Swift LocalRetrieval must reproduce, and the
# thing golden.json records. It is a direct translation of
# handler._semantic_search onto the pack's schema — same oversampling, same
# RRF constant, same score arithmetic.
# --------------------------------------------------------------------------


def fts_terms(query: str) -> list[str]:
    """Tokenise a query into bare alphanumeric terms for FTS5.

    Strips apostrophes, quotes and punctuation that would otherwise be read as
    FTS5 query syntax, so ``Lot's`` becomes ``lot``, ``s``. Mirrors
    ``doc_kg.store._fts_terms``.

    :param query: The user's query text.
    :returns: The searchable terms, in order; empty when nothing is searchable.
    """
    return [t for t in ("".join(c if c.isalnum() else " " for c in query)).split() if t]


def fts_phrase_expression(query: str) -> str:
    """The exact-phrase FTS5 expression: every term, adjacent and in order.

    Tried *before* :func:`fts_match_expression`, because a rare phrase diluted
    in a long chunk is exactly what the dense channel buries — "pillar of salt"
    ranks the Lot's-wife verse 604th on cosine alone, and only a phrase match
    recovers it. ``doc_kg.store.GraphStore.search_lexical`` does the same two
    steps in the same order; this is the pack's copy of that behaviour.

    :param query: The user's query text.
    :returns: A quoted phrase expression, or ``""`` when nothing is searchable.
    """
    terms = fts_terms(query)
    return '"' + " ".join(terms) + '"' if terms else ""


def fts_match_expression(query: str) -> str:
    """The any-term FTS5 expression — the recall fallback behind the phrase.

    Every term is quoted and the terms are OR-ed, so an apostrophe or a
    question mark in the query cannot become FTS5 syntax — and a query is never
    rejected wholesale for one odd character.

    :param query: The user's query text.
    :returns: An FTS5 MATCH expression, or ``""`` when nothing is searchable.
    """
    return " OR ".join(f'"{term}"' for term in fts_terms(query))


def _scope_clause(*, genre: str | None, author: str | None = None, prefix: str = "") -> str:
    """The worker's search scope as SQL: searchable kinds, optionally one genre or author.

    :param genre: Genre slug to restrict to, or None.
    :param author: Author to restrict to, or None.
    :param prefix: Table alias prefix (``"p."``) when the clause sits in a join.
    :returns: A WHERE fragment; a bound ``?`` follows for the genre and then
        for the author, each when given.
    """
    kinds = ", ".join(f"'{kind}'" for kind in SEARCHED_KINDS)
    clause = f"{prefix}kind IN ({kinds})"
    if genre:
        clause += f" AND {prefix}genre = ?"
    if author:
        clause += f" AND {prefix}author = ?"
    return clause


def search_pack_with_provenance(
    pack: Path,
    query_vector,
    query_text: str,
    *,
    k: int = 10,
    genre: str | None = None,
    author: str | None = None,
    min_score: float = 0.0,
    lexical: bool = True,
) -> tuple[list[dict], set[str]]:
    """Run the packed corpus's own hybrid search — dense + BM25, fused by RRF.

    A direct translation of ``handler._semantic_search`` onto the pack: same
    ``k * 3`` oversampling in both channels, same :data:`RRF_K`, same
    ``round(1 - distance, 4)`` score, and the same hydrate-missing-cosine step
    so every fused hit carries an honest score.

    The dense channel is a dot product over the memory-mapped sidecar rather
    than a vec0 query, which is what the Swift engine does with Accelerate.
    Both are exhaustive, so this is the same ranking by a simpler route.

    :param pack: A passage pack (its sidecar sits beside it).
    :param query_vector: The query embedding (numpy float32, 384-d).
    :param query_text: The raw query, for the lexical channel.
    :param k: Hits to return.
    :param genre: Restrict to one genre, as the worker's ``genre_filter`` does.
    :param author: Restrict to one author, as the app does for a question
        that names one diarist.
    :param min_score: Drop hits below this cosine score.
    :param lexical: Include the BM25 channel. False gives the dense channel
        alone, which is what :func:`verify_pack` compares against dense
        ground truth — fusing BM25 into one side of that comparison made the
        quantisation gate report hybrid-vs-dense divergence as recall loss.
    :returns: Hit dicts in the worker's shape, best-first, and the node ids
        among them the lexical channel rescued -- found by BM25 outside the
        dense top ``k``.  :func:`build_golden` needs the second to record the
        ``corpus=all`` merge the way the worker and the app perform it.
    """
    numpy = _load_numpy()
    con = sqlite3.connect(f"file:{pack}?mode=ro", uri=True)
    con.row_factory = sqlite3.Row
    try:
        scope = _scope_clause(genre=genre, author=author)
        params: list[object] = [value for value in (genre, author) if value]

        dense_ids: list[str] = []
        distance_by_id: dict[str, float] = {}
        sidecar = pack.with_suffix(".vectors")
        if sidecar.exists():
            matrix, dtype = read_vector_sidecar(sidecar)
            rows = con.execute(
                f"SELECT id, vector_index FROM passages WHERE vector_index IS NOT NULL AND {scope}",
                params,
            ).fetchall()
            if rows:
                ids = [row["id"] for row in rows]
                indices = numpy.fromiter(
                    (row["vector_index"] for row in rows), dtype=numpy.int64, count=len(rows)
                )
                # int8 rows are unit vectors scaled by 127; the scale cancels
                # once the similarity is renormalised, so ranking is unaffected.
                candidates = numpy.asarray(matrix[indices], dtype=numpy.float32)
                norms = numpy.linalg.norm(candidates, axis=1).clip(min=1e-12)
                query = numpy.asarray(query_vector, dtype=numpy.float32)
                query = query / max(float(numpy.linalg.norm(query)), 1e-12)
                similarity = (candidates @ query) / norms
                order = numpy.argsort(-similarity)[: k * 3]
                dense_ids = [ids[i] for i in order]
                distance_by_id = {ids[i]: 1.0 - float(similarity[i]) for i in order}
                # Keep every candidate's score available for the lexical
                # hydration step below, without re-reading the sidecar.
                _all_scores = {ids[i]: float(similarity[i]) for i in range(len(ids))}
            else:
                _all_scores = {}
        else:
            _all_scores = {}

        lexical_ids: list[str] = []
        if lexical:
            lex_sql = (
                "SELECT p.id AS id FROM passages_fts f "
                "JOIN passages p ON p.rowid = f.rowid "
                f"WHERE passages_fts MATCH ? AND {_scope_clause(genre=genre, author=author, prefix='p.')} "
                "ORDER BY bm25(passages_fts) LIMIT ?"
            )

            def run_lexical(expression: str) -> list[str]:
                if not expression:
                    return []
                try:
                    return [r["id"] for r in con.execute(lex_sql, [expression, *params, k * 3])]
                except sqlite3.Error:
                    return []

            # Phrase first, then any-term for recall — the order
            # ``GraphStore.search_lexical`` uses. A phrase hit is a literal
            # match and deserves to seed the fusion; the OR form is what keeps
            # a query with no adjacent match from returning nothing at all.
            lexical_ids = run_lexical(fts_phrase_expression(query_text))
            if not lexical_ids:
                lexical_ids = run_lexical(fts_match_expression(query_text))

        # Hydrate cosine for lexical-only ids so every fused hit carries an
        # honest score — handler._semantic_search does exactly this.
        for node_id in lexical_ids:
            if node_id not in distance_by_id and node_id in _all_scores:
                distance_by_id[node_id] = 1.0 - _all_scores[node_id]
        lexical_ids = [i for i in lexical_ids if i in distance_by_id]

        ordered = rrf_fuse(dense_ids, lexical_ids, k) if lexical_ids else dense_ids[:k]
        # What the dense channel would have returned on its own.  A lexical hit
        # outside it is one cosine did not find -- the definition
        # ``LocalRetrieval.search`` uses, so the golden ``all`` ranking and the
        # app's are built from the same set.
        dense_top = set(dense_ids[:k])
        rescued = {i for i in lexical_ids if i not in dense_top}
        if not ordered:
            return [], set()

        placeholders = ", ".join("?" for _ in ordered)
        by_id = {
            row["id"]: dict(row)
            for row in con.execute(f"SELECT * FROM passages WHERE id IN ({placeholders})", ordered)
        }
        hits = []
        for node_id in ordered:
            row = by_id.get(node_id)
            if row is None:
                continue
            score = round(1.0 - distance_by_id.get(node_id, 1.0), 4)
            if score < min_score:
                continue
            hits.append(
                {
                    "kg_name": row["kg_name"],
                    "kg_kind": row["kg_kind"],
                    "node_id": node_id,
                    "name": row["name"] or row["title"] or "",
                    "kind": row["kind"],
                    "score": score,
                    "summary": row["content"],
                    "source_path": row["file_path"] or "",
                    "content": row["content"],
                    "timestamp": row["timestamp"],
                    "genre": row["genre"],
                    "title": row["title"],
                    "author": row["author"],
                }
            )
        return hits, rescued & {h["node_id"] for h in hits}
    finally:
        con.close()


def search_pack(
    pack: Path,
    query_vector,
    query_text: str,
    *,
    k: int = 10,
    genre: str | None = None,
    author: str | None = None,
    min_score: float = 0.0,
    lexical: bool = True,
) -> list[dict]:
    """Run the packed corpus's own hybrid search — dense + BM25, fused by RRF.

    :func:`search_pack_with_provenance` without the rescued set; see it for the
    parameters.
    """
    return search_pack_with_provenance(
        pack,
        query_vector,
        query_text,
        k=k,
        genre=genre,
        author=author,
        min_score=min_score,
        lexical=lexical,
    )[0]


def rrf_fuse[Id: Hashable](dense_ids: Sequence[Id], lexical_ids: Sequence[Id], k: int) -> list[Id]:
    """Blend two rank lists with reciprocal rank fusion.

    Byte-for-byte the arithmetic in ``handler._rrf_fuse``, at the same
    :data:`RRF_K`. A hit ranked well by either channel floats up; one ranked by
    both wins.

    :param dense_ids: Ids best-first by cosine.
    :param lexical_ids: Ids best-first by BM25.
    :param k: How many fused ids to return.
    :returns: Fused ids, best-first.
    """
    scores: dict[Id, float] = {}
    # Lexical first, so a cross-channel tie goes to the exact match.
    for rank, node_id in enumerate(lexical_ids):
        scores[node_id] = scores.get(node_id, 0.0) + 1.0 / (RRF_K + rank)
    for rank, node_id in enumerate(dense_ids):
        scores[node_id] = scores.get(node_id, 0.0) + 1.0 / (RRF_K + rank)
    return sorted(scores, key=lambda i: -scores[i])[:k]


def _make_embedder():
    """Load the corpus embedder — the same model the vectors were built with.

    :returns: An embedder exposing ``embed_texts``.
    :raises ExportError: When the embedder cannot be loaded, naming the flag
        that skips the step instead.
    """
    try:
        from kg_utils.embedder import SentenceTransformerEmbedder  # noqa: PLC0415

        return SentenceTransformerEmbedder(EMBED_MODEL)
    except Exception as exc:  # noqa: BLE001 — any import/download failure
        raise ExportError(
            f"could not load the embedder {EMBED_MODEL} ({exc}). "
            "Pass --no-golden to build the packs without the parity file."
        ) from exc


def build_golden(
    packs: dict[str, Path],
    *,
    k: int,
    dtype: str,
    queries: Sequence[str] = GOLDEN_QUERIES,
    progress=None,
) -> dict:
    """Record each golden query's top-k, as the packs themselves answer it.

    The Swift engine is correct when it reproduces this file: same node ids in
    roughly the same order, same scores to two decimal places. Divergence
    localises to one of two places — the WordPiece tokenizer in front of the
    Core ML embedder, or the int8 quantisation — which is what makes the gate
    worth having.

    :param packs: ``{"gutenberg": path, "diaries": path}``; missing keys skipped.
    :param k: Hits to record per query.
    :param dtype: The packs' vector dtype.
    :param queries: Queries to record.
    :param progress: Optional status callable.
    :returns: The golden document, ready to serialise.
    """
    say = progress or (lambda _message: None)
    embedder = _make_embedder()
    say(f"  embedding {len(queries)} golden queries…")
    vectors = embedder.embed_texts(list(queries))

    def ranked(hits: Sequence[dict]) -> list[dict]:
        return [
            {"rank": rank, "node_id": hit["node_id"], "score": hit["score"]}
            for rank, hit in enumerate(hits)
        ]

    entries = []
    for query, vector in zip(queries, vectors, strict=False):
        record: dict = {"query": query, "packs": {}}
        per_pack: dict[str, list[dict]] = {}
        rescued: set[str] = set()
        for name, path in packs.items():
            hits, found = search_pack_with_provenance(path, vector, query, k=k)
            per_pack[name] = hits
            rescued |= found
            record["packs"][name] = ranked(hits)
        # The ``corpus=all`` ranking, from the same per-pack lists recorded
        # above, folded by the worker's own merge.  This is what makes the
        # golden file a reference for the cross-pack merge and not only for
        # each pack alone -- until it was recorded, nothing checked that the
        # app and the worker fold the two lists the same way.
        if "gutenberg" in per_pack and "diaries" in per_pack:
            record["all"] = ranked(
                merge_by_rank(
                    per_pack["gutenberg"],
                    per_pack["diaries"],
                    k,
                    rrf_k=RRF_K,
                    lexically_rescued=rescued,
                )
            )
        entries.append(record)

    return {
        "generated": datetime.now(UTC).isoformat(timespec="seconds"),
        "embed_model": EMBED_MODEL,
        "embed_dim": EMBED_DIM,
        "vector_dtype": dtype,
        "rrf_k": RRF_K,
        "k": k,
        # Recorded so the app can assert its own constant equals this one,
        # by name, rather than discover a drift as ranking symptoms.
        "rescue_tolerance": RESCUE_TOLERANCE,
        # max_rank_drift bounds how far a shared hit may move between the
        # reference and the Swift engine. It is not zero because the dense
        # channels differ in their last bits — numpy's argsort over
        # dequantised int8 against Accelerate's dot product — so near-ties
        # come back in either order, and a tie swapped is not a ranking
        # fault. It is small because losing the fused order altogether (say,
        # by re-sorting on cosine) moves a lexically-promoted hit much
        # further than a place or two.
        "tolerance": {"rank_overlap": 0.9, "score_delta": 0.02, "max_rank_drift": 2},
        "queries": entries,
    }


def verify_pack(
    pack: Path,
    source: _PassageSource,
    *,
    k: int,
    dtype: str,
    queries: Sequence[str] = GOLDEN_QUERIES,
    progress=None,
) -> dict:
    """Measure what quantisation cost, against exact fp32 ground truth.

    Computes the true top-k by brute force over the *source* vectors — the same
    method ``benchmarks/bench_sqlite_vec.py`` uses — and compares it with what
    the pack's dense channel returns (``search_pack(..., lexical=False)``; the
    BM25 channel is deliberately off, because ground truth here is dense-only
    and fusing lexical hits into one side reported the divergence as recall
    loss — measured at 0.567 apparent vs 0.958 actual on 2026-09-01). This is
    a build-time gate: an int8 recall that has quietly fallen is something to
    see here, not in a user's answer.

    :param pack: The finished pack.
    :param source: The KG whose source vectors are the ground truth.
    :param k: Depth to compare at.
    :param dtype: The pack's vector dtype.
    :param queries: Queries to check.
    :param progress: Optional status callable.
    :returns: ``{"recall_at_k", "mean_score_delta", "queries": [...]}``.
    """
    say = progress or (lambda _message: None)
    numpy = _load_numpy()
    embedder = _make_embedder()

    say("  loading source vectors for exact ground truth…")
    ids: list[str] = []
    rows: list = []
    for node_id, vector in iter_source_vectors(source.vectors, allowed_keys=source.allowed_keys):
        ids.append(f"{source.kg_name}:{node_id}")
        rows.append(vector)
    if not rows:
        raise ExportError("no source vectors to verify against")
    matrix = numpy.vstack(rows).astype(numpy.float32)
    matrix /= numpy.linalg.norm(matrix, axis=1, keepdims=True).clip(min=1e-12)

    # Ground truth is over the pack's own id set, so a passage the pack
    # deliberately omits never counts as a miss.
    con = sqlite3.connect(f"file:{pack}?mode=ro", uri=True)
    try:
        packed_ids = {row[0] for row in con.execute("SELECT id FROM passages")}
    finally:
        con.close()
    keep = [i for i, node_id in enumerate(ids) if node_id in packed_ids]
    matrix = matrix[keep]
    ids = [ids[i] for i in keep]

    vectors = embedder.embed_texts(list(queries))
    recalls: list[float] = []
    deltas: list[float] = []
    per_query = []
    for query, vector in zip(queries, vectors, strict=False):
        qvec = numpy.asarray(vector, dtype=numpy.float32)
        qvec = qvec / max(float(numpy.linalg.norm(qvec)), 1e-12)
        exact_scores = matrix @ qvec
        top = numpy.argsort(-exact_scores)[:k]
        expected = {ids[i]: float(exact_scores[i]) for i in top}

        got = search_pack(pack, vector, query, k=k, lexical=False)
        got_ids = [hit["node_id"] for hit in got]
        overlap = len(set(got_ids) & set(expected)) / max(len(expected), 1)
        recalls.append(overlap)

        query_deltas = [
            abs(hit["score"] - expected[hit["node_id"]])
            for hit in got
            if hit["node_id"] in expected
        ]
        deltas.extend(query_deltas)
        per_query.append(
            {
                "query": query,
                "recall": round(overlap, 4),
                "mean_score_delta": round(sum(query_deltas) / len(query_deltas), 5)
                if query_deltas
                else None,
            }
        )
        say(f"  {overlap:.2f}  {query}")

    return {
        "k": k,
        "vector_dtype": dtype,
        "recall_at_k": round(sum(recalls) / len(recalls), 4) if recalls else 0.0,
        "mean_score_delta": round(sum(deltas) / len(deltas), 5) if deltas else None,
        "queries": per_query,
    }


def _is_right(question: LabeledQuery, hit: dict) -> bool:
    """Whether a hit is in the place a labeled question names.

    :param question: The labeled question.
    :param hit: One hit from :func:`search_pack`.
    :returns: True when the hit's day or file path matches the label.
    """
    if question.days:
        day = (hit.get("timestamp") or "")[:10]
        return question.days[0] <= day <= question.days[1]
    return (hit.get("source_path") or "").startswith(question.paths)


def _has_answer(pack: Path, question: LabeledQuery) -> bool:
    """Whether a pack holds any searchable passage in the labeled place.

    :param pack: A passage pack.
    :param question: The labeled question.
    :returns: False when the pack was built without that diary or book.
    """
    clause = _scope_clause(genre=None, author=question.author) + " AND editor_note = 0"
    params: list[object] = [question.author] if question.author else []
    if question.days:
        clause += " AND substr(timestamp, 1, 10) BETWEEN ? AND ?"
        params += question.days
    else:
        clause += " AND (" + " OR ".join("substr(file_path, 1, ?) = ?" for _ in question.paths)
        clause += ")"
        params += [value for path in question.paths for value in (len(path), path)]
    con = sqlite3.connect(f"file:{pack}?mode=ro", uri=True)
    try:
        return (
            con.execute(f"SELECT 1 FROM passages WHERE {clause} LIMIT 1", params).fetchone()
            is not None
        )
    finally:
        con.close()


def score_labeled(
    packs: dict[str, Path],
    *,
    k: int,
    questions: Sequence[LabeledQuery] = LABELED_QUERIES,
    progress=None,
) -> dict:
    """Count how many labeled questions put a right passage in the top ``k``.

    Each question is searched the way the app searches it, dense and BM25
    fused, and again on the dense channel alone. Its rank is the place of the
    first hit in the labeled day span or book; a question with no such hit in
    the top ``k`` is a miss. A question whose pack is absent, or whose pack
    holds nothing in the labeled place, is skipped: a selective export leaves
    books and diaries out.

    This reports and never fails an export. No threshold is set.

    :param packs: ``{"gutenberg": path, "diaries": path}``; missing keys skipped.
    :param k: Depth searched.
    :param questions: The labeled questions.
    :param progress: Optional status callable.
    :returns: ``{"k", "scored", "skipped", "hybrid", "dense", "queries"}``.
        ``hybrid`` and ``dense`` each hold ``hit_at_1``, ``hit_at_5``,
        ``hit_at_k`` and ``mrr``.
    """
    say = progress or (lambda _message: None)
    asked = [q for q in questions if q.pack in packs and _has_answer(packs[q.pack], q)]
    skipped = [q.name for q in questions if q not in asked]
    channels = {"hybrid": True, "dense": False}
    ranks: dict[str, list[int | None]] = {name: [] for name in channels}
    if asked:
        vectors = _make_embedder().embed_texts([q.query for q in asked])
        for question, vector in zip(asked, vectors, strict=True):
            for name, lexical in channels.items():
                hits = search_pack(
                    packs[question.pack],
                    vector,
                    question.query,
                    k=k,
                    author=question.author,
                    lexical=lexical,
                )
                right = [i for i, hit in enumerate(hits, start=1) if _is_right(question, hit)]
                ranks[name].append(right[0] if right else None)

    def summary(found: list[int | None]) -> dict:
        placed = [rank for rank in found if rank is not None]
        return {
            "hit_at_1": sum(rank <= 1 for rank in placed),
            "hit_at_5": sum(rank <= 5 for rank in placed),
            "hit_at_k": len(placed),
            "mrr": round(sum(1 / rank for rank in placed) / len(found), 4) if found else 0.0,
        }

    hybrid = summary(ranks["hybrid"])
    result = {
        "k": k,
        "scored": len(asked),
        "skipped": skipped,
        "hybrid": hybrid,
        "dense": summary(ranks["dense"]),
        "queries": [
            {"name": q.name, "hybrid_rank": ranks["hybrid"][i], "dense_rank": ranks["dense"][i]}
            for i, q in enumerate(asked)
        ],
    }
    say(
        f"  {hybrid['hit_at_k']} of {len(asked)} labeled questions "
        f"have a right passage in the top {k}"
    )
    return result


# --------------------------------------------------------------------------
# Orchestration
# --------------------------------------------------------------------------


@dataclass
class ExportOptions:
    """Inputs to :func:`export_swift`.

    ``catalog_keys``, ``diary_dirs``, ``golden_queries``, ``product_name``,
    and ``product_version`` are the selective-bundle-export additions
    (``analysis/SELECTIVE_BUNDLE_EXPORT_PLAN.md`` phase 2). Every one of them
    defaults to ``None``, and ``None`` reproduces the export's original,
    unfiltered behaviour exactly — an existing caller that never sets them
    is unaffected.
    """

    bundle: Path = DEFAULT_BUNDLE
    out: Path | None = None
    dtype: str = "int8"
    max_chars: int = 0
    include_diaries: bool = True
    with_vectors: bool = True
    golden: bool = True
    golden_k: int = 10
    verify: bool = False
    force: bool = False
    #: Restrict to these ``"<genre>/<book>"`` keys. ``None`` keeps every book.
    catalog_keys: frozenset[str] | None = None
    #: Diary slugs to bundle. ``None`` defers to ``include_diaries`` (the
    #: original on/off switch); a tuple is an explicit allow-list, and an
    #: *empty* tuple explicitly means no diaries — distinct from ``None``,
    #: which is "unspecified, use the flag".
    diary_dirs: tuple[str, ...] | None = None
    #: Golden queries to record verbatim, e.g. a spec's own. ``None`` keeps
    #: the module-level :data:`GOLDEN_QUERIES`.
    golden_queries: tuple[str, ...] | None = None
    #: Recorded in the manifest's nested ``"product"`` block, only emitted
    #: when ``catalog_keys`` is set — an unfiltered export is not a named
    #: product and gets no such claim.
    product_name: str | None = None
    product_version: str | None = None
    #: The author voice table for ``core.pack``'s ``gender`` and ``accent``.
    voices_path: Path = VOICES_PATH

    def resolved_out(self) -> Path:
        """Output directory; defaults to ``<bundle>/swift``."""
        return Path(self.out) if self.out else Path(self.bundle) / "swift"


@dataclass
class ExportReport:
    """What an export produced."""

    out: Path
    packs: list[PackStats] = field(default_factory=list)
    golden: dict | None = None
    verification: dict | None = None
    relevance: dict | None = None
    text_coverage: dict | None = None
    elapsed_s: float = 0.0

    @property
    def total_bytes(self) -> int:
        return sum(pack.total_bytes for pack in self.packs)


def export_swift(options: ExportOptions, *, progress=None) -> ExportReport:
    """Build the on-device packs from a bundle.

    :param options: Export inputs.
    :param progress: Optional ``callable(str)`` for status lines.
    :returns: A report naming every file written.
    :raises ExportError: On a missing bundle, an unreadable store, or an
        existing output directory without ``force``.
    """
    say = progress or (lambda _message: None)
    started = time.perf_counter()

    if options.dtype not in ("int8", "float"):
        raise ExportError(f"dtype must be 'int8' or 'float', got {options.dtype!r}")
    # CORPUS_ROOT sits beside src/ in the checkout. From an installed package it
    # points into the environment, and the export used to skip the chunk gaps
    # without a word, shipping packs whose chapters lose text at every seam.
    if not CORPUS_ROOT.is_dir():
        raise ExportError(
            f"no corpus at {CORPUS_ROOT}. The export reads it for the gaps between "
            "chunks, and packs without them lose text where chunks meet. Run gutenkg "
            "from the gutenberg_kg checkout (`make export-swift`)."
        )

    bundle = locate_bundle(Path(options.bundle))
    # Before the old packs are cleared, so a refusal leaves them in place.
    from gutenberg_kg.library_check import library_problems  # noqa: PLC0415

    problems = library_problems(bundle.graph, CORPUS_ROOT)
    if problems:
        raise ExportError(
            f"{options.bundle} is not fit to export: {'; '.join(problems)}. "
            "Run `gutenkg check-library --repair`."
        )
    out = options.resolved_out()
    if out.exists() and any(out.iterdir()):
        if not options.force:
            raise ExportError(f"{out} is not empty — pass --force to overwrite it.")
        # Wipe rather than write over: a spec whose book set shrank must not
        # leave the previous run's orphaned pack files sitting next to the
        # new, smaller ones.
        #
        # Only this export's own artifacts, though. `gutenkg export-embedder`
        # writes BGEEmbedder.mlpackage, vocab.txt and embedder.json into this
        # same directory by default, so clearing every child destroyed the
        # Core ML model the packs are useless without -- silently, and needing
        # a separate toolchain to rebuild. The orphan the wipe exists to catch
        # is always one of the names below.
        for child in out.iterdir():
            if child.is_file() and (
                child.suffix in (".pack", ".vectors")
                or child.name in ("manifest.json", "golden.json")
            ):
                child.unlink()
    out.mkdir(parents=True, exist_ok=True)

    catalog = load_catalog(bundle.catalog)
    if not catalog:
        say("  WARNING: no catalog.json — books will carry no title or author")

    if options.diary_dirs is not None:
        allowed_diary_slugs = frozenset(options.diary_dirs)
        diaries = tuple(d for d in bundle.diaries if d.slug in allowed_diary_slugs)
    else:
        diaries = bundle.diaries if options.include_diaries else ()
    report = ExportReport(out=out)

    book_count = len(options.catalog_keys) if options.catalog_keys is not None else len(catalog)
    say(f"core.pack  ← {book_count} books")
    report.packs.append(
        build_core_pack(
            out / "core.pack",
            bundle=bundle,
            catalog=catalog,
            diary_count=len(diaries),
            catalog_keys=options.catalog_keys,
            voices=read_voices(options.voices_path),
        )
    )

    books_source = _PassageSource(
        graph=bundle.graph,
        kg_name="gutenberg",
        kg_kind="KGKind.GUTENBERG",
        vectors=bundle.vectors,
        allowed_keys=options.catalog_keys,
    )
    say("gutenberg.pack")
    report.packs.append(
        build_passage_pack(
            out / "gutenberg.pack",
            [books_source],
            catalog=catalog,
            dtype=options.dtype,
            max_chars=options.max_chars,
            with_vectors=options.with_vectors,
            corpus_root=CORPUS_ROOT,
            progress=say,
        )
    )

    if diaries:
        say("diaries.pack")
        report.packs.append(
            build_passage_pack(
                out / "diaries.pack",
                [
                    _PassageSource(
                        graph=diary.graph,
                        kg_name=diary.slug,
                        kg_kind="KGKind.DIARY",
                        vectors=diary.vectors,
                    )
                    for diary in diaries
                ],
                catalog=catalog,
                dtype=options.dtype,
                max_chars=options.max_chars,
                with_vectors=options.with_vectors,
                progress=say,
            )
        )

    pack_paths = {pack.path.stem: pack.path for pack in report.packs if pack.path.stem != "core"}

    if options.golden and options.with_vectors:
        say("golden.json")
        report.golden = build_golden(
            pack_paths,
            k=options.golden_k,
            dtype=options.dtype,
            queries=options.golden_queries or GOLDEN_QUERIES,
            progress=say,
        )
        (out / "golden.json").write_text(
            json.dumps(report.golden, indent=2, ensure_ascii=False), encoding="utf-8"
        )

    if options.verify and options.with_vectors and bundle.has_vectors:
        say(f"verifying {options.dtype} recall against exact fp32 ground truth")
        report.verification = verify_pack(
            out / "gutenberg.pack",
            books_source,
            k=options.golden_k,
            dtype=options.dtype,
            progress=say,
        )

    if options.verify and options.with_vectors:
        say("scoring the labeled questions")
        report.relevance = score_labeled(pack_paths, k=options.golden_k, progress=say)

    if options.verify:
        say("checking that the packs hold all of their source text")
        coverage = check_packs(out, CORPUS_ROOT)
        report.text_coverage = coverage.summary()
        gaps_path = out / "text_gaps.tsv"
        # A list left by an earlier failed export would describe other packs.
        gaps_path.unlink(missing_ok=True)
        if not coverage.ok:
            gaps_path.write_text(
                "source\twhere\tchars\ttext\n"
                + "".join(f"{g.source}\t{g.where}\t{g.chars}\t{g.text}\n" for g in coverage.gaps),
                encoding="utf-8",
            )
            raise ExportError(
                f"the packs lose source text: {len(coverage.gaps)} gaps of "
                f"{MAX_GAP_CHARS}+ characters, listed in {gaps_path}"
            )

    report.elapsed_s = time.perf_counter() - started
    (out / "manifest.json").write_text(
        json.dumps(_manifest(report, bundle, options), indent=2, ensure_ascii=False),
        encoding="utf-8",
    )
    return report


def _manifest(report: ExportReport, bundle: BundlePaths, options: ExportOptions) -> dict:
    """Describe the export for the app to check itself against.

    The embedder block is the important part: the pack's vectors are meaningless
    to a query embedded by a different model, so the app asserts this matches
    the embedder it ships before it searches anything.

    :param report: The finished export.
    :param bundle: The source bundle.
    :param options: The options used.
    :returns: The manifest document.
    """
    product = None
    if options.catalog_keys is not None:
        keys_digest = hashlib.sha256(
            "\n".join(sorted(options.catalog_keys)).encode("utf-8")
        ).hexdigest()
        product = {
            "name": options.product_name or "",
            "version": options.product_version or "",
            "catalog_keys_sha256": keys_digest,
            "book_count": len(options.catalog_keys),
        }
    return {
        "pack_version": PACK_VERSION,
        "product": product,
        "generated": datetime.now(UTC).isoformat(timespec="seconds"),
        "source_bundle": str(bundle.root),
        "embedder": {
            "model": EMBED_MODEL,
            "dim": EMBED_DIM,
            "normalized": True,
            "note": "Query vectors must come from this model; the packs are unusable without it.",
        },
        "vector_dtype": options.dtype if options.with_vectors else "none",
        "rrf_k": RRF_K,
        "searched_kinds": list(SEARCHED_KINDS),
        "max_passage_chars": options.max_chars or None,
        "vector_sidecar": {
            "magic": VECTOR_MAGIC.decode("ascii"),
            "header_bytes": VECTOR_HEADER_BYTES,
            "layout": "row-major, one vector per row, indexed by passages.vector_index",
        },
        "packs": [
            {
                "name": pack.name,
                "bytes": pack.bytes,
                "sha256": pack.sha256,
                "passages": pack.passages,
                "vectors": pack.vectors,
                "passages_without_vectors": pack.missing_vectors,
                "editor_notes": pack.editor_notes,
                "sidecar": (
                    {
                        "name": pack.sidecar.name,
                        "bytes": pack.sidecar_bytes,
                        "sha256": pack.sidecar_sha256,
                    }
                    if pack.sidecar is not None
                    else None
                ),
            }
            for pack in report.packs
        ],
        "total_bytes": report.total_bytes,
        "golden": "golden.json" if report.golden else None,
        "verification": report.verification,
        "relevance": report.relevance,
        "text_coverage": report.text_coverage,
        "elapsed_s": round(report.elapsed_s, 1),
    }
