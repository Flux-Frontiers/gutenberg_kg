"""The worker's chapters, rebuilt from a real DocKG store and its source file."""

from __future__ import annotations

from pathlib import Path

from doc_kg.chunker import VerseChunker
from doc_kg.dockg import DocNode
from doc_kg.store import GraphStore

from gutenberg_kg.build_corpus import restore_verse_text, write_chunk_gaps
from gutenberg_kg.serve.chapter_text import chapter_text

FILE = "drama/Macbeth/macbeth.md"
SOURCE = (
    "Doubtful it stood, and choke their art. The merciless Macdonwald,\n"
    "Worthy to be a rebel.\nFor to that the villainies swarm.\n\n"
    "But all's too weak; for brave Macbeth carved out his passage.\n"
)
CHUNKS = [
    "Doubtful it stood, and choke their art.",
    "The merciless Macdonwald,\nWorthy to be a rebel.",
    "For to that the villainies swarm.",
    "But all's too weak; for brave Macbeth",
    "for brave Macbeth carved out his passage.",
]


def _store(tmp_path: Path) -> GraphStore:
    source = tmp_path / "corpus" / FILE
    source.parent.mkdir(parents=True)
    source.write_text(SOURCE, encoding="utf-8")
    store = GraphStore(tmp_path / "graph.sqlite")
    store.write(
        [
            DocNode(
                id=f"chunk:{FILE}:{i:04d}",
                kind="chunk",
                name=f"chunk:{i:04d}",
                title=None,
                file_path=FILE,
                char_start=SOURCE.index(text),
                char_end=SOURCE.index(text) + len(text),
                heading_level=None,
                text=text,
            )
            for i, text in enumerate(CHUNKS)
        ],
        [],
    )
    return store


def _text(store: GraphStore) -> str:
    return chapter_text(store.con, store.query_nodes(kinds=["chunk"], file_path=FILE))


def test_a_chapter_reads_as_its_source_does(tmp_path: Path):
    store = _store(tmp_path)
    assert write_chunk_gaps(tmp_path / "graph.sqlite", tmp_path / "corpus") == 3
    assert _text(store) == SOURCE.strip()
    # Again, as an --update build does.
    assert write_chunk_gaps(tmp_path / "graph.sqlite", tmp_path / "corpus") == 3


def test_a_bundle_without_gaps_drops_repeats_and_keeps_blank_lines(tmp_path: Path):
    text = _text(_store(tmp_path))
    assert text.count("for brave Macbeth") == 1
    assert "choke their art.\n\nThe merciless" in text


def test_no_chunks_is_an_empty_chapter(tmp_path: Path):
    assert chapter_text(_store(tmp_path).con, []) == ""


VERSE_FILE = "sacred-texts/Bible/bible.md"
VERSES = (
    "## Genesis\n\n"
    "1:1 In the beginning God created the heaven\nand the earth.\n\n"
    "1:2 And the earth was without form, and void; 1:3 And God said,\nLet there be light.\n\n"
    "1:4 And God saw the light, that it was good.\n\n"
    "## Exodus\n\n"
    "1:1 Now these are the names of the children of Israel.\n"
)


def _verse_store(tmp_path: Path) -> GraphStore:
    """A store holding what doc_kg's own verse chunker makes of ``VERSES``."""
    source = tmp_path / "corpus" / VERSE_FILE
    source.parent.mkdir(parents=True)
    source.write_text(VERSES, encoding="utf-8")
    store = GraphStore(tmp_path / "graph.sqlite")
    store.write(
        [
            DocNode(
                id=f"chunk:{VERSE_FILE}:{i:04d}",
                kind="chunk",
                name=f"chunk:{i:04d}",
                title=None,
                file_path=VERSE_FILE,
                char_start=c["char_start"],
                char_end=c["char_end"],
                heading_level=None,
                text=c["text"],
                content_type=c["content_type"],
            )
            for i, c in enumerate(VerseChunker(verses_per_chunk=2).chunk(VERSES))
        ],
        [],
    )
    return store


def _verse_text(store: GraphStore) -> str:
    return chapter_text(store.con, store.query_nodes(kinds=["chunk"], file_path=VERSE_FILE))


def test_verse_numbers_and_breaks_come_back(tmp_path: Path):
    store = _verse_store(tmp_path)
    assert "1:1 In the beginning" not in _verse_text(store)
    graph, corpus = tmp_path / "graph.sqlite", tmp_path / "corpus"
    assert restore_verse_text(graph, corpus) == 3
    write_chunk_gaps(graph, corpus)
    genesis, exodus = VERSES.removeprefix("## Genesis\n\n").split("## Exodus\n\n")
    assert _verse_text(store) == genesis + exodus.strip()
    assert restore_verse_text(graph, corpus) == 0


def test_verses_edited_since_the_build_are_left_alone(tmp_path: Path):
    store = _verse_store(tmp_path)
    before = _verse_text(store)
    (tmp_path / "corpus" / VERSE_FILE).write_text(VERSES.replace("light", "night"))
    restore_verse_text(tmp_path / "graph.sqlite", tmp_path / "corpus")
    assert "night" not in _verse_text(store)
    (tmp_path / "corpus" / VERSE_FILE).unlink()
    assert restore_verse_text(tmp_path / "graph.sqlite", tmp_path / "corpus") == 0
    assert before.split()[-3:] == _verse_text(store).split()[-3:]
