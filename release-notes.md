# Release Notes -- v1.45.0

> Released: 2026-12-12

### Added

- **`make scan-image`** lists the image's known vulnerabilities that have a
  fix, with Docker Scout. It is now a step before and after every publish
  (`docs/INSTALLATION.md`).
- **`make check-models`** reports whether the models `docker/.env` names are on
  this Mac. `make up`, `make run` and `make chat` run it first and stop when
  oMLX is running without a configured model. Before, the worker started
  normally and then failed on the first answer or picture.
  `SKIP_MODEL_CHECK=1` skips it.
- **`docs/MODELS.md`** lists every model the project uses: text, moot, image,
  embedding and spaCy. `scripts/check_pins.py` fails when a default is missing
  from it.
- **Five deciduous species have leaves and bark:** ginkgo, European larch,
  common fig, European beech and copper beech (`leafshapes.LEAF_SHAPES`,
  `assets/bark/`). Their habits come from kgmodule-utils 0.36.0, now the
  floor.

### Changed

- **Seven genres change trees** (`treegeom.GENRE_SPECIES`), so every
  genre's tree is deciduous: science fiction a ginkgo (was silver fir),
  natural history a larch (was Douglas fir), ancient-classical a fig and
  sacred texts a London plane (both were stone pine), horror a copper beech
  and German literature a beech (both were blackthorn), and Spanish
  literature a fig (was London plane).
  The four replaced species keep their leaves and bark.
- **kg-rag 0.25.0 and kgmodule-utils 0.36.0** are the new floors, in
  `pyproject.toml`, the lock and the worker image.
- **`make models` also downloads the FLUX image model** (4.6 GB) unless it is
  cached or `IMAGES=openai` is given.
- **`make publish-worker-image` builds without the cache**, so a cached layer cannot
  keep old Debian or Python packages in a published image.

### Security

- **The worker image takes its Debian and Python security fixes.** The build
  now upgrades the base image's packages, and gets torch's dependencies from
  PyPI. The PyTorch index had supplied old copies of filelock and setuptools.

---

_Full changelog: [CHANGELOG.md](CHANGELOG.md)_
