"""The worker's diary search, held to the app's rules (``DiaryQueryTests``)."""

from __future__ import annotations

import re
import sqlite3

import pytest

from gutenberg_kg.serve.diary_search import (
    DiaryWords,
    hybrid_rows,
    leaves_books_out,
    named_diarist,
)

EVELYN = {"evelyn-volume-1", "evelyn-volume-2"}


def test_a_named_diarist_is_a_filter_and_leaves_the_text():
    assert named_diarist("How did Evelyn's son Richard die?") == (
        EVELYN,
        "How did son Richard die?",
    )
    assert named_diarist("What did Samuel Pepys\u2019 wife say?") == (
        {"pepys-complete"},
        "What did wife say?",
    )


@pytest.mark.parametrize(
    "question",
    ["descriptions of the Great Fire of London", "What did Pepys think of Evelyn?", "Pepys", ""],
)
def test_other_questions_are_searched_as_written(question):
    assert named_diarist(question) == (frozenset(), question)


CATALOG = [
    {"genre": "diaries", "author": "Samuel Pepys"},
    {"genre": "diaries", "author": "James Boswell"},
    {"genre": "biography", "author": "James Boswell"},
    {"genre": "fiction", "author": "Herman Melville"},
]


@pytest.mark.parametrize(
    ("question", "left_out"),
    [
        ("What did Pepys see of the Great Fire?", True),
        ("What did Boswell say of Johnson's fear of death?", False),  # he wrote a book too
        ("What did Pepys think of Evelyn?", False),
        ("the Great Fire of London", False),
    ],
)
def test_a_named_diarist_leaves_the_books_out(question, left_out):
    assert leaves_books_out(question, CATALOG) is left_out


class _Table:
    """A vector table whose rows carry fixed distances."""

    def __init__(self, distances: dict[str, float]):
        self.distances = distances

    def search(self, _vector, k, where):
        wanted = set(re.findall(r"'([^']+)'", where)) if where.startswith("id IN") else None
        rows = [
            {"id": i, "_distance": d}
            for i, d in self.distances.items()
            if wanted is None or i in wanted
        ]
        return sorted(rows, key=lambda r: r["_distance"])[:k]


@pytest.fixture
def words(tmp_path):
    texts = {
        "pepys-complete": {
            "c1": "To the office all the morning",
            "c2": "I did send for a cup of tee",
        },
        "johnson": {"c1": "We drank a cup of tea at Dunvegan", "c2": "A storm at sea"},
    }
    graphs = {}
    for slug, rows in texts.items():
        graphs[slug] = tmp_path / f"{slug}.sqlite"
        with sqlite3.connect(graphs[slug]) as con:
            con.execute("CREATE TABLE nodes (id TEXT, kind TEXT, text TEXT)")
            con.executemany("INSERT INTO nodes VALUES (?, 'chunk', ?)", rows.items())
            con.execute("INSERT INTO nodes VALUES ('t', 'topic', 'cup of tea')")
    return DiaryWords(graphs)


def test_words_search_tries_the_phrase_then_any_word(words):
    both = {"pepys-complete", "johnson"}
    assert len(words) == 4
    assert words.search("cup of tea", 9, both) == [("johnson", "c1")]
    assert set(words.search("tea office", 9, both)) == {("johnson", "c1"), ("pepys-complete", "c1")}
    assert words.search("tea", 9, {"pepys-complete"}) == []
    assert words.search("?!", 9, both) == []


def test_a_literal_match_cosine_missed_is_found_and_reported(words):
    pepys = _Table({f"d{i}": 0.1 + i / 100 for i in range(6)} | {"c2": 0.9})
    rows, rescued = hybrid_rows("cup of tee", None, {"pepys-complete": pepys}, words, k=2)
    assert [row["id"] for _, row in rows] == ["c2", "d0"]
    assert rows[0][1]["_distance"] == 0.9  # its own cosine, not a placeholder
    assert rescued == {"c2"}


def test_the_same_id_in_two_diaries_is_two_passages(words):
    tables = {"pepys-complete": _Table({"c1": 0.2}), "johnson": _Table({"c1": 0.3})}
    rows, _ = hybrid_rows("zzz", None, tables, words, k=5)
    assert [(slug, row["id"]) for slug, row in rows] == [
        ("pepys-complete", "c1"),
        ("johnson", "c1"),
    ]


def test_the_floor_reads_the_best_cosine(words):
    tables = {"pepys-complete": _Table({"c2": 0.6})}
    assert hybrid_rows("cup of tee", None, tables, words, 3, semantic_floor=0.5) == ([], set())
    assert hybrid_rows("cup of tee", None, tables, words, 3, semantic_floor=0.3)[0]
