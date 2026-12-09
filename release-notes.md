# Release Notes -- v1.44.1

> Released: 2026-12-09

### Changed

- **The export and the worker take their embedder from kg_utils.**
  `export_swift` (the golden parity file) and the serve worker imported
  `SentenceTransformerEmbedder` from kg-rag's private `kg_rag._embedders`;
  both now import it from `kg_utils.embedder`, the class that builds the
  corpus vectors. `export-swift` no longer needs the `kgdeps` extra for it.
- **`sentence-transformers` is capped below 6.** It came only through doc-kg
  and kgmodule-utils, which leave it uncapped, so a fresh install resolved
  6.x. The lock is unchanged at 5.7.0.

---

_Full changelog: [CHANGELOG.md](CHANGELOG.md)_
