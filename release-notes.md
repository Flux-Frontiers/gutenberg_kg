# Release Notes -- v1.46.1

> Released: 2026-12-21

### Added

- **`export-swift --verify` checks that the packs hold all their text.**
  Each parsed diary entry must be covered by that day's passages in
  `diaries.pack`, and each book by its passages' source slices in
  `gutenberg.pack` (heading lines aside; verse documents verse by verse).
  A gap of 10 or more characters fails the export and is listed in
  `text_gaps.tsv`; the kept share goes into `manifest.json`. The 1.46.0
  export, built with doc-kg 0.32.0, fails it with 1,377 gaps (books kept
  99.976% of their text, diaries 99.879%). With doc-kg 0.32.1 and the
  parser fixes below it passes with no gaps: the four rebuilt diary indexes
  (128 characters left, all in pieces under 10), all 261 books chunked
  afresh, and 15 of the worst books run through the real semantic ingest.
  The earlier checks each stopped one stage short of the shipped files, and
  this one starts from the parsed entries: a word-by-word comparison of each
  diary's text with its entries found the two parser losses below.
- **An audit of every diary parse.** `make audit-diaries` checks Pepys,
  both Evelyn volumes and Boswell: dates inside each diary's span, no date
  repeated or running backwards unless the text prints it so (each such
  case is recorded with its reason), and no paragraph starting with a day
  marker left inside another entry. Pepys is also checked against the
  calendar (every day from 1 January 1660 to 31 May 1669 has an entry or a
  recorded reason for having none) and Boswell's weekdays against 1773. It
  writes each audited entry list (date, source line, content hash) to
  `entries.audit.tsv` beside the diary, and `tests/test_diary_audit.py`
  fails when a parse no longer matches. Run against the old parsers, the
  audit reports 53 unexplained Pepys gaps, 50 missed Pepys day markers and
  10 missed Evelyn entries.
- **A check that the diary chunks keep all the text.** After chunking,
  each entry's chunks, read in order, must give back the parsed entry;
  only pieces under ten characters ("To bed.") may be missing, which
  diary-kg drops as fragments. `gutenkg chunk-diaries` fails a diary
  whose chunks lose or reorder text, and `make audit-diaries` and
  `tests/test_diary_audit.py` check the same on a chunked corpus. Run
  against the last build, it fails 2,931 of 3,411 Pepys entries.

### Changed

- **doc-kg 0.32.1** (lock, Dockerfile and floor). Its chunker dropped any
  piece under 50 characters: closing lines of diary entries ("So to supper,
  prayers, and bed.") and plays' one-line speeches, each under its own
  speaker heading (The House of Atreus lost 6.8% of its text from its
  chunks). Short pieces now join a neighbor. The whole corpus must be
  rebuilt for this to take effect.
- **diary-kg 0.107.0** (lock, Dockerfile and floor). Its chunker took
  `max_chunks_per_entry=0` as a cap: it kept the first chunk, sorted the
  rest by length and dropped the shortest. The four diaries held 86.96%
  of their parsed text (Pepys 85.03%), and about a quarter of Pepys
  entries came out of order. With 0.107.0 they keep all of it. The
  diaries must be rechunked (`make chunk-diaries`, then
  `make build-diaries`) for this to take effect.

### Fixed

- **The diaries keep their footnotes.** The parser cut every bracketed
  note out of the entries: Wheatley's notes in Pepys, Evelyn's numbered
  footnotes (some with whole letters in them) and Boswell's. Each now stays
  in the entry it annotates; only the bare "[4]" markers go. The diaries'
  text the export check compares grows from 6.64 to 7.05 million characters.
- **Evelyn's and Boswell's openings are entries.** Text before the first
  dated entry was dropped. Evelyn's memoir of his birth, parents and
  boyhood (about 1,900 words) now starts on 31 October 1620, the birth date
  it gives, and its year-only paragraphs ("1623.") before 1632 are filed
  under 1 January of that year: Evelyn Volume 1 has 883 entries, up from
  876. Boswell's narrative from the epigraph after the dedication to the
  first dated day (about 3,500 words: Johnson's character, the letters
  that set up the tour, his arrival) is filed under 14 August 1773, the day
  Johnson reached Edinburgh: 89 entries, up from 88.
- **A heading inside a diary entry no longer hides the text after it.**
  The parser joined "### MEDITATION ON A PUDDING" onto the paragraph that
  follows, and DocKG read the whole line as a heading, so Johnson's essay
  (667 characters) was never indexed. Heading markers inside an entry are
  now removed and their words kept. Four entries change: Evelyn 19 November
  1644 and Boswell 5 September, 17 and 24 October 1773.
- **50 Pepys entries were merged into the day before.** The parser missed
  four ways the text marks a day: Pepys's own 2d, 3d, 22d and 23d (40
  entries), a colon ("27th:", 7), no punctuation ("31st Office day.", 2)
  and a stray space ("21 st.", 1). Among them was the coronation of Charles
  II (22 and 23 April 1661), filed under the 21st. Pepys now parses to
  3,411 entries for the 3,439 days from 1 January 1660 to 31 May 1669; the
  rest are days he covered in one entry, a 13-day gap in October 1668, days
  with no entry. Three days the text misnumbers ("4th." for 14 November
  1661, "10th." for 20 May 1662, a second "5th." for 6 December 1664) are
  corrected from a short list keyed by their opening words. "2d" and "6d" are also
  pence, so the old form counts only at the start of a paragraph. The
  diaries index must be rebuilt for the fix to take effect.
- **10 Evelyn entries were merged into the one before or dropped.** The
  parser missed a weekday before the date ("Sunday 7th July, 1650."), day
  ranges ("9th-16th June, 1700.", "8th to 30th November, 1691.", filed
  under the first day) and a feast before the year ("8th February, Ash
  Wednesday, 1665."). Entries under 10 characters ("8th July, 1669.
  Oxford.", "A fast.") were dropped, as was "29th February, 1671.", a day
  1671 did not have; it is now filed under the 28th. Evelyn now parses to
  876 and 1,436 entries (was 875 and 1,427). Boswell needed no change.

---

_Full changelog: [CHANGELOG.md](CHANGELOG.md)_
