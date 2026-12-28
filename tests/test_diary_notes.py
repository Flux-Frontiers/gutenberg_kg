"""The editor's notes are cut before a diary is split, and put back for the reader."""

from __future__ import annotations

import json
import sqlite3
from datetime import datetime
from pathlib import Path
from types import SimpleNamespace

import pytest

from gutenberg_kg.diary.audit import searched_entries
from gutenberg_kg.diary.chunk import PSV_FILE_NAME, ChunkDiariesOptions, chunk_diary
from gutenberg_kg.diary.notes import (
    NOTES_FILE_NAME,
    day_notes,
    notes_searched,
    place_notes,
    read_notes,
    with_notes,
    write_notes,
)
from gutenberg_kg.diary.parser import Note, ParsedEntry, PepysParser, cut_notes
from gutenberg_kg.export_swift import _PASSAGE_SCHEMA, _fresh_db, insert_notes, mark_editor_notes
from gutenberg_kg.serve.diary_browse import diary_chapter

BARON = "[Pepys was himself one of the Barons of the Cinque Ports at the Coronation.]"


class TestCutNotes:
    def test_a_long_bracket_is_a_note_and_takes_its_dashes(self):
        content, notes = cut_notes(f"carried by Barons --{BARON} and little bells")
        assert content == "carried by Barons and little bells"
        assert notes == (Note(offset=17, cut=f" --{BARON}"),)
        assert notes[0].text == BARON

    def test_a_supplied_word_stays(self):
        text = "and [he] went to [Brentford] to dine"
        assert cut_notes(text) == (text, ())

    def test_a_named_kind_is_a_note_however_short(self):
        content, notes = cut_notes("To London. [Sidenote: LONDON] I dined.")
        assert content == "To London. I dined."
        assert [n.text for n in notes] == ["[Sidenote: LONDON]"]

    def test_brackets_inside_a_note_go_with_it(self):
        content, notes = cut_notes(
            "Up. [A note with [sic] inside it, long enough to count.] To bed."
        )
        assert content == "Up. To bed."
        assert len(notes) == 1

    def test_a_note_that_opens_the_entry_takes_the_space_after(self):
        content, notes = cut_notes(f"{BARON} Up betimes.")
        assert content == "Up betimes."
        assert notes[0].offset == 0

    @pytest.mark.parametrize("text", ["a [note that never closes", "closed by nothing] here"])
    def test_unpaired_brackets_fail(self, text: str):
        with pytest.raises(ValueError, match="bracket"):
            cut_notes(text)

    def test_the_original_comes_back_to_the_character(self):
        text = f"Up, --{BARON} and to [the] office. [Footnote: short] So home.{BARON}"
        content, notes = cut_notes(text)
        entry = ParsedEntry(
            timestamp=datetime(1661, 4, 23), content=content, source_line=1, notes=notes
        )
        assert entry.original == text


def _pepys(tmp_path: Path, body: str) -> list[ParsedEntry]:
    path = tmp_path / "pepys.md"
    path.write_text(body, encoding="utf-8")
    return list(PepysParser().parse(path))


class TestParser:
    def test_the_transcribers_list_is_not_the_diary(self, tmp_path: Path):
        entries = _pepys(
            tmp_path,
            "DECEMBER 1660\n\n31st. At the office all day.\n\n"
            "ETEXT EDITOR'S BOOKMARKS:\n\nGreat thaw it is not for a man to walk the streets\n\n"
            "JANUARY 1660-1661\n\n1st. Called up this morning.\n",
        )
        assert [e.content for e in entries] == ["At the office all day.", "Called up this morning."]

    def test_a_date_that_cannot_be_opens_no_entry(self, tmp_path: Path):
        entries = _pepys(
            tmp_path,
            "FEBRUARY 1661-62\n\n20th. All the morning at the office.\n\n"
            "31st, Sir Richard Stayner came with his ship.\n\n21st. To Westminster.\n",
        )
        assert [e.timestamp.day for e in entries] == [20, 21]
        assert "Sir Richard Stayner" in entries[0].content

    def test_an_entry_keeps_its_notes_apart(self, tmp_path: Path):
        (entry,) = _pepys(
            tmp_path, f"APRIL 1661\n\n23rd. About 4 I rose\n--{BARON}\nand got to the Abbey.\n"
        )
        assert entry.content == "About 4 I rose and got to the Abbey."
        assert [n.text for n in entry.notes] == [BARON]


def _entry(day: int, text: str) -> ParsedEntry:
    content, notes = cut_notes(text)
    return ParsedEntry(
        timestamp=datetime(1661, 4, day), content=content, source_line=1, notes=notes
    )


class TestNotesFile:
    def test_a_note_is_kept_with_the_text_before_it(self, tmp_path: Path):
        entries = [_entry(23, f"About 4 I rose {BARON} and got to the Abbey.")]
        assert day_notes(entries) == {
            "1661-04-23T00:00": [{"before": "About4Irose", "text": BARON}]
        }
        assert write_notes(entries, tmp_path / "notes.json") == 1
        assert read_notes(tmp_path) == day_notes(entries)

    def test_a_second_entry_on_a_day_reads_on_from_the_first(self):
        notes = day_notes([_entry(8, "First entry."), _entry(8, f"Second {BARON} entry.")])
        assert notes["1661-04-08T00:00"][0]["before"] == "Firstentry.Second"

    def test_an_index_without_the_file_has_no_notes(self, tmp_path: Path):
        assert read_notes(tmp_path) == {}


class TestPlaceNotes:
    PASSAGES = [
        "About 4 I rose and got",
        "to the Abbey, where I followed",
        "Sir J. Denham the surveyor.",
    ]

    def test_a_note_follows_the_passage_that_ends_its_context(self):
        notes = [{"before": "AboutIroseandgottotheAbbey,", "text": "n"}]
        notes[0]["before"] = "About4IroseandgottotheAbbey,"
        assert place_notes(self.PASSAGES, notes) == ([1], 0)

    def test_notes_keep_their_order_and_may_share_a_passage(self):
        notes = [
            {"before": "About4Irose", "text": "a"},
            {"before": "About4Irose", "text": "b"},
            {"before": "thesurveyor.", "text": "c"},
        ]
        assert place_notes(self.PASSAGES, notes) == ([0, 0, 2], 0)

    def test_a_note_that_opens_the_day_follows_the_first_passage(self):
        assert place_notes(self.PASSAGES, [{"before": "", "text": "a"}]) == ([0], 0)

    def test_a_context_not_found_stays_with_the_note_before(self):
        notes = [{"before": "theAbbey,", "text": "a"}, {"before": "nowhereinthisday", "text": "b"}]
        assert place_notes(self.PASSAGES, notes) == ([1, 1], 1)


def _pack(tmp_path: Path, passages: list[str]) -> sqlite3.Connection:
    con = _fresh_db(tmp_path / "diaries.pack", _PASSAGE_SCHEMA)
    start = 0
    for number, text in enumerate(passages):
        con.execute(
            "INSERT INTO passages (id, kg_name, kg_kind, kind, title, file_path, char_start, "
            " timestamp, content) VALUES (?, 'pepys', 'diary', 'chunk', 'The Diary', "
            " '.diary/entry_0001_chunk_0.md', ?, '1661-04-23T00:00', ?)",
            (f"pepys:chunk:{number}", start, text),
        )
        start += len(text) + 1
    con.commit()
    return con


class TestInsertNotes:
    def test_a_note_is_read_after_its_passage_and_not_searched(self, tmp_path: Path):
        con = _pack(tmp_path, TestPlaceNotes.PASSAGES)
        notes = {"1661-04-23T00:00": [{"before": "About4Irose", "text": BARON}]}
        assert insert_notes(con, "pepys", notes) == (1, 0)
        rows = con.execute(
            "SELECT content, editor_note, title FROM passages "
            "ORDER BY length(file_path), file_path, char_start"
        ).fetchall()
        assert [r[0] for r in rows] == [
            TestPlaceNotes.PASSAGES[0],
            BARON,
            *TestPlaceNotes.PASSAGES[1:],
        ]
        assert [r[1] for r in rows] == [0, 1, 0, 0]
        assert rows[1][2] == "The Diary"
        # The check for notes left in the text does not count the ones put back.
        assert mark_editor_notes(con, "pepys") == 0

    def test_a_day_with_no_passages_is_skipped(self, tmp_path: Path):
        con = _pack(tmp_path, [])
        assert insert_notes(
            con, "pepys", {"1661-04-23T00:00": [{"before": "", "text": BARON}]}
        ) == (0, 0)


def test_the_worker_reads_a_note_after_its_passage(tmp_path: Path):
    store = tmp_path / ".diarykg"
    store.mkdir()
    con = sqlite3.connect(store / "graph.sqlite")
    con.execute(
        "CREATE TABLE nodes (kind TEXT, timestamp TEXT, file_path TEXT, char_start INT, text TEXT)"
    )
    for number, text in enumerate(TestPlaceNotes.PASSAGES):
        con.execute(
            "INSERT INTO nodes VALUES ('chunk', '1661-04-23T00:00', 'entry_0001_chunk_0.md', ?, ?)",
            (number, text),
        )
    con.commit()
    con.close()
    notes = {"1661-04-23T00:00": [{"before": "About4Irose", "text": BARON}]}
    (store / "notes.json").write_text(json.dumps({"version": 1, "days": notes}), encoding="utf-8")
    chapter = diary_chapter(store / "graph.sqlite", "1661-04-23T00:00")
    assert chapter["text"].split("\n\n") == [
        TestPlaceNotes.PASSAGES[0],
        BARON,
        *TestPlaceNotes.PASSAGES[1:],
    ]


class TestSearchNotes:
    """``--search-notes`` leaves the notes in the text; the default takes them out."""

    def test_with_notes_puts_them_back_in_the_text(self):
        text = f"Up, --{BARON} and to the office."
        (entry,) = with_notes([_entry(23, text)])
        assert (entry.content, entry.notes) == (text, ())

    @pytest.mark.parametrize("searched", [False, True])
    def test_the_split_text_and_the_marker(self, tmp_path: Path, searched: bool):
        (tmp_path / ".diary_format").write_text("pepys\n", encoding="utf-8")
        (tmp_path / "pepys.md").write_text(
            f"APRIL 1661\n\n23rd. About 4 I rose {BARON} and got to the Abbey.\n", encoding="utf-8"
        )
        chunk_diary(tmp_path, ChunkDiariesOptions(force=True, search_notes=searched))
        assert (BARON in (tmp_path / PSV_FILE_NAME).read_text(encoding="utf-8")) is searched
        notes = tmp_path / NOTES_FILE_NAME
        assert notes_searched(notes) is searched
        assert bool(json.loads(notes.read_text(encoding="utf-8"))["days"]) is not searched

    def test_an_index_without_the_file_is_not_marked_searched(self, tmp_path: Path):
        assert notes_searched(tmp_path / "notes.json") is False

    def test_the_audit_compares_with_the_text_that_was_split(self, tmp_path: Path):
        spec = SimpleNamespace(directory=tmp_path)
        entries = [_entry(23, f"About 4 I rose {BARON} and got to the Abbey.")]
        assert searched_entries(spec, entries) == entries
        write_notes([], tmp_path / NOTES_FILE_NAME, searched=True)
        assert BARON in searched_entries(spec, entries)[0].content
