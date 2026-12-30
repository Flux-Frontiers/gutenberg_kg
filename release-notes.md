# Release Notes -- v1.51.0

> Released: 2026-12-30

### Changed

- The worker searches the diaries the way the app does. A question that names
  one diarist searches only that writer's diaries, without the name, and
  keyword matches (BM25) are merged with the embedding matches. Before, the
  worker's diary search used embeddings alone. On 140 blind questions the
  right day is in the top five for 86, from 66, and in the top 12 for 108,
  from 82. The word index is built in memory at startup, in about 0.3 s; no
  rebuild is needed.
- The diary planner is the shared one, `kg_utils.retrieval.diary_plan`. The
  worker keeps its prompts and the names that pick a diary. Plans and picks
  are unchanged. The kgmodule-utils floor is 0.41.0.
- A full `build-corpus` no longer deletes `vectors.sqlite` first.
  kgmodule-utils 0.41.0 shrinks the file when it wipes it.
- The worker image, the lock and the minimum versions move to kg-rag 0.30.1 and
  doc-kg 0.35.1. doc-kg 0.35.1 indexes text without verse numbers in a verse
  document. On this library that is five more passages, all in *The Apocrypha*,
  and they appear at the next `make build-corpus`.
- The lock carries imagewright 0.3.0 and quiltwright 0.17.1.

---

_Full changelog: [CHANGELOG.md](CHANGELOG.md)_
