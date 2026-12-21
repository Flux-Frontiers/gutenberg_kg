"""Audit of the Pepys diary parse against the calendar.

Pepys wrote nearly every day from 1 January 1660 to 31 May 1669, so the
parsed entries can be checked day by day: every calendar day must have exactly
one entry or a recorded reason for having none, dates must never repeat or run
backwards, and no paragraph may start with a day marker that opened no entry.
A parser change that merges or splits entries fails this audit.

The audited entry list is committed beside the diary as ``entries.audit.tsv``
(date, source line, content hash). ``make audit-diaries`` rewrites it after a
deliberate parser change; ``tests/test_diary_audit.py`` checks that the parse
still matches it.
"""

from __future__ import annotations

import hashlib
import re
import sys
from dataclasses import dataclass, field
from datetime import date, timedelta
from pathlib import Path

from gutenberg_kg.diary.parser import ParsedEntry, PepysParser

PEPYS_DIR = Path("corpus/diaries/The Diary of Samuel Pepys — Complete")
PEPYS_MD = PEPYS_DIR / "the_diary_of_samuel_pepys_complete.md"
PEPYS_AUDIT = PEPYS_DIR / "entries.audit.tsv"

PEPYS_FIRST = date(1660, 1, 1)
PEPYS_LAST = date(1669, 5, 31)

# Calendar days with no entry of their own, and why. Found by reading the text
# around each gap; a new gap fails the audit until it is explained here.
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

# Paragraphs that start like a day but are not one: lines of a play Pepys
# quotes in a footnote (August 1667). Matched by their opening words.
PEPYS_NOT_DAYS: tuple[str, ...] = (
    "3d Man.  Impudent rascal",
    "2nd Doorkeeper.  Will you pay me",
    "4th Man.  No; I don",
    "2nd Doorkeeper.  So you say every day",
)

# Deliberately looser than the parser: any paragraph that opens with a number
# and an ordinal suffix is a candidate day, whatever follows it.
_DAY_MARKER_RE = re.compile(r"^(?:[A-Z][a-z]+\.?\s+)?\d{1,2} ?(?:st|nd|rd|th|d)\b")


@dataclass
class AuditResult:
    """What the audit found. ``ok`` is true when every list is empty."""

    entries: list[ParsedEntry]
    out_of_range: list[date] = field(default_factory=list)
    repeated: list[date] = field(default_factory=list)
    backwards: list[tuple[date, date]] = field(default_factory=list)
    unexplained_gaps: list[date] = field(default_factory=list)
    stale_explanations: list[date] = field(default_factory=list)
    unopened_markers: list[tuple[int, str]] = field(default_factory=list)

    @property
    def ok(self) -> bool:
        return not (
            self.out_of_range
            or self.repeated
            or self.backwards
            or self.unexplained_gaps
            or self.stale_explanations
            or self.unopened_markers
        )


def audit_pepys(md_path: Path = PEPYS_MD) -> AuditResult:
    """Parse the Pepys diary and check it against the calendar.

    :param md_path: The Pepys markdown.
    :return: The parsed entries and every problem found.
    """
    entries = list(PepysParser().parse(md_path))
    days = [e.timestamp.date() for e in entries]
    result = AuditResult(entries=entries)

    result.out_of_range = [d for d in days if not PEPYS_FIRST <= d <= PEPYS_LAST]
    seen: set[date] = set()
    for d in days:
        if d in seen:
            result.repeated.append(d)
        seen.add(d)
    result.backwards = [(a, b) for a, b in zip(days, days[1:], strict=False) if b < a]

    calendar = {PEPYS_FIRST + timedelta(n) for n in range((PEPYS_LAST - PEPYS_FIRST).days + 1)}
    result.unexplained_gaps = sorted(calendar - seen - PEPYS_NO_ENTRY_DAYS.keys())
    result.stale_explanations = sorted(PEPYS_NO_ENTRY_DAYS.keys() & seen)

    lines = md_path.read_text(encoding="utf-8").splitlines()
    starts = {e.source_line for e in entries}
    first_section = min(starts, default=0)
    for n, raw in enumerate(lines, start=1):
        line = raw.strip()
        if n < first_section or n in starts or (n > 1 and lines[n - 2].strip()):
            continue
        if _DAY_MARKER_RE.match(line) and not line.startswith(PEPYS_NOT_DAYS):
            result.unopened_markers.append((n, line[:60]))
    return result


def audit_rows(entries: list[ParsedEntry]) -> list[str]:
    """One TSV row per entry: date, source line, first 12 hex of the content's SHA-256.

    :param entries: Parsed entries in file order.
    :return: Rows without trailing newlines, header first.
    """
    rows = ["date\tsource_line\tcontent_sha256"]
    for e in entries:
        digest = hashlib.sha256(e.content.encode("utf-8")).hexdigest()[:12]
        rows.append(f"{e.timestamp.date().isoformat()}\t{e.source_line}\t{digest}")
    return rows


def main(argv: list[str] | None = None) -> int:
    """Audit Pepys; with ``--write``, rewrite the committed entry list.

    :param argv: Command-line arguments; ``--write`` is the only one.
    :return: 0 when the audit passes, 1 otherwise.
    """
    args = sys.argv[1:] if argv is None else argv
    result = audit_pepys()
    n = len(result.entries)
    print(f"Pepys: {n} entries, {len(PEPYS_NO_ENTRY_DAYS)} explained days without one")
    for name in (
        "out_of_range",
        "repeated",
        "backwards",
        "unexplained_gaps",
        "stale_explanations",
        "unopened_markers",
    ):
        found = getattr(result, name)
        if found:
            print(f"  {name}: {len(found)}: {found[:10]}")
    if not result.ok:
        print("audit FAILED; entries.audit.tsv not written")
        return 1
    if "--write" in args:
        PEPYS_AUDIT.write_text("\n".join(audit_rows(result.entries)) + "\n", encoding="utf-8")
        print(f"wrote {PEPYS_AUDIT}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
