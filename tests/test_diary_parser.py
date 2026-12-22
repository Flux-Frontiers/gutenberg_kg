"""Tests for the Gutenberg diary parsers (gutenberg_kg.diary.parser).

Covers the three date formats (pepys / evelyn / boswell), the parser registry,
and PSV serialisation.  Inputs are small synthetic snippets so the tests stay
fast and independent of the downloaded corpus.
"""

from __future__ import annotations

from datetime import datetime
from pathlib import Path

import pytest

from gutenberg_kg.diary import get_parser, parse, write_psv
from gutenberg_kg.diary.parser import BoswellParser, EvelynParser, PepysParser


def _write(tmp_path: Path, text: str) -> Path:
    md = tmp_path / "diary.md"
    md.write_text(text, encoding="utf-8")
    return md


# ---------------------------------------------------------------------------
# Pepys format
# ---------------------------------------------------------------------------


def test_pepys_section_header_and_continuation(tmp_path):
    """Dual-year header sets the later year; continuation entries inherit it.

    Pepys uses abbreviated months with an optional parenthetical
    (``Jan. 1st (Lord's day).``), then day-only continuations (``2nd.``).
    """
    md = _write(
        tmp_path,
        "Front matter that should be skipped before the first section.\n\n"
        "JANUARY 1659-1660\n\n"
        "Jan. 1st (Lord's day). This morning I rose and put on my suit with skirts.\n\n"
        "2nd. The second day continued with much business at the office today.\n",
    )
    entries = list(PepysParser().parse(md))
    assert len(entries) == 2
    assert entries[0].timestamp == datetime(1660, 1, 1)
    assert entries[1].timestamp == datetime(1660, 1, 2)
    assert entries[0].content.startswith("This morning I rose")


def test_pepys_requires_section_header():
    """Pepys parser ignores date lines before any section header."""
    assert PepysParser().requires_section_header is True


def test_footnotes_stay_in_their_entry_without_reference_markers(tmp_path):
    """Editorial [footnotes] stay in the entry they annotate; "[4]" markers go."""
    md = _write(
        tmp_path,
        "APRIL 1660\n\nApr. 1st. We sailed onward[4] [this is an editorial footnote] to the sea.\n",
    )
    entries = list(PepysParser().parse(md))
    assert "[this is an editorial footnote]" in entries[0].content
    assert "onward [this" in entries[0].content
    assert "[4]" not in entries[0].content


@pytest.mark.parametrize(
    "marker,day",
    [
        ("11th (Lord's day).", 11),
        ("26th (Office day).", 26),
        ("29th (Michaelmas day).", 29),
        ("8th (Sunday).", 8),
    ],
)
def test_pepys_continuation_with_parenthetical(tmp_path, marker, day):
    """A day-only continuation may carry a parenthetical before its period.

    Regression: ``_CONT_DATE_RE`` used to require the period immediately after
    the ordinal, so ``11th (Lord's day).`` never opened an entry and its text was
    appended to the preceding day.  That silently dropped ~500 Pepys entries --
    essentially every Sunday of the diary.
    """
    md = _write(
        tmp_path,
        "JANUARY 1659-1660\n\n"
        "Jan. 1st. The first day of the year passed quietly enough at home.\n\n"
        f"{marker} Up betimes and to church, where a very good sermon was had.\n",
    )
    entries = list(PepysParser().parse(md))
    assert len(entries) == 2
    assert entries[1].timestamp == datetime(1660, 1, day)
    assert entries[1].content.startswith("Up betimes")
    # the parenthetical itself must not leak into the entry body
    assert "day)" not in entries[1].content


def test_pepys_plain_continuation_still_matches(tmp_path):
    """The ordinary ``2nd.`` continuation keeps working alongside the above."""
    md = _write(
        tmp_path,
        "JANUARY 1659-1660\n\n"
        "Jan. 1st. The first day of the year passed quietly enough at home.\n\n"
        "2nd. The second day continued with much business at the office today.\n",
    )
    entries = list(PepysParser().parse(md))
    assert [e.timestamp for e in entries] == [datetime(1660, 1, 1), datetime(1660, 1, 2)]


def test_pepys_old_style_ordinals_open_entries(tmp_path):
    """Pepys writes ``2d.``, ``3d.``, ``22d.`` and ``23d.`` for 2nd and 3rd.

    Regression: only ``st|nd|rd|th`` opened a continuation, so the coronation
    days (22d and 23d April 1661) were filed under the 21st.
    """
    md = _write(
        tmp_path,
        "APRIL 1661\n\n"
        "21st (Lord's day). In the morning we were troubled to hear it rain.\n\n"
        "22d. KING'S GOING FROM YE TOWER TO WHITE HALL.\n\n"
        "Up early and made myself as fine as I could.\n\n"
        "23d. About 4 I rose and got to the Abbey.\n\n"
        "2d (Lord's day). To church in the morning.\n",
    )
    entries = list(PepysParser().parse(md))
    assert [e.timestamp.day for e in entries] == [21, 22, 23, 2]
    assert entries[1].content.startswith("KING'S GOING")
    assert "made myself as fine" in entries[1].content
    assert entries[2].content.startswith("About 4 I rose")
    assert entries[3].content.startswith("To church")


@pytest.mark.parametrize(
    "marker",
    ["27th: The last night", "31st Office day. The last night", "21 st. The last night"],
)
def test_pepys_loose_continuation_markers(tmp_path, marker):
    """A colon, no punctuation, or a stray space after the day still opens it."""
    md = _write(
        tmp_path,
        "JULY 1660\n\n"
        "1st. The first day of the month passed quietly at home.\n\n"
        f"{marker} Sir W. Batten came to his house.\n",
    )
    entries = list(PepysParser().parse(md))
    assert len(entries) == 2
    assert entries[1].timestamp.day == int(marker[:2])
    assert entries[1].content.endswith("came to his house.")


def test_pepys_play_dialogue_is_not_a_date(tmp_path):
    """Quoted play lines such as ``2nd Doorkeeper.`` do not open entries."""
    md = _write(
        tmp_path,
        "JULY 1660\n\n"
        "1st. To the playhouse, where a scene went thus:\n\n"
        "2nd Doorkeeper.  Will you pay me, sir?\n\n"
        "4th Man.  No; I don't intend to stay.\n",
    )
    entries = list(PepysParser().parse(md))
    assert len(entries) == 1
    assert "intend to stay" in entries[0].content


def test_pepys_misnumbered_day_is_corrected(tmp_path):
    """The text prints "4th." for 14 November 1661; only that entry moves."""
    md = _write(
        tmp_path,
        "NOVEMBER 1661\n\n"
        "4th. To the office, and so home to dinner and to bed.\n\n"
        "13th. By appointment, we all went this morning to wait upon the Duke.\n\n"
        "4th. At the office all the morning. At noon I went by appointment to the Sun.\n",
    )
    entries = list(PepysParser().parse(md))
    assert [e.timestamp.day for e in entries] == [4, 13, 14]


def test_pepys_pence_at_line_start_is_not_a_date(tmp_path):
    """A wrapped line starting with pence (``6d.``, ``2d.``) continues the entry."""
    md = _write(
        tmp_path,
        "APRIL 1661\n\n"
        "21st. Paid the gardener 2s.\n"
        "6d., and so to bed. My boy had\n"
        "2d. change for each.\n",
    )
    entries = list(PepysParser().parse(md))
    assert len(entries) == 1
    assert "change for each" in entries[0].content


@pytest.mark.parametrize(
    "header,expected_year",
    [
        ("JANUARY 1659-1660", 1660),
        ("FEBRUARY 1660-61", 1661),
        ("APRIL 1660", 1660),
    ],
)
def test_pepys_section_header_year(tmp_path, header, expected_year):
    """Dual-year headers resolve to the later year, two-digit form included.

    Regression: ``FEBRUARY 1660-61`` -- the single abbreviated header among 112
    four-digit ones -- did not match ``_SECTION_RE``, so all of February 1661 was
    stamped with January 1661 dates (45 entries in a 31-day month, 0 in February).
    """
    md = _write(tmp_path, f"{header}\n\n1st. A sufficiently long entry body for the parser.\n")
    entries = list(PepysParser().parse(md))
    assert len(entries) == 1
    assert entries[0].timestamp.year == expected_year


@pytest.mark.parametrize(
    "marker,month,day",
    [
        ("April 1st.", 4, 1),
        ("April 1st (Lord's day).", 4, 1),
        ("September 1st.", 9, 1),
        ("February 1st.", 2, 1),
        ("December 25th.", 12, 25),
        ("May 1st.", 5, 1),
        ("June 3rd.", 6, 3),
        ("April 1st, 1660.", 4, 1),
    ],
)
def test_pepys_full_month_name_opens_entry(tmp_path, marker, month, day):
    """A spelled-out month opens an entry -- ``_FULL_DATE_RE`` must actually match.

    Regression: that pattern is built by implicit concatenation where only the
    first fragment is an f-string, so its ``{{1,2}}`` / ``{{4}}`` quantifiers were
    never collapsed to ``{1,2}`` / ``{4}``.  The compiled regex read "a digit, then
    one or two literal '{', then '}'" and so matched nothing whatsoever.  Full
    month names survived only where _ABBR_DATE_RE incidentally covered them --
    May, June and July, whose names start with a listed abbreviation followed by
    whitespace -- while April, September, February and the rest silently opened
    no entry, dropping the first-of-month entry for most months of the diary.
    """
    md = _write(
        tmp_path,
        f"APRIL 1660\n\n{marker} A sufficiently long entry body follows the date marker here.\n",
    )
    entries = list(PepysParser().parse(md))
    assert len(entries) == 1
    assert (entries[0].timestamp.month, entries[0].timestamp.day) == (month, day)
    assert entries[0].content.startswith("A sufficiently long entry")


def test_pepys_full_date_re_has_no_doubled_braces():
    """Guard the f-string escaping directly -- a doubled brace compiles but is dead."""
    from gutenberg_kg.diary.parser import _FULL_DATE_RE

    assert "{{" not in _FULL_DATE_RE.pattern


def test_pepys_two_digit_year_not_read_as_literal(tmp_path):
    """``1660-61`` must expand to 1661, not to the year 61."""
    assert PepysParser()._match_section("FEBRUARY 1660-61") == (2, 1661)


# ---------------------------------------------------------------------------
# Evelyn format
# ---------------------------------------------------------------------------


def test_evelyn_day_first_inline_year(tmp_path):
    """Evelyn entries carry their own inline year; no section headers."""
    md = _write(
        tmp_path,
        "21st October, 1632. My eldest sister was married to Edward Darcy, Esq.\n\n"
        "3d February, 1660. Another entry written with the older ordinal suffix.\n",
    )
    entries = list(EvelynParser().parse(md))
    assert len(entries) == 2
    assert entries[0].timestamp == datetime(1632, 10, 21)
    assert entries[1].timestamp == datetime(1660, 2, 3)


@pytest.mark.parametrize(
    "marker,day,month,year",
    [
        ("Sunday 7th July, 1650.", 7, 7, 1650),
        ("9th and 10th October, 1671.", 9, 10, 1671),
        ("8th to 30th November, 1691.", 8, 11, 1691),
        ("15th-23d November, 1696.", 15, 11, 1696),
        ("9th-16th June, 1700.", 9, 6, 1700),
        ("8th February, Ash Wednesday, 1665.", 8, 2, 1665),
    ],
)
def test_evelyn_marker_variants_open_entries(tmp_path, marker, day, month, year):
    """A weekday, a day range or a feast name in the marker still opens the entry.

    Regression: each of these was read as text of the entry before, under its date.
    """
    md = _write(
        tmp_path,
        "1st January, 1640. An earlier entry with enough text to be kept.\n\n"
        f"{marker} The entry itself begins here and runs on.\n",
    )
    entries = list(EvelynParser().parse(md))
    assert len(entries) == 2
    assert entries[1].timestamp == datetime(year, month, day)
    assert entries[1].content.startswith("The entry itself")


def test_evelyn_impossible_date_is_corrected_not_dropped(tmp_path):
    """The text's "29th February, 1671." is kept, filed under the 28th."""
    md = _write(
        tmp_path,
        "29th February, 1671. I went to thank the Treasurer, who was my great friend.\n",
    )
    entries = list(EvelynParser().parse(md))
    assert [e.timestamp for e in entries] == [datetime(1671, 2, 28)]


@pytest.mark.parametrize(
    "marker,expected_year",
    [
        ("29th December, 1659.", 1659),
        ("3d January, 1665-66.", 1666),
        ("17th January, 1696-7.", 1697),
        ("6th February, 1669-70.", 1670),
        ("23d January, 1677-78.", 1678),
    ],
)
def test_evelyn_dual_year_resolves_to_later_year(tmp_path, marker, expected_year):
    r"""Old Style dual years belong to the LATER year, at any width of second half.

    Regression: ``_DAY_FIRST_RE`` matched the second half with ``(?:-\d{2,4})?``
    and discarded it, so ``3d January, 1665-66.`` was stored as 1665 — the diary
    appeared to jump back a year every January. The two-digit form also missed
    ``1696-7`` entirely, leaking a literal ``-7.`` into the entry body.
    """
    md = _write(tmp_path, f"{marker} A sufficiently long entry body follows here.\n")
    entries = list(EvelynParser().parse(md))
    assert len(entries) == 1
    assert entries[0].timestamp.year == expected_year
    assert not entries[0].content.lstrip().startswith("-")


@pytest.mark.parametrize(
    "first,second,expected",
    [("1660", None, 1660), ("1659", "1660", 1660), ("1660", "61", 1661), ("1696", "7", 1697)],
)
def test_resolve_dual_year(first, second, expected):
    """The shared Old Style helper, used by both the Pepys and Evelyn parsers."""
    from gutenberg_kg.diary.parser import _resolve_dual_year

    assert _resolve_dual_year(first, second) == expected


# ---------------------------------------------------------------------------
# End-of-diary sentinel
# ---------------------------------------------------------------------------


@pytest.mark.parametrize(
    "sentinel", ["END OF THE DIARY.", "### THE END", "Transcriber's Note", "Transcriber's note:"]
)
def test_back_matter_is_not_appended_to_the_last_entry(tmp_path, sentinel):
    """Parsing stops at the back matter rather than accumulating it to EOF.

    Regression: with no sentinel, every book's final entry swallowed the editor's
    afterword and appendices — Pepys' 1669-05-31 ran to 13,330 words, 48x the
    median, and included the editor's closing essay as if Pepys had written it.
    """
    md = _write(
        tmp_path,
        "MAY 1669\n\n"
        "May 31st. Up very betimes, and so continued all the morning with W. Hewer.\n\n"
        f"{sentinel}\n\n"
        "In the present volume the Diary is completed, and we here take leave of a\n"
        "writer who has done so much to interest successive generations of readers.\n",
    )
    entries = list(PepysParser().parse(md))
    assert len(entries) == 1
    assert "W. Hewer" in entries[0].content
    assert "take leave" not in entries[0].content


def test_sentinel_does_not_fire_before_the_diary_starts(tmp_path):
    """Evelyn Volume 2 opens with a front-matter "Transcriber's note:" at line 21."""
    md = _write(
        tmp_path,
        "Transcriber's note:\n\n"
        "Footnotes have been moved below the paragraph to which they relate.\n\n"
        "21st October, 1632. My eldest sister was married to Edward Darcy, Esq.\n",
    )
    entries = list(EvelynParser().parse(md))
    assert len(entries) == 1
    assert entries[0].timestamp == datetime(1632, 10, 21)


def test_mid_diary_heading_does_not_end_the_diary(tmp_path):
    """Boswell sets "### ODA" and "### MEDITATION ON A PUDDING" mid-tour.

    The sentinel must key on explicit end markers, not on markdown headings —
    stopping at any heading would truncate Boswell to a third of its length.
    """
    md = _write(
        tmp_path,
        "Sunday, 15th August. Mr Scott came to breakfast with Dr Johnson today.\n\n"
        "### ODA\n\n"
        "Some Latin verses that Dr Johnson composed upon the island.\n\n"
        "Monday, 16th August. We set out early upon our tour of the Hebrides.\n",
    )
    entries = list(BoswellParser(anchor_year=1773).parse(md))
    assert len(entries) == 2
    assert entries[1].timestamp == datetime(1773, 8, 16)


def test_heading_inside_an_entry_keeps_its_words_not_its_markers(tmp_path):
    """Regression: "### MEDITATION ON A PUDDING" was joined onto the paragraph
    after it, and DocKG read the whole line as a heading, so the essay was
    never indexed.
    """
    md = _write(
        tmp_path,
        "Sunday, 24th October. Dr Johnson wrote this for my readers.\n\n"
        "### MEDITATION ON A PUDDING\n\n"
        "Let us seriously reflect of what a pudding is composed.\n",
    )
    (entry,) = BoswellParser(anchor_year=1773).parse(md)
    assert "#" not in entry.content
    assert "readers. MEDITATION ON A PUDDING Let us seriously" in entry.content


# ---------------------------------------------------------------------------
# Boswell format
# ---------------------------------------------------------------------------


def test_boswell_weekday_prefix_anchor_year(tmp_path):
    """Boswell weekday-prefixed dates use the construction-time anchor year."""
    md = _write(
        tmp_path,
        "Sunday, 15th August. Mr Scott came to breakfast with Dr Johnson today.\n\n"
        "Monday, 16th August. We set out early upon our tour of the Hebrides.\n",
    )
    entries = list(BoswellParser(anchor_year=1773).parse(md))
    assert len(entries) == 2
    assert entries[0].timestamp == datetime(1773, 8, 15)
    assert entries[1].timestamp == datetime(1773, 8, 16)


# ---------------------------------------------------------------------------
# Registry + module-level API
# ---------------------------------------------------------------------------


@pytest.mark.parametrize(
    "fmt,cls",
    [("pepys", PepysParser), ("evelyn", EvelynParser), ("boswell", BoswellParser)],
)
def test_get_parser_registry(fmt, cls):
    assert isinstance(get_parser(fmt), cls)


def test_get_parser_unknown_defaults_to_pepys():
    assert isinstance(get_parser("nonexistent-format"), PepysParser)


def test_module_level_parse_uses_pepys(tmp_path):
    md = _write(tmp_path, "MAY 1660\n\nMay 1st. A short but sufficiently long entry here.\n")
    entries = list(parse(md))
    assert len(entries) == 1
    assert entries[0].timestamp == datetime(1660, 5, 1)


# ---------------------------------------------------------------------------
# PSV serialisation
# ---------------------------------------------------------------------------


def test_write_psv_format_and_count(tmp_path):
    """write_psv emits 'TIMESTAMP | diary | prose | CONTENT' and returns the count."""
    md = _write(
        tmp_path,
        "JUNE 1660\n\nJune 1st. Pipe | characters must be replaced in the output.\n",
    )
    out = tmp_path / "out.psv"
    n = write_psv(PepysParser().parse(md), out)
    assert n == 1
    line = out.read_text(encoding="utf-8").strip()
    assert line.startswith("1660-06-01T00:00:00 | diary | prose | ")
    # the literal pipe in content is replaced with an em-dash, so only the
    # three structural delimiters remain
    assert line.count(" | ") == 3
    assert "—" in line


def test_evelyn_opening_memoir_becomes_entries(tmp_path):
    """The memoir before the first dated entry starts on Evelyn's birth date;
    its year-only paragraphs before 1632 get 1 January of their year."""
    md = _write(
        tmp_path,
        "An editor's life of Evelyn, which is left out.\n\n"
        "DIARY OF JOHN EVELYN.\n\n"
        "I was born at Wotton, in the County of Surrey.\n\n"
        "1623. The very first thing that I can call to memory.\n\n"
        "21st October, 1632. My eldest sister was married.\n\n"
        "1635. But my dear mother being now dangerously sick.\n",
    )
    entries = list(EvelynParser().parse(md))
    assert [e.timestamp for e in entries] == [
        datetime(1620, 10, 31),
        datetime(1623, 1, 1),
        datetime(1632, 10, 21),
    ]
    assert entries[0].content == "I was born at Wotton, in the County of Surrey."
    # After the first dated entry a year-only paragraph stays in that entry.
    assert entries[2].content.endswith("1635. But my dear mother being now dangerously sick.")


def test_boswell_opening_narrative_is_filed_under_14_august(tmp_path):
    """Everything from the epigraph after the dedication to the first dated day."""
    md = _write(
        tmp_path,
        "DEDICATION TO EDMOND MALONE, ESQ.\n\nMy Dear Sir, left out.\n\n"
        '"He was of an admirable pregnancy of wit."--Baker\'s Chronicle\n\n'
        "Dr Johnson had for many years given me hopes.\n\n"
        "Sunday, 15th August\n\nWe went to church.\n",
    )
    entries = list(BoswellParser().parse(md))
    assert [e.timestamp for e in entries] == [datetime(1773, 8, 14), datetime(1773, 8, 15)]
    assert entries[0].content.startswith('"He was of an admirable pregnancy')
    assert "given me hopes" in entries[0].content
    assert "Dear Sir" not in entries[0].content
