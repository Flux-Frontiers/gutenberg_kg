"""The check that a built library is fit to ship, on real DocKG stores."""

from __future__ import annotations

from pathlib import Path

import pytest
from click.testing import CliRunner
from doc_kg.chunker import VerseChunker
from doc_kg.dockg import DocNode
from doc_kg.store import GraphStore

from gutenberg_kg.build_corpus import restore_verse_text, write_chunk_gaps
from gutenberg_kg.cli.cmd_check_library import check_library
from gutenberg_kg.export_swift import ExportError, ExportOptions, export_swift
from gutenberg_kg.library_check import library_problems

FILE = "sacred-texts/Bible/bible.md"
VERSES = (
    "## Genesis\n\n"
    "1:1 In the beginning God created the heaven\nand the earth.\n\n"
    "1:2 And the earth was without form, and void.\n\n"
    "1:3 And God said, Let there be light: and there was light.\n"
)


@pytest.fixture
def library(tmp_path: Path) -> tuple[Path, Path]:
    """A library as doc_kg leaves it, word index built, and its corpus."""
    corpus = tmp_path / "corpus"
    source = corpus / FILE
    source.parent.mkdir(parents=True)
    source.write_text(VERSES, encoding="utf-8")
    graph = tmp_path / "bundles" / "mini" / ".dockg" / "graph.sqlite"
    graph.parent.mkdir(parents=True)
    store = GraphStore(graph)
    store.write(
        [
            DocNode(
                id=f"chunk:{FILE}:{i:04d}",
                kind="chunk",
                name=f"chunk:{i:04d}",
                title=None,
                file_path=FILE,
                char_start=c["char_start"],
                char_end=c["char_end"],
                heading_level=None,
                text=c["text"],
                content_type=c["content_type"],
                chapter=c["chapter"],
            )
            for i, c in enumerate(VerseChunker(verses_per_chunk=2).chunk(VERSES))
        ],
        [],
    )
    store.rebuild_fts(quiet=True)
    store.close()
    return graph, corpus


def test_an_untouched_build_is_refused(library):
    (numbers,) = library_problems(*library)
    assert numbers == "2 verse chunks have no verse numbers"
    # Stripped chunks are not slices of the source, so no gap is known yet.
    assert restore_verse_text(*library) == 2
    (spacing,) = library_problems(*library)
    assert spacing == "1 chunks lack the spacing that follows them in the source"


def test_a_repaired_library_passes(library):
    restore_verse_text(*library)
    write_chunk_gaps(*library)
    assert library_problems(*library) == []


def test_verse_numbers_in_the_word_index_are_found(library):
    graph, _corpus = library
    restore_verse_text(*library)
    write_chunk_gaps(*library)
    store = GraphStore(graph)
    store.rebuild_fts(quiet=True)  # indexes the restored text, numbers and all
    store.close()
    (problem,) = library_problems(*library)
    assert problem.startswith("2 verse chunks have verse numbers in the word index")


def test_a_missing_library_is_a_problem_and_is_not_created(tmp_path):
    graph = tmp_path / "graph.sqlite"
    assert library_problems(graph, tmp_path)
    assert not graph.exists()


def test_export_refuses_and_keeps_the_old_packs(library, tmp_path, monkeypatch):
    graph, corpus = library
    monkeypatch.setattr("gutenberg_kg.export_swift.CORPUS_ROOT", corpus)
    out = tmp_path / "swift"
    out.mkdir()
    (out / "gutenberg.pack").write_bytes(b"yesterday's")
    options = ExportOptions(
        bundle=graph.parent.parent, out=out, with_vectors=False, golden=False, force=True
    )
    with pytest.raises(ExportError, match="no verse numbers"):
        export_swift(options)
    assert (out / "gutenberg.pack").read_bytes() == b"yesterday's"


def test_the_command_reports_then_repairs(library, tmp_path, monkeypatch):
    _graph, corpus = library
    monkeypatch.setattr("gutenberg_kg.cli.cmd_check_library.REPO_ROOT", tmp_path)
    monkeypatch.setattr("gutenberg_kg.cli.cmd_check_library.CORPUS_ROOT", corpus)
    refused = CliRunner().invoke(check_library, ["--bundle", "mini"])
    assert refused.exit_code == 1
    assert "--repair" in refused.output
    repaired = CliRunner().invoke(check_library, ["--bundle", "mini", "--repair"])
    assert repaired.exit_code == 0, repaired.output
