# Release Notes -- v1.44.0

> Released: 2026-12-03

### Added

- **Sugar maple and Douglas fir.** American literature now grows sugar maples
  and natural history Douglas firs, as in the Knowledge Press web forest. Both
  have their own leaf outline and bark (ambientCG Bark 011; Poly Haven
  `pine_bark`, CC0). Needs kgmodule-utils 0.33.0, now the floor.
- **`scripts/forest_table.py`** writes the genre map and leaf outlines as JSON,
  the fixture the web forest's parity test checks its own copies against.

### Changed

- **Leaf outlines synced with the web forest.** The fir spray is six pointed
  needles a side (was twelve blunt ones), pine needles have three points (were
  four), and the oak leaf keeps its sharp lobes (was smoothed). Hero trees now
  carry the leaves the web forest draws.
- **One Poetry writes `poetry.lock`: 2.4.3.** `pyproject.toml` sets
  `requires-poetry = "==2.4.3"`, and every CI `snok/install-poetry` step pins
  the same version (they were unpinned). Poetry 2.5.x drops part of the
  nvidia markers; an older one rewrites the lock. `tests/test_lock_markers.py`
  now also fails when the lock header or a CI pin disagrees with
  `requires-poetry`, and the release skill checks the Poetry version before
  any relock.
- **kg-rag floor 0.21.0 and diary-kg floor 0.101.1**, with the lock and the
  worker image's `KG_RAG_VERSION` and `DIARY_KG_VERSION` moved to match.

### Fixed

- **A request's `image_backend` override reads the environment like the
  default does.** The worker built the override's config by hand, dropping
  `IMAGE_STEPS` (it rendered at 4) and the `GUTENKG_IMAGE_ENDPOINT` fallback.
  It now starts from `imagewright.image_config_from_env()`, reuses the default
  synthesizer when the request names its backend, and clears `IMAGE_MODEL` on
  a switch. The logic moved to `serve/image_backends.py`
  (`image_synth_for_backend`), which loads no indices, so it is now tested.

---

_Full changelog: [CHANGELOG.md](CHANGELOG.md)_
