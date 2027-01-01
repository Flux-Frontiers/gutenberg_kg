"""Rebuild a chapter's text from its chunks.

Chunks carry none of the whitespace around them, and some overlap. The Swift
packs and the DocKG bundle both record what the source has between one chunk
and the next, and this joins them with it. Kept out of ``handler.py``, which
starts the worker when it is imported.
"""

from __future__ import annotations

import re
import sqlite3
from collections.abc import Mapping, Sequence

#: A verse's own number, which doc_kg's verse chunker leaves out of the text.
_VERSE_NUMBER = re.compile(r"^\d+:\d+\s+", re.MULTILINE)


def without_verse_numbers(text: str) -> str:
    """Verse text as search sees it: the number that opens each verse removed.

    :param text: A verse chunk's text.
    :returns: The same words, without the numbers.
    """
    return _VERSE_NUMBER.sub("", text)


def join_chunks(chunks: Sequence[Mapping]) -> str:
    """A chapter's text from its chunks, in reading order.

    A chunk recording ``gap_after`` is followed by exactly that whitespace, so
    a seam in the middle of a line stays one line. Chunks that overlap lose
    the repeated text, but only when the overlapping characters agree; any
    other seam is a blank line, as before ``gap_after`` existed.

    :param chunks: Rows with ``char_start``, ``content`` and ``gap_after``
        (``None`` in a pack or bundle that predates it).
    :returns: The joined text.
    """
    text = ""
    previous = None
    for chunk in chunks:
        content = chunk["content"]
        if previous is None:
            text = content
        else:
            gap = previous["gap_after"]
            overlap = previous["char_start"] + len(previous["content"]) - chunk["char_start"]
            if gap is not None:
                text += gap + content
            elif overlap >= len(content) and previous["content"].endswith(content):
                continue  # wholly inside the previous chunk; keep it as the one to trim against
            elif 0 < overlap < len(content) and previous["content"].endswith(content[:overlap]):
                text += content[overlap:]
            else:
                text += "\n\n" + content
        previous = chunk
    return text


def chapter_text(con: sqlite3.Connection, chunks: Sequence[Mapping]) -> str:
    """One chapter's text from its DocKG chunk nodes.

    :param con: The open DocKG graph. ``chunk_gaps`` holds what the source has
        between chunks (``build_corpus.write_chunk_gaps``); a bundle that
        predates the table still loses repeated text, and keeps the blank lines.
    :param chunks: Chunk nodes in reading order, with ``id``, ``char_start``
        and ``text``.
    :returns: The joined text.
    """
    gaps: dict[str, str] = {}
    if chunks and con.execute("SELECT 1 FROM sqlite_master WHERE name = 'chunk_gaps'").fetchone():
        gaps = dict(
            con.execute(
                "SELECT id, gap_after FROM chunk_gaps JOIN nodes USING (id) WHERE file_path = ?",
                (chunks[0]["file_path"],),
            ).fetchall()
        )
    return join_chunks(
        [
            {
                "char_start": c["char_start"],
                "content": c["text"],
                "gap_after": gaps.get(c["id"]),
            }
            for c in chunks
        ]
    )
