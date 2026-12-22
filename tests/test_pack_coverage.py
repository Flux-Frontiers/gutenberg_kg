"""The export check that the packs hold all of their source text."""

from __future__ import annotations

import sqlite3
from datetime import datetime
from pathlib import Path
from types import SimpleNamespace

from gutenberg_kg import pack_coverage
from gutenberg_kg.diary.parser import ParsedEntry
from gutenberg_kg.pack_coverage import CoverageReport, check_books, check_diaries

BOOK = """# A Play

## CHORUS

Hail, herald of the Greeks, new-come from war, and welcome home at last.

## HERALD

All hail! not death itself can fright me now, so glad am I to be home.
"""


def _pack(path: Path, rows: list[tuple[str, str, int, str, str]]) -> Path:
    db = sqlite3.connect(path)
    db.execute(
        "create table passages (file_path text, title text, char_start integer,"
        " timestamp text, content text)"
    )
    db.executemany("insert into passages values (?, ?, ?, ?, ?)", rows)
    db.commit()
    db.close()
    return path


def _book(tmp_path: Path, passages: list[str]) -> CoverageReport:
    fp = "drama/A Play/a_play.md"
    (tmp_path / "corpus/drama/A Play").mkdir(parents=True)
    (tmp_path / "corpus" / fp).write_text(BOOK, encoding="utf-8")
    rows = [(fp, "A Play", BOOK.index(p), "", p) for p in passages]
    report = CoverageReport()
    check_books(_pack(tmp_path / "gutenberg.pack", rows), tmp_path / "corpus", report)
    return report


SPEECH_1 = "Hail, herald of the Greeks, new-come from war, and welcome home at last."
SPEECH_2 = "All hail! not death itself can fright me now, so glad am I to be home."


def test_a_book_whose_passages_hold_its_text_passes(tmp_path):
    report = _book(tmp_path, [SPEECH_1, SPEECH_2])
    assert report.ok
    assert report.missing["books"] == 0


def test_a_dropped_speech_is_a_gap(tmp_path):
    report = _book(tmp_path, [SPEECH_1])
    assert [g.text for g in report.gaps] == [SPEECH_2]


def test_a_short_gap_is_allowed(tmp_path):
    report = _book(tmp_path, [SPEECH_1, SPEECH_2[:-5]])
    assert report.ok
    assert report.missing["books"] == len("home.")


def test_a_verse_book_is_checked_verse_by_verse(tmp_path):
    fp = "sacred/Bible/bible.md"
    text = "## Genesis\n\n1:1 In the beginning God created the heaven.\n\n1:2 And the earth.\n"
    (tmp_path / "corpus/sacred/Bible").mkdir(parents=True)
    (tmp_path / "corpus" / fp).write_text(text, encoding="utf-8")
    rows = [(fp, "Bible", 0, "", "In the beginning God created the heaven.")]
    report = CoverageReport()
    check_books(_pack(tmp_path / "gutenberg.pack", rows), tmp_path / "corpus", report)
    assert [g.text for g in report.gaps] == ["And the earth."]


def test_a_diary_entry_must_be_covered_by_its_days_passages(tmp_path, monkeypatch):
    entry = ParsedEntry(
        datetime(1661, 4, 23), "Up early. So to the Abbey for the coronation. So to bed.", 1
    )
    spec = SimpleNamespace(folder="Pepys", directory=tmp_path)
    monkeypatch.setattr(pack_coverage, "DIARIES", (spec,))
    monkeypatch.setattr(pack_coverage, "audit_diary", lambda s: SimpleNamespace(entries=[entry]))
    rows = [("e.md", "Pepys", 0, "1661-04-23T00:00", "Up early.")]
    report = CoverageReport()
    check_diaries(_pack(tmp_path / "diaries.pack", rows), report)
    assert [g.where for g in report.gaps] == ["1661-04-23"]
    rows.append(("e.md", "Pepys", 0, "1661-04-23T00:00", "So to the Abbey for the coronation."))
    report = CoverageReport()
    check_diaries(_pack(tmp_path / "diaries2.pack", rows), report)
    assert report.ok  # "So to bed." is 8 characters, a fragment diary-kg drops


def test_a_paragraph_glued_onto_a_heading_is_not_exempt(tmp_path):
    fp = "essays/Pudding/pudding.md"
    glued = (
        "### MEDITATION ON A PUDDING "
        + "Let us seriously reflect of what a pudding is composed. " * 4
    )
    text = "Johnson wrote it down for my readers, so here it is in full.\n\n" + glued + "\n"
    (tmp_path / "corpus/essays/Pudding").mkdir(parents=True)
    (tmp_path / "corpus" / fp).write_text(text, encoding="utf-8")
    rows = [(fp, "Pudding", 0, "", "Johnson wrote it down for my readers, so here it is in full.")]
    report = CoverageReport()
    check_books(_pack(tmp_path / "gutenberg.pack", rows), tmp_path / "corpus", report)
    assert len(report.gaps) == 1 and report.gaps[0].text.startswith("### MEDITATION")


def test_a_repeated_short_passage_covers_its_own_occurrence(tmp_path, monkeypatch):
    text = "He argued. PENNINGTON. 'Fear.' JOHNSON. 'Infamy.' PENNINGTON. 'Both, sir.'"
    entry = ParsedEntry(datetime(1773, 10, 20), text, 1)
    spec = SimpleNamespace(folder="Boswell", directory=tmp_path)
    monkeypatch.setattr(pack_coverage, "DIARIES", (spec,))
    monkeypatch.setattr(pack_coverage, "audit_diary", lambda s: SimpleNamespace(entries=[entry]))
    ts = "1773-10-20T00:00"
    passages = [
        "He argued. PENNINGTON.",
        "'Fear.' JOHNSON. 'Infamy.'",
        "PENNINGTON.",
        "'Both, sir.'",
    ]
    rows = [("e.md", "Boswell", 0, ts, p) for p in passages]
    report = CoverageReport()
    check_diaries(_pack(tmp_path / "diaries.pack", rows), report)
    assert report.ok and report.missing["diaries"] == 0
