"""notes.py — The editor's notes cut from a diary, kept beside its index.

:func:`gutenberg_kg.diary.parser.cut_notes` takes the notes out of each entry
before it is split and embedded, so search reads the diarist alone. They are
written here to ``notes.json``, which travels inside ``.diarykg/``, and the
readers (the pack export, the worker's diary browse) put each one back as a
paragraph of its own after the passage it was cut from.

A day is split twice on its way to passages, and the splitters drop pieces
under ten characters, so a note's place is not kept as an offset. It is kept
as the text that came just before it, which is found again in the passages.
"""

from __future__ import annotations

import json
import re
from bisect import bisect_right
from collections.abc import Iterable, Sequence
from dataclasses import replace
from pathlib import Path

from gutenberg_kg.diary.parser import ParsedEntry

#: The file in a diary's folder, written when the diary is split.
NOTES_FILE_NAME = ".diary_notes.json"
#: The same file inside ``.diarykg/``, where the bundle and the worker find it.
STORE_NOTES_NAME = "notes.json"

#: Characters of the diarist's text kept to find a note's place again.
CONTEXT_CHARS = 80

_SPACE_RE = re.compile(r"\s+")


def _squeeze(text: str) -> str:
    return _SPACE_RE.sub("", text.replace("|", "\u2014"))


def day_key(entry: ParsedEntry) -> str:
    """The entry's day as the index and the packs write it, ``1661-04-23T00:00``."""
    return entry.timestamp.strftime("%Y-%m-%dT%H:%M")


def day_notes(entries: Iterable[ParsedEntry]) -> dict[str, list[dict[str, str]]]:
    """Every note of every day, in reading order.

    Two entries can carry one date, and readers join a day's passages, so a
    note's context is taken from the day's text and not its entry's.

    :param entries: Parsed entries in file order.
    :return: ``{day: [{"before": ..., "text": ...}, ...]}`` for days with notes.
        ``before`` is the text just before the note, without whitespace.
    """
    days: dict[str, list[dict[str, str]]] = {}
    read: dict[str, str] = {}
    for entry in entries:
        key = day_key(entry)
        so_far = read.get(key, "")
        for note in entry.notes:
            before = so_far + _squeeze(entry.content[: note.offset])
            days.setdefault(key, []).append({"before": before[-CONTEXT_CHARS:], "text": note.text})
        read[key] = so_far + _squeeze(entry.content)
    return days


def write_notes(entries: Iterable[ParsedEntry], path: Path, *, searched: bool = False) -> int:
    """Write a diary's notes file.

    :param entries: Parsed entries in file order.
    :param path: Destination, :data:`NOTES_FILE_NAME` in the diary's folder.
    :param searched: The notes were left in the entries' text, to be searched.
    :return: How many notes were written.
    """
    days = day_notes(entries)
    path.write_text(
        json.dumps({"version": 1, "searched": searched, "days": days}, ensure_ascii=False, indent=0)
        + "\n",
        encoding="utf-8",
    )
    return sum(len(notes) for notes in days.values())


def read_notes(store_dir: Path) -> dict[str, list[dict[str, str]]]:
    """A diary's notes by day, or ``{}`` for an index built before notes were cut.

    :param store_dir: The diary's ``.diarykg`` directory.
    """
    path = store_dir / STORE_NOTES_NAME
    if not path.is_file():
        return {}
    return json.loads(path.read_text(encoding="utf-8"))["days"]


def with_notes(entries: Iterable[ParsedEntry]) -> list[ParsedEntry]:
    """The entries with their notes back in the text, where search finds them.

    :param entries: Parsed entries in file order.
    """
    return [replace(entry, content=entry.original, notes=()) for entry in entries]


def notes_searched(path: Path) -> bool:
    """Whether the diary was split with its notes left in the searched text.

    :param path: A notes file: :data:`NOTES_FILE_NAME` in the diary's folder,
        or :data:`STORE_NOTES_NAME` in its ``.diarykg``.
    """
    return path.is_file() and bool(
        json.loads(path.read_text(encoding="utf-8")).get("searched", False)
    )


def place_notes(passages: Sequence[str], notes: Sequence[dict[str, str]]) -> tuple[list[int], int]:
    """Find the passage each of a day's notes follows.

    :param passages: The day's passages, in reading order.
    :param notes: The day's notes, from :func:`day_notes`.
    :return: For each note the index of the passage it goes after, and how
        many could not be found and were put after the note before them.
        A note that opens the day goes after the first passage.
    """
    squeezed = [_squeeze(text) for text in passages]
    joined = "".join(squeezed)
    ends: list[int] = []
    total = 0
    for text in squeezed:
        total += len(text)
        ends.append(total)

    places: list[int] = []
    unplaced = 0
    cursor = 0
    for note in notes:
        before = note["before"]
        place = places[-1] if places else 0
        if before:
            for width in (CONTEXT_CHARS, CONTEXT_CHARS // 2, CONTEXT_CHARS // 4):
                tail = before[-width:]
                at = joined.find(tail, cursor)
                if at >= 0:
                    cursor = at
                    place = min(bisect_right(ends, at + len(tail) - 1), len(passages) - 1)
                    break
            else:
                unplaced += 1
        places.append(max(place, 0))
    return places, unplaced
