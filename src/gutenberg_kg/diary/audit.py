"""Audit of the diary parses: dates, order, gaps and missed day markers.

Each diary's parsed entries are checked against what the text can promise:
dates inside the diary's span, no date repeated or running backwards unless
the text itself prints it so (recorded below with the reason), and no
paragraph starting with a day marker left inside another entry. Pepys wrote
nearly every day, so his diary is also checked day by day against the
calendar: every day from 1 January 1660 to 31 May 1669 has an entry or a
recorded reason for having none. Boswell's weekdays are checked against the
1773 calendar. A parser change that merges, splits or redates an entry fails.

Once a diary is chunked, its chunks are checked against the parse: each
entry's chunks, read in order, must give back the entry's text. Only pieces
under ten characters ("To bed.") may be missing; diary_transformer drops
those as fragments. A chunker that drops or reorders text fails.

Each diary's audited entry list is committed beside it as
``entries.audit.tsv`` (date, source line, content hash). ``make
audit-diaries`` rewrites them after a deliberate parser change;
``tests/test_diary_audit.py`` checks that the parses still match.
"""

from __future__ import annotations

import hashlib
import re
import sys
from dataclasses import dataclass, field
from datetime import date, timedelta
from pathlib import Path

from gutenberg_kg.diary.notes import NOTES_FILE_NAME, notes_searched, with_notes
from gutenberg_kg.diary.parser import ParsedEntry, get_parser

DIARIES_ROOT = Path("corpus/diaries")

# Calendar days with no Pepys entry of their own, and why. Found by reading the
# text around each gap; a new gap fails the audit until it is explained here.
_JULY_1661_A = "one entry headed '8th, 9th, Loth, 11th, 12th, 13th.'"
_JULY_1661_B = "one entry headed '16th, 17th, 18th, 19th.'"
_OCT_1668 = "editor's note: no entry occurs for thirteen days"
_NONE = "no entry in the text"
PEPYS_NO_ENTRY_DAYS: dict[date, str] = {
    **{date(1661, 7, d): _JULY_1661_A for d in range(9, 14)},
    **{date(1661, 7, d): _JULY_1661_B for d in range(17, 20)},
    **{date(1668, 10, d): _OCT_1668 for d in range(1, 11)},
    **{
        d: _NONE
        for d in (
            date(1661, 11, 26),
            date(1662, 3, 25),
            date(1662, 5, 13),
            date(1662, 8, 16),
            date(1662, 11, 19),
            date(1662, 11, 21),
            date(1663, 8, 30),
            date(1664, 9, 4),
            date(1668, 4, 11),
            date(1668, 9, 30),
        )
    },
}


@dataclass(frozen=True)
class DiarySpec:
    """What the audit expects of one diary.

    :param folder: The diary's folder under ``corpus/diaries``.
    :param fmt: Parser format name.
    :param first: Earliest date an entry may carry.
    :param last: Latest date an entry may carry.
    :param no_entry_days: For a daily diary, the days without an entry and why;
        ``None`` skips the calendar check.
    :param repeats: Dates the text itself prints twice, and why.
    :param backwards: ``(earlier entry, later entry)`` date pairs the text
        itself prints out of order, and why.
    :param not_days: Opening words of paragraphs that look like a day marker
        but are not one.
    :param check_weekdays: Check a leading weekday against the date.
    """

    folder: str
    fmt: str
    first: date
    last: date
    no_entry_days: dict[date, str] | None = None
    repeats: dict[date, str] = field(default_factory=dict)
    backwards: dict[tuple[date, date], str] = field(default_factory=dict)
    not_days: tuple[str, ...] = ()
    check_weekdays: bool = False

    @property
    def directory(self) -> Path:
        return DIARIES_ROOT / self.folder

    @property
    def markdown(self) -> Path:
        return next(p for p in sorted(self.directory.glob("*.md")) if p.name != "reference.md")

    @property
    def audit_file(self) -> Path:
        return self.directory / "entries.audit.tsv"

    @property
    def chunks_dir(self) -> Path:
        return self.directory / ".diary"


_AS_PRINTED = "printed so in the text"
DIARIES: tuple[DiarySpec, ...] = (
    DiarySpec(
        folder="The Diary of Samuel Pepys — Complete",
        fmt="pepys",
        first=date(1660, 1, 1),
        last=date(1669, 5, 31),
        no_entry_days=PEPYS_NO_ENTRY_DAYS,
        not_days=(
            # Lines of a play Pepys quotes in a footnote (August 1667).
            "3d Man.  Impudent rascal",
            "2nd Doorkeeper.  Will you pay me",
            "4th Man.  No; I don",
            "2nd Doorkeeper.  So you say every day",
            # The date of a letter he copies out, and his closing date line.
            "November 17, 1663.",
            "May 31, 1669.",
        ),
    ),
    DiarySpec(
        folder="The Diary of John Evelyn — Volume 1",
        fmt="evelyn",
        first=date(1620, 10, 31),
        last=date(1664, 12, 31),
        repeats={date(1641, 10, 8): "two entries headed 8th October, 1641"},
        backwards={(date(1660, 11, 1), date(1660, 10, 3)): _AS_PRINTED},
        # A row of a table of expenses.
        not_days=("11th Aug., 1645",),
    ),
    DiarySpec(
        folder="The Diary of John Evelyn — Volume 2",
        fmt="evelyn",
        first=date(1665, 1, 1),
        last=date(1706, 2, 27),
        repeats={date(1671, 2, 28): "the text's 29th February, 1671 is filed under the 28th"},
        backwards={
            (date(1695, 6, 7), date(1695, 5, 14)): _AS_PRINTED,
            (date(1704, 10, 31), date(1704, 2, 9)): _AS_PRINTED,
        },
    ),
    DiarySpec(
        folder="The Journal of a Tour to the Hebrides with Samuel Johnson",
        fmt="boswell",
        first=date(1773, 8, 14),
        last=date(1773, 11, 22),
        # The date of Boswell's postscript, after the tour.
        not_days=("March 3, 1785.",),
        check_weekdays=True,
    ),
)

_MONTHS = (
    "January|February|March|April|May|June|July|August|September|October|November|December"
    "|Jan|Feb|Mar|Apr|Jun|Jul|Aug|Sept?|Oct|Nov|Dec"
)
_WEEKDAYS = "Monday|Tuesday|Wednesday|Thursday|Friday|Saturday|Sunday"

# Deliberately looser than the parsers: a paragraph that opens with a day
# number and an ordinal suffix, or a month and a number, perhaps after a
# weekday, is a candidate day whatever follows it.
_DAY_MARKER_RE = re.compile(
    rf"^(?:(?:{_WEEKDAYS})[.,]?\s+)?"
    rf"(?:\d{{1,2}} ?(?:st|nd|rd|th|d)\b|(?:{_MONTHS})\.?\s+\d{{1,2}}\b)"
)
_LEADING_WEEKDAY_RE = re.compile(rf"^({_WEEKDAYS})\b")


@dataclass
class AuditResult:
    """What the audit found. ``ok`` is true when every list is empty."""

    spec: DiarySpec
    entries: list[ParsedEntry]
    out_of_range: list[date] = field(default_factory=list)
    repeated: list[date] = field(default_factory=list)
    backwards: list[tuple[date, date]] = field(default_factory=list)
    unexplained_gaps: list[date] = field(default_factory=list)
    stale_explanations: list[object] = field(default_factory=list)
    unopened_markers: list[tuple[int, str]] = field(default_factory=list)
    wrong_weekdays: list[tuple[date, str]] = field(default_factory=list)

    PROBLEMS = (
        "out_of_range",
        "repeated",
        "backwards",
        "unexplained_gaps",
        "stale_explanations",
        "unopened_markers",
        "wrong_weekdays",
    )

    @property
    def ok(self) -> bool:
        return not any(getattr(self, name) for name in self.PROBLEMS)


def audit_diary(spec: DiarySpec) -> AuditResult:
    """Parse one diary and check it against its spec.

    :param spec: The diary and what to expect of it.
    :return: The parsed entries and every problem found.
    """
    md_path = spec.markdown
    entries = list(get_parser(spec.fmt).parse(md_path))
    days = [e.timestamp.date() for e in entries]
    result = AuditResult(spec=spec, entries=entries)

    result.out_of_range = [d for d in days if not spec.first <= d <= spec.last]

    seen: set[date] = set()
    repeated: set[date] = set()
    for d in days:
        if d in seen:
            repeated.add(d)
        seen.add(d)
    result.repeated = sorted(repeated - spec.repeats.keys())
    pairs = {(a, b) for a, b in zip(days, days[1:], strict=False) if b < a}
    result.backwards = sorted(pairs - spec.backwards.keys())
    result.stale_explanations = [
        *sorted(spec.repeats.keys() - repeated),
        *sorted(spec.backwards.keys() - pairs),
    ]

    if spec.no_entry_days is not None:
        span = (spec.last - spec.first).days + 1
        calendar = {spec.first + timedelta(n) for n in range(span)}
        result.unexplained_gaps = sorted(calendar - seen - spec.no_entry_days.keys())
        result.stale_explanations += sorted(spec.no_entry_days.keys() & seen)

    lines = md_path.read_text(encoding="utf-8").splitlines()
    starts = {e.source_line for e in entries}
    first_entry = min(starts, default=0)
    for n, raw in enumerate(lines, start=1):
        line = raw.strip()
        if n < first_entry or n in starts or (n > 1 and lines[n - 2].strip()):
            continue
        if _DAY_MARKER_RE.match(line) and not line.startswith(spec.not_days):
            result.unopened_markers.append((n, line[:60]))

    if spec.check_weekdays:
        for e in entries:
            m = _LEADING_WEEKDAY_RE.match(lines[e.source_line - 1].strip())
            if m and m.group(1) != e.timestamp.strftime("%A"):
                result.wrong_weekdays.append((e.timestamp.date(), m.group(1)))
    return result


def audit_rows(entries: list[ParsedEntry]) -> list[str]:
    """One TSV row per entry: date, source line, first 12 hex of the text's SHA-256.

    The text hashed is the entry as the source prints it, notes included, so
    a change to what counts as a note moves no row.

    :param entries: Parsed entries in file order.
    :return: Rows without trailing newlines, header first.
    """
    rows = ["date\tsource_line\tcontent_sha256"]
    for e in entries:
        digest = hashlib.sha256(e.original.encode("utf-8")).hexdigest()[:12]
        rows.append(f"{e.timestamp.date().isoformat()}\t{e.source_line}\t{digest}")
    return rows


# diary_transformer drops a chunk under ten characters as a fragment.
_FRAGMENT_CHARS = 10
_CHUNK_FILE_RE = re.compile(r"entry_(\d+)_chunk_(\d+)\.md$")
_TOPICS_LINE_RE = re.compile(r"^\[Topics:.*\]\s*$", re.MULTILINE)
_SPACE_RE = re.compile(r"\s+")


def _squeeze(text: str) -> str:
    return _SPACE_RE.sub("", text)


def _chunk_text(path: Path) -> str:
    text = path.read_text(encoding="utf-8")
    if text.startswith("---"):
        text = text.split("---", 2)[2]
    return _TOPICS_LINE_RE.sub("", text).strip()


def _gaps(want: str, chunks: list[str]) -> list[int] | None:
    """Lengths of the text between the chunks, or None if they are not all in order."""
    gaps, pos = [], 0
    for chunk in chunks:
        at = want.find(chunk, pos)
        if at < 0:
            return None
        gaps.append(at - pos)
        pos = at + len(chunk)
    return [*gaps, len(want) - pos]


def chunk_coverage(entries: list[ParsedEntry], chunks_dir: Path) -> list[tuple[date, str]]:
    """Check that an entry's chunks, in order, give back its text.

    Whitespace is ignored. An entry may lose only pieces under ten characters,
    which the chunker drops as fragments; an entry under ten characters may have
    no chunks at all.

    :param entries: Parsed entries in file order.
    :param chunks_dir: The diary's ``.diary`` folder of ``entry_N_chunk_M.md`` files.
    :return: ``(date, problem)`` for every entry whose text the chunks do not keep.
    """
    groups: dict[int, list[tuple[int, Path]]] = {}
    for path in chunks_dir.glob("entry_*_chunk_*.md"):
        m = _CHUNK_FILE_RE.search(path.name)
        if m:
            groups.setdefault(int(m.group(1)), []).append((int(m.group(2)), path))
    chunked = [
        [_squeeze(_chunk_text(p)) for _, p in sorted(group)] for _, group in sorted(groups.items())
    ]
    problems: list[tuple[date, str]] = []
    gi = 0
    for e in entries:
        want = _squeeze(e.content.replace("|", "\u2014"))
        gaps = _gaps(want, chunked[gi]) if gi < len(chunked) else None
        if gaps is not None and all(g < _FRAGMENT_CHARS for g in gaps):
            gi += 1
        elif gaps is not None:
            lost = sum(gaps)
            problems.append((e.timestamp.date(), f"{lost} of {len(want)} characters missing"))
            gi += 1
        elif gi < len(chunked) and all(c in want for c in chunked[gi]):
            problems.append((e.timestamp.date(), "chunks out of text order"))
            gi += 1
        elif len(want) >= _FRAGMENT_CHARS:
            problems.append((e.timestamp.date(), "no chunks"))
    if gi < len(chunked):
        problems.append((date.min, f"{len(chunked) - gi} chunked entries match no parsed entry"))
    return problems


def searched_entries(spec: DiarySpec, entries: list[ParsedEntry]) -> list[ParsedEntry]:
    """The entries as the diary was last split: its notes in the text, or not.

    :param spec: The diary.
    :param entries: Its parsed entries.
    """
    return with_notes(entries) if notes_searched(spec.directory / NOTES_FILE_NAME) else entries


def main(argv: list[str] | None = None) -> int:
    """Audit every diary; with ``--write``, rewrite their committed entry lists.

    :param argv: Command-line arguments; ``--write`` is the only one.
    :return: 0 when every audit passes, 1 otherwise.
    """
    args = sys.argv[1:] if argv is None else argv
    results = [audit_diary(spec) for spec in DIARIES]
    for r in results:
        print(f"{r.spec.folder}: {len(r.entries)} entries")
        for name in AuditResult.PROBLEMS:
            found = getattr(r, name)
            if found:
                print(f"  {name}: {len(found)}: {found[:10]}")
    if not all(r.ok for r in results):
        print("audit FAILED; entries.audit.tsv not written")
        return 1
    if "--write" in args:
        for r in results:
            text = "\n".join(audit_rows(r.entries)) + "\n"
            r.spec.audit_file.write_text(text, encoding="utf-8")
            print(f"wrote {r.spec.audit_file}")
    failed_coverage = False
    for r in results:
        if not r.spec.chunks_dir.is_dir():
            continue
        problems = chunk_coverage(searched_entries(r.spec, r.entries), r.spec.chunks_dir)
        print(f"{r.spec.folder}: chunks keep the text of {len(r.entries) - len(problems)} entries")
        if problems:
            failed_coverage = True
            print(f"  text lost: {len(problems)}: {problems[:10]}")
    if failed_coverage:
        print("chunk coverage FAILED: rechunk with `make chunk-diaries`")
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
