# © 2026 Eric G. Suchanek, PhD -- Flux-Frontiers · SPDX-License-Identifier: Elastic-2.0
"""Is a built library fit to make app packs or a worker image from?

Readers need the source's verse numbers and spacing; search must not see the
numbers. :func:`library_problems` checks both against the source files, and
``export-swift``, ``bundle image`` and ``make build`` stop when it finds any.
"""

from __future__ import annotations

import sqlite3
from contextlib import closing
from pathlib import Path

from gutenberg_kg.build_corpus import source_gaps, stripped_verses
from gutenberg_kg.serve.chapter_text import without_verse_numbers


def _has_table(con: sqlite3.Connection, name: str) -> bool:
    return bool(con.execute("SELECT 1 FROM sqlite_master WHERE name = ?", (name,)).fetchone())


def verses_indexed_with_numbers(
    con: sqlite3.Connection, index: str, verses: list[tuple[int, str]]
) -> int:
    """Count the verse chunks whose word-index entry includes verse numbers.

    FTS5 records each row's length in words, so each row is compared with the
    length of the same text indexed without the numbers.

    :param con: The open graph or pack.
    :param index: Its FTS5 table, one text column.
    :param verses: ``(rowid, text)`` for the verse chunks.
    :returns: How many rows have a different length.
    """
    con.execute("CREATE VIRTUAL TABLE temp.verse_words USING fts5(content, content='')")
    con.executemany(
        "INSERT INTO temp.verse_words(rowid, content) VALUES (?, ?)",
        [(rowid, without_verse_numbers(text)) for rowid, text in verses],
    )
    (count,) = con.execute(
        "SELECT count(*) FROM temp.verse_words_docsize w "
        f"JOIN main.{index}_docsize d ON d.id = w.id WHERE d.sz != w.sz"
    ).fetchone()
    con.execute("DROP TABLE temp.verse_words")
    return count


def library_problems(graph: Path, corpus_root: Path) -> list[str]:
    """What makes a built library unfit to ship.

    :param graph: The bundle's ``graph.sqlite``.
    :param corpus_root: Directory the nodes' ``file_path`` is relative to.
    :returns: One line per problem; empty when the library is fit.
    """
    if not graph.is_file():  # sqlite3 would make an empty one
        return [f"there is no {graph}"]
    problems = []
    with closing(sqlite3.connect(graph)) as con:
        columns = {row[1] for row in con.execute("PRAGMA table_info(nodes)")}
        if "content_type" in columns:
            stripped = len(stripped_verses(con, corpus_root))
            if stripped:
                problems.append(f"{stripped:,} verse chunks have no verse numbers")
            verses = con.execute(
                "SELECT rowid, text FROM nodes WHERE kind = 'chunk' AND content_type = 'verse'"
            ).fetchall()
            if verses and _has_table(con, "nodes_fts"):
                numbered = verses_indexed_with_numbers(con, "nodes_fts", verses)
                if numbered:
                    problems.append(
                        f"{numbered:,} verse chunks have verse numbers in the word index "
                        "(only `make build-corpus` fixes this)"
                    )
        recorded = (
            dict(con.execute("SELECT id, gap_after FROM chunk_gaps"))
            if _has_table(con, "chunk_gaps")
            else {}
        )
        missing = sum(recorded.get(key) != gap for gap, key in source_gaps(con, corpus_root))
        if missing:
            problems.append(f"{missing:,} chunks lack the spacing that follows them in the source")
    return problems
