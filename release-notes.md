# Release Notes -- v1.48.0

> Released: 2026-12-27

### Added

- **`scripts/bench_moot_models.py` compares models as moot speakers.** Each
  model holds the same six moots, and the report gives its speed, load time
  and memory, and how many first-draft quotes were exact, nearly right, the
  other book's words or invented. First drafts matter because a finished moot
  has already retried and corrected its quotes. `docs/MODELS.md` has the first
  results.
- **gutenberg-kg is on PyPI**, from 1.47.1: `pip install gutenberg-kg`. The
  release workflow publishes each tag's files, and can publish an existing
  release when started by hand.
- **A Claude Code and Codex plugin, `gutenkg`.** It starts the MCP server for
  the open project and carries the skill. `gutenkg mcp --write-plugin plugin`
  generates it, and a test fails when it is stale. The lock moves to
  kgmodule-utils 0.40.0, which writes the Codex files, and so does the worker
  image's pin. The repo's own `gutenkg` entry leaves `.mcp.json`.

### Changed

- **Moots default to Qwen4 on Macs of 48 GB or more, and to Gemma 4 12B
  below that.** On an M4 Pro, Qwen4-35B-A3B took 6.8 s a turn against 28.6 s
  for Qwen3.8-27B-4bit, the old default, and quoted as accurately. Gemma left
  31% of turns ungrounded against 73% for Qwen3 8B, the old small-Mac choice;
  it has not been measured on a small Mac. `make models` now downloads and
  tests the moot model as well as the answer model, and always names it in
  `MOOT_MODEL`. An empty `MOOT_MODEL` means `Qwen4-35B-A3B-oQ4e-mtp`. An existing
  `docker/.env` that names a moot model keeps it until `make models` is run;
  on a Mac under 48 GB with `MOOT_MODEL` empty, run `make models`.
- **`make models` picks Qwen4 to write answers on Macs of 48 GB or more**, in
  place of Qwen3.6-35B-A3B. One model, `Qwen4-35B-A3B-oQ4e-mtp` (35.2 GB), now
  does both jobs there.
- **`make models` picks Qwen3 8B to write answers on Macs of 32-36 GB**, in
  place of Qwen3.8-27B-4bit. On 44 dated diary questions both found the right
  day 35 times, and the 27B took 2.5 times as long to answer.
- **A tree's height shows its book's size, as in the web and app forests.** The
  Python layout now uses their power law instead of a logarithm. The smallest
  book stands 9 units tall instead of 23, and the tallest is still 45.
- **The image server unloads FLUX after five idle minutes on every Mac.**
  `make models` set `IMAGE_IDLE_UNLOAD_S=300` only up to 24 GB, and larger Macs
  kept the model in memory until a restart. Reloading is cheap: a picture took
  1.6 s after an unload against 1.2 s before on an M5 Max, and 8.1 s against
  7.4 s on an M4 Pro. An existing Mac needs `make models`, then
  `make image-agent-install`.
- **The lock and the worker image** move to kg-rag 0.30.0, doc-kg 0.33.0 and
  diary-kg 0.108.1. The kgmodule-utils minimum rises to 0.40.0, which the
  `gutenkg` plugin needs.

### Fixed

- The README banner uses absolute URLs, so it also shows on PyPI.

---

_Full changelog: [CHANGELOG.md](CHANGELOG.md)_
