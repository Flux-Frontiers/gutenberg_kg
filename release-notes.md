# Release Notes -- v1.47.0

> Released: 2026-12-24

### Changed

- **Editor's notes in the diaries are read but not searched.** `export-swift`
  follows the square brackets through each diary day and marks a passage that
  is nine-tenths or more note (`passages.editor_note`): 1,131 of 34,747. A
  marked passage has no vector and no row in the word index, and stays in the
  pack for the reader. Notes are in modern words, so they came before the
  diary: 14 of the first 20 passages for "the coronation of Charles II". The
  36 days whose brackets do not pair are left as they were. The worker's own
  diary search is unchanged. Needs a new export; no index is rebuilt.
- **The on-device guide describes the `editor_note` column** (#333), in "The
  pack schema" of `docs/ON_DEVICE.md`.
- **kg-rag 0.28.0.** The floor, the lock and the worker image's pin move from
  0.27.0.

### Fixed

- **Long diary days read in order.** A day of more than ten parts was joined
  in name order, so part 10 came before part 2: 160 of the 5,814 days in the
  four diaries. The worker's reader and `export-web-books` now put the parts
  in number order. The indexes do not need a rebuild; the web books need a
  new export.

---

_Full changelog: [CHANGELOG.md](CHANGELOG.md)_
