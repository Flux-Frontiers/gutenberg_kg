# Release Notes -- v1.46.2

> Released: 2026-12-22

### Fixed

- **Answers get diary dates right more often.** The answer model now sees the
  date of each diary passage it is given, from kgmodule-utils 0.39.1 (lock,
  Dockerfile and floor). Before, it had only the text, and could give the
  coronation of Charles II as 1681 from passages dated 1661. Search and the
  indexes do not change.
- **The worker image no longer carries the app's Swift packs.**
  `.dockerignore` left out old `bundles/*/swift-*` copies but not
  `bundles/*/swift` itself, so `COPY bundles/` took the current packs
  (772 MB) into the image. The worker never reads them.

### Changed

- **The corpus counts are from the 1.46.1 rebuild:** 265 works, 1,400,798
  nodes and 5,501,163 edges. The diaries grew to 98,326 nodes, because the
  build keeps the text and footnotes that earlier ones dropped.

### Security

- **transformers 5.27.1** (lock). 5.24.0 carried GHSA-p9cj-vqc4-6qf6 (high):
  `transformers serve` could be made to load another model and run its
  code. Nothing here runs `transformers serve`; transformers comes in only
  through sentence-transformers for embedding, and 5.27.1 gives the same
  vectors as 5.24.0, so built indexes stay valid. It adds `kernels` and
  `tomlkit` as dependencies.

---

_Full changelog: [CHANGELOG.md](CHANGELOG.md)_
