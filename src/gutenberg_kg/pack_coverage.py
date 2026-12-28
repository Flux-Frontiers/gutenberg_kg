"""Check that the exported packs hold all the text they were built from.

Every stage between the source and the app can drop text: the diary parser,
diary-kg's chunker, DocKG's chunker, the export. Each stage's own tests passed
while text went missing in the next, so this check reads the shipped files.

- **Diaries** (``diaries.pack``): each parsed entry's text must be covered by
  the passages dated that day, whitespace ignored.
- **Books** (``gutenberg.pack``): each book's text must be covered by the
  source slices its passages point at (``char_start`` plus the content).
  Heading lines are left out: DocKG keeps them as section titles. A verse
  document (the KJV Bible) is checked verse by verse instead, since its
  chunks hold the verses without their numbers.

A gap is a run of missing text. Gaps under :data:`MAX_GAP_CHARS` non-space
characters are allowed: diary-kg drops fragments that short ("To bed."), and
DocKG's chunk spans can stop short of a lone closing quote mark. A gap with no
letter or digit in it (rules, emphasis markers) is allowed too.
"""

from __future__ import annotations

import re
import sqlite3
from collections import defaultdict
from dataclasses import dataclass, field
from pathlib import Path

from doc_kg.chunker import _HEADING, VerseChunker

from gutenberg_kg.diary.audit import DIARIES, audit_diary, searched_entries

#: The largest gap, in non-space characters, that is not reported.
MAX_GAP_CHARS = 10

_SPACE_RE = re.compile(r"\s+")
_VERSE_RE = re.compile(r"(?m)^\d+:\d+\s+(.*?)(?=\n\s*\n|\n\d+:\d+\s|\Z)", re.S)
_WORD_RE = re.compile(r"\w")
# A heading line this long with lowercase words in it is a paragraph glued
# onto a heading ("### MEDITATION ON A PUDDING Let us seriously reflect..."),
# which DocKG reads as a title; it gets no exemption.
_GLUED_HEADING_CHARS = 200
_LOWERCASE_WORD_RE = re.compile(r"[a-z]{3,}")


@dataclass
class Gap:
    """One run of source text that no passage holds."""

    source: str
    where: str
    chars: int
    text: str


@dataclass
class CoverageReport:
    """What the check measured, per pack."""

    wanted: dict[str, int] = field(default_factory=dict)
    missing: dict[str, int] = field(default_factory=dict)
    gaps: list[Gap] = field(default_factory=list)

    @property
    def ok(self) -> bool:
        return not self.gaps

    def summary(self) -> dict:
        """The numbers for the export manifest."""
        return {
            pack: {
                "chars": self.wanted[pack],
                "missing": self.missing[pack],
                "kept": round(1 - self.missing[pack] / max(self.wanted[pack], 1), 6),
            }
            for pack in self.wanted
        } | {"gaps": len(self.gaps)}


def _squeeze(text: str) -> str:
    return _SPACE_RE.sub("", text)


def _gaps(covered: bytearray, text: str, source: str, where: str) -> tuple[int, list[Gap]]:
    """Count uncovered non-space characters and report the gaps too big to allow."""
    missing, found = 0, []
    for m in re.finditer(rb"\x00+", bytes(covered)):
        piece = text[m.start() : m.end()]
        n = len(_squeeze(piece))
        missing += n
        if n >= MAX_GAP_CHARS and _WORD_RE.search(piece):
            found.append(Gap(source, where, n, " ".join(piece.split())[:120]))
    return missing, found


def _first_uncovered(text: str, passage: str, covered: bytearray) -> int:
    """Find *passage* in *text*, preferring an occurrence not yet covered.

    A short passage ("PENNINGTON.", a speaker's name) can occur several times
    in one entry; matching only the first would leave a later one uncovered.

    :param text: The entry text.
    :param passage: The passage to place.
    :param covered: Which characters of *text* earlier passages cover.
    :returns: Start of the occurrence, or -1 if *passage* is not in *text*.
    """
    first = at = text.find(passage)
    while at >= 0:
        if not all(covered[at : at + len(passage)]):
            return at
        at = text.find(passage, at + 1)
    return first


def check_diaries(pack: Path, report: CoverageReport) -> None:
    """Check every audited diary's entries against ``diaries.pack``.

    :param pack: Path to ``diaries.pack``.
    :param report: Report to add to.
    """
    db = sqlite3.connect(pack)
    by_day: dict[tuple[str, str], list[str]] = defaultdict(list)
    for title, ts, content in db.execute("select title, timestamp, content from passages"):
        by_day[(title, (ts or "")[:10])].append(_squeeze(content))
    db.close()
    exported = {title for title, _ in by_day}
    wanted = missing = 0
    for spec in DIARIES:
        # A filtered export may leave a diary out on purpose.
        if spec.folder not in exported or not spec.directory.is_dir():
            continue
        for entry in searched_entries(spec, audit_diary(spec).entries):
            day = entry.timestamp.date().isoformat()
            text = _squeeze(entry.content.replace("|", "\u2014"))
            covered = bytearray(len(text))
            for passage in by_day.get((spec.folder, day), []):
                at = _first_uncovered(text, passage, covered)
                if at >= 0:
                    covered[at : at + len(passage)] = b"\1" * len(passage)
            n, gaps = _gaps(covered, text, spec.folder, day)
            wanted += len(text)
            missing += n
            report.gaps += gaps
    report.wanted["diaries"] = wanted
    report.missing["diaries"] = missing


def check_books(pack: Path, corpus_root: Path, report: CoverageReport) -> None:
    """Check every book in ``gutenberg.pack`` against its source Markdown.

    :param pack: Path to ``gutenberg.pack``.
    :param corpus_root: The corpus folder that ``file_path`` is relative to.
    :param report: Report to add to.
    """
    db = sqlite3.connect(pack)
    passages: dict[str, list[tuple[int, str]]] = defaultdict(list)
    for fp, start, content in db.execute("select file_path, char_start, content from passages"):
        passages[fp].append((start or 0, content))
    db.close()
    wanted = missing = 0
    for fp, rows in sorted(passages.items()):
        source = (corpus_root / fp).read_text(encoding="utf-8")
        book = fp.split("/")[1] if "/" in fp else fp
        # DocKG's own test, so the two cannot disagree about a book.
        if VerseChunker.is_verse_document(source):
            held = " ".join(" ".join(c.split()) for _, c in rows)
            for verse in _VERSE_RE.findall(source):
                verse = " ".join(verse.split())
                wanted += len(_squeeze(verse))
                if verse not in held:
                    missing += len(_squeeze(verse))
                    report.gaps.append(Gap(book, "verse", len(_squeeze(verse)), verse[:120]))
            continue
        covered = bytearray(len(source))
        for start, content in rows:
            if source[start : start + len(content)] == content:
                covered[start : start + len(content)] = b"\1" * len(content)
        # Heading lines are section titles, not text a chunk must hold. DocKG's
        # own pattern, so a "#" line followed by text counts as it does there.
        for m in _HEADING.finditer(source):
            line = m.group(0)
            if len(line) > _GLUED_HEADING_CHARS and _LOWERCASE_WORD_RE.search(line):
                continue
            covered[m.start() : m.end()] = b"\1" * (m.end() - m.start())
        n, gaps = _gaps(covered, source, book, fp)
        wanted += len(_squeeze(source))
        missing += n
        report.gaps += gaps
    report.wanted["books"] = wanted
    report.missing["books"] = missing


def check_packs(out: Path, corpus_root: Path, *, diaries: bool = True) -> CoverageReport:
    """Check the exported packs in *out*.

    :param out: The export folder holding ``gutenberg.pack`` and ``diaries.pack``.
    :param corpus_root: The corpus folder the books were built from.
    :param diaries: Check ``diaries.pack`` too, when the export has one.
    :return: The report; ``ok`` is false when any gap is too big.
    """
    report = CoverageReport()
    check_books(out / "gutenberg.pack", corpus_root, report)
    if diaries and (out / "diaries.pack").exists():
        check_diaries(out / "diaries.pack", report)
    return report
