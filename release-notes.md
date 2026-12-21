# Release Notes -- v1.46.0

> Released: 2026-12-21

### Added

- **Diary questions find the entries they ask about.** When an answer is
  requested, the answer model first turns the question into a date range and
  a few phrases in period wording, and a named diarist (Pepys, Evelyn,
  Boswell or Johnson) limits the search to that diary. "What did Pepys see
  during the Great Fire of London?" now returns his September 1666 entries
  instead of fireworks and *The War of the Worlds*. These hits keep their
  rank in `corpus="all"` results. Search-only queries are unchanged, and
  each answered query gets one extra model call of about 1 s.

### Changed

- **diary-kg 0.106.1** (lock, Dockerfile and floor). Its text-diary indices no
  longer embed each entry's front matter and topics line, so the first chunk
  of every entry is searchable again. Rebuild the diary indices to pick it up.
- **The KG pins move as a set:** kgmodule-utils 0.39.0, kg-rag 0.27.0 and
  doc-kg 0.32.0 in the lock and the Dockerfile. With kgmodule-utils 0.38.0
  the MCP server starts without a graph and reports a missing bundle on the
  first tool call.
- The `gutenkg` Claude Code skill moved to `plugin/skills/gutenkg/`.
  `.claude/skills/gutenkg` is now a symlink to it, and the generated
  `plugin/.mcp.json` is tracked.
- **`make pull-worker-image RUNTIME=apple` downloads half as much,** about 3 GB.
  It now asks for `linux/arm64` only; Apple's `container image pull` fetches
  every platform by default. Docker already fetched one.
- **`docs/INSTALLATION.md` explains a changed oMLX key:** update `docker/.env`
  too, and how to spot a mismatch.
- **`gutenkg imagine` and the MCP image tools rewrite with the answer
  model.** The rewrite now goes through the same synthesizer as written
  answers and the worker: `SYNTH_*`/`VLLM_*` set its server, model and key.
  Before, it read its own endpoint and model variables and sent no API key.

### Removed

- **`GUTENKG_VLM_ENDPOINT` and `GUTENKG_VLM_MODEL`.** Set `VLLM_ENDPOINT_URL`
  and `VLLM_MODEL` (or `SYNTH_ENDPOINT` and `SYNTH_MODEL`) instead.

---

_Full changelog: [CHANGELOG.md](CHANGELOG.md)_
