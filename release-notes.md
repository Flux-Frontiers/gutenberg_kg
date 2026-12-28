# Release Notes -- v1.49.0

> Released: 2026-12-28

### Added

- `analysis/HISTORICAL_EMBEDDING_RECALL_20261227.md`: a survey and measured
  comparison of embedding models for the diaries. On 47 diary questions
  BGE-small put the right day in the top ten for 34 and Arctic-Embed-m-v1.5
  for 38 to 40. It recommends no model change yet. The dev group gains
  `datasets`, `einops` and `nltk` for its scripts.

### Changed

- `build-corpus` embeds chunks and sections only, the two kinds the worker and
  the app search. Topics, entities, keywords and documents stay in the graph
  but no longer get vectors, which were 47% of the bundle's vector store and
  never read by either. Worker and app search results do not change. The
  local tools that call `DocKG.query` with no kind filter (`gutenkg imagine`,
  the `gutenkg` MCP server) now seed on chunks and sections only and return
  different passages. Takes effect at the next full build; `--update` on an
  older bundle prunes the unused vectors.
- KG pins: doc-kg 0.34.0, diary-kg 0.109.0, kg-rag floor 0.30.0. With
  diary-kg 0.109.0, `build-diaries` embeds chunks only; an existing diary
  index shrinks when rebuilt with `--force`.

### Fixed

- A full `build-corpus` writes a fresh `vectors.sqlite`. It used to drop the
  tables inside the old file, and SQLite keeps a file's size when tables are
  dropped, so a build that wrote fewer vectors left the difference as empty
  space: 581 MB of a 1.33 GB file after the change above. `--update` still
  writes into the existing file. Restart anything that has the bundle open
  after a full build.

---

_Full changelog: [CHANGELOG.md](CHANGELOG.md)_
