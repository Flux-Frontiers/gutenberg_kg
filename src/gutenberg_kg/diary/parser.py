"""parser.py — Parse Project Gutenberg diary markdown into dated PSV entries.

Supports multiple diary date formats via pluggable parser subclasses:

- ``pepys``   — ALL-CAPS MONTH YEAR section headers + ``Month Nth.`` entries
                (Pepys, any standard Gutenberg diary)
- ``evelyn``  — Day-first inline year: ``29th December, 1659.``
- ``boswell`` — Weekday prefix, no inline year: ``Sunday, 15th August``
                (year anchored at construction time, default 1773)

Use :func:`get_parser` to select a parser by format name, or instantiate
directly.  The module-level :func:`parse` and :func:`write_psv` use the
Pepys format for backward compatibility.

Output: pipe-delimited lines compatible with ``DiaryTransformer``::

    TIMESTAMP | diary | prose | CONTENT
"""

from __future__ import annotations

import re
from abc import ABC, abstractmethod
from collections.abc import Iterable, Iterator
from dataclasses import dataclass
from datetime import datetime
from pathlib import Path

# ---------------------------------------------------------------------------
# Month name → integer
# ---------------------------------------------------------------------------

_MONTH_MAP: dict[str, int] = {
    "january": 1,
    "jan": 1,
    "february": 2,
    "feb": 2,
    "march": 3,
    "mar": 3,
    "april": 4,
    "apr": 4,
    "may": 5,
    "june": 6,
    "jun": 6,
    "july": 7,
    "jul": 7,
    "august": 8,
    "aug": 8,
    "september": 9,
    "sep": 9,
    "sept": 9,
    "october": 10,
    "oct": 10,
    "november": 11,
    "nov": 11,
    "december": 12,
    "dec": 12,
}

_MONTH_NAMES = (
    "January|February|March|April|May|June|July|August|September|October|November|December"
)

# ---------------------------------------------------------------------------
# Compiled patterns
# ---------------------------------------------------------------------------

# Pepys: ALL-CAPS section header "JANUARY 1659-1660" or "APRIL 1660"
# The second year may be abbreviated: Pepys has one "FEBRUARY 1660-61" among
# 112 four-digit headers.  Accept both widths.
_SECTION_RE = re.compile(r"^([A-Z]+)\s+(\d{4})(?:-(\d{1,4}))?$")

# Pepys: full-month entry "January 1st." / "April 1st, 1661."
# NB: only the first fragment is an f-string, so the quantifiers below take
# SINGLE braces.  They were doubled, which compiles to "a digit, then one or two
# literal '{', then '}'" -- the pattern matched nothing at all, and full month
# names survived only where _ABBR_DATE_RE happened to cover them (May, June,
# July).  "April 1st." and every other spelled-out month opened no entry.
_FULL_DATE_RE = re.compile(
    rf"^({_MONTH_NAMES})"
    r"\.?\s+(\d{1,2})(?:st|nd|rd|th)"
    r"(?:[.,]\s*|\s+(?=\())"
    r"(?:\d{4}[.,]?\s*)?"
    r"(?:\([^)]*\))?[.,]?\s*(.*)",
    re.DOTALL | re.IGNORECASE,
)

# Pepys: abbreviated-month entry "Jan. 1st (Lord's day)."
_ABBR_DATE_RE = re.compile(
    r"^(Jan|Feb|Mar|Apr|May|June|July|Aug|Sept?|Oct|Nov|Dec)\.?\s+"
    r"(\d{1,2})(?:st|nd|rd|th)"
    r"(?:[.,]\s*|\s+(?=\())"
    r"(?:\([^)]*\))?[.,]?\s*(.*)",
    re.DOTALL | re.IGNORECASE,
)

# Pepys: continuation entry "2nd." or "11th (Lord's day)."
# The text also has "27th:" (7 times), "31st Office day." with no punctuation
# (2) and "21 st." (1). A bare space must be followed by a word and a space,
# so quoted play lines such as "2nd Doorkeeper." stay in the entry.
_CONT_DATE_RE = re.compile(
    r"^(\d{1,2}) ?(?:st|nd|rd|th)"
    r"(?:[.,:]\s*|\s+(?=\()|\s+(?=[A-Z][a-z]*\s))"
    r"(?:\([^)]*\))?[.,]?\s*(.*)",
    re.DOTALL,
)

# Pepys: old-style ordinal "22d." / "3d (Lord's day)." for 2nd, 3rd, 22nd, 23rd.
# "2d." and "6d." are also pence, and a wrapped line can start with a price, so
# this opens an entry only at the start of a paragraph (see PepysParser).
_OLD_CONT_DATE_RE = re.compile(
    r"^(2|3|22|23)d"
    r"(?:[.,]\s*|\s+(?=\())"
    r"(?:\([^)]*\))?[.,]?\s*(.*)",
    re.DOTALL,
)

# Pepys: days the Gutenberg text misnumbers, found by checking parsed days
# against the calendar. Each is the day after its neighbor and repeats an
# earlier day number. Keyed by (year, month, printed day, opening words) so a
# change elsewhere in the text cannot misfire it.
_PEPYS_DAY_CORRECTIONS: dict[tuple[int, int, int, str], int] = {
    (1661, 11, 4, "At the office all the morning. At noon I went by appointment"): 14,
    (1662, 5, 10, "Sir W. Pen and I did a little business at the office"): 20,
    (1664, 12, 5, "Up, and in Sir W. Batten"): 6,
}

# Evelyn: day-first with inline year "29th December, 1659." / "3d February, 1660."
# Note: Evelyn uses "3d" / "22d" for rd — included in suffix alternation.
# The text also has "Sunday 7th July, 1650.", day ranges ("9th-16th June",
# "8th to 30th November", "9th and 10th October", filed under the first day)
# and a feast between month and year ("8th February, Ash Wednesday, 1665.").
_DAY_FIRST_RE = re.compile(
    r"^(?:(?:Monday|Tuesday|Wednesday|Thursday|Friday|Saturday|Sunday),?\s+)?"
    r"(\d{1,2})(?:st|nd|rd|th|d)"
    r"(?:\s*(?:-|to|and)\s*\d{1,2}(?:st|nd|rd|th|d))?"
    rf"\.?\s+({_MONTH_NAMES})"
    r"[,.]?\s+(?:[A-Z][a-z]+(?: [A-Z][a-z]+)*,\s+)?"
    r"(\d{4})(?:-(\d{1,4}))?[.,]?\s*(.*)",
    re.DOTALL | re.IGNORECASE,
)

# Evelyn: dates the text prints wrongly, keyed like _PEPYS_DAY_CORRECTIONS.
# 1671 was not a leap year, so "29th February, 1671." would be dropped whole.
_EVELYN_DATE_CORRECTIONS: dict[tuple[int, int, int, str], tuple[int, int, int]] = {
    (1671, 2, 29, "I went to thank the Treasurer"): (1671, 2, 28),
}

# Boswell: weekday-prefixed, no year "Sunday, 15th August"
_WEEKDAY_RE = re.compile(
    rf"^(?:Monday|Tuesday|Wednesday|Thursday|Friday|Saturday|Sunday)[.,]?\s+"
    rf"(\d{{1,2}})(?:st|nd|rd|th|d)\.?\s+({_MONTH_NAMES})"
    r"[.,]?\s*(.*)",
    re.DOTALL | re.IGNORECASE,
)

# Shared: the book's back matter begins here — everything after it is the
# editor's, not the diarist's. Matched only once in_diary is set, so Evelyn
# Volume 2's front-matter "Transcriber's note:" cannot end the diary before it
# starts. Deliberately NOT "any markdown heading": Boswell sets "### ODA" and
# "### MEDITATION ON A PUDDING" mid-tour, and Evelyn Volume 1 sets Latin
# inscriptions the same way, so that rule would truncate both books.
_END_OF_DIARY_RE = re.compile(
    r"^(?:#{1,6}\s*)?(?:END OF THE DIARY\b|THE END\s*$|Transcriber['’]s Note)",
    re.IGNORECASE,
)

# Pepys: the heading of the transcriber's list of quotable lines.
_BOOKMARKS_RE = re.compile(r"^ETEXT EDITOR.S BOOKMARKS\b")

# Shared: a bare footnote reference ("[4]"). The footnotes themselves
# ("[Footnote 4: ...]", Pepys's "--[...]") stay in the entry they annotate.
_NOTE_MARKER_RE = re.compile(r"\[\d{1,3}\]")

# Evelyn: the memoir before his first dated entry (21st October 1632) marks
# its paragraphs with a year alone ("1623. The very first thing...").
_YEAR_ONLY_RE = re.compile(r"^(1[67]\d\d)\.\s+(.*)", re.DOTALL)
_EVELYN_YEAR_ONLY_BEFORE = 1632


# ---------------------------------------------------------------------------
# Public types
# ---------------------------------------------------------------------------


@dataclass(frozen=True)
class Note:
    """An editor's note or footnote cut out of an entry.

    :param offset: Where in the entry's ``content`` the note stood.
    :param cut: The text taken out, with the spaces and ``--`` that led into it.
    """

    offset: int
    cut: str

    @property
    def text(self) -> str:
        """The note alone, brackets included."""
        return self.cut[self.cut.index("[") :]


@dataclass
class ParsedEntry:
    """One dated diary entry extracted from a Gutenberg diary markdown.

    ``content`` is the diarist's text alone: it is what gets split, embedded
    and searched. The notes are kept beside it for the reader.
    """

    timestamp: datetime
    content: str
    source_line: int
    notes: tuple[Note, ...] = ()

    @property
    def original(self) -> str:
        """The entry as the source prints it, notes back in their places."""
        text = self.content
        for note in reversed(self.notes):
            text = text[: note.offset] + note.cut + text[note.offset :]
        return text


# ---------------------------------------------------------------------------
# Shared helpers
# ---------------------------------------------------------------------------


def _clean(text: str) -> str:
    text = _NOTE_MARKER_RE.sub("", text)
    # A heading inside an entry (the title of a poem or essay the diarist
    # copies out) keeps its words but not its markers: joined into one line,
    # "### MEDITATION ON A PUDDING Let us..." reads to DocKG as a heading,
    # and the whole paragraph after it is lost.
    text = re.sub(r"(?m)^[ \t]*#{1,6}[ \t]+", "", text)
    text = re.sub(r"[ \t]+", " ", text)
    text = re.sub(r"\n+", " ", text)
    return text.strip()


#: A top-level bracket this long, both brackets counted, is a note. Shorter
#: ones are words the editor supplied inside a sentence ("[he]", "[Brentford]")
#: and stay in it.
NOTE_MIN_CHARS = 40
_NOTE_KIND_RE = re.compile(r"\[(?:Footnote|Sidenote|Illustration)\b")

# Brackets the source prints wrongly, found by reading each entry (2026-12-23).
# Keyed by format and date; each pair is (text as printed, text as meant) and
# must occur once in the entry. An entry whose brackets still do not pair
# fails the parse, so a new one is read and added here.
_BRACKET_CORRECTIONS: dict[tuple[str, tuple[int, int, int]], tuple[tuple[str, str], ...]] = {
    # A parenthesis opened with a bracket inside a note.
    ("pepys", (1660, 3, 16)): (("[‘Exit tyrannus", "(‘Exit tyrannus"),),
    ("pepys", (1662, 7, 26)): (("[‘Continuation of Life", "(‘Continuation of Life"),),
    # A footnote that runs to the end of the day with no closing bracket.
    ("boswell", (1773, 8, 19)): (("readily answered.' &c.", "readily answered.' &c.]"),),
    # A closing bracket with nothing to close.
    ("boswell", (1773, 10, 23)): (("poor old Morel],", "poor old Morel,"),),
    ("boswell", (1773, 11, 11)): (("birth-place of the king?]", "birth-place of the king?"),),
}


def cut_notes(text: str) -> tuple[str, tuple[Note, ...]]:
    """Take the editor's notes and footnotes out of one entry.

    Brackets are matched through the whole entry, since a note can run over
    several paragraphs. A top-level bracket is a note when it is
    :data:`NOTE_MIN_CHARS` long or begins Footnote, Sidenote or Illustration.
    The spaces before a note go with it, and so does a ``--`` that led into it.

    :param text: The entry's text, already joined into one line.
    :return: The diarist's text, and the notes with their places in it.
    :raises ValueError: If the entry's brackets do not pair up.
    """
    opened: list[int] = []
    spans: list[tuple[int, int]] = []
    for position, character in enumerate(text):
        if character == "[":
            opened.append(position)
        elif character == "]":
            if not opened:
                raise ValueError(f"closing bracket with no opening at {position}")
            start = opened.pop()
            if not opened and (
                position - start + 1 >= NOTE_MIN_CHARS or _NOTE_KIND_RE.match(text, start)
            ):
                spans.append((start, position + 1))
    if opened:
        raise ValueError(f"bracket opened at {opened[0]} never closes")

    kept: list[str] = []
    notes: list[Note] = []
    last = length = 0
    for start, end in spans:
        lead = start
        while lead > last and text[lead - 1] == " ":
            lead -= 1
        if text[max(last, lead - 2) : lead] == "--":
            lead -= 2
            while lead > last and text[lead - 1] == " ":
                lead -= 1
        if lead == 0:  # a note that opens the entry takes the space after it
            while end < len(text) and text[end] == " ":
                end += 1
        kept.append(text[last:lead])
        length += lead - last
        notes.append(Note(offset=length, cut=text[lead:end]))
        last = end
    kept.append(text[last:])
    return "".join(kept), tuple(notes)


def _is_date(year: int, month: int, day: int) -> bool:
    try:
        datetime(year, month, day)
    except ValueError:
        return False
    return True


def _month_num(name: str) -> int | None:
    return _MONTH_MAP.get(name.lower().rstrip("."))


def _resolve_dual_year(first: str, second: str | None) -> int:
    """Resolve an Old Style dual year to the year the entry belongs to.

    Dual years ("1659-1660", "1665-66") are written only for dates between
    1 January and 24 March, where Old and New Style disagree — so the later half
    is always the intended year. A two-digit second half is expanded against the
    first's century; ``int("66")`` alone would yield the year 66.

    :param first: The four-digit first year.
    :param second: The second half, two or four digits, or ``None`` if not dual.
    :return: The resolved year.
    """
    if not second:
        return int(first)
    # Expand against however much of the first year is needed to reach four
    # digits: "1665-66" -> 1666, "1696-7" -> 1697, "1659-1660" -> 1660.
    return int(first[: 4 - len(second)] + second)


# ---------------------------------------------------------------------------
# Base parser
# ---------------------------------------------------------------------------


class BaseDiaryParser(ABC):
    """State-machine base for Gutenberg diary parsing.

    Subclasses implement :meth:`_match_section` and :meth:`_match_date`.
    Set ``requires_section_header = True`` (Pepys) to skip date matching
    before the first section header fires; leave ``False`` (Evelyn, Boswell)
    to start accumulating from the first matched date line.
    """

    requires_section_header: bool = False

    #: Format name, the key into :data:`_BRACKET_CORRECTIONS`.
    fmt: str = ""

    #: Undated opening text that is the diarist's own: a line matching the
    #: pattern, before any dated entry, starts an entry on the given
    #: ``(year, month, day)``; with ``keep_line`` False the line itself (a
    #: title) is left out.
    opening: tuple[re.Pattern[str], tuple[int, int, int], bool] | None = None

    def parse(self, md_path: Path) -> Iterator[ParsedEntry]:
        """Yield dated entries from a Gutenberg diary markdown file.

        :param md_path: Path to the downloaded markdown.
        :yields: :class:`ParsedEntry` in chronological order.
        """
        lines = md_path.read_text(encoding="utf-8").splitlines()

        in_diary = False
        current_year = 0
        current_month = 0
        current_day = 0
        current_lines: list[str] = []
        current_start = 0

        def _flush() -> ParsedEntry | None:
            if not current_lines or current_day == 0:
                return None
            content = _clean("\n".join(current_lines))
            ts = datetime(current_year, current_month, current_day)
            fixes = _BRACKET_CORRECTIONS.get((self.fmt, (ts.year, ts.month, ts.day)), ())
            for printed, meant in fixes:
                if content.count(printed) != 1:
                    raise ValueError(f"{ts.date()}: bracket correction {printed!r} does not apply")
                content = content.replace(printed, meant)
            try:
                content, notes = cut_notes(content)
            except ValueError as exc:
                raise ValueError(
                    f"{ts.date()} (line {current_start}): {exc}; read the entry and "
                    "add it to _BRACKET_CORRECTIONS"
                ) from exc
            # An entry that is all note keeps its place, or the note is lost.
            if len(content) < 5 and not notes:
                return None
            return ParsedEntry(
                timestamp=ts, content=content, source_line=current_start, notes=notes
            )

        bracket_depth = 0
        after_blank = True

        for lineno, raw_line in enumerate(lines, start=1):
            line = raw_line.strip()
            paragraph_start, after_blank = after_blank, not line

            if not line:
                bracket_depth = 0
            depth_at_start = bracket_depth
            bracket_depth = max(0, bracket_depth + line.count("[") - line.count("]"))

            # Back matter — stop before the editor's afterword, transcriber's
            # notes and appendices are accumulated into the final entry.
            if depth_at_start == 0 and in_diary and _END_OF_DIARY_RE.match(line):
                break

            # The transcriber's list of quotable lines after each Pepys year:
            # not the diary. Left in, it joins 31 December, and a search for
            # a famous line finds that day. Skip to the next section or date.
            if depth_at_start == 0 and _BOOKMARKS_RE.match(line):
                entry = _flush()
                if entry:
                    yield entry
                current_lines = []
                current_day = 0
                continue

            # Section header (e.g. JANUARY 1660)
            if depth_at_start == 0:
                section = self._match_section(line)
                if section is not None:
                    month, year = section
                    if in_diary and current_day:
                        entry = _flush()
                        if entry:
                            yield entry
                        current_lines = []
                        current_day = 0
                    in_diary = True
                    current_month = month
                    current_year = year
                    continue

            # For Pepys-style parsers: skip preamble before first section header
            if not in_diary and self.requires_section_header:
                continue

            # The diarist's undated opening, before the first dated entry
            if depth_at_start == 0 and not in_diary and self.opening is not None:
                pattern, (year, month, day), keep_line = self.opening
                if pattern.match(line):
                    in_diary = True
                    current_year, current_month, current_day = year, month, day
                    current_lines = [raw_line] if keep_line else []
                    current_start = lineno
                    continue

            # Date matching
            if depth_at_start == 0:
                result = self._match_date(
                    line, current_month, current_year, paragraph_start=paragraph_start
                )
                if result is not None and not _is_date(result[2], result[1], result[0]):
                    # "31st, Sir Richard Stayner..." inside a February note:
                    # not a day, and the text belongs to the entry it is in.
                    result = None
                if result is not None:
                    day, month, year, rest = result
                    entry = _flush()
                    if entry:
                        yield entry
                    in_diary = True
                    current_day = day
                    current_month = month
                    current_year = year
                    current_lines = [rest] if rest.strip() else []
                    current_start = lineno
                    continue

            if in_diary and current_day > 0:
                current_lines.append(raw_line)

        if in_diary and current_day:
            entry = _flush()
            if entry:
                yield entry

    @abstractmethod
    def _match_section(self, line: str) -> tuple[int, int] | None:
        """Return ``(month, year)`` if *line* is a section header, else ``None``."""

    @abstractmethod
    def _match_date(
        self, line: str, current_month: int, current_year: int, *, paragraph_start: bool = True
    ) -> tuple[int, int, int, str] | None:
        """Return ``(day, month, year, rest)`` if *line* opens a dated entry.

        :param paragraph_start: True when the line follows a blank line.
        """


# ---------------------------------------------------------------------------
# Format-specific parsers
# ---------------------------------------------------------------------------


class PepysParser(BaseDiaryParser):
    """Pepys format: ALL-CAPS MONTH YEAR headers + ``Month Nth.`` entries."""

    requires_section_header = True
    fmt = "pepys"

    def _match_section(self, line: str) -> tuple[int, int] | None:
        m = _SECTION_RE.match(line)
        if not m:
            return None
        month = _month_num(m.group(1))
        if not month:
            return None
        return month, _resolve_dual_year(m.group(2), m.group(3))

    def _match_date(
        self, line: str, current_month: int, current_year: int, *, paragraph_start: bool = True
    ) -> tuple[int, int, int, str] | None:
        m = _FULL_DATE_RE.match(line)
        if m:
            month = _month_num(m.group(1)) or current_month
            return int(m.group(2)), month, current_year, m.group(3) or ""

        m = _ABBR_DATE_RE.match(line)
        if m:
            month = _month_num(m.group(1)) or current_month
            return int(m.group(2)), month, current_year, m.group(3) or ""

        if current_month and current_year:
            m = _CONT_DATE_RE.match(line)
            if m:
                day = int(m.group(1))
                rest = m.group(2) or ""
                for (year, month, printed, opening), fixed in _PEPYS_DAY_CORRECTIONS.items():
                    if (current_year, current_month, day) == (year, month, printed) and (
                        rest.startswith(opening)
                    ):
                        day = fixed
                if 1 <= day <= 31:
                    return day, current_month, current_year, rest
            if paragraph_start:
                m = _OLD_CONT_DATE_RE.match(line)
                if m:
                    return int(m.group(1)), current_month, current_year, m.group(2) or ""

        return None


class EvelynParser(BaseDiaryParser):
    """Evelyn format: day-first with inline year — ``29th December, 1659.``

    Each entry carries its own year; no section headers.  Handles the older
    ordinal ``d`` suffix used by Evelyn (``3d``, ``22d``). The memoir that
    opens the diary starts on his birth date, which it states, and its
    year-only paragraphs before 1632 are filed under 1 January of that year.
    """

    fmt = "evelyn"
    opening = (re.compile(r"^DIARY OF JOHN EVELYN\.$"), (1620, 10, 31), False)

    def _match_section(self, line: str) -> tuple[int, int] | None:
        return None

    def _match_date(
        self, line: str, current_month: int, current_year: int, *, paragraph_start: bool = True
    ) -> tuple[int, int, int, str] | None:
        m = _DAY_FIRST_RE.match(line)
        if not m:
            year_only = _YEAR_ONLY_RE.match(line) if paragraph_start else None
            if year_only and current_year < int(year_only.group(1)) < _EVELYN_YEAR_ONLY_BEFORE:
                return 1, 1, int(year_only.group(1)), year_only.group(2)
            return None
        month = _month_num(m.group(2))
        if not month:
            return None
        year = _resolve_dual_year(m.group(3), m.group(4))
        day, rest = int(m.group(1)), m.group(5) or ""
        for (y, mo, d, opening), fixed in _EVELYN_DATE_CORRECTIONS.items():
            if (year, month, day) == (y, mo, d) and rest.startswith(opening):
                year, month, day = fixed
        return day, month, year, rest


class BoswellParser(BaseDiaryParser):
    """Boswell format: ``Sunday, 15th August`` — weekday prefix, no inline year.

    The tour (1773) spans a single year, supplied via ``anchor_year``. The
    narrative before the first dated day, from the epigraph after the
    dedication, is filed under 14 August 1773, the day Johnson arrived.
    """

    fmt = "boswell"
    opening = (re.compile(r'^"He was of an admirable pregnancy of wit'), (1773, 8, 14), True)

    def __init__(self, anchor_year: int = 1773) -> None:
        self.anchor_year = anchor_year

    def _match_section(self, line: str) -> tuple[int, int] | None:
        return None

    def _match_date(
        self, line: str, current_month: int, current_year: int, *, paragraph_start: bool = True
    ) -> tuple[int, int, int, str] | None:
        m = _WEEKDAY_RE.match(line)
        if not m:
            return None
        month = _month_num(m.group(2))
        if not month:
            return None
        year = current_year if current_year else self.anchor_year
        return int(m.group(1)), month, year, m.group(3) or ""


# ---------------------------------------------------------------------------
# Parser registry
# ---------------------------------------------------------------------------

_PARSERS: dict[str, BaseDiaryParser] = {
    "pepys": PepysParser(),
    "evelyn": EvelynParser(),
    "boswell": BoswellParser(anchor_year=1773),
}


def get_parser(fmt: str) -> BaseDiaryParser:
    """Return the parser for *fmt* (default: ``pepys`` if unknown).

    :param fmt: Format name — one of ``"pepys"``, ``"evelyn"``, ``"boswell"``.
    :return: Shared :class:`BaseDiaryParser` instance.
    """
    return _PARSERS.get(fmt.lower().strip(), _PARSERS["pepys"])


# ---------------------------------------------------------------------------
# Backward-compatible module-level API
# ---------------------------------------------------------------------------


def parse(md_path: Path) -> Iterator[ParsedEntry]:
    """Parse using the Pepys format (default).  See :func:`get_parser` for others."""
    return PepysParser().parse(md_path)


def write_psv(entries: Iterable[ParsedEntry], out_path: Path) -> int:
    """Write parsed entries as a pipe-delimited file for DiaryTransformer.

    Format per line::

        TIMESTAMP | diary | prose | CONTENT

    Pipe characters within content are replaced with em-dashes.

    :param entries: Iterator of :class:`ParsedEntry` objects.
    :param out_path: Destination ``.psv`` file path.
    :return: Number of lines written.
    """
    count = 0
    with out_path.open("w", encoding="utf-8") as fh:
        for entry in entries:
            ts = entry.timestamp.strftime("%Y-%m-%dT%H:%M:%S")
            content = entry.content.replace("|", "—")
            fh.write(f"{ts} | diary | prose | {content}\n")
            count += 1
    return count
