# Release Notes -- v1.50.0

> Released: 2026-12-29

### Added

- *The Apocrypha* (King James Version, #124). All 15 books and their 5,705
  verses are in the verse index. The converter missed three headings, and two
  books had no `chapter:verse` numbers, which the verse chunker skips without
  a warning; both were corrected in the text and noted in its `reference.md`.
  No wording was changed. The corpus holds 265 books.
- `gutenkg export-swift --verify` scores 58 labeled questions and reports how
  many put a right passage in the top 10. `labeled_queries.py` holds 47 diary
  questions, each with the day or days that answer it, and 11 of the golden
  queries, each with the book that answers it. The result goes under
  `relevance` in `manifest.json`. It is a report and fails nothing. A question
  whose diary or book is not in the packs is skipped.
- `gutenkg chunk-diaries --search-notes`, or `make build-diaries
  SEARCH_NOTES=1`, leaves the editor's notes in the entry text so they are
  searched too. `.diary_notes.json` records the choice, and `export-swift`
  then marks no passage as a note. It is a build option because a note that
  can be searched needs a vector in every store: it takes effect at the next
  rebuild and export.
- `search_pack` takes `author`, the scope the app uses for a question that
  names one diarist.

### Changed

- **Editor's notes stay in a diary for the reader and are no longer searched.**
  The parser follows the square brackets through each dated entry and takes
  out every note of 40 characters or more, and every Footnote, Sidenote and
  Illustration: 877 in Pepys, 467 in Evelyn, 117 in Boswell. Only the
  diarist's own text is split, embedded and searched. The notes go to
  `.diary_notes.json`, copied into `.diarykg/notes.json`; `export-swift` and
  the worker's diary reader put each one back as a paragraph of its own after
  the passage it was cut from. No searchable passage then holds a note (857
  did). Five entries whose brackets do not pair are corrected by a table; a
  new one fails the parse. No model is involved. Needs the four diaries
  rebuilt and a new export. Of 47 test questions the right day is in the first
  ten for 29, against 32 with the notes searched as they are in 1.49.0
  (measured 2026-12-24).
- KG pins: doc-kg 0.35.0. A chunk or section over 1,024 characters is now
  embedded whole, in overlapping windows, where only its first 1,024
  characters were before. Takes effect at the next full `build-corpus`; 3,245
  of 380,901 book chunks get a new vector, and the few diary chunks that long.
- KG pins: kgmodule-utils 0.41.0, in the lock and the worker Dockerfile.

### Removed

- *The Quran* (Rodwell translation, #2800). The edition mixes the translator's
  preface and notes with the verses, and search returned them as the book's
  own text. The golden query about it is now "What does Confucius say about
  filial piety?".

### Fixed

- **The transcriber's lists of quotable lines are no longer part of Pepys.**
  Each year ended with an "ETEXT EDITOR'S BOOKMARKS" list that joined 31
  December, so a search for a famous line found that day.
- **Text after a date that cannot be is kept.** "31st, Sir Richard Stayner..."
  inside the entry for 20 February 1662 opened a day that does not exist, and
  the text was dropped.
- `gutenkg snapshot save` says when nothing changed and nothing was saved. It
  would have failed with an `AttributeError` once kgmodule-utils 0.41 returns
  no path for an unchanged snapshot.

---

_Full changelog: [CHANGELOG.md](CHANGELOG.md)_
