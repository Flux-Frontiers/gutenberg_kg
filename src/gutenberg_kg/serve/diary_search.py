"""The worker's diary search: cosine and BM25 fused, as the app does it.

Follows the app's ``LocalRetrieval`` and ``DiaryQuery``, so a question finds
the same diary passages in both.  No model is involved beyond the embedder.
Kept free of the handler's import-time startup so it can be tested.
"""

from __future__ import annotations

import re
import sqlite3
from collections.abc import Collection, Iterable, Mapping
from pathlib import Path

from gutenberg_kg.diary_meta import DIARY_META
from gutenberg_kg.export_swift import fts_match_expression, fts_phrase_expression, rrf_fuse

DIARY_WHERE = "kind IN ('chunk', 'section')"

#: The app's ``DiaryQuery.diarists``, pattern for pattern.
_DIARISTS = (
    ("Samuel Pepys", re.compile(r"\b(Samuel\s+)?Pepys\b(['’]s?)?", re.IGNORECASE)),
    ("John Evelyn", re.compile(r"\b(John\s+)?Evelyn\b(['’]s)?", re.IGNORECASE)),
    ("James Boswell", re.compile(r"\b(James\s+)?Boswell\b(['’]s)?", re.IGNORECASE)),
)


def named_diarist(question: str) -> tuple[frozenset[str], str]:
    """The diaries of the one diarist a question names, and the words left.

    A diarist never writes their own name, so it is taken out of the search.

    :param question: The reader's question.
    :returns: ``DIARY_META`` slugs and the question without the name; no slugs
        and the question unchanged when it names no diarist, or several, or
        nothing else.
    """
    named = [(author, name) for author, name in _DIARISTS if name.search(question)]
    if len(named) != 1:
        return frozenset(), question
    author, name = named[0]
    rest = " ".join(name.sub(" ", question).split())
    if not any(c.isalpha() for c in rest):
        return frozenset(), question
    return frozenset(s for s, meta in DIARY_META.items() if meta["author"] == author), rest


def leaves_books_out(question: str, catalog: Iterable[Mapping]) -> bool:
    """Whether a whole-library question belongs to one diarist's diary alone.

    It does when it names one diarist and no book is by that writer.  Boswell
    also wrote the *Life of Johnson*, so a question about him keeps the books.

    :param question: The reader's question.
    :param catalog: ``catalog.json`` entries, diaries included.
    :returns: ``True`` when the books should not be searched.
    """
    authors = {DIARY_META[slug]["author"] for slug in named_diarist(question)[0]}
    return bool(authors) and not any(
        meta.get("author") in authors for meta in catalog if meta.get("genre") != "diaries"
    )


class DiaryWords:
    """One in-memory BM25 index over every diary.

    Each diary's graph has its own word index, but BM25 scores from different
    indexes do not compare.  The app's diaries pack holds one, and so does this.
    """

    def __init__(self, graphs: Mapping[str, Path]):
        """Index the searched text of each diary.

        :param graphs: ``graph.sqlite`` path by diary slug.
        """
        self._con = sqlite3.connect(":memory:", check_same_thread=False)
        self._con.execute("CREATE TABLE passages (slug TEXT, id TEXT)")
        self._con.execute(
            "CREATE VIRTUAL TABLE words USING fts5("
            "text, content='', tokenize='porter unicode61 remove_diacritics 2')"
        )
        for slug, path in graphs.items():
            with sqlite3.connect(f"{Path(path).absolute().as_uri()}?mode=ro", uri=True) as graph:
                rows = graph.execute(
                    f"SELECT id, text FROM nodes WHERE {DIARY_WHERE} AND text IS NOT NULL ORDER BY id"
                )
                for node_id, text in rows:
                    row = self._con.execute("INSERT INTO passages VALUES (?, ?)", (slug, node_id))
                    self._con.execute(
                        "INSERT INTO words(rowid, text) VALUES (?, ?)", (row.lastrowid, text)
                    )

    def __len__(self) -> int:
        return self._con.execute("SELECT count(*) FROM passages").fetchone()[0]

    def search(self, query: str, limit: int, slugs: Collection[str]) -> list[tuple[str, str]]:
        """Passages holding the query as a phrase, or else any of its words.

        :param query: The words to search for.
        :param limit: Most passages to return.
        :param slugs: Diaries to search.
        :returns: ``(slug, node id)`` pairs, best-first by BM25.
        """
        marks = ", ".join("?" for _ in slugs)
        for expression in (fts_phrase_expression(query), fts_match_expression(query)):
            if not expression:
                continue
            found = self._con.execute(
                "SELECT p.slug, p.id FROM words JOIN passages p ON p.rowid = words.rowid "
                f"WHERE words MATCH ? AND p.slug IN ({marks}) ORDER BY bm25(words) LIMIT ?",
                (expression, *slugs, limit),
            ).fetchall()
            if found:
                return found
        return []


def hybrid_rows(
    query: str,
    vector,
    tables: Mapping,
    words: DiaryWords,
    k: int,
    semantic_floor: float = 0.0,
) -> tuple[list[tuple[str, dict]], set[str]]:
    """Search the diaries by cosine and by BM25, and fuse the two by rank.

    :param query: The words to search for.
    :param vector: The query's embedding.
    :param tables: Vector tables by diary slug.
    :param words: The word index.
    :param k: Rows to return.
    :param semantic_floor: Return nothing if the best cosine is below this.
    :returns: ``(slug, vector row)`` pairs, best-first, and the node ids among
        them that BM25 found outside the top ``k`` by cosine.
    """
    # Node ids repeat across diaries, so a passage is known by its slug too.
    rows: dict[tuple[str, str], dict] = {}
    for slug, table in tables.items():
        for row in table.search(vector, k * 3, where=DIARY_WHERE):
            rows[slug, row["id"]] = row
    dense = sorted(rows, key=lambda key: rows[key]["_distance"])[: k * 3]
    if semantic_floor > 0.0:
        best = round(1.0 - float(rows[dense[0]]["_distance"]), 4) if dense else 0.0
        if best < semantic_floor:
            return [], set()

    lexical = words.search(query, k * 3, tables)
    for slug, table in tables.items():
        # A passage only BM25 found still gets its real cosine score.
        missing = [i for s, i in lexical if s == slug and (s, i) not in rows]
        if missing:
            ids = ", ".join("'" + i.replace("'", "''") + "'" for i in missing)
            for row in table.search(vector, len(missing), where=f"id IN ({ids})"):
                rows[slug, row["id"]] = row
    lexical = [key for key in lexical if key in rows]

    ordered = rrf_fuse(dense, lexical, k) if lexical else dense[:k]
    rescued = (set(lexical) - set(dense[:k])) & set(ordered)
    return [(key[0], rows[key]) for key in ordered], {node_id for _, node_id in rescued}
