# Release Notes -- v1.44.2

> Released: 2026-12-10

### Changed

- **The KG pins move to the 2026-12-10 releases:** kg-rag 0.24.0,
  kgmodule-utils 0.35.0, doc-kg 0.31.0 and diary-kg 0.103.0, in the
  `pyproject.toml` floors, the lock and the worker image's build ARGs.
  Nothing else in the lock moved.

### Fixed

- **`export-swift` refuses to run without the corpus.** It reads `corpus/`
  beside the checkout's `src/` for the whitespace between chunks. Run from an
  installed package, that path points into the environment, and the export
  used to skip the gaps silently: 1.44.1 exported that way wrote no
  `gap_after` at all, and Knowledge Press lost text where chunks meet (its
  Macbeth seam test caught it). The export now stops with an error that says
  to run it from the checkout. Exports from the checkout are unchanged.

---

_Full changelog: [CHANGELOG.md](CHANGELOG.md)_
