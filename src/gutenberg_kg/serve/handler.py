# © 2026 Eric G. Suchanek, PhD — Flux-Frontiers · SPDX-License-Identifier: Elastic-2.0
"""
KGRAG handler — GutenbergKG corpus.

Serves semantic search over the full Project Gutenberg corpus baked into this
image at /workspace/gutenberg/:
  .dockg/            — consolidated DocKG (241 books, 20 genres, 1.3M nodes)
  diaries/*/diarykg/ — 4 DiaryKG temporal indices (Pepys, Evelyn, Boswell)

Serves RunPod's request format (POST /runsync, see serve/worker_api.py) so it
can be driven by the Chat.py Streamlit UI, curl, or any compatible HTTP client.

Volume layout (baked in at build time)
---------------------------------------
  /workspace/gutenberg/
    .dockg/
      graph.sqlite
      vectors.sqlite
      catalog.json
    diaries/
      <name>/.diarykg/
        graph.sqlite
        vectors.sqlite

Environment variables
---------------------
GUTENBERG_ROOT     Root of the baked-in bundle.   Default: /workspace/gutenberg
EMBED_MODEL        Sentence-transformer model ID.  Default: BAAI/bge-small-en-v1.5
HANDLER_SECRET     Optional shared secret.  Requests must include {"secret": "<value>"}.
MOOT_TOKEN         Optional token the moot ops accept in place of HANDLER_SECRET, so a
                   browser never holds the secret.  See serve/moot_ops.py.
GUTENKG_CORS_ORIGINS  Comma-separated origins a browser may call from (serve/cors.py).
                   Unset: no CORS.
GUTENKG_VOICES     The author voice table for live moots.  Default: corpus/authors/voices.json
VLLM_ENDPOINT_URL  Optional OpenAI-compatible endpoint for synthesis (oMLX/Ollama/vLLM).
VLLM_API_KEY       Bearer token for the synthesis endpoint.  Omit for Ollama.
VLLM_MODEL         Model ID.  Default: Qwen3-8B-MLX-4bit
                   (scripts/model_tiers.json; `make models` sets it per Mac)
MOOT_MODEL         Model a moot uses on oMLX.  Default: Qwen4-35B-A3B-oQ4e-mtp
SYNTH_MAX_K        Max snippets fed to synthesis.  Default: 12
SYNTH_PROMPT       System prompt: guide | worker.  Default: guide

Request schema
--------------
{
  "query":          str   — natural-language query (required)
  "secret":         str   — required when HANDLER_SECRET is set
  "corpus":         str   — "all" | "gutenberg" | "diary" | <genre> | <genre>/<book>
                            (default: "all")
                            <genre> is any genre name, e.g. "philosophy", "sacred-texts"
                            <genre>/<book> is a catalog.json key and searches that one
                            book only; "diaries/<title>" searches that one diary's
                            DiaryKG. A book-scoped query never merges in the diaries.
  "k":              int   — top-k hits  (default: 8)
  "min_score":      float — drop hits below this score  (default: 0.0)
  "semantic_floor": float — discard KG if best hit is below this  (default: 0.0)
  "synthesize":     bool  — call vLLM for a generated answer  (default: false)
  "model":          str   — override VLLM_MODEL for this request
  "op":             str   — "models" returns {"models": [...], "default": ...}
                            "stats" returns {"books", "genres", "diaries", "nodes", "edges", "embed_model"}
                            "list_genres" returns [{"genre", "book_count"}, ...]
                            "list_books" (needs "genre") returns its books
                            "get_chapters" (needs "genre", "book") returns its chapter list
                            "get_chapter" (needs "genre", "book", "section_id") returns chapter text
                            "image_backends" returns {"default", "backends": [{"key", "label",
                            "available", "detail"}, ...]} for the image-backend picker
                            "moot_start", "moot_turn", "moot_stop": live moots, held by the
                            worker; see serve/moot_ops.py and docs/MOOTS.md
}
"""

from __future__ import annotations

import json
import os
import re
import sqlite3
import time
import uuid
from collections import defaultdict
from datetime import UTC, datetime
from pathlib import Path

from imagewright import ImageSynthesizer, image_config_from_env
from kg_utils.retrieval import attach_content_by_sqlite
from kg_utils.retrieval.diary_plan import PICK_CANDIDATES, DiaryPlan, lead_with, weave
from kg_utils.synthesis import text_synth_for_backend, text_synthesizer_from_env
from kg_utils.worker import handle_aux_ops

from gutenberg_kg.author_voices import VOICES_PATH, read_voices
from gutenberg_kg.diary_meta import DIARY_META as _DIARY_META
from gutenberg_kg.diary_meta import diary_slug as _diary_slug
from gutenberg_kg.serve.chapter_text import chapter_text
from gutenberg_kg.serve.cors import CORS_ENV, cors_origins
from gutenberg_kg.serve.diary_browse import diary_chapter as _diary_chapter
from gutenberg_kg.serve.diary_browse import diary_chapters as _diary_chapters
from gutenberg_kg.serve.diary_plan import pick_diary_entries, plan_diary_query
from gutenberg_kg.serve.diary_search import DIARY_WHERE as _DIARY_WHERE
from gutenberg_kg.serve.diary_search import (
    DiaryWords,
    hybrid_rows,
    leaves_books_out,
    named_diarist,
)
from gutenberg_kg.serve.fusion import merge_by_rank as _merge_by_rank
from gutenberg_kg.serve.image_backends import image_backends, image_synth_for_backend
from gutenberg_kg.serve.moot_ops import MOOT_OPS, MootSessions, authorized
from gutenberg_kg.serve.scope import dense_scope_sql as _dense_scope_sql
from gutenberg_kg.serve.scope import keep_in_scope as _keep_in_scope
from gutenberg_kg.serve.scope import resolve_corpus as _resolve_corpus
from gutenberg_kg.serve.scope import scope_prefix as _scope_prefix
from gutenberg_kg.serve.synth_status import empty_synthesis_error
from gutenberg_kg.synthesis_prompts import IMAGE_REWRITE_SYSTEM, image_rewrite_input, system_prompt
from gutenberg_kg.vector_store import resolve_vectors_path

# ---------------------------------------------------------------------------
# Config
# ---------------------------------------------------------------------------

GUTENBERG_ROOT = Path(os.environ.get("GUTENBERG_ROOT", "/workspace/gutenberg"))
REGISTRY_PATH = Path("/tmp/gutenberg_worker/registry.sqlite")
SYNTH_MAX_K = int(os.environ.get("SYNTH_MAX_K", "12"))
SYNTH_PROMPT = os.environ.get("SYNTH_PROMPT", "")
EMBED_MODEL = os.environ.get("EMBED_MODEL", "BAAI/bge-small-en-v1.5")
HANDLER_SECRET = os.environ.get("HANDLER_SECRET", "")
# Lets a browser run live moots without holding HANDLER_SECRET (serve/moot_ops.py).
MOOT_TOKEN = os.environ.get("MOOT_TOKEN", "")

_DOCKG_SQLITE = GUTENBERG_ROOT / ".dockg" / "graph.sqlite"
_CATALOG_PATH = GUTENBERG_ROOT / ".dockg" / "catalog.json"
# Metadata columns the sqlite-vec store carries (matches doc_kg's index).
_VEC_META = ("kind", "name", "title", "file_path")
_DIARIES_ROOT = GUTENBERG_ROOT / "diaries"

# Valid genre names, populated from catalog.json at startup (see _load_catalog).
# Derived from the live corpus rather than hardcoded, so newly-added genres are
# accepted as corpus filters without touching this file.
_ALL_GENRES: set[str] = set()

# Populated at startup: kg_name → sqlite path (for _attach_content lookups).
_KG_SQLITE: dict[str, Path] = {}

# Populated at startup: the consolidated DocKG sqlite-vec store, used by the
# semantic-first retrieval path (pure cosine ranking, no graph-hop expansion).
_DOCKG_TABLE = None

# Populated at startup: diary slug → its DiaryKG sqlite-vec store, so diaries share
# the same true-cosine scoring as the books (no orchestrator hop-expansion).
_DIARY_TABLES: dict = {}

# Populated at startup: a GraphStore over the consolidated DocKG SQLite, used for
# the FTS5/BM25 lexical retrieval channel that is fused with dense cosine search
# via reciprocal rank fusion (RRF).  None when the corpus has no lexical index,
# in which case retrieval degrades to pure dense ranking.
_DOCKG_STORE = None

# Populated on first use: a plain GraphStore for chapter/section reads (Browse
# page), independent of the FTS gate on _DOCKG_STORE above.
_DOCKG_STORE_RO = None

# RRF constant — matches doc_kg's _fused_seeds so the handler and library blend
# dense + lexical ranks on the same scale.
_RRF_K = 60

# Populated at startup: "<genre>/<book>" → {title, author, genre, ...}
_catalog: dict[str, dict] = {}

# Static metadata for diary KGs (not in catalog.json, which covers prose/verse only).

# ---------------------------------------------------------------------------
# Startup
# ---------------------------------------------------------------------------


def _source_file_for(diary_dir: Path) -> str:
    """Look up a diary's original source filename from its DiaryKG config.

    :param diary_dir: Diary directory containing a ``.diarykg/`` subdirectory.
    :returns: The recorded ``source_file`` value, or ``""`` if unavailable.
    """
    config = diary_dir / ".diarykg" / "config.json"
    if config.exists():
        return json.loads(config.read_text()).get("source_file", "")
    return ""


def _bootstrap_registry():
    """Register the consolidated DocKG and every DiaryKG in the KGRegistry at startup.

    Populates the module-level ``_KG_SQLITE`` and ``_DIARY_TABLES`` caches as a
    side effect, opening each diary's vector store for semantic-first search.

    :returns: The populated ``KGRegistry`` instance.
    """
    from kg_rag.corpus_registry import CorpusRegistry
    from kg_rag.primitives import CorpusEntry, KGEntry, KGKind
    from kg_rag.registry import KGRegistry

    REGISTRY_PATH.parent.mkdir(parents=True, exist_ok=True)
    reg = KGRegistry(db_path=REGISTRY_PATH)
    corp_reg = CorpusRegistry(db_path=REGISTRY_PATH)

    # --- DocKG (consolidated prose + verse) ---
    if not _DOCKG_SQLITE.exists():
        print(f"[bootstrap] WARNING: DocKG not found at {_DOCKG_SQLITE}")
        print("[bootstrap]   Run 'gutenkg build-corpus' then rebuild the image.")
    else:
        _vectors = resolve_vectors_path(GUTENBERG_ROOT / ".dockg")
        entry = KGEntry(
            id=str(uuid.uuid4()),
            name="gutenberg",
            kind=KGKind.GUTENBERG,
            repo_path=GUTENBERG_ROOT,
            venv_path=Path("/usr"),
            sqlite_path=_DOCKG_SQLITE,
            vectors_path=_vectors,
            created_at=datetime.now(UTC),
            updated_at=datetime.now(UTC),
        )
        reg.register(entry)
        _KG_SQLITE["gutenberg"] = _DOCKG_SQLITE
        print(f"[bootstrap] registered gutenberg dockg ({_DOCKG_SQLITE})")

    # --- DiaryKG indices (one per diary) ---
    corp_reg.create(CorpusEntry(name="diaries", description="Project Gutenberg — diary corpora"))
    n_diaries = 0
    if _DIARIES_ROOT.exists():
        for diary_dir in sorted(_DIARIES_ROOT.iterdir()):
            if not diary_dir.is_dir() or diary_dir.name.startswith("."):
                continue
            diarykg_dir = diary_dir / ".diarykg"
            sqlite = diarykg_dir / "graph.sqlite"
            vectors = resolve_vectors_path(diarykg_dir)
            if not sqlite.exists():
                print(f"[bootstrap] skipping {diary_dir.name} — no .diarykg/graph.sqlite")
                continue
            slug = _diary_slug(diary_dir.name)
            entry = KGEntry(
                id=str(uuid.uuid4()),
                name=slug,
                kind=KGKind.DIARY,
                repo_path=diary_dir,
                venv_path=Path("/usr"),
                sqlite_path=sqlite,
                vectors_path=vectors,
                metadata={"source_file": _source_file_for(diary_dir)},
                created_at=datetime.now(UTC),
                updated_at=datetime.now(UTC),
            )
            reg.register(entry)
            corp_reg.add_kg("diaries", entry.id)
            _KG_SQLITE[slug] = sqlite
            # Open the diary's sqlite-vec store.
            try:
                src = _open_vector_source(diarykg_dir, label=f"diary {slug}")
                if src is not None:
                    _DIARY_TABLES[slug] = src
            except Exception as exc:  # noqa: BLE001
                print(f"[bootstrap] WARNING: could not open diary store {slug}: {exc}")
            n_diaries += 1
            print(f"[bootstrap] registered diary: {slug}")
    else:
        print("[bootstrap] no diaries/ directory found")
    print(f"[bootstrap] diaries corpus: {n_diaries} KG(s)")

    return reg


def _stored_vector_dim(path: Path, default: int = 384) -> int:
    """Return the embedding width a sqlite-vec store was actually built with.

    ``SqliteVecBackend.open()`` creates its vec0 table with ``CREATE VIRTUAL
    TABLE IF NOT EXISTS``, so for a store that already exists the ``dim`` passed
    to the constructor is accepted and then silently ignored — the table keeps
    the width it was built with.  Hardcoding a dimension therefore does *not*
    fail at startup; it fails at the first query, with ``OperationalError:
    Dimension mismatch for query vector``.  Since ``EMBED_MODEL`` is
    configurable and not every sentence-transformer is 384-wide (bge-base and
    mpnet are 768, bge-large is 1024), read the width off the store instead of
    asserting one.

    :param path: Path to the ``vectors.sqlite`` store.
    :param default: Width to assume when the store has no vec0 table yet — a
        fresh store, where the value is used to *create* the table rather than
        to match an existing one.
    :return: The declared embedding width.
    """
    try:
        with sqlite3.connect(str(path)) as con:
            row = con.execute(
                "SELECT sql FROM sqlite_master WHERE type='table' AND name='vec_nodes'"
            ).fetchone()
    except sqlite3.Error:
        return default
    if not row or not row[0]:
        return default
    m = re.search(r"embedding\s+\w+\[(\d+)\]", row[0])
    return int(m.group(1)) if m else default


def _open_vector_source(dockg_dir, *, label: str):
    """Open the sqlite-vec store in a ``.dockg`` / ``.diarykg`` dir.

    LanceDB support was removed with doc-kg and kgmodule-utils 0.29.0; the
    worker image never installed it, so the old ``lancedb/`` fallback could
    not run. A store with only ``lancedb/`` is reported and skipped.

    :param dockg_dir: The directory holding ``vectors.sqlite``.
    :param label: Human label for startup logging.
    :returns: An open ``SqliteVecBackend``, or ``None``.
    """
    vectors = dockg_dir / "vectors.sqlite"
    if not vectors.exists():
        stale = (
            " (only a LanceDB store, which is no longer read)"
            if (dockg_dir / "lancedb").exists()
            else ""
        )
        print(f"[startup] WARNING: no vector store for {label} in {dockg_dir}{stale}")
        return None
    from kg_utils.vector_backend import SqliteVecBackend

    dim = _stored_vector_dim(vectors)
    be = SqliteVecBackend(vectors, dim=dim, meta_columns=_VEC_META, check_same_thread=False)
    be.open(wipe=False)
    print(f"[startup] {label}: sqlite-vec store ({be.count()} vectors, dim={dim})")
    return be


def _open_dockg_table() -> None:
    """Open the consolidated DocKG vector store (sqlite-vec preferred)."""
    global _DOCKG_TABLE
    _DOCKG_TABLE = _open_vector_source(GUTENBERG_ROOT / ".dockg", label="DocKG")


def _open_dockg_store() -> None:
    """Open the consolidated DocKG SQLite for FTS5/BM25 lexical search.

    The lexical channel only activates when the corpus carries a ``nodes_fts``
    index (built by ``dockg reindex-fts`` / a recent ``dockg build``).  When it
    is absent the store stays ``None`` and retrieval falls back to pure dense
    cosine ranking, so older corpora keep working unchanged.
    """
    global _DOCKG_STORE
    if not _DOCKG_SQLITE.exists():
        return
    try:
        from doc_kg.store import GraphStore

        store = GraphStore(_DOCKG_SQLITE)
        if not store.has_fts():
            print(
                f"[startup] WARNING: no FTS5 index in {_DOCKG_SQLITE}; lexical "
                "channel disabled (run 'dockg reindex-fts' or rebuild the corpus)"
            )
            store.close()
            return
        _DOCKG_STORE = store
        print("[startup] opened DocKG lexical (FTS5) index — hybrid retrieval enabled")
    except Exception as exc:  # noqa: BLE001 — degrade to dense-only on any error
        print(f"[startup] WARNING: could not open DocKG lexical store: {exc}")


def _load_catalog() -> None:
    """Load ``catalog.json`` into the module-level ``_catalog`` dict, if present."""
    if _CATALOG_PATH.exists():
        with open(_CATALOG_PATH, encoding="utf-8") as f:
            _catalog.update(json.load(f))
        _ALL_GENRES.update(m["genre"] for m in _catalog.values() if m.get("genre"))
        print(f"[startup] loaded catalog: {len(_catalog)} books, {len(_ALL_GENRES)} genres")
    else:
        print(f"[startup] WARNING: catalog.json not found at {_CATALOG_PATH}")


def _make_embedder():
    """Load the sentence-transformer embedder and warm it up with a dummy embed call.

    :returns: A ready-to-use ``SentenceTransformerEmbedder`` instance.
    """
    from kg_utils.embedder import SentenceTransformerEmbedder

    print(f"[startup] loading embedder: {EMBED_MODEL}")
    emb = SentenceTransformerEmbedder(EMBED_MODEL)
    emb.embed_texts(["warm up"])
    print("[startup] embedder ready")
    return emb


print("[startup] bootstrapping registry ...")
_registry = _bootstrap_registry()

print("[startup] loading catalog ...")
_load_catalog()

print("[startup] loading embedder ...")
_embedder = _make_embedder()

print("[startup] indexing diary words ...")
_diary_words = DiaryWords({slug: _KG_SQLITE[slug] for slug in _DIARY_TABLES})
print(f"[startup] diary word index: {len(_diary_words)} passages")

print("[startup] opening DocKG vector table ...")
_open_dockg_table()

print("[startup] opening DocKG lexical index ...")
_open_dockg_store()

print("[startup] initialising synthesis backends ...")
_text_synth = text_synthesizer_from_env()
_image_synth = ImageSynthesizer(image_config_from_env())
print("[startup] ready")


# ---------------------------------------------------------------------------
# Per-request backend factory
# ---------------------------------------------------------------------------


def _synth_for_backend(backend_str: str):
    """Resolve the text synthesizer to use for a request, falling back to the env default.

    :param backend_str: Backend name requested by the caller (e.g. ``"ollama"``), or ``""``.
    :returns: A text synthesizer instance for the resolved backend.
    """
    return text_synth_for_backend(backend_str, _text_synth)


def _image_for_backend(backend_str: str):
    """Resolve the image synthesizer to use for a request, falling back to the env default.

    :param backend_str: Backend name requested by the caller (e.g. ``"openai"``), or ``""``.
    :returns: An image synthesizer instance for the resolved backend.
    """
    return image_synth_for_backend(backend_str, _image_synth)


# ---------------------------------------------------------------------------
# Hit serialisation
# ---------------------------------------------------------------------------


def _attach_content(hits: list[dict]) -> None:
    """Fetch full node text from the appropriate SQLite for each hit."""
    attach_content_by_sqlite(hits, _KG_SQLITE)


def _table_search(table, qvec, where: str, k: int) -> list[dict]:
    """Run a cosine kNN search with a pre-filter; returns rows with ``_distance``.

    The sqlite-vec backend is exact (recall 1.0) and its ``where`` compiles to
    a true rowid-subquery prefilter.
    """
    return table.search(qvec, k, where=where)


def _rrf_fuse(dense_ids: list[str], lex_ids: list[str], k: int) -> list[str]:
    """Blend dense and lexical rank lists with reciprocal rank fusion (RRF).

    Each channel contributes ``1 / (_RRF_K + rank)`` to a node's score, so a
    chunk ranked highly by *either* cosine or BM25 floats up, while a chunk
    ranked by both wins decisively.  This is what lets exact-term matches the
    dense embedder buries (e.g. "Hell" in Dante's *Inferno*) seed the answer.

    :param dense_ids: Node IDs ordered best-first by cosine distance.
    :param lex_ids: Node IDs ordered best-first by BM25 lexical score.
    :param k: Number of fused IDs to return.
    :returns: Node IDs ordered best-first by fused RRF score.
    """
    # Lexical first: the sort is stable, so a tie keeps first-seen order, and
    # a tie is always one channel's rank n against the other's. The exact
    # match wins it -- "pillar of salt" has one BM25 hit, Genesis 19:26, and
    # it used to lose to the dense channel's top hit, Ruskin's "pillar of
    # sand", at the same 1/60.
    scores: dict[str, float] = {}
    for rank, nid in enumerate(lex_ids):
        scores[nid] = scores.get(nid, 0.0) + 1.0 / (_RRF_K + rank)
    for rank, nid in enumerate(dense_ids):
        scores[nid] = scores.get(nid, 0.0) + 1.0 / (_RRF_K + rank)
    return sorted(scores, key=lambda i: -scores[i])[:k]


def _rows_to_hits(rows: list[dict], kg_name: str, kg_kind: str, min_score: float) -> list[dict]:
    """Shape vector-store rows into hit dicts (clean content hydrated separately).

    The store's ``text`` column holds the structured *embed-text* (``KIND:/TITLE:/
    FILE:/TEXT:`` prefixed), not the clean passage — so ``content``/``summary`` are
    left empty here and filled from SQLite by ``_attach_content`` / ``_attach_diary_fields``.
    """
    hits: list[dict] = []
    for row in rows:
        score = round(1.0 - float(row.get("_distance", 1.0)), 4)
        if score < min_score:
            continue
        hits.append(
            {
                "kg_name": kg_name,
                "kg_kind": kg_kind,
                "node_id": row.get("id"),
                "name": row.get("name") or row.get("title") or "",
                "kind": row.get("kind", "chunk"),
                "score": score,
                "summary": "",
                "source_path": row.get("file_path") or "",
                "content": "",
                "timestamp": None,
            }
        )
    return hits


def _attach_diary_fields(hits: list[dict]) -> None:
    """Hydrate clean passage text and temporal ``timestamp`` from diary SQLite."""
    by_kg: dict[str, list[dict]] = defaultdict(list)
    for h in hits:
        by_kg[h.get("kg_name", "")].append(h)
    for slug, kg_hits in by_kg.items():
        db_path = _KG_SQLITE.get(slug)
        if not db_path or not Path(db_path).exists():
            continue
        ids = [h["node_id"] for h in kg_hits if h.get("node_id")]
        if not ids:
            continue
        field_by_id: dict[str, tuple[str, str | None]] = {}
        try:
            with sqlite3.connect(str(db_path)) as con:
                placeholders = ",".join("?" * len(ids))
                rows = con.execute(
                    f"SELECT id, text, timestamp FROM nodes WHERE id IN ({placeholders})", ids
                )
                for nid, text, ts in rows:
                    field_by_id[nid] = (text or "", ts)
        except Exception:  # noqa: BLE001
            continue
        for h in kg_hits:
            text, ts = field_by_id.get(h.get("node_id", ""), ("", None))
            h["content"] = text
            h["summary"] = text
            h["timestamp"] = ts


def _semantic_search(
    query: str,
    k: int,
    min_score: float = 0.0,
    semantic_floor: float = 0.0,
    genre_filter: str | None = None,
    book_filter: str | None = None,
) -> tuple[list[dict], set[str]]:
    """Hybrid (dense + lexical) search over the consolidated DocKG.

    Ranks every chunk/section by its *own* relevance to the query — no graph-hop
    expansion, so a query that names a book surfaces that book's passages on top
    instead of letting them inherit a flat seed score from a few graph-expanded
    neighbours.  Two channels run over the same in-scope subset and are blended
    with reciprocal rank fusion:

    * **dense** — cosine kNN over the sqlite-vec store;
    * **lexical** — FTS5/BM25 over the SQLite ``nodes_fts`` index.

    The lexical channel recovers exact-term hits that the embedder buries — e.g.
    "circles of Hell" drifts semantically toward Dante's geometric *Paradiso*,
    while BM25 pins the literal *Inferno* passages.  When no lexical index is
    present (``_DOCKG_STORE is None``) the search degrades to pure dense ranking.
    Content-kind and genre filters are pushed into *both* channels so the top-k
    is computed over the eligible subset.

    :param query: Natural-language query string.
    :param k: Number of hits to return.
    :param min_score: Drop hits whose cosine similarity is below this.
    :param semantic_floor: If the best *dense* hit is below this, discard the set.
    :param genre_filter: Restrict to a single genre subtree (e.g. ``sacred-texts``).
    :param book_filter: Restrict to a single ``"<genre>/<book>"`` subtree; wins
        over ``genre_filter``.
    :returns: Hit dictionaries ranked best-first, shaped like ``hit_to_dict``,
        and the node IDs among them that the lexical channel rescued -- found
        by BM25 outside the dense top ``k``.  The ``corpus="all"`` merge needs
        that to know which low scores are low by construction.
    """
    if _DOCKG_TABLE is None:
        return [], set()
    qvec = _embedder.embed_texts([query])[0]
    where = "kind IN ('chunk', 'section') AND file_path NOT LIKE '%reference.md'"
    # Both filters are validated against the catalog before this call.
    prefix = _scope_prefix(genre_filter, book_filter)
    if prefix:
        where += _dense_scope_sql(prefix)

    # Dense channel — oversample so RRF has rank headroom for the lexical blend.
    # LIKE treats "_" and "%" in a book name as wildcards; drop the over-match.
    dense_rows = _keep_in_scope(_table_search(_DOCKG_TABLE, qvec, where, k * 3), prefix)

    # Lexical channel — BM25 over the same genre/kind-scoped subset (pushed down
    # into the FTS5 SQL), returning chunk IDs ordered best-first.
    lex_ids: list[str] = []
    if _DOCKG_STORE is not None:
        try:
            lex_ids = _DOCKG_STORE.search_lexical(
                query,
                limit=k * 3,
                file_prefixes=[prefix] if prefix else None,
                node_kinds=("chunk", "section"),
            )
        except Exception as exc:  # noqa: BLE001 — degrade to dense-only on any error
            print(f"[query] WARNING: lexical search failed, dense-only: {exc}")

    row_by_id: dict[str, dict] = {r["id"]: r for r in dense_rows}
    rescued: set[str] = set()
    if lex_ids:
        # Hydrate cosine rows for lexical-only IDs so every fused hit carries an
        # honest cosine score and stays inside the genre/kind scope.
        missing = [i for i in lex_ids if i and i not in row_by_id]
        if missing:
            id_list = ", ".join("'" + i.replace("'", "''") + "'" for i in missing)
            lex_rows = _table_search(
                _DOCKG_TABLE, qvec, f"{where} AND id IN ({id_list})", len(missing)
            )
            for r in _keep_in_scope(lex_rows, prefix):
                row_by_id.setdefault(r["id"], r)
        lex_ids = [i for i in lex_ids if i in row_by_id]  # drop out-of-scope IDs
        # What the dense channel would have returned on its own.  A lexical hit
        # outside it is one cosine did not find -- the whole reason the hybrid
        # exists, and the reason its score cannot be trusted to rank it later.
        dense_top = {r["id"] for r in dense_rows[:k]}
        rescued = {i for i in lex_ids if i not in dense_top}
        ordered_ids = _rrf_fuse([r["id"] for r in dense_rows], lex_ids, k)
        ordered_rows = [row_by_id[i] for i in ordered_ids]
    else:
        ordered_rows = dense_rows[:k]

    hits = _rows_to_hits(ordered_rows, "gutenberg", "KGKind.GUTENBERG", min_score)
    _attach_content(hits)  # clean passage text from SQLite
    for h in hits:
        h["summary"] = h.get("content", "")
    # The semantic floor gauges whether the KG is relevant at all, so test it
    # against the best *dense* cosine (the lexical channel can surface a literal
    # match with modest cosine that should not, by itself, keep a stale set).
    if semantic_floor > 0.0:
        best_dense = round(1.0 - float(dense_rows[0]["_distance"]), 4) if dense_rows else 0.0
        if best_dense < semantic_floor:
            return [], set()
    return hits, rescued & {h["node_id"] for h in hits}


def _semantic_search_diaries(
    query: str,
    k: int,
    min_score: float = 0.0,
    semantic_floor: float = 0.0,
    slug: str | None = None,
    plan: DiaryPlan | None = None,
    pick=None,
) -> tuple[list[dict], set[str]]:
    """Cosine and BM25 search across the diaries, fused by rank like the books.

    The same search the app does (:mod:`~gutenberg_kg.serve.diary_search`).  A
    question that names one diarist searches only that writer's diaries, without
    the name; if that finds nothing, it is searched as written.  Each hit's
    ``score`` is its cosine, so a unified (``all``) query ranks both corpora on
    one scale.

    :param query: Natural-language query string.
    :param k: Number of hits to return across all diaries.
    :param min_score: Drop hits whose cosine similarity is below this.
    :param semantic_floor: If the best cosine is below this, discard the whole set.
    :param slug: Search only this diary's table (a ``DIARY_META`` slug); ``None``
        searches them all. A slug with no open table returns no hits.
    :param plan: The answer model's plan (:mod:`~gutenberg_kg.serve.diary_plan`).
        Its hits come first, in fused order, and the plain hits fill the rest of
        ``k``; each hit's ``planned`` flag says which it is.  ``slug`` wins over
        the plan's diarist.
    :param pick: Chooses the entries that answer from those the plan found
        (:func:`_planned_diary_search`); ``None`` to use the plan's dates as a
        filter.
    :returns: Hit dictionaries ranked best-first across all diary KGs, and the
        node IDs among them that BM25 found outside the dense top ``k``.
    """
    tables = _DIARY_TABLES
    if slug is not None:
        tables = {slug: _DIARY_TABLES[slug]} if slug in _DIARY_TABLES else {}
    if not tables:
        return [], set()
    named, words = named_diarist(query)
    searches = [(query, tables)]
    if mine := {s: t for s, t in tables.items() if s in named}:
        searches.insert(0, (words, mine))
    hits: list[dict] = []
    rescued: set[str] = set()
    for text, within in searches:
        qvec = _embedder.embed_texts([text])[0]
        rows, rescued = hybrid_rows(text, qvec, within, _diary_words, k, semantic_floor)
        for name, row in rows:
            hits.extend(_rows_to_hits([row], name, "KGKind.DIARY", min_score))
        if hits:
            break
    # The floor judges whether the diaries answer the question at all, so it
    # reads the plain search; a plan cannot make an irrelevant corpus relevant.
    if semantic_floor > 0.0 and not hits:
        return [], set()
    if plan is not None and (plan.queries or plan.filtered):
        if slug is None and plan.slugs:
            tables = {s: t for s, t in tables.items() if s in plan.slugs}
        planned = _planned_diary_search(query, plan, k, min_score, tables, pick)
        if planned:
            seen = {h["node_id"] for h in planned}
            hits = (planned + [h for h in hits if h["node_id"] not in seen])[:k]
    _attach_diary_fields(hits)  # clean text + timestamp from each diary's SQLite
    return hits, rescued & {h["node_id"] for h in hits}


def _diary_ids_in_range(slug: str, date_from, date_to) -> list[str]:
    """Chunk and section ids of one diary whose entry date falls in a range.

    :param slug: A registered diary's slug.
    :param date_from: First day, inclusive, as a date or ``YYYY-MM-DD``, or
        ``None`` for no lower bound.
    :param date_to: Last day, inclusive, the same way, or ``None`` for no upper
        bound.
    :returns: Node ids; empty when the diary has no graph or no entry in range.
    """
    db_path = _KG_SQLITE.get(slug)
    if not db_path or not Path(db_path).exists():
        return []
    sql = "SELECT id FROM nodes WHERE kind IN ('chunk', 'section')"
    args: list[str] = []
    if date_from:
        sql += " AND substr(timestamp, 1, 10) >= ?"
        args.append(str(date_from))
    if date_to:
        sql += " AND substr(timestamp, 1, 10) <= ?"
        args.append(str(date_to))
    with sqlite3.connect(str(db_path)) as con:
        return [row[0] for row in con.execute(sql, args)]


def _id_list_sql(ids) -> str:
    """Quote node ids, taken from our own graphs, for an ``id IN (...)`` clause."""
    return ", ".join("'" + i.replace("'", "''") + "'" for i in ids)


def _fused_diary_hits(
    vecs: list, tables: dict, where_by_slug: dict[str, str], k: int, min_score: float
) -> list[dict]:
    """Search the diaries for several texts and fuse the rank lists.

    A hit's ``score`` is its cosine to the first text, the reader's question,
    as everywhere else, so ``min_score`` and the ``all`` merge read one scale.

    :param vecs: Vectors of the question and the plan's phrases, question first.
    :param tables: Diary tables by slug.
    :param where_by_slug: The filter for each diary to search.
    :param k: Hits per text and table, and hits returned.
    :param min_score: Drop hits whose cosine to the question is below this.
    :returns: Hits, best-first by reciprocal rank, each with ``planned`` set.
    """
    slug_of: dict[str, str] = {}
    scores: dict[str, float] = {}
    for vec in vecs:
        rows: list[tuple[float, str]] = []
        for name, where in where_by_slug.items():
            for row in _table_search(tables[name], vec, where, k):
                slug_of[row["id"]] = name
                rows.append((float(row.get("_distance", 1.0)), row["id"]))
        rows.sort()
        for rank, (_, nid) in enumerate(rows):
            scores[nid] = scores.get(nid, 0.0) + 1.0 / (_RRF_K + rank)
    ordered = sorted(scores, key=lambda i: -scores[i])[:k]

    row_by_id: dict[str, dict] = {}
    for name in where_by_slug:
        mine = [i for i in ordered if slug_of[i] == name]
        if mine:
            where = f"id IN ({_id_list_sql(mine)})"
            for row in _table_search(tables[name], vecs[0], where, len(mine)):
                row_by_id[row["id"]] = row
    hits: list[dict] = []
    for nid in ordered:
        if nid in row_by_id:
            for hit in _rows_to_hits([row_by_id[nid]], slug_of[nid], "KGKind.DIARY", min_score):
                hit["planned"] = True
                hits.append(hit)
    return hits


def _planned_diary_search(
    query: str, plan: DiaryPlan, k: int, min_score: float, tables: dict, pick=None
) -> list[dict]:
    """Search the diaries for the question and the plan's phrases.

    The hits are low by construction -- the plan found them where the
    question's cosine did not -- which is why the merge pins them like a
    lexical rescue.

    Without ``pick`` the plan's dates are a filter.  With it they are not: the
    search without dates and the search inside the dates are woven into one
    list, ``pick`` chooses the entries that answer, and the days those were
    written on lead the results (see :mod:`~gutenberg_kg.serve.diary_plan`).

    :param query: The reader's question.
    :param plan: The plan.
    :param k: Number of hits to return.
    :param min_score: Drop hits whose cosine to the question is below this.
    :param tables: Diary tables to search, already narrowed to the diarist.
    :param pick: Given the found hits, returns the positions of those that
        answer; ``None`` to use the plan's dates as a filter.
    :returns: Hits, best-first, each with ``planned`` set; empty when nothing
        is found.
    """
    vecs = _embedder.embed_texts([query, *plan.queries])

    def in_range(date_from, date_to) -> dict[str, str]:
        where_by_slug = {}
        for name in tables:
            ids = _diary_ids_in_range(name, date_from, date_to)
            if ids:
                where_by_slug[name] = f"{_DIARY_WHERE} AND id IN ({_id_list_sql(ids)})"
        return where_by_slug

    plain = dict.fromkeys(tables, _DIARY_WHERE)
    has_dates = bool(plan.date_from or plan.date_to)
    dated = in_range(plan.date_from, plan.date_to) if has_dates else {}
    if pick is None:
        return _fused_diary_hits(vecs, tables, dated if has_dates else plain, k, min_score)

    by_id: dict[str, dict] = {}
    found = []
    for where_by_slug in (plain, dated):
        hits = _fused_diary_hits(vecs, tables, where_by_slug, PICK_CANDIDATES, min_score)
        by_id.update((h["node_id"], h) for h in hits)
        found.append([h["node_id"] for h in hits])
    woven = weave(found[0], found[1], PICK_CANDIDATES)
    shown = [by_id[i] for i in woven]
    _attach_diary_fields(shown)  # the model reads each entry's date and text
    picked = [shown[i] for i in pick(shown)]

    lead = [h["node_id"] for h in picked]
    days = {str(h.get("timestamp") or "")[:10] for h in picked} - {""}
    if days:
        # Every passage of a picked day, not only the passage that was shown.
        same_day: dict[str, str] = {}
        for name in tables:
            ids = [i for d in sorted(days) for i in _diary_ids_in_range(name, d, d)]
            if ids:
                same_day[name] = f"{_DIARY_WHERE} AND id IN ({_id_list_sql(ids)})"
        for hit in _fused_diary_hits(vecs, tables, same_day, k, min_score):
            if hit["node_id"] not in lead:
                by_id.setdefault(hit["node_id"], hit)
                lead.append(hit["node_id"])
    return [by_id[i] for i in lead_with(lead, woven, k)]


def _dockg_store_ro():
    """Return a ``GraphStore`` for read-only node lookups (chapters/sections).

    Reuses ``_DOCKG_STORE`` if the FTS-gated lexical channel already opened one;
    otherwise lazily opens and caches a plain store, since chapter/section reads
    don't require an FTS5 index.

    :returns: An open ``GraphStore``, or ``None`` if the DocKG SQLite is missing.
    """
    global _DOCKG_STORE_RO
    if _DOCKG_STORE is not None:
        return _DOCKG_STORE
    if _DOCKG_STORE_RO is None and _DOCKG_SQLITE.exists():
        from doc_kg.store import GraphStore

        _DOCKG_STORE_RO = GraphStore(_DOCKG_SQLITE)
    return _DOCKG_STORE_RO


def _resolve_book_file_path(genre: str, book: str) -> str | None:
    """Look up the content ``.md`` file path for a ``<genre>/<book>`` pair.

    Each book directory has exactly one content document plus a ``reference.md``;
    this is a single prefix lookup that ``GraphStore.query_nodes`` doesn't support
    directly (it only matches ``file_path`` exactly), so it stays raw SQL.

    :param genre: Genre slug, e.g. ``"american-literature"``.
    :param book: Book directory name, e.g. ``"Adventures of Huckleberry Finn"``.
    :returns: The node ``file_path`` for the book's content document, or ``None``.
    """
    store = _dockg_store_ro()
    if store is None:
        return None
    row = store.con.execute(
        "SELECT file_path FROM nodes WHERE kind='document' AND file_path LIKE ? "
        "AND file_path NOT LIKE '%reference.md' LIMIT 1",
        (f"{genre}/{book}/%",),
    ).fetchone()
    return row[0] if row else None


def _list_genres() -> dict:
    """List every genre in ``catalog.json`` with its book count.

    :returns: ``{"genres": [{"genre": ..., "book_count": ...}, ...]}``, sorted by genre.
    """
    counts: dict[str, int] = defaultdict(int)
    for meta in _catalog.values():
        counts[meta.get("genre", "")] += 1
    genres = [{"genre": genre, "book_count": count} for genre, count in sorted(counts.items())]
    return {"genres": genres}


def _corpus_stats() -> dict:
    """Return live corpus totals for the chat UI header (no hardcoded counts).

    Books and genres come from ``catalog.json``; node/edge totals from the
    consolidated ``graph.sqlite``; diary count from the registered DiaryKG
    tables. Returns zeros for any store that can't be opened.

    :returns: ``{"books", "genres", "diaries", "nodes", "edges", "embed_model"}``.
    """
    genres = {meta.get("genre", "") for meta in _catalog.values() if meta.get("genre")}
    nodes = edges = 0
    if _DOCKG_SQLITE.exists():
        try:
            with sqlite3.connect(_DOCKG_SQLITE) as con:
                nodes = con.execute("SELECT COUNT(*) FROM nodes").fetchone()[0]
                edges = con.execute("SELECT COUNT(*) FROM edges").fetchone()[0]
        except sqlite3.Error:
            pass
    return {
        "books": len(_catalog),
        "genres": len(genres),
        "diaries": len(_DIARY_TABLES),
        "nodes": nodes,
        "edges": edges,
        "embed_model": EMBED_MODEL,
    }


def _list_books(genre: str) -> dict:
    """List every book in a genre from ``catalog.json``.

    :param genre: Genre slug to filter by.
    :returns: ``{"genre": ..., "books": [{"book", "title", "author", "ebook_id"}, ...]}``.
    """
    books = [
        {
            "book": meta.get("book"),
            "title": meta.get("title"),
            "author": meta.get("author"),
            "ebook_id": meta.get("ebook_id"),
        }
        for meta in _catalog.values()
        if meta.get("genre") == genre
    ]
    books.sort(key=lambda b: b.get("title") or "")
    return {"genre": genre, "books": books}


def _diary_graph(book: str) -> Path | None:
    """A diary's DiaryKG ``graph.sqlite``, from the ones registered at startup.

    Only a registered diary resolves, so ``book`` never builds a path.

    :param book: Diary directory name, e.g. ``"The Diary of Samuel Pepys — Complete"``.
    :returns: The graph path, or ``None`` when no diary has that name.
    """
    graph = _KG_SQLITE.get(_diary_slug(book))
    if graph is None or Path(graph).parent.parent.name != book:
        return None
    return Path(graph)


def _get_chapters(genre: str, book: str) -> dict:
    """List a book's chapters (from ``section`` nodes, or ``chunk.chapter`` as fallback).

    A diary lives in its own DiaryKG, not the DocKG; its chapters are its dated
    entries (:mod:`gutenberg_kg.serve.diary_browse`).

    :param genre: Genre slug.
    :param book: Book directory name.
    :returns: ``{"book", "chapters": [{"id", "title", "index"}, ...]}``, or an
        ``"error"`` key if the book/store can't be resolved.
    """
    if genre == "diaries":
        graph = _diary_graph(book)
        if graph is None:
            return {"error": f"book not found: {genre}/{book}"}
        return {"book": book, "chapters": _diary_chapters(graph)}

    store = _dockg_store_ro()
    if store is None:
        return {"error": "DocKG store unavailable"}
    file_path = _resolve_book_file_path(genre, book)
    if file_path is None:
        return {"error": f"book not found: {genre}/{book}"}

    sections = store.query_nodes(kinds=["section"], file_path=file_path)
    if sections:
        chapters = [
            {"id": s["id"], "title": s.get("title") or s.get("name"), "index": i}
            for i, s in enumerate(sections)
        ]
        return {"book": book, "chapters": chapters}

    # Verse-chunked genres (sacred-texts) may carry no section nodes — fall back
    # to grouping chunks by their `chapter` column.
    chunks = store.query_nodes(kinds=["chunk"], file_path=file_path)
    seen_chapters: list[int] = []
    for c in chunks:
        ch = c.get("chapter")
        if ch is not None and ch not in seen_chapters:
            seen_chapters.append(ch)
    chapters = [
        {"id": f"chapter:{ch}", "title": f"Chapter {ch}", "index": i}
        for i, ch in enumerate(seen_chapters)
    ]
    return {"book": book, "chapters": chapters}


def _get_chapter(genre: str, book: str, section_id: str) -> dict:
    """Reconstruct one chapter's text by joining its chunks in order.

    :param genre: Genre slug.
    :param book: Book directory name.
    :param section_id: A chapter id from :func:`_get_chapters` — either a
        ``section`` node id, or a synthetic ``"chapter:<n>"`` id from the
        chunk-grouping fallback.
    :returns: ``{"title", "text", "index", "total", "prev_id", "next_id"}``, or
        an ``"error"`` key if the book/section can't be resolved.
    """
    if genre == "diaries":
        graph = _diary_graph(book)
        if graph is None:
            return {"error": f"book not found: {genre}/{book}"}
        entry = _diary_chapter(graph, section_id)
        return entry if entry is not None else {"error": f"unknown entry: {section_id}"}

    store = _dockg_store_ro()
    if store is None:
        return {"error": "DocKG store unavailable"}
    file_path = _resolve_book_file_path(genre, book)
    if file_path is None:
        return {"error": f"book not found: {genre}/{book}"}

    sections = store.query_nodes(kinds=["section"], file_path=file_path)
    if sections:
        index = next((i for i, s in enumerate(sections) if s["id"] == section_id), None)
        if index is None:
            return {"error": f"unknown section: {section_id}"}
        start = sections[index]["char_start"]
        end = sections[index + 1]["char_start"] if index + 1 < len(sections) else None
        chunks = store.query_nodes(kinds=["chunk"], file_path=file_path)
        text = chapter_text(
            store.con,
            [
                c
                for c in chunks
                if c["char_start"] >= start and (end is None or c["char_start"] < end)
            ],
        )
        return {
            "title": sections[index].get("title") or sections[index].get("name"),
            "text": text,
            "index": index,
            "total": len(sections),
            "prev_id": sections[index - 1]["id"] if index > 0 else None,
            "next_id": sections[index + 1]["id"] if index + 1 < len(sections) else None,
        }

    # Chunk-grouping fallback (verse-chunked genres).
    if not section_id.startswith("chapter:"):
        return {"error": f"unknown section: {section_id}"}
    chapter_num = int(section_id.split(":", 1)[1])
    chunks = store.query_nodes(kinds=["chunk"], file_path=file_path)
    seen_chapters: list[int] = []
    for c in chunks:
        ch = c.get("chapter")
        if ch is not None and ch not in seen_chapters:
            seen_chapters.append(ch)
    if chapter_num not in seen_chapters:
        return {"error": f"unknown chapter: {chapter_num}"}
    index = seen_chapters.index(chapter_num)
    text = "\n\n".join(c["text"] for c in chunks if c.get("chapter") == chapter_num)
    prev_ch = seen_chapters[index - 1] if index > 0 else None
    next_ch = seen_chapters[index + 1] if index + 1 < len(seen_chapters) else None
    return {
        "title": f"Chapter {chapter_num}",
        "text": text,
        "index": index,
        "total": len(seen_chapters),
        "prev_id": f"chapter:{prev_ch}" if prev_ch is not None else None,
        "next_id": f"chapter:{next_ch}" if next_ch is not None else None,
    }


def _enrich_catalog(hits: list[dict]) -> None:
    """Join author/title/genre from catalog.json onto DocKG hits."""
    for h in hits:
        if h.get("kg_kind") in ("KGKind.GUTENBERG", "gutenberg"):
            src = h.get("source_path", "")
            parts = src.split("/")
            if len(parts) >= 2:
                key = f"{parts[0]}/{parts[1]}"
                meta = _catalog.get(key, {})
                h["genre"] = meta.get("genre") or parts[0]
                h["title"] = meta.get("title") or parts[1]
                h["author"] = meta.get("author")
        # Diary hits: fall back to static map keyed by slug.
        diary = _DIARY_META.get(h.get("kg_name", ""))
        if diary and not h.get("author"):
            h["genre"] = diary["genre"]
            h["title"] = diary["title"]
            h["author"] = diary["author"]


# ---------------------------------------------------------------------------
# Handler
# ---------------------------------------------------------------------------


class _LocalClient:
    """Retrieval for live moots: the same search a ``WorkerClient`` reaches over HTTP."""

    def query(self, text: str, *, corpus: str, k: int) -> dict:
        """Search one book, as ``WorkerClient.query`` does."""
        return handler(
            {"input": {"query": text, "corpus": corpus, "k": k, "secret": HANDLER_SECRET}}
        )


def _is_book(key: str) -> bool:
    """Whether ``key`` names one book or one diary this worker serves."""
    scope = _resolve_corpus(key, _catalog, _ALL_GENRES)
    return bool(scope.get("book_filter") or scope.get("diary_slug"))


_moots: MootSessions | None = None


def _moot_sessions() -> MootSessions:
    """The live moots this worker holds, created on first use."""
    global _moots  # noqa: PLW0603 -- one table per worker process
    if _moots is None:
        voices = read_voices(Path(os.environ.get("GUTENKG_VOICES", str(VOICES_PATH))))
        backend = _text_synth._cfg.backend.value  # pylint: disable=protected-access
        _moots = MootSessions(_LocalClient(), _text_synth, backend, _is_book, voices)
    return _moots


def handler(job: dict) -> dict:
    """The worker's entry point: search the corpus and optionally synthesise an answer.

    :param job: Job dict (RunPod's shape); ``job["input"]`` holds the request schema described
        in this module's docstring (query, corpus, k, min_score, semantic_floor,
        synthesize, model, secret, op).
    :returns: A result dict with hits, timing, and optional synthesis text, or
        ``{"error": ...}`` on validation/auth failure.
    """
    inp = job.get("input", {})

    # Moot ops come first: they take MOOT_TOKEN in place of HANDLER_SECRET.
    if inp.get("op") in MOOT_OPS:
        if not authorized(inp, moot_token=MOOT_TOKEN, handler_secret=HANDLER_SECRET):
            return {"error": "unauthorized"}
        return _moot_sessions().handle(inp["op"], inp)

    if HANDLER_SECRET and inp.get("secret") != HANDLER_SECRET:
        return {"error": "unauthorized"}

    if inp.get("op") == "rewrite":
        inp = {
            **inp,
            "text": image_rewrite_input(inp.get("text") or ""),
            "system": (inp.get("system") or "").strip() or IMAGE_REWRITE_SYSTEM,
        }
    aux_result = handle_aux_ops(inp, _synth_for_backend, _image_for_backend)
    if aux_result is not None:
        return aux_result

    op = inp.get("op", "")
    if op == "image_backends":
        return image_backends(_image_synth._cfg.backend.value)  # pylint: disable=protected-access
    if op == "stats":
        return _corpus_stats()
    if op == "list_genres":
        return _list_genres()
    if op == "list_books":
        return _list_books(inp.get("genre", ""))
    if op == "get_chapters":
        return _get_chapters(inp.get("genre", ""), inp.get("book", ""))
    if op == "get_chapter":
        return _get_chapter(inp.get("genre", ""), inp.get("book", ""), inp.get("section_id", ""))

    query = inp.get("query", "").strip()
    corpus = inp.get("corpus", "all")
    k = max(1, int(inp.get("k", 8)))
    min_score = float(inp.get("min_score", 0.0))
    semantic_floor = float(inp.get("semantic_floor", 0.0))
    synthesize = bool(inp.get("synthesize", False))
    model = (inp.get("model") or "").strip() or None

    if not query:
        return {"error": "query is required"}

    scope = _resolve_corpus(corpus, _catalog, _ALL_GENRES)
    if "error" in scope:
        return scope

    active_synth = _synth_for_backend(inp.get("backend", ""))
    # The diaries answer in period wording, so a question needs the answer
    # model's help to find them (see diary_plan).  Only when an answer was
    # asked for: the model is in use then anyway, and the plan adds ~1 s.
    # A plan that narrows by date or diarist also has the model pick from the
    # entries found, each shown with its date: ~3 s more, diary questions only.
    plan: DiaryPlan | None = None
    pick = None
    if synthesize and (scope["diary_slug"] or corpus in ("diary", "all")):
        t0_plan = time.perf_counter()
        plan = plan_diary_query(active_synth, query, model)
        print(
            f"[query] diary plan in {(time.perf_counter() - t0_plan) * 1000:.0f}ms: "
            f"{plan.date_from}..{plan.date_to} {sorted(plan.slugs)} {list(plan.queries)}"
        )
        if plan.filtered:

            def pick(found: list[dict]) -> list[int]:
                t0_pick = time.perf_counter()
                chosen = pick_diary_entries(active_synth, query, found, model)
                days = sorted({str(found[i].get("timestamp") or "")[:10] for i in chosen})
                print(
                    f"[query] diary pick in {(time.perf_counter() - t0_pick) * 1000:.0f}ms: "
                    f"{len(chosen)} of {len(found)} entries, days {days}"
                )
                return chosen

    t0_search = time.perf_counter()

    if scope["diary_slug"]:
        # One diary, searched in its own DiaryKG table.
        hits, _ = _semantic_search_diaries(
            query,
            k=k,
            min_score=min_score,
            semantic_floor=semantic_floor,
            slug=scope["diary_slug"],
            plan=plan,
            pick=pick,
        )
        _enrich_catalog(hits)
        kgs_queried = 1
    elif corpus == "diary":
        # Diaries only — semantic-first across the DiaryKG vector tables.
        hits, _ = _semantic_search_diaries(
            query,
            k=k,
            min_score=min_score,
            semantic_floor=semantic_floor,
            plan=plan,
            pick=pick,
        )
        _enrich_catalog(hits)
        kgs_queried = len(_DIARY_TABLES)
    else:
        dhits: list[dict] = []
        diary_rescued: set[str] = set()
        if corpus == "all":
            dhits, diary_rescued = _semantic_search_diaries(
                query,
                k=k,
                min_score=min_score,
                semantic_floor=semantic_floor,
                plan=plan,
                pick=pick,
            )
            _enrich_catalog(dhits)
        if dhits and leaves_books_out(query, _catalog.values()):
            # The question is about one diarist's diary, as in the app.  With
            # nothing found there, the books are searched as before.
            hits = dhits
            kgs_queried = len(_DIARY_TABLES)
        else:
            # Semantic-first: rank chunks by their own cosine distance (no graph-hop
            # expansion), so a query that names a book surfaces that book on top.
            hits, rescued = _semantic_search(
                query,
                k=k,
                min_score=min_score,
                semantic_floor=semantic_floor,
                genre_filter=scope["genre_filter"],
                book_filter=scope["book_filter"],
            )
            _enrich_catalog(hits)
            kgs_queried = 1  # the consolidated 'gutenberg' DocKG
            if corpus == "all":
                # Fold in the diaries by fused *rank*, not by score.
                #
                # Both lists arrive ranked already, by RRF, and re-sorting the
                # union on score discards that. It
                # does so in the one place it hurts most: a literal BM25 match owes
                # its rank to the lexical channel precisely because the dense
                # channel buried it, so its cosine is low by construction. "pillar
                # of salt" fuses the Lot's-wife verse to the top of the books at
                # 0.59, where every diary chunk scores ~0.70; sorting the union by
                # score does not reorder the verse, it drops it out of the top k
                # entirely. The better the lexical channel works, the more reliably
                # the merge threw its result away.
                #
                # But only a *rescued* hit needs that protection.  Merging every
                # hit by rank made the fold a strict round-robin -- ids are
                # disjoint, so rank 0 ties rank 0 -- and four diaries took half of
                # every window.  Both searches report which ids BM25 rescued;
                # those keep their fused rank and the rest compete on cosine.
                # A plan that narrowed by date or diarist found its hits where the
                # question's cosine could not, so they keep their rank like a rescue.
                pinned = (
                    {h["node_id"] for h in dhits if h.get("planned")}
                    if plan is not None and plan.filtered
                    else set()
                )
                hits = _merge_by_rank(
                    hits,
                    dhits,
                    k,
                    rrf_k=_RRF_K,
                    lexically_rescued=rescued | diary_rescued,
                    pinned=pinned,
                )
                kgs_queried += len(_DIARY_TABLES)

    search_ms = (time.perf_counter() - t0_search) * 1000
    print(f"[query] {len(hits)} matching results found in {search_ms:.0f}ms")

    synthesis = None
    synthesis_error: str | None = None
    synthesis_ms: float | None = None
    if synthesize:
        t0_synth = time.perf_counter()
        # Synthesis is the optional half of the response: the search already
        # succeeded, and an unreachable LLM server, an unloaded model or a
        # timeout should not throw those hits away. The failure is reported as
        # `synthesis_error` alongside the results, which is what Chat.py's
        # "Answer generation failed" branch has always rendered — that branch
        # was unreachable until now because nothing ever set the key.
        try:
            synthesis = active_synth.synthesize_rag(
                query, hits, model=model, max_k=SYNTH_MAX_K, system=system_prompt(SYNTH_PROMPT)
            )
        except Exception as exc:  # noqa: BLE001 — any backend failure degrades the same way
            synthesis_error = f"{type(exc).__name__}: {exc}"
            print(f"[query] synthesis FAILED: {synthesis_error}")
        if synthesis_error is None and not synthesis:
            synthesis_error = empty_synthesis_error(
                hits, model or active_synth._cfg.resolved_model(), SYNTH_MAX_K
            )
            if synthesis_error:
                print(f"[query] synthesis FAILED: {synthesis_error}")
        synthesis_ms = (time.perf_counter() - t0_synth) * 1000
        if synthesis_error is None:
            print(f"[query] synthesis returned in {synthesis_ms:.0f}ms")

    return {
        "query": query,
        "corpus": corpus,
        "total_hits": len(hits),
        "kgs_queried": kgs_queried,
        "hits": hits,
        "search_ms": round(search_ms),
        "synthesis": synthesis,
        "synthesis_error": synthesis_error,
        "synthesis_ms": round(synthesis_ms) if synthesis_ms is not None else None,
        "model": (model or active_synth._cfg.resolved_model()) if synthesize else None,
    }


def main() -> None:
    """Start the worker's HTTP server (``gutenkg-handler`` entry point).

    Takes ``--host`` and ``--port``. RunPod's old flags (``--rp_serve_api``,
    ``--rp_api_host``, ``--rp_api_port``) still work, so a new image runs under
    an older compose file or Makefile.
    """
    import argparse

    import uvicorn

    from gutenberg_kg.serve.worker_api import KEEP_ALIVE_S, create_app

    parser = argparse.ArgumentParser(prog="gutenkg-handler")
    parser.add_argument("--host", "--rp_api_host", dest="host", default="localhost")
    parser.add_argument("--port", "--rp_api_port", dest="port", type=int, default=8000)
    parser.add_argument("--rp_serve_api", action="store_true", help=argparse.SUPPRESS)
    args, ignored = parser.parse_known_args()
    if ignored:
        print(f"[startup] ignoring arguments: {' '.join(ignored)}")

    origins = cors_origins(os.environ.get(CORS_ENV, ""))
    if origins:
        print(f"[startup] CORS allowed for: {', '.join(sorted(origins))}")
    uvicorn.run(
        create_app(handler, origins),
        host=args.host,
        port=args.port,
        log_level=os.environ.get("UVICORN_LOG_LEVEL", "info"),
        access_log=False,
        timeout_keep_alive=KEEP_ALIVE_S,
    )


if __name__ == "__main__":
    main()
