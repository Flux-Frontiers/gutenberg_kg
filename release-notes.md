# Release Notes -- v1.47.1

> Released: 2026-12-26

### Changed

- **The worker's guide prompt matches The Knowledge Press 2.2.1.**
  `GUIDE_SYSTEM` takes the app's new text: answer first, gather the details by
  subject, never copy a passage's label, and give dates only when the reader
  asks when. Answers are about a quarter shorter on both worker models.
- **The worker's diary search no longer trusts the model's guess at a date.**
  The answer model used to guess the dates a question was about, and the
  search looked only inside them, so a wrong guess hid the right day. Now the
  search without dates and the search inside the guess are woven into one
  list of 40 entries, the model sees each entry with the date it was written
  and picks those that answer, and the picked days lead the results. On 44
  questions with known dates the right day reached the first 12 passages for
  35 with Qwen3 8B (24 before) and 37 with Qwen4 35B (32 before). The pick
  adds about 3 seconds, only to questions that name a diarist or a date.

---

_Full changelog: [CHANGELOG.md](CHANGELOG.md)_
