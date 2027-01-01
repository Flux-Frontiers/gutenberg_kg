"""Unit tests for gutenberg_kg.export_swift — the on-device corpus packs.

Deliberately free of any ``kg_rag``/``numpy``/``sqlite-vec`` dependency for the
schema half, so the shape of the pack is guarded in CI even where the ML stack
is absent; the vector half skips when sqlite-vec is not importable.

The regressions these guard for are all silent ones — a pack that builds
cleanly and is quietly missing something the app needs: a book's ``reference.md``
boilerplate ranked as prose, a chapter list emptied because section markers
carry no text, or a section's chapter name overwritten by its book's title.
"""

from __future__ import annotations

import ast
import json
import sqlite3
from importlib.util import find_spec
from pathlib import Path

import pytest

from gutenberg_kg.export_swift import (
    _PASSAGE_SCHEMA,
    ExportError,
    ExportOptions,
    _file_path_scope,
    _truncate,
    build_golden,
    chunk_gap,
    editor_note_passages,
    export_swift,
    fill_chunk_gaps,
    fts_match_expression,
    fts_phrase_expression,
    iter_source_vectors,
    locate_bundle,
    resolve_catalog_selectors,
    rrf_fuse,
    split_source_path,
    window_oversized_sections,
)

BOOK_COLUMNS = (
    "id TEXT PRIMARY KEY",
    "kind TEXT",
    "name TEXT",
    "title TEXT",
    "file_path TEXT",
    "text TEXT",
    "char_start INTEGER",
    "chapter INTEGER",
)
DIARY_COLUMNS = (
    "id TEXT PRIMARY KEY",
    "kind TEXT",
    "name TEXT",
    "text TEXT",
    "timestamp TEXT",
)

DOC = "philosophy/Leviathan/leviathan.md"
BIBLE = "sacred-texts/The Bible (King James Version)/the_bible.md"
BOOK_ROWS = [
    ("doc:1", "document", "leviathan.md", "Leviathan", DOC, "", 0, None),
    ("doc:ref", "document", "reference.md", None, "philosophy/Leviathan/reference.md", "", 0, None),
    ("sec:1", "section", "Of Man", "Of Man", DOC, "", 0, None),
    (
        "c:1",
        "chunk",
        "chunk 1",
        None,
        DOC,
        "  The life of man, nasty, brutish, and short.  ",
        10,
        1,
    ),
    ("c:2", "chunk", "chunk 2", None, DOC, "Covenants, without the Sword, are but Words.", 120, 1),
    # A book's metadata sheet: never prose, never a search hit.
    (
        "c:ref",
        "chunk",
        "ref",
        None,
        "philosophy/Leviathan/reference.md",
        "Gutenberg ID 3207",
        0,
        None,
    ),
    ("c:blank", "chunk", "blank", None, DOC, "   ", 300, 1),
    # Not a searched kind — 324K of these stay out of the pack.
    ("t:1", "topic", "sovereignty", None, DOC, "sovereignty", 0, None),
    # A second genre: without one, neither the genre filter nor the fused
    # ranking below is being tested against anything.
    ("doc:2", "document", "the_bible.md", "Genesis", BIBLE, "", 0, None),
    (
        "s:1",
        "chunk",
        "Genesis 19",
        None,
        BIBLE,
        "But his wife looked back from behind him, and she became a pillar of salt.",
        0,
        19,
    ),
]
DIARY_ROWS = [
    (
        "p:1",
        "chunk",
        "September 2nd 1666",
        "The poor pigeons were loth to leave.",
        "1666-09-02T00:00:00",
    ),
    (
        "p:2",
        "chunk",
        "September 3rd 1666",
        "The fire continuing, I took coach.",
        "1666-09-03T00:00:00",
    ),
]


def _graph(path, columns, rows, *, edges=True):
    path.parent.mkdir(parents=True, exist_ok=True)
    con = sqlite3.connect(str(path))
    con.execute(f"CREATE TABLE nodes ({', '.join(columns)})")
    if edges:
        con.execute("CREATE TABLE edges (src TEXT, rel TEXT, dst TEXT)")
        con.execute("INSERT INTO edges VALUES ('doc:1','CONTAINS','c:1')")
    con.executemany(f"INSERT INTO nodes VALUES ({', '.join('?' * len(columns))})", rows)
    con.commit()
    con.close()


@pytest.fixture
def bundle(tmp_path):
    """A miniature bundle in the real layout: one book, one diary."""
    root = tmp_path / "bundle"
    _graph(root / ".dockg" / "graph.sqlite", BOOK_COLUMNS, BOOK_ROWS)
    (root / ".dockg" / "catalog.json").write_text(
        json.dumps(
            {
                "philosophy/Leviathan": {
                    "genre": "philosophy",
                    "book": "Leviathan",
                    "title": "Leviathan",
                    "author": "Thomas Hobbes",
                    "ebook_id": 3207,
                },
                "sacred-texts/The Bible (King James Version)": {
                    "genre": "sacred-texts",
                    "book": "The Bible (King James Version)",
                    "title": "The Bible (King James Version)",
                    "author": None,
                    "ebook_id": 10,
                },
            }
        ),
        encoding="utf-8",
    )
    # No file_path column at all — a DiaryKG's schema differs from DocKG's, and
    # the exporter reads whatever columns each store actually has.
    _graph(
        root / "diaries" / "The Diary of Samuel Pepys — Complete" / ".diarykg" / "graph.sqlite",
        DIARY_COLUMNS,
        DIARY_ROWS,
        edges=False,
    )
    return root


@pytest.fixture
def packs(bundle, tmp_path):
    """A built export, without the vector or golden stages.

    Its voice table knows Hobbes only, so the fixture does not depend on the
    corpus's own ``voices.json``.
    """
    out = tmp_path / "swift"
    voices = tmp_path / "voices.json"
    voices.write_text(json.dumps({"thomas_hobbes": {"gender": "male", "accent": "en-GB"}}))
    report = export_swift(
        ExportOptions(
            bundle=bundle,
            out=out,
            with_vectors=False,
            golden=False,
            force=True,
            voices_path=voices,
        )
    )
    return report, out


def _rows(pack, sql, params=()):
    con = sqlite3.connect(str(pack))
    con.row_factory = sqlite3.Row
    try:
        return [dict(row) for row in con.execute(sql, params)]
    finally:
        con.close()


class TestLocateBundle:
    def test_finds_stores_and_diaries(self, bundle):
        found = locate_bundle(bundle)
        assert found.catalog is not None
        assert [d.slug for d in found.diaries] == ["pepys-complete"]

    def test_missing_bundle_names_the_fix(self, tmp_path):
        with pytest.raises(ExportError, match="make build-corpus"):
            locate_bundle(tmp_path / "nope")

    def test_directory_without_a_graph_is_rejected(self, tmp_path):
        (tmp_path / "empty").mkdir()
        with pytest.raises(ExportError, match="no consolidated DocKG"):
            locate_bundle(tmp_path / "empty")


class TestPassageSelection:
    def test_carries_only_searchable_nodes(self, packs):
        _, out = packs
        ids = {r["id"] for r in _rows(out / "gutenberg.pack", "SELECT id FROM passages")}
        assert ids == {"gutenberg:c:1", "gutenberg:c:2", "gutenberg:sec:1", "gutenberg:s:1"}

    def test_reference_sheets_never_become_passages(self, packs):
        _, out = packs
        ids = {r["id"] for r in _rows(out / "gutenberg.pack", "SELECT id FROM passages")}
        assert "gutenberg:c:ref" not in ids

    def test_empty_sections_survive_because_browse_needs_them(self, packs):
        """A section marker carries no prose but is still a chapter."""
        _, out = packs
        rows = _rows(out / "gutenberg.pack", "SELECT id FROM passages WHERE kind='section'")
        assert [r["id"] for r in rows] == ["gutenberg:sec:1"]

    def test_content_is_stripped(self, packs):
        _, out = packs
        (row,) = _rows(
            out / "gutenberg.pack", "SELECT content FROM passages WHERE id='gutenberg:c:1'"
        )
        assert row["content"].startswith("The life")
        assert row["content"].endswith("short.")


class TestCatalogJoin:
    def test_hits_carry_the_works_title_and_author(self, packs):
        _, out = packs
        (row,) = _rows(
            out / "gutenberg.pack",
            "SELECT title, author, genre, book FROM passages WHERE id='gutenberg:c:1'",
        )
        assert row == {
            "title": "Leviathan",
            "author": "Thomas Hobbes",
            "genre": "philosophy",
            "book": "Leviathan",
        }

    def test_section_keeps_its_own_chapter_name(self, packs):
        """`title` is the work; `node_title` is the chapter. Browse needs both."""
        _, out = packs
        (row,) = _rows(
            out / "gutenberg.pack",
            "SELECT title, node_title FROM passages WHERE id='gutenberg:sec:1'",
        )
        assert row == {"title": "Leviathan", "node_title": "Of Man"}


class TestDiaries:
    def test_timestamps_and_static_metadata_survive(self, packs):
        _, out = packs
        rows = _rows(
            out / "diaries.pack",
            "SELECT id, kg_name, kg_kind, author, timestamp FROM passages ORDER BY id",
        )
        assert rows[0]["kg_name"] == "pepys-complete"
        assert rows[0]["kg_kind"] == "KGKind.DIARY"
        assert rows[0]["author"] == "Samuel Pepys"
        assert rows[0]["timestamp"] == "1666-09-02T00:00:00"

    def test_excluded_on_request(self, bundle, tmp_path):
        out = tmp_path / "books-only"
        export_swift(
            ExportOptions(
                bundle=bundle,
                out=out,
                with_vectors=False,
                golden=False,
                include_diaries=False,
                force=True,
            )
        )
        assert not (out / "diaries.pack").exists()


class TestFullTextIndex:
    def test_matches_passage_prose(self, packs):
        _, out = packs
        rows = _rows(
            out / "gutenberg.pack",
            "SELECT p.id FROM passages_fts f JOIN passages p ON p.rowid = f.rowid "
            "WHERE passages_fts MATCH ?",
            ('"brutish"',),
        )
        assert [r["id"] for r in rows] == ["gutenberg:c:1"]

    def test_stems_so_a_singular_query_finds_a_plural(self, packs):
        _, out = packs
        rows = _rows(
            out / "gutenberg.pack",
            "SELECT p.id FROM passages_fts f JOIN passages p ON p.rowid = f.rowid "
            "WHERE passages_fts MATCH ?",
            ('"covenant"',),
        )
        assert [r["id"] for r in rows] == ["gutenberg:c:2"]


class TestCorePack:
    def test_books_genres_and_stats(self, packs):
        _, out = packs
        books = {b["key"]: b for b in _rows(out / "core.pack", "SELECT * FROM books")}
        assert books["philosophy/Leviathan"]["ebook_id"] == 3207
        # reference.md is never a book's entry point.
        assert books["philosophy/Leviathan"]["file_path"] == DOC

        genres = _rows(out / "core.pack", "SELECT * FROM genres ORDER BY genre")
        assert genres == [
            {"genre": "philosophy", "book_count": 1},
            {"genre": "sacred-texts", "book_count": 1},
        ]

        (stats,) = _rows(out / "core.pack", "SELECT * FROM corpus_stats")
        assert (stats["books"], stats["genres"], stats["diaries"]) == (2, 2, 1)

    def test_books_carry_their_authors_voice(self, packs):
        """The app's reader picks a voice from these; an unknown author reads NULL."""
        _, out = packs
        voices = {
            b["key"]: (b["gender"], b["accent"])
            for b in _rows(out / "core.pack", "SELECT key, gender, accent FROM books")
        }
        assert voices == {
            "philosophy/Leviathan": ("male", "en-GB"),
            "sacred-texts/The Bible (King James Version)": (None, None),
        }

    def test_chapter_list_is_servable_from_the_packs(self, packs):
        """The Browse drill, entirely offline: book → its chapters."""
        _, out = packs
        (book,) = _rows(
            out / "core.pack", "SELECT file_path FROM books WHERE key='philosophy/Leviathan'"
        )
        chapters = _rows(
            out / "gutenberg.pack",
            "SELECT id, COALESCE(node_title, name) AS title FROM passages "
            "WHERE kind='section' AND file_path=? ORDER BY char_start",
            (book["file_path"],),
        )
        assert chapters == [{"id": "gutenberg:sec:1", "title": "Of Man"}]


class TestManifest:
    def test_names_the_embedder_the_packs_require(self, packs):
        report, out = packs
        manifest = json.loads((out / "manifest.json").read_text())
        assert manifest["embedder"]["model"] == "BAAI/bge-small-en-v1.5"
        assert manifest["embedder"]["dim"] == 384
        assert manifest["rrf_k"] == 60
        assert {p["name"] for p in manifest["packs"]} == {
            "core.pack",
            "gutenberg.pack",
            "diaries.pack",
        }
        assert manifest["total_bytes"] == report.total_bytes

    def test_every_pack_is_checksummed(self, packs):
        _, out = packs
        manifest = json.loads((out / "manifest.json").read_text())
        for pack in manifest["packs"]:
            assert len(pack["sha256"]) == 64


class TestGuards:
    def test_refuses_to_clobber_without_force(self, bundle, tmp_path):
        out = tmp_path / "swift"
        options = ExportOptions(bundle=bundle, out=out, with_vectors=False, golden=False)
        export_swift(options)
        with pytest.raises(ExportError, match="--force"):
            export_swift(options)

    def test_rejects_an_unknown_dtype(self, bundle, tmp_path):
        with pytest.raises(ExportError, match="int8"):
            export_swift(
                ExportOptions(bundle=bundle, out=tmp_path / "x", dtype="fp16", golden=False)
            )

    def test_refuses_to_export_without_the_corpus(self, bundle, tmp_path, monkeypatch):
        # What an installed package sees: CORPUS_ROOT resolves into the
        # environment, where there is no corpus to read chunk gaps from.
        import gutenberg_kg.export_swift as export_module

        monkeypatch.setattr(export_module, "CORPUS_ROOT", tmp_path / "site-packages" / "corpus")
        out = tmp_path / "swift"
        with pytest.raises(ExportError, match="no corpus at"):
            export_swift(ExportOptions(bundle=bundle, out=out, with_vectors=False, golden=False))
        assert not out.exists()


class TestHelpers:
    def test_rrf_matches_the_handlers_arithmetic(self):
        # A hit both channels rank wins over one only the dense channel found,
        # and the tie between dense rank 1 (b) and lexical rank 1 (d) goes to d.
        assert rrf_fuse(["a", "b", "c"], ["c", "d"], 3) == ["c", "a", "d"]

    def test_rrf_tie_goes_to_the_lexical_channel(self):
        """ "pillar of salt": BM25's only hit ties the dense top hit at 1/60."""
        assert rrf_fuse(["ruskin", "moby"], ["genesis"], 3) == ["genesis", "ruskin", "moby"]

    def test_rrf_is_the_handlers_rrf(self):
        # Read out of the source: importing the handler runs the worker's
        # whole startup (see test_synthesis_parity).

        src = Path("src/gutenberg_kg/serve/handler.py").read_text(encoding="utf-8")
        fn = next(
            n
            for n in ast.parse(src).body
            if isinstance(n, ast.FunctionDef) and n.name == "_rrf_fuse"
        )
        namespace: dict = {"_RRF_K": 60}
        exec(compile(ast.Module([fn], []), "handler", "exec"), namespace)  # noqa: S102
        _rrf_fuse = namespace["_rrf_fuse"]

        cases = [(["a", "b", "c"], ["c", "d"]), (["x", "y"], ["z"]), (["p"], []), ([], ["q", "r"])]
        for dense, lexical in cases:
            assert rrf_fuse(dense, lexical, 5) == _rrf_fuse(dense, lexical, 5)

    def test_fts_expression_survives_punctuation(self):
        assert fts_match_expression("What does the Quran say about Moses?").endswith('"Moses"')
        assert "?" not in fts_match_expression("Moses?")

    def test_fts_expression_of_pure_punctuation_is_empty(self):
        assert fts_match_expression("!!! ???") == ""

    def test_phrase_expression_keeps_the_terms_adjacent(self):
        assert fts_phrase_expression("pillar of salt") == '"pillar of salt"'
        assert fts_phrase_expression("Moses?") == '"Moses"'
        assert fts_phrase_expression("!!! ???") == ""

    def test_truncate_cuts_at_a_word_boundary(self):
        assert _truncate("the quick brown fox", 12) == "the quick…"
        assert _truncate("short", 100) == "short"

    def test_split_source_path(self):
        assert split_source_path("philosophy/Leviathan/leviathan.md") == (
            "philosophy",
            "Leviathan",
        )
        assert split_source_path(None) == (None, None)
        assert split_source_path("bare.md") == (None, None)


def _seed_source_vectors(bundle, axes, *, store=None):
    """Give a store in the fixture bundle a vec0 source, as a real bundle has.

    The *source* is still sqlite-vec — that is what `dockg convert-index`
    produces — even though the pack it becomes is not.

    :param store: The `.dockg`/`.diarykg` directory to seed; defaults to the
        bundle's consolidated `.dockg`.
    """
    import numpy as np

    from gutenberg_kg.export_swift import EMBED_DIM, _connect_with_vec

    con = _connect_with_vec((store or bundle / ".dockg") / "vectors.sqlite")
    con.execute("CREATE TABLE vec_meta(id TEXT PRIMARY KEY, kind TEXT)")
    con.execute(
        f"CREATE VIRTUAL TABLE vec_nodes USING vec0(embedding float[{EMBED_DIM}] "
        "distance_metric=cosine)"
    )
    for rowid, (node_id, axis) in enumerate(axes, start=1):
        vector = np.zeros(EMBED_DIM, dtype=np.float32)
        vector[axis] = 1.0
        con.execute(
            "INSERT INTO vec_meta(rowid, id, kind) VALUES (?, ?, 'chunk')", (rowid, node_id)
        )
        con.execute(
            "INSERT INTO vec_nodes(rowid, embedding) VALUES (?, ?)", (rowid, vector.tobytes())
        )
    con.commit()
    con.close()


@pytest.mark.skipif(
    find_spec("sqlite_vec") is None or find_spec("numpy") is None,
    reason="vector packs need sqlite-vec (to read the source) and numpy",
)
class TestVectorSidecar:
    """The vectors live beside the pack, not inside it.

    A ``vec0`` table cannot be read without the sqlite-vec C extension, and
    iOS ships stock SQLite — so the pack would be unopenable on the device it
    was built for. The sidecar is a header plus row-major vectors, which any
    platform can memory-map.
    """

    def test_sidecar_is_written_with_a_valid_header(self, bundle, tmp_path):
        from gutenberg_kg.export_swift import (
            EMBED_DIM,
            VECTOR_HEADER_BYTES,
            VECTOR_MAGIC,
            read_vector_sidecar,
        )

        _seed_source_vectors(bundle, [("c:1", 0), ("c:2", 1)])
        out = tmp_path / "swift"
        export_swift(ExportOptions(bundle=bundle, out=out, golden=False, force=True))

        sidecar = out / "gutenberg.vectors"
        assert sidecar.read_bytes()[:8] == VECTOR_MAGIC
        matrix, dtype = read_vector_sidecar(sidecar)
        assert matrix.shape == (2, EMBED_DIM)
        assert dtype == "int8"
        assert sidecar.stat().st_size == VECTOR_HEADER_BYTES + 2 * EMBED_DIM

    def test_pack_carries_no_vec0_table(self, bundle, tmp_path):
        """The pack must open on stock SQLite, with no extension loaded."""
        _seed_source_vectors(bundle, [("c:1", 0), ("c:2", 1)])
        out = tmp_path / "swift"
        export_swift(ExportOptions(bundle=bundle, out=out, golden=False, force=True))

        con = sqlite3.connect(str(out / "gutenberg.pack"))
        try:
            names = {
                row[0] for row in con.execute("SELECT name FROM sqlite_master WHERE type='table'")
            }
            # A plain connection can read every table in the pack.
            for name in names:
                con.execute(f"SELECT COUNT(*) FROM {name}").fetchone()
        finally:
            con.close()
        assert "vec_nodes" not in names

    def test_vector_index_is_dense_and_points_at_the_right_row(self, bundle, tmp_path):
        """A passage with no source vector must not leave a hole in the file."""
        import numpy as np

        from gutenberg_kg.export_swift import read_vector_sidecar

        _seed_source_vectors(bundle, [("c:1", 0), ("s:1", 7)])
        out = tmp_path / "swift"
        export_swift(ExportOptions(bundle=bundle, out=out, golden=False, force=True))

        rows = _rows(
            out / "gutenberg.pack",
            "SELECT id, vector_index FROM passages ORDER BY vector_index",
        )
        indexed = {r["id"]: r["vector_index"] for r in rows if r["vector_index"] is not None}
        assert sorted(indexed.values()) == [0, 1]
        # c:2 and sec:1 had no vector in the source and stay unindexed.
        assert {r["id"] for r in rows if r["vector_index"] is None} == {
            "gutenberg:c:2",
            "gutenberg:sec:1",
        }

        matrix, _ = read_vector_sidecar(out / "gutenberg.vectors")
        assert int(np.argmax(matrix[indexed["gutenberg:c:1"]])) == 0
        assert int(np.argmax(matrix[indexed["gutenberg:s:1"]])) == 7

    def test_missing_vectors_are_counted_not_hidden(self, bundle, tmp_path):
        _seed_source_vectors(bundle, [("c:1", 0)])
        out = tmp_path / "swift"
        report = export_swift(ExportOptions(bundle=bundle, out=out, golden=False, force=True))
        pack = next(p for p in report.packs if p.name == "gutenberg.pack")
        assert pack.vectors == 1
        assert pack.missing_vectors == pack.passages - 1

    def test_truncated_sidecar_is_rejected(self, bundle, tmp_path):
        from gutenberg_kg.export_swift import ExportError, read_vector_sidecar

        _seed_source_vectors(bundle, [("c:1", 0), ("c:2", 1)])
        out = tmp_path / "swift"
        export_swift(ExportOptions(bundle=bundle, out=out, golden=False, force=True))

        sidecar = out / "gutenberg.vectors"
        sidecar.write_bytes(sidecar.read_bytes()[:-16])
        with pytest.raises(ExportError, match="truncated"):
            read_vector_sidecar(sidecar)

    def test_manifest_lists_the_sidecar(self, bundle, tmp_path):
        _seed_source_vectors(bundle, [("c:1", 0)])
        out = tmp_path / "swift"
        report = export_swift(ExportOptions(bundle=bundle, out=out, golden=False, force=True))
        manifest = json.loads((out / "manifest.json").read_text())
        entry = next(p for p in manifest["packs"] if p["name"] == "gutenberg.pack")
        assert entry["sidecar"]["name"] == "gutenberg.vectors"
        assert len(entry["sidecar"]["sha256"]) == 64
        # Total bytes must include the sidecar: it is what has to reach the phone.
        assert manifest["total_bytes"] == report.total_bytes
        assert manifest["total_bytes"] >= entry["sidecar"]["bytes"]


@pytest.mark.skipif(
    find_spec("sqlite_vec") is None or find_spec("numpy") is None,
    reason="the reference search needs sqlite-vec and numpy",
)
class TestSearchPack:
    """The reference query path — the specification Swift's engine must match.

    Vectors here are one-hot unit vectors, so the cosine ranking is exactly
    known and every assertion is about the retrieval logic rather than about an
    embedder's opinion.
    """

    @staticmethod
    def _basis(axis):
        import numpy as np

        from gutenberg_kg.export_swift import EMBED_DIM

        vector = np.zeros(EMBED_DIM, dtype=np.float32)
        vector[axis] = 1.0
        return vector

    @pytest.fixture
    def searchable(self, bundle, tmp_path):
        """A pack whose three passages sit on three orthogonal axes."""
        _seed_source_vectors(bundle, [("c:1", 0), ("c:2", 1), ("s:1", 2)])
        out = tmp_path / "searchable"
        export_swift(ExportOptions(bundle=bundle, out=out, golden=False, force=True))
        return out / "gutenberg.pack"

    def test_dense_channel_ranks_by_cosine(self, searchable):
        from gutenberg_kg.export_swift import search_pack

        # "zzzz" matches nothing lexically, so this is the dense channel alone.
        hits = search_pack(searchable, self._basis(2), "zzzz", k=3)
        assert hits[0]["node_id"] == "gutenberg:s:1"
        assert hits[0]["score"] == pytest.approx(1.0, abs=0.02)

    def test_hits_carry_the_worker_hit_shape(self, searchable):
        from gutenberg_kg.export_swift import search_pack

        (hit, *_) = search_pack(searchable, self._basis(2), "zzzz", k=1)
        assert set(hit) >= {
            "kg_name",
            "kg_kind",
            "node_id",
            "name",
            "kind",
            "score",
            "source_path",
            "content",
            "timestamp",
            "genre",
            "title",
            "author",
        }
        assert hit["genre"] == "sacred-texts"
        assert "pillar of salt" in hit["content"]

    def test_genre_filter_scopes_both_channels(self, searchable):
        from gutenberg_kg.export_swift import search_pack

        hits = search_pack(searchable, self._basis(2), "pillar of salt", k=5, genre="philosophy")
        assert {hit["node_id"] for hit in hits} <= {
            "gutenberg:c:1",
            "gutenberg:c:2",
            "gutenberg:sec:1",
        }
        assert all(hit["genre"] == "philosophy" for hit in hits)

    def test_lexical_channel_rescues_what_the_embedder_buries(self, searchable):
        """The 'circles of Hell' case, in miniature.

        The query vector points squarely at ``c:1``, so dense ranking alone
        returns it. BM25 finds the literal terms in ``s:1``, and RRF promotes
        it past the dense winner — which is the whole reason the lexical
        channel exists.

        The query is content words only. ``fts_match_expression`` ORs every
        term, so in a four-passage fixture a stop word like "of" is a genuine
        match that shifts the ranks; across 364 K real passages it matches
        almost everything and BM25's IDF weighting reduces it to noise. The
        fixture cannot show that, so it does not pretend to.
        """
        from gutenberg_kg.export_swift import search_pack

        dense_only = search_pack(searchable, self._basis(0), "zzzz", k=1)
        assert dense_only[0]["node_id"] == "gutenberg:c:1"

        fused = search_pack(searchable, self._basis(0), "pillar salt", k=1)
        assert fused[0]["node_id"] == "gutenberg:s:1"

    def test_phrase_beats_the_or_fallback(self, searchable):
        """The "pillar of salt" case — the one that motivated the channel.

        The dense vector points at ``c:1``, so cosine alone returns it. The
        literal verse lives in ``s:1``. Searching the exact phrase must find
        ``s:1`` and let RRF promote it: an OR over the terms puts the stop word
        "of" in play, which across 364 K real passages matches nearly
        everything and dilutes BM25 until the verse is unreachable. That is the
        failure this two-step exists to prevent, so it is asserted here rather
        than left to the corpus to demonstrate.
        """
        from gutenberg_kg.export_swift import search_pack

        fused = search_pack(searchable, self._basis(0), "pillar of salt", k=1)
        assert fused[0]["node_id"] == "gutenberg:s:1"

    def test_or_fallback_runs_when_no_passage_holds_the_phrase(self, searchable):
        """No passage contains "pillar salt" adjacently, so the phrase misses.

        Falling back to the any-term query is what keeps that from returning
        nothing — `s:1` is still reachable through the terms it does hold.
        """
        from gutenberg_kg.export_swift import search_pack

        assert fts_phrase_expression("pillar salt") == '"pillar salt"'
        fused = search_pack(searchable, self._basis(0), "pillar salt", k=1)
        assert fused[0]["node_id"] == "gutenberg:s:1"

    def test_lexical_false_gives_the_dense_channel_alone(self, searchable):
        """`verify_pack` measures quantisation, so it must not fuse BM25.

        Same setup as the rescue test above: lexically, "pillar salt" promotes
        `s:1` past the dense winner. With `lexical=False` that channel is off
        and the dense winner stands — which is what dense-only fp32 ground
        truth expects. Comparing the *hybrid* top-k against dense truth is the
        bug that reported recall 0.567 while true int8 recall was 0.958.
        """
        from gutenberg_kg.export_swift import search_pack

        dense = search_pack(searchable, self._basis(0), "pillar salt", k=1, lexical=False)
        assert dense[0]["node_id"] == "gutenberg:c:1"

    def test_min_score_drops_weak_hits(self, searchable):
        from gutenberg_kg.export_swift import search_pack

        # Orthogonal passages score ~0.0; only the on-axis one clears the floor.
        hits = search_pack(searchable, self._basis(2), "zzzz", k=3, min_score=0.5)
        assert [hit["node_id"] for hit in hits] == ["gutenberg:s:1"]


EVELYN_DIR = "The Diary of John Evelyn — Volume 1"
PEPYS_DIR = "The Diary of Samuel Pepys — Complete"


class TestCrossDiaryIdCollisions:
    """Diary node ids repeat across books, and the pack must survive that.

    Real diary ids look like ``chunk:entry_0000_chunk_0.md:0000`` — the entry
    file within a book, not the book — and every diary numbers its entries
    from ``entry_0000``. Before the ``<kg_name>:`` prefix, merging four
    diaries into one id-keyed table dropped 4,601 of 27,462 passages via
    ``INSERT OR IGNORE``, silently: every later diary lost the rows whose ids
    an earlier diary had already claimed.
    """

    @pytest.fixture
    def colliding_bundle(self, bundle):
        """The fixture bundle plus a second diary reusing the same node ids."""
        _graph(
            bundle / "diaries" / EVELYN_DIR / ".diarykg" / "graph.sqlite",
            DIARY_COLUMNS,
            [
                (
                    "p:1",
                    "chunk",
                    "September 2nd 1666",
                    "The dreadful fire near Fish Street.",
                    "1666-09-02T00:00:00",
                ),
                (
                    "p:2",
                    "chunk",
                    "September 3rd 1666",
                    "The fire increasing to Cheapside.",
                    "1666-09-03T00:00:00",
                ),
            ],
            edges=False,
        )
        return bundle

    def test_colliding_ids_all_survive_with_their_own_content(self, colliding_bundle, tmp_path):
        out = tmp_path / "swift"
        export_swift(
            ExportOptions(
                bundle=colliding_bundle, out=out, with_vectors=False, golden=False, force=True
            )
        )
        rows = _rows(out / "diaries.pack", "SELECT id, kg_name, content FROM passages")
        assert {r["id"] for r in rows} == {
            "evelyn-volume-1:p:1",
            "evelyn-volume-1:p:2",
            "pepys-complete:p:1",
            "pepys-complete:p:2",
        }
        by_id = {r["id"]: r for r in rows}
        assert by_id["evelyn-volume-1:p:1"]["content"].startswith("The dreadful fire")
        assert by_id["pepys-complete:p:1"]["content"].startswith("The poor pigeons")

    def test_reported_passage_count_matches_the_pack(self, colliding_bundle, tmp_path):
        """The log counts real inserts, not attempts — the drop was invisible
        because ``stats.passages`` tallied attempted rows."""
        out = tmp_path / "swift"
        report = export_swift(
            ExportOptions(
                bundle=colliding_bundle, out=out, with_vectors=False, golden=False, force=True
            )
        )
        pack = next(p for p in report.packs if p.name == "diaries.pack")
        (count,) = _rows(out / "diaries.pack", "SELECT COUNT(*) AS n FROM passages")
        assert pack.passages == count["n"] == 4

    @pytest.mark.skipif(
        find_spec("sqlite_vec") is None or find_spec("numpy") is None,
        reason="vector packs need sqlite-vec and numpy",
    )
    def test_each_diary_keeps_its_own_vector(self, colliding_bundle, tmp_path):
        """A diary's vector must not claim another diary's colliding row."""
        import numpy as np

        from gutenberg_kg.export_swift import read_vector_sidecar

        root = colliding_bundle / "diaries"
        _seed_source_vectors(colliding_bundle, [("p:1", 3)], store=root / EVELYN_DIR / ".diarykg")
        _seed_source_vectors(colliding_bundle, [("p:1", 5)], store=root / PEPYS_DIR / ".diarykg")
        out = tmp_path / "swift"
        export_swift(ExportOptions(bundle=colliding_bundle, out=out, golden=False, force=True))

        rows = _rows(
            out / "diaries.pack",
            "SELECT id, vector_index FROM passages WHERE vector_index IS NOT NULL",
        )
        indexed = {r["id"]: r["vector_index"] for r in rows}
        assert set(indexed) == {"evelyn-volume-1:p:1", "pepys-complete:p:1"}

        matrix, _ = read_vector_sidecar(out / "diaries.vectors")
        assert int(np.argmax(matrix[indexed["evelyn-volume-1:p:1"]])) == 3
        assert int(np.argmax(matrix[indexed["pepys-complete:p:1"]])) == 5


NOTE = [
    "I saw the King crowned. [The Barons of the Cinque Ports carried the canopy,",
    "as they had done at every coronation since the Conquest, and",
    "claimed the cloth as their fee.] And so home.",
]


class TestEditorNotes:
    """An editor's note is in the pack to be read, and in neither search index."""

    def test_a_note_is_followed_through_the_passages_it_spans(self):
        # The middle passage holds no bracket at all.
        assert editor_note_passages([NOTE[0], NOTE[1], "claimed the cloth as their fee.]"]) == [
            False,
            True,
            True,
        ]

    def test_a_passage_that_is_mostly_the_diarists_stays(self):
        assert editor_note_passages(NOTE) == [False, True, False]

    def test_a_word_the_editor_supplied_is_not_a_note(self):
        assert editor_note_passages(["[he] went to [Brentford]", "[Sidenote: LONDON]"]) == [
            False,
            False,
        ]

    def test_a_bracket_inside_a_note_does_not_end_it(self):
        assert editor_note_passages(
            ["[The Duke [of York] was then", "at sea with the fleet.]"]
        ) == [
            True,
            True,
        ]

    def test_an_entry_whose_brackets_do_not_pair_is_left_alone(self):
        assert editor_note_passages(["[A long note that the editor never closed,", "and so"]) == [
            False,
            False,
        ]
        assert editor_note_passages(["closed but never opened, a long way in.]"]) == [False]

    @pytest.fixture
    def annotated(self, bundle):
        """The fixture diary plus one day whose tenth and later parts are a note."""
        columns = ["id", "kind", "name", "text", "timestamp", "file_path", "char_start"]
        day = "1661-04-23T00:00:00"
        own = [f"Part {n} of what I saw." for n in range(9)]
        parts = [*own, "Thence home. [The Barons of the Cinque Ports", "carried the canopy.]"]
        rows = [
            (f"n:{n}", "chunk", "April 23rd 1661", text, day, f"entry_0001_chunk_{n}.md", 0)
            for n, text in enumerate(parts)
        ]
        rows.append(
            (
                "n:x",
                "chunk",
                "April 24th 1661",
                "Waked with my head aching.",
                day[:9] + "4",
                None,
                0,
            )
        )
        _graph(
            bundle / "diaries" / EVELYN_DIR / ".diarykg" / "graph.sqlite",
            columns,
            rows,
            edges=False,
        )
        return bundle

    def test_a_note_is_marked_and_kept_for_the_reader(self, annotated, tmp_path):
        out = tmp_path / "swift"
        report = export_swift(
            ExportOptions(bundle=annotated, out=out, with_vectors=False, golden=False, force=True)
        )
        rows = _rows(out / "diaries.pack", "SELECT id, editor_note FROM passages")
        # Read in part order: by name, chunk_10 would come before chunk_9's "[".
        assert {r["id"] for r in rows if r["editor_note"]} == {"evelyn-volume-1:n:10"}
        assert len(rows) == 14
        pack = next(p for p in report.packs if p.name == "diaries.pack")
        assert pack.editor_notes == 1

    def test_notes_built_to_be_searched_are_not_marked(self, annotated, tmp_path):
        store = annotated / "diaries" / EVELYN_DIR / ".diarykg"
        (store / "notes.json").write_text(
            '{"version": 1, "searched": true, "days": {}}', encoding="utf-8"
        )
        out = tmp_path / "swift"
        export_swift(
            ExportOptions(bundle=annotated, out=out, with_vectors=False, golden=False, force=True)
        )
        assert _rows(out / "diaries.pack", "SELECT id FROM passages WHERE editor_note") == []
        found = "SELECT rowid FROM passages_fts WHERE passages_fts MATCH ?"
        assert len(_rows(out / "diaries.pack", found, ("canopy",))) == 1

    def test_a_note_is_not_in_the_word_index(self, annotated, tmp_path):
        out = tmp_path / "swift"
        export_swift(
            ExportOptions(bundle=annotated, out=out, with_vectors=False, golden=False, force=True)
        )
        found = "SELECT p.id FROM passages_fts f JOIN passages p ON p.rowid = f.rowid WHERE passages_fts MATCH ?"
        assert _rows(out / "diaries.pack", found, ("canopy",)) == []
        assert [r["id"] for r in _rows(out / "diaries.pack", found, ("Barons",))] == [
            "evelyn-volume-1:n:9"
        ]

    def test_a_books_brackets_are_not_notes(self, packs):
        _, out = packs
        assert _rows(out / "gutenberg.pack", "SELECT id FROM passages WHERE editor_note") == []

    @pytest.mark.skipif(
        find_spec("sqlite_vec") is None or find_spec("numpy") is None,
        reason="vector packs need sqlite-vec (to read the source) and numpy",
    )
    def test_a_note_has_no_vector_and_is_not_counted_missing(self, annotated, tmp_path):
        store = annotated / "diaries" / EVELYN_DIR / ".diarykg"
        _seed_source_vectors(annotated, [(f"n:{n}", n) for n in range(11)], store=store)
        out = tmp_path / "swift"
        report = export_swift(ExportOptions(bundle=annotated, out=out, golden=False, force=True))
        rows = _rows(
            out / "diaries.pack",
            "SELECT id, vector_index FROM passages WHERE kg_name LIKE 'evelyn%'",
        )
        assert {r["id"] for r in rows if r["vector_index"] is None} == {
            "evelyn-volume-1:n:10",
            "evelyn-volume-1:n:x",
        }
        pack = next(p for p in report.packs if p.name == "diaries.pack")
        assert pack.vectors == 10
        # n:x and the fixture's two Pepys passages have no source vector; the note is not one of them.
        assert pack.missing_vectors == 3


class TestVerseNumbersInTheWordIndex:
    """Readers see verse numbers; the word index does not."""

    VERSES = (
        "19:25 And he overthrew those cities.\n\n19:26 But his wife looked back from behind him."
    )

    @pytest.fixture
    def pack(self, bundle, tmp_path):
        con = sqlite3.connect(bundle / ".dockg" / "graph.sqlite")
        con.execute("UPDATE nodes SET text = ? WHERE id = 's:1'", (self.VERSES,))
        # A time at the start of a line in an ordinary book is not a verse.
        con.execute(
            "UPDATE nodes SET text = '5:45 the train left.', chapter = NULL WHERE id = 'c:2'"
        )
        con.commit()
        con.close()
        out = tmp_path / "verses"
        export_swift(
            ExportOptions(bundle=bundle, out=out, with_vectors=False, golden=False, force=True)
        )
        return out / "gutenberg.pack"

    def _found(self, pack, expression):
        sql = (
            "SELECT p.id, p.content FROM passages_fts f JOIN passages p ON p.rowid = f.rowid "
            "WHERE passages_fts MATCH ?"
        )
        return [(r["id"], r["content"]) for r in _rows(pack, sql, (expression,))]

    def test_a_phrase_across_two_verses_is_found(self, pack):
        assert self._found(pack, '"those cities but his wife"') == [("gutenberg:s:1", self.VERSES)]

    def test_a_verse_number_is_not_a_word(self, pack):
        assert self._found(pack, "26") == []

    def test_a_number_in_an_ordinary_book_is_a_word(self, pack):
        assert [i for i, _ in self._found(pack, "45")] == ["gutenberg:c:2"]


class TestChunkGaps:
    """What separates two chunks in the source, so Browse can rejoin them."""

    SOURCE = (
        "Their art.\n\nThe merciless Macdonwald,\n"
        "Show'd like a rebel's whore. But all's too weak;\n"
        "For brave Macbeth.\n\n## SCENE III\n\nA heath."
    )

    def test_classifies_the_gap(self):
        assert chunk_gap("a. B", 2, 3) == " "
        assert chunk_gap("a.\nB", 2, 3) == "\n"
        assert chunk_gap("a.\n  \nB", 2, 6) == "\n\n"  # reflow splits on exactly this
        assert chunk_gap("a!  B", 2, 4) == "  "  # spaces verbatim
        assert chunk_gap("a.\n\n\nB", 2, 5) == "\n\n"
        assert chunk_gap("a. B", 3, 2) is None  # overlap
        assert chunk_gap("a.\n## H\nB", 2, 8) is None  # a heading between

    def _pack(self, tmp_path, chunks):
        (tmp_path / "corpus" / "drama" / "M").mkdir(parents=True)
        (tmp_path / "corpus" / "drama" / "M" / "m.md").write_text(self.SOURCE, encoding="utf-8")
        con = sqlite3.connect(str(tmp_path / "p.pack"))
        con.executescript(_PASSAGE_SCHEMA)
        con.executemany(
            "INSERT INTO passages (id, kg_name, kg_kind, kind, file_path, char_start, content)"
            " VALUES (?, 'gutenberg', 'doc', 'chunk', 'drama/M/m.md', ?, ?)",
            [(f"g:c:{i}", self.SOURCE.index(text), text) for i, text in enumerate(chunks)],
        )
        con.commit()
        return con

    def test_fills_gaps_from_the_source(self, tmp_path):
        chunks = [
            "Their art.",
            "The merciless Macdonwald,\nShow'd like a rebel's whore.",
            "But all's too weak;\nFor brave Macbeth.",
            "A heath.",
        ]
        con = self._pack(tmp_path, chunks)
        assert fill_chunk_gaps(con, "gutenberg", tmp_path / "corpus") == 2
        gaps = [g for (g,) in con.execute("SELECT gap_after FROM passages ORDER BY char_start")]
        # Paragraph break, same line, then a heading between (no gap), last chunk none.
        assert gaps == ["\n\n", " ", None, None]
        con.close()

    def test_a_chunk_that_is_not_its_source_slice_gets_no_gap(self, tmp_path):
        con = self._pack(tmp_path, ["Their art.", "The merciless Macdonwald,"])
        con.execute("UPDATE passages SET content = 'Their  art.' WHERE id = 'g:c:0'")
        assert fill_chunk_gaps(con, "gutenberg", tmp_path / "corpus") == 0
        con.close()

    def test_a_missing_source_leaves_gaps_empty(self, tmp_path):
        con = self._pack(tmp_path, ["Their art.", "The merciless Macdonwald,"])
        assert fill_chunk_gaps(con, "gutenberg", tmp_path / "elsewhere") == 0
        con.close()


class TestWindowOversizedSections:
    """Browse-only splitting of sections too long to read as one chapter."""

    @staticmethod
    def _pack(path, chunk_count, chunk_chars=100):
        con = sqlite3.connect(str(path))
        con.executescript(_PASSAGE_SCHEMA)
        con.execute(
            "INSERT INTO passages (id, kg_name, kg_kind, kind, name, title, node_title, "
            " author, genre, book, file_path, char_start, content) "
            "VALUES ('g:sec:1','gutenberg','doc','section','body','A Book','THE BODY',"
            " 'A. Author','biography','A Book',?,0,'')",
            (DOC,),
        )
        con.executemany(
            "INSERT INTO passages (id, kg_name, kg_kind, kind, name, title, file_path, "
            " char_start, content) VALUES (?,'gutenberg','doc','chunk','c','A Book',?,?,?)",
            [(f"g:c:{i}", DOC, i * chunk_chars, "x" * chunk_chars) for i in range(chunk_count)],
        )
        con.commit()
        return con

    def test_splits_a_long_section_into_even_parts(self, tmp_path):
        # 25 chunks x 100 chars = 2,500; a 1,000-char ceiling wants 3 parts.
        con = self._pack(tmp_path / "p.pack", 25)
        assert window_oversized_sections(con, trigger_chars=1000, part_chars=1000) == 2

        rows = list(
            con.execute(
                "SELECT id, node_title, char_start, content FROM passages "
                "WHERE kind='section' ORDER BY char_start"
            )
        )
        assert [r[1] for r in rows] == [
            "THE BODY (Part 1 of 3)",
            "THE BODY (Part 2 of 3)",
            "THE BODY (Part 3 of 3)",
        ]
        # The parent keeps its id, so anything holding one still resolves.
        assert rows[0][0] == "g:sec:1"
        # Cuts land on real chunk boundaries, evenly, and carry no prose.
        assert [r[2] for r in rows] == [0, 900, 1700]
        assert all(r[3] == "" for r in rows[1:])
        con.close()

    def test_measures_characters_not_chunks(self, tmp_path):
        """Many small chunks stay one chapter; few large ones get split."""
        many_small = self._pack(tmp_path / "small.pack", 40, chunk_chars=10)
        assert window_oversized_sections(many_small, trigger_chars=1000, part_chars=1000) == 0
        many_small.close()

        few_large = self._pack(tmp_path / "large.pack", 4, chunk_chars=1000)
        assert window_oversized_sections(few_large, trigger_chars=1000, part_chars=1000) > 0
        few_large.close()

    def test_leaves_a_section_within_budget_alone(self, tmp_path):
        con = self._pack(tmp_path / "p.pack", 10)
        assert window_oversized_sections(con, trigger_chars=100_000) == 0
        (title,) = con.execute("SELECT node_title FROM passages WHERE kind='section'").fetchone()
        assert title == "THE BODY"
        con.close()

    def test_a_single_chunk_is_never_split(self, tmp_path):
        """No boundary exists inside one chunk, however long it is."""
        con = self._pack(tmp_path / "p.pack", 1, chunk_chars=50_000)
        assert window_oversized_sections(con, trigger_chars=1000, part_chars=1000) == 0
        con.close()

    def test_a_real_chapter_near_the_trigger_is_left_whole(self, tmp_path):
        """The trigger sits above chapter scale on purpose.

        A flat ceiling shattered books that were already right: War and Peace's
        370 real chapters came out as 1,118 "CHAPTER I (Part 1 of 4)" fragments.
        """
        con = self._pack(tmp_path / "p.pack", 90)  # 9,000 chars, a long chapter
        assert window_oversized_sections(con, trigger_chars=12_000, part_chars=3_500) == 0
        (title,) = con.execute("SELECT node_title FROM passages WHERE kind='section'").fetchone()
        assert title == "THE BODY"
        con.close()

    def test_past_the_trigger_parts_aim_at_part_chars_not_the_trigger(self, tmp_path):
        con = self._pack(tmp_path / "p.pack", 200)  # 20,000 chars
        added = window_oversized_sections(con, trigger_chars=12_000, part_chars=3_500)
        assert added == 5  # 20,000 / 3,500 -> 6 parts
        con.close()

    def test_disabled_by_a_non_positive_budget(self, tmp_path):
        con = self._pack(tmp_path / "p.pack", 500)
        assert window_oversized_sections(con, trigger_chars=0) == 0
        con.close()


# --------------------------------------------------------------------------
# Phase 2 of analysis/SELECTIVE_BUNDLE_EXPORT_PLAN.md — filter-at-export.
#
# Every test below defaults its filtering fields to None/unset somewhere in
# the same test class as an unfiltered equivalent, or relies on the `packs`
# fixture (which never sets them) for that baseline — the invariant being
# guarded is that an existing, unfiltered caller sees no behavior change.
# --------------------------------------------------------------------------


class TestFilePathScope:
    """The predicate shared by the passage and vector filters."""

    def test_none_matches_everything(self):
        clause, params = _file_path_scope(None)
        assert clause == "1"
        assert params == []

    def test_empty_set_matches_nothing(self):
        clause, params = _file_path_scope(frozenset())
        assert clause == "0"
        assert params == []

    def test_one_key_is_a_single_prefix_predicate(self):
        clause, params = _file_path_scope(frozenset({"philosophy/Leviathan"}))
        assert clause == "(file_path LIKE ?)"
        assert params == ["philosophy/Leviathan/%"]

    def test_several_keys_are_ored_together(self):
        clause, params = _file_path_scope(frozenset({"a/b", "c/d"}))
        assert clause.count(" OR ") == 1
        assert set(params) == {"a/b/%", "c/d/%"}

    def test_column_can_be_qualified_for_a_join(self):
        clause, _ = _file_path_scope(frozenset({"a/b"}), column="vec_meta.file_path")
        assert clause == "(vec_meta.file_path LIKE ?)"


class TestSelectiveExportCorePack:
    def test_filters_to_the_given_catalog_keys(self, bundle, tmp_path):
        out = tmp_path / "swift"
        export_swift(
            ExportOptions(
                bundle=bundle,
                out=out,
                with_vectors=False,
                golden=False,
                force=True,
                catalog_keys=frozenset({"philosophy/Leviathan"}),
            )
        )
        keys = {b["key"] for b in _rows(out / "core.pack", "SELECT key FROM books")}
        assert keys == {"philosophy/Leviathan"}
        assert _rows(out / "core.pack", "SELECT * FROM genres") == [
            {"genre": "philosophy", "book_count": 1}
        ]

    def test_empty_catalog_keys_selects_no_books(self, bundle, tmp_path):
        out = tmp_path / "swift"
        export_swift(
            ExportOptions(
                bundle=bundle,
                out=out,
                with_vectors=False,
                golden=False,
                force=True,
                catalog_keys=frozenset(),
            )
        )
        assert _rows(out / "core.pack", "SELECT key FROM books") == []


class TestSelectiveExportPassages:
    def test_excludes_passages_from_the_other_book(self, bundle, tmp_path):
        out = tmp_path / "swift"
        export_swift(
            ExportOptions(
                bundle=bundle,
                out=out,
                with_vectors=False,
                golden=False,
                force=True,
                catalog_keys=frozenset({"philosophy/Leviathan"}),
            )
        )
        ids = {r["id"] for r in _rows(out / "gutenberg.pack", "SELECT id FROM passages")}
        assert ids == {"gutenberg:c:1", "gutenberg:c:2", "gutenberg:sec:1"}
        # s:1 is the Bible's passage — a different book, must not appear.
        assert "gutenberg:s:1" not in ids


def _seed_two_book_vectors(bundle):
    """Vectors for both fixture books, keyed by ``file_path`` so the per-book
    filter has something to discriminate on.

    ``_seed_source_vectors`` (used by ``TestVectorSidecar``) deliberately
    omits ``file_path`` since none of its callers filter by book; this is a
    separate helper rather than a change to that one, so existing tests keep
    the exact schema they were written against.
    """
    import numpy as np

    from gutenberg_kg.export_swift import EMBED_DIM, _connect_with_vec

    con = _connect_with_vec(bundle / ".dockg" / "vectors.sqlite")
    con.execute("CREATE TABLE vec_meta(id TEXT PRIMARY KEY, kind TEXT, file_path TEXT)")
    con.execute(
        f"CREATE VIRTUAL TABLE vec_nodes USING vec0(embedding float[{EMBED_DIM}] "
        "distance_metric=cosine)"
    )
    # c:1/c:2/sec:1 belong to Leviathan; s:1 to the Bible; t:1 is an
    # enrichment kind that must never survive a filtered scan even though it
    # shares Leviathan's file_path.
    rows = [
        ("c:1", "chunk", DOC, 0),
        ("c:2", "chunk", DOC, 1),
        ("sec:1", "section", DOC, 2),
        ("s:1", "chunk", BIBLE, 3),
        ("t:1", "topic", DOC, 4),
    ]
    for rowid, (node_id, kind, file_path, axis) in enumerate(rows, start=1):
        vector = np.zeros(EMBED_DIM, dtype=np.float32)
        vector[axis] = 1.0
        con.execute(
            "INSERT INTO vec_meta(rowid, id, kind, file_path) VALUES (?, ?, ?, ?)",
            (rowid, node_id, kind, file_path),
        )
        con.execute(
            "INSERT INTO vec_nodes(rowid, embedding) VALUES (?, ?)", (rowid, vector.tobytes())
        )
    con.commit()
    con.close()


@pytest.mark.skipif(
    find_spec("sqlite_vec") is None or find_spec("numpy") is None,
    reason="vector packs need sqlite-vec (to read the source) and numpy",
)
class TestSelectiveExportVectors:
    """Filter point 3: the scan itself must narrow, not just the write.

    Without this, a three-book export still streams every vector in the
    store — the thing the design calls out as "phase 2 required".
    """

    def test_unfiltered_scan_still_yields_every_kind(self, bundle):
        _seed_two_book_vectors(bundle)
        ids = {node_id for node_id, _ in iter_source_vectors(bundle / ".dockg" / "vectors.sqlite")}
        assert ids == {"c:1", "c:2", "sec:1", "s:1", "t:1"}

    def test_filtered_scan_excludes_the_other_book_and_enrichment_kinds(self, bundle):
        _seed_two_book_vectors(bundle)
        ids = {
            node_id
            for node_id, _ in iter_source_vectors(
                bundle / ".dockg" / "vectors.sqlite",
                allowed_keys=frozenset({"philosophy/Leviathan"}),
            )
        }
        assert ids == {"c:1", "c:2", "sec:1"}

    def test_end_to_end_sidecar_carries_only_the_selected_book(self, bundle, tmp_path):
        _seed_two_book_vectors(bundle)
        out = tmp_path / "swift"
        report = export_swift(
            ExportOptions(
                bundle=bundle,
                out=out,
                golden=False,
                force=True,
                catalog_keys=frozenset({"philosophy/Leviathan"}),
            )
        )
        pack = next(p for p in report.packs if p.name == "gutenberg.pack")
        # c:1, c:2, sec:1 — not the Bible's s:1, not the topic t:1.
        assert pack.vectors == 3


class TestSelectiveExportDiaryDirs:
    """``diary_dirs`` is a tri-state override, not another on/off flag."""

    def test_none_defers_to_include_diaries(self, bundle, tmp_path):
        out = tmp_path / "swift"
        export_swift(
            ExportOptions(bundle=bundle, out=out, with_vectors=False, golden=False, force=True)
        )
        assert (out / "diaries.pack").exists()

    def test_empty_tuple_excludes_despite_include_diaries_defaulting_true(self, bundle, tmp_path):
        out = tmp_path / "swift"
        export_swift(
            ExportOptions(
                bundle=bundle,
                out=out,
                with_vectors=False,
                golden=False,
                force=True,
                diary_dirs=(),
            )
        )
        assert not (out / "diaries.pack").exists()

    def test_matching_slug_includes_the_diary(self, bundle, tmp_path):
        out = tmp_path / "swift"
        export_swift(
            ExportOptions(
                bundle=bundle,
                out=out,
                with_vectors=False,
                golden=False,
                force=True,
                diary_dirs=("pepys-complete",),
            )
        )
        assert (out / "diaries.pack").exists()

    def test_non_matching_slug_excludes_the_diary(self, bundle, tmp_path):
        out = tmp_path / "swift"
        export_swift(
            ExportOptions(
                bundle=bundle,
                out=out,
                with_vectors=False,
                golden=False,
                force=True,
                diary_dirs=("some-other-diary",),
            )
        )
        assert not (out / "diaries.pack").exists()


class TestSelectiveExportGoldenQueries:
    def test_custom_queries_are_recorded_verbatim(self, packs, monkeypatch):
        pytest.importorskip("numpy")
        import numpy as np

        class FakeEmbedder:
            def embed_texts(self, texts):
                return [np.zeros(384, dtype=np.float32) for _ in texts]

        monkeypatch.setattr("gutenberg_kg.export_swift._make_embedder", lambda: FakeEmbedder())
        _, out = packs
        result = build_golden(
            {"gutenberg": out / "gutenberg.pack"},
            k=1,
            dtype="int8",
            queries=("q1", "q2", "q3"),
        )
        assert [entry["query"] for entry in result["queries"]] == ["q1", "q2", "q3"]

    def test_the_cross_pack_merge_is_recorded_when_both_packs_exist(self, packs, monkeypatch):
        """The ``all`` ranking is the reference for the app's merge, and the
        tolerance is recorded so the app can check its constant by name.
        Content is the real corpus's job (the Swift golden gate); this pins
        the schema so a golden file cannot silently stop carrying it."""
        pytest.importorskip("numpy")
        import numpy as np

        from gutenberg_kg.serve.fusion import RESCUE_TOLERANCE

        class FakeEmbedder:
            def embed_texts(self, texts):
                return [np.zeros(384, dtype=np.float32) for _ in texts]

        monkeypatch.setattr("gutenberg_kg.export_swift._make_embedder", lambda: FakeEmbedder())
        _, out = packs
        result = build_golden(
            {"gutenberg": out / "gutenberg.pack", "diaries": out / "diaries.pack"},
            k=2,
            dtype="int8",
            queries=("q1",),
        )
        assert result["rescue_tolerance"] == RESCUE_TOLERANCE
        (entry,) = result["queries"]
        assert isinstance(entry["all"], list)
        recorded = {h["node_id"] for name in ("gutenberg", "diaries") for h in entry["packs"][name]}
        assert {h["node_id"] for h in entry["all"]} <= recorded

    def test_the_cross_pack_merge_is_absent_with_one_pack(self, packs, monkeypatch):
        pytest.importorskip("numpy")
        import numpy as np

        class FakeEmbedder:
            def embed_texts(self, texts):
                return [np.zeros(384, dtype=np.float32) for _ in texts]

        monkeypatch.setattr("gutenberg_kg.export_swift._make_embedder", lambda: FakeEmbedder())
        _, out = packs
        result = build_golden(
            {"gutenberg": out / "gutenberg.pack"}, k=2, dtype="int8", queries=("q1",)
        )
        assert "all" not in result["queries"][0]


class TestSelectiveExportManifest:
    def test_product_is_absent_without_catalog_keys(self, packs):
        _, out = packs
        manifest = json.loads((out / "manifest.json").read_text())
        assert manifest["product"] is None

    def test_product_is_recorded_with_catalog_keys(self, bundle, tmp_path):
        out = tmp_path / "swift"
        export_swift(
            ExportOptions(
                bundle=bundle,
                out=out,
                with_vectors=False,
                golden=False,
                force=True,
                catalog_keys=frozenset({"philosophy/Leviathan"}),
                product_name="philosophy-starter",
                product_version="0.1.0",
            )
        )
        manifest = json.loads((out / "manifest.json").read_text())
        product = manifest["product"]
        assert product["name"] == "philosophy-starter"
        assert product["version"] == "0.1.0"
        assert product["book_count"] == 1
        assert len(product["catalog_keys_sha256"]) == 64


class TestSelectiveExportDestinationWipe:
    def test_force_removes_a_prior_exports_orphaned_pack(self, bundle, tmp_path):
        out = tmp_path / "swift"
        export_swift(
            ExportOptions(bundle=bundle, out=out, with_vectors=False, golden=False, force=True)
        )
        assert (out / "diaries.pack").exists()

        # Re-export as books-only. Without a wipe, the stale diaries.pack
        # from the first run would sit beside the new files forever.
        export_swift(
            ExportOptions(
                bundle=bundle,
                out=out,
                with_vectors=False,
                golden=False,
                force=True,
                include_diaries=False,
            )
        )
        assert not (out / "diaries.pack").exists()
        assert (out / "gutenberg.pack").exists()

    def test_force_keeps_the_embedder_the_packs_are_useless_without(self, bundle, tmp_path):
        """`gutenkg export-embedder` writes into this same directory by default.

        The wipe used to clear every child, so a re-export destroyed a Core ML
        model that manifest.json still declares the packs unusable without --
        and that only a separate toolchain can rebuild.
        """
        out = tmp_path / "swift"
        export_swift(
            ExportOptions(bundle=bundle, out=out, with_vectors=False, golden=False, force=True)
        )
        package = out / "BGEEmbedder.mlpackage"
        (package / "Data").mkdir(parents=True)
        (package / "Data" / "model.mlmodel").write_bytes(b"coreml")
        (out / "vocab.txt").write_text("[PAD]\n")
        (out / "embedder.json").write_text('{"model": "BAAI/bge-small-en-v1.5"}')

        export_swift(
            ExportOptions(bundle=bundle, out=out, with_vectors=False, golden=False, force=True)
        )

        assert (package / "Data" / "model.mlmodel").read_bytes() == b"coreml"
        assert (out / "vocab.txt").exists()
        assert (out / "embedder.json").exists()
        assert (out / "gutenberg.pack").exists()


class TestResolveCatalogSelectors:
    """CLI --book/--genre resolution against a built bundle's catalog.json.

    A sibling to bundle_spec.resolve_selection, tested separately: this one
    resolves against catalog.json entries, not corpus/ reference.md files,
    so it works against a bundle with no source corpus/ tree beside it.
    """

    CATALOG = {
        "philosophy/Leviathan": {"genre": "philosophy", "ebook_id": 3207},
        "philosophy/The Republic": {"genre": "philosophy", "ebook_id": 1497},
        "sacred-texts/The Bible (King James Version)": {
            "genre": "sacred-texts",
            "ebook_id": 10,
        },
    }

    def test_explicit_catalog_key(self):
        keys, missing = resolve_catalog_selectors(
            books=["philosophy/Leviathan"], genres=[], catalog=self.CATALOG
        )
        assert keys == {"philosophy/Leviathan"}
        assert missing == ()

    def test_ebook_id(self):
        keys, missing = resolve_catalog_selectors(books=["3207"], genres=[], catalog=self.CATALOG)
        assert keys == {"philosophy/Leviathan"}
        assert missing == ()

    def test_unknown_ebook_id_is_missing(self):
        keys, missing = resolve_catalog_selectors(books=["999999"], genres=[], catalog=self.CATALOG)
        assert keys == frozenset()
        assert missing == ("999999",)

    def test_bare_name_unique_across_catalog(self):
        keys, missing = resolve_catalog_selectors(
            books=["Leviathan"], genres=[], catalog=self.CATALOG
        )
        assert keys == {"philosophy/Leviathan"}
        assert missing == ()

    def test_genre_expands_to_every_book_in_it(self):
        keys, missing = resolve_catalog_selectors(
            books=[], genres=["philosophy"], catalog=self.CATALOG
        )
        assert keys == {"philosophy/Leviathan", "philosophy/The Republic"}
        assert missing == ()

    def test_unknown_selectors_are_all_reported(self):
        keys, missing = resolve_catalog_selectors(
            books=["nope"], genres=["nope-genre"], catalog=self.CATALOG
        )
        assert keys == frozenset()
        assert set(missing) == {"nope", "nope-genre"}

    def test_books_and_genres_union_without_duplicates(self):
        keys, missing = resolve_catalog_selectors(
            books=["philosophy/Leviathan"], genres=["philosophy"], catalog=self.CATALOG
        )
        assert keys == {"philosophy/Leviathan", "philosophy/The Republic"}
        assert missing == ()


class TestLabeledQueries:
    """Questions with a known right place, scored on a real pack."""

    AXES = {"qfire": {4: 1.0}, "qsalt": {0: 1.0, 2: 0.5, 1: 0.1}, "qevelyn": {5: 1.0, 3: 0.5}}

    @pytest.fixture
    def scored(self, bundle, tmp_path, monkeypatch):
        """Both packs with vectors, and an embedder that maps each test query to axes."""
        np = pytest.importorskip("numpy")
        diaries = bundle / "diaries"
        _graph(
            diaries / EVELYN_DIR / ".diarykg" / "graph.sqlite",
            DIARY_COLUMNS,
            [("p:1", "chunk", "September 2nd 1666", "The fire began.", "1666-09-02T00:00:00")],
            edges=False,
        )
        _seed_source_vectors(bundle, [("c:1", 0), ("c:2", 1), ("s:1", 2)])
        _seed_source_vectors(
            bundle, [("p:1", 3), ("p:2", 4)], store=diaries / PEPYS_DIR / ".diarykg"
        )
        _seed_source_vectors(bundle, [("p:1", 5)], store=diaries / EVELYN_DIR / ".diarykg")
        out = tmp_path / "scored"
        export_swift(ExportOptions(bundle=bundle, out=out, golden=False, force=True))

        class AxisEmbedder:
            def embed_texts(self, texts):
                vectors = []
                for text in texts:
                    vector = np.zeros(384, dtype=np.float32)
                    for axis, weight in TestLabeledQueries.AXES[text].items():
                        vector[axis] = weight
                    vectors.append(vector)
                return vectors

        monkeypatch.setattr("gutenberg_kg.export_swift._make_embedder", lambda: AxisEmbedder())
        return {"gutenberg": out / "gutenberg.pack", "diaries": out / "diaries.pack"}

    def test_author_scope_keeps_one_diarist(self, scored):
        from gutenberg_kg.export_swift import search_pack

        np = pytest.importorskip("numpy")
        vector = np.zeros(384, dtype=np.float32)
        vector[5], vector[3] = 1.0, 0.5
        everyone = search_pack(scored["diaries"], vector, "qevelyn", k=3)
        assert everyone[0]["node_id"] == "evelyn-volume-1:p:1"
        pepys = search_pack(scored["diaries"], vector, "qevelyn", k=3, author="Samuel Pepys")
        assert [hit["node_id"] for hit in pepys] == ["pepys-complete:p:1", "pepys-complete:p:2"]

    def test_ranks_the_first_hit_in_the_labeled_place(self, scored):
        from gutenberg_kg.export_swift import score_labeled
        from gutenberg_kg.labeled_queries import LabeledQuery

        questions = (
            LabeledQuery("day", "qfire", author="Samuel Pepys", days=("1666-09-03", "1666-09-03")),
            LabeledQuery("book", "qsalt", pack="gutenberg", paths=("sacred-texts/",)),
        )
        result = score_labeled(scored, k=3, questions=questions)
        assert result["scored"] == 2
        assert result["skipped"] == []
        assert result["queries"] == [
            {"name": "day", "hybrid_rank": 1, "dense_rank": 1},
            {"name": "book", "hybrid_rank": 2, "dense_rank": 2},
        ]
        assert result["dense"] == {"hit_at_1": 1, "hit_at_5": 2, "hit_at_k": 2, "mrr": 0.75}

    def test_a_right_passage_below_k_is_a_miss(self, scored):
        from gutenberg_kg.export_swift import score_labeled
        from gutenberg_kg.labeled_queries import LabeledQuery

        question = LabeledQuery("book", "qsalt", pack="gutenberg", paths=("sacred-texts/",))
        result = score_labeled(scored, k=1, questions=(question,))
        assert result["queries"] == [{"name": "book", "hybrid_rank": None, "dense_rank": None}]
        assert result["dense"] == {"hit_at_1": 0, "hit_at_5": 0, "hit_at_k": 0, "mrr": 0.0}

    def test_questions_the_pack_cannot_answer_are_skipped(self, scored):
        """A selective export leaves books and diaries out; that is not a miss."""
        from gutenberg_kg.export_swift import score_labeled
        from gutenberg_kg.labeled_queries import LabeledQuery

        questions = (
            LabeledQuery("absent-book", "qsalt", pack="gutenberg", paths=("science-fiction/",)),
            LabeledQuery("absent-day", "qfire", days=("1773-08-14", "1773-08-14")),
            LabeledQuery(
                "absent-author", "qfire", author="James Boswell", days=("1666-09-02", "1666-09-03")
            ),
        )
        result = score_labeled(scored, k=3, questions=questions)
        assert result["scored"] == 0
        assert result["skipped"] == ["absent-book", "absent-day", "absent-author"]
        only_books = score_labeled(
            {"gutenberg": scored["gutenberg"]},
            k=3,
            questions=(LabeledQuery("day", "qfire", days=("1666-09-02", "1666-09-03")),),
        )
        assert only_books["skipped"] == ["day"]

    def test_the_shipped_labels_are_well_formed(self):
        from gutenberg_kg.export_swift import GOLDEN_QUERIES
        from gutenberg_kg.labeled_queries import LABELED_QUERIES

        names = [question.name for question in LABELED_QUERIES]
        assert len(names) == len(set(names))
        for question in LABELED_QUERIES:
            assert bool(question.days) != bool(question.paths), question.name
            assert question.pack == ("diaries" if question.days else "gutenberg"), question.name
            if question.days:
                assert question.days[0] <= question.days[1], question.name
            if question.name.startswith("golden-"):
                assert question.query in GOLDEN_QUERIES, question.name
