# Installation

This guide covers everything needed to install, build, and run GutenbergKG — both the **CLI workflow** (build and query the corpus directly) and the **Docker workflow** (run the corpus behind a query worker and chat UI).

> **TL;DR** — Run `make bootstrap` (preview with `make bootstrap DRY_RUN=1`). It checks the requirements, installs what is missing and fetches the local models. Then, for the CLI: `gutenkg ingest --force-build`. For Docker: `make pull-worker-image && make up`, or `make build-corpus && make build && make up` to build it yourself. Querying needs no LLM. Synthesis and image generation need a backend: a local one (oMLX or Ollama for text, FLUX or SDXL for images) **or** an `OPENAI_API_KEY`, which covers both with nothing else installed.

> **Just want to read?** The [Knowledge Press Forest](https://flux-frontiers.github.io/knowledge_press/) runs in the browser with nothing to install. The Knowledge Press app for iPhone, iPad and Mac is on the [App Store](https://apps.apple.com/us/app/the-knowledge-press/id6812116080). Both live in the [knowledge_press](https://github.com/Flux-Frontiers/knowledge_press) repo; see [Knowledge Press apps](KNOWLEDGE_PRESS.md).

---

## Quick start: `make bootstrap`

One command takes a fresh clone to a working install. It uses only the system `python3`, so it runs before Poetry or the venv exist:

```bash
make bootstrap DRY_RUN=1     # report what is present and what it would do; changes nothing
make bootstrap               # do it, asking before each install
make bootstrap YES=1         # do it without asking
make bootstrap PROVIDER=omlx # also set up an LLM provider: omlx | openai | anthropic | none
```

No `make` yet? Run the script directly: `python3 scripts/bootstrap.py --dry-run`.

It walks the [requirements](#requirements) in order:

| Step | Present | Missing |
|---|---|---|
| Python 3.12 or 3.13 | reports the version | reports it and how to install it; never installs Python |
| Poetry 2.x | reports the version | installs it with `pipx` if you have it, else the [official installer](https://python-poetry.org/docs/#installation), after you confirm |
| GNU Make | reports it | warns; only the build and run targets need it |
| Docker or Apple `container` | reports it, and whether the Docker daemon is up | warns; on Apple Silicon with macOS 26 or later offers `make setup RUNTIME=apple` |
| Python dependencies | `poetry install --extras "kgdeps viz viz3d mcp"` (safe to re-run); refused while a virtualenv other than `.venv` is active, since Poetry would install into it | |
| Local models | `gutenkg init` fetches the spaCy and embedder models | |
| `docker/.env` | left unchanged | copied from `docker/.env.example` |
| LLM and image backends | reports oMLX, Ollama and whether an OpenAI key is set | reports only |
| LLM provider | sets up the one chosen with `PROVIDER=`, or asked for on a terminal (see below) | with no choice, says how to make one |

The provider step backs up `docker/.env` before it changes it, and never prints a key:

- `omlx` (Apple Silicon): checks that oMLX is installed and running, offering to open the app; that the port oMLX listens on matches `VLLM_ENDPOINT_URL`; and that `VLLM_API_KEY` is oMLX's key, offering to copy it in. Then it runs `scripts/setup_models.py` (as `make models` does, without pulling the worker image) to fetch and test the model for this Mac's memory.
- `openai` or `anthropic`: asks for the key when `docker/.env` has none, checks it against the provider's model list (no tokens spent) and writes it. A rejected key is not written.
- `none`: nothing to set up; querying the corpus needs no LLM.

`YES=1` and runs off a terminal never pick a provider; pass `PROVIDER=` for that. Ollama is not set up here yet; see [Ollama](#ollama-cross-platform).

Options: `DEV=1` also installs the contributor toolchain (`--with dev` and the `image` and `pov` extras), and `CLI_ONLY=1` skips the container check. With `DRY_RUN=1` the only command that runs is the read-only `gutenkg init --check`, and only when the venv already exists.

It exits `1` when a requirement is missing that it cannot or did not install, or when the chosen provider could not be set up, and `0` otherwise. It ends by printing the next command and does not run it: building the corpus takes 30-45 minutes, and `make pull-worker-image` skips that.

---

## Requirements

| | Required for | Version | Notes |
|---|---|---|---|
| **Python** | everything | 3.12 or 3.13 (`>=3.12,<3.14`) | 3.14 not yet supported. `uv python install 3.12` is the easiest route and needs no Homebrew; see [Using a uv-managed Python](#using-a-uv-managed-python) |
| **[Poetry](https://python-poetry.org/)** | CLI workflow | 2.x | dependency management + virtual env |
| **[GNU Make](https://www.gnu.org/software/make/)** | build/run targets | any | drives `build-corpus`, `build`, `run`, `chat`, `up` |
| **[Docker](https://docs.docker.com/get-docker/)** | container workflow | Engine 24+, Compose v2 | `docker compose` (v2 syntax, not `docker-compose`) — or Apple's [`container`](https://github.com/apple/container) CLI on macOS 26 via `make … RUNTIME=apple` (see [APPLE_CONTAINERS.md](APPLE_CONTAINERS.md)) |
| **LLM backend** | synthesis + image generation *(optional)* | — | Local: [oMLX](https://omlx.ai) on Apple Silicon, or [Ollama](https://ollama.com) cross-platform, plus a local image server. Cloud: an `OPENAI_API_KEY` alone, nothing installed (see the OpenAI section below), or an `ANTHROPIC_API_KEY` for synthesis only |

### Do I need an LLM?

**No — not to query the corpus.** The knowledge graph and vector index answer semantic queries deterministically on their own. A backend is only required for the two optional layers:

- **Synthesis** — summarizing and comparing retrieved passages (`kgrag synthesize`, chat UI).
- **Image generation** — rendering a scene from a passage (chat UI's *Render response*, the apps, `gutenkg imagine`).

Each layer has a local and a cloud route, and you can mix them:

| | Local | Cloud |
|---|---|---|
| Synthesis | oMLX (Apple Silicon, recommended) or Ollama (macOS, Linux, Windows) | OpenAI, with `OPENAI_API_KEY`, or Anthropic, with `ANTHROPIC_API_KEY` |
| Image generation | FLUX.2 (`make image-server`) or SDXL-Lightning (`make sdxl-server`) | OpenAI `gpt-image-1`, with `OPENAI_API_KEY` |

With `OPENAI_API_KEY` set in `docker/.env`, the worker and chat UI generate images with no image server and no local model. The `gutenkg imagine` CLI is the exception: it always calls an image server, so it still needs FLUX or SDXL running.

### Platform notes

- **Apple Silicon (M-series)** is the primary target. The full corpus rebuilds in ~30 min on an M5 Max, ~45 min on a Mac mini M4. oMLX is Apple-Silicon-only. FLUX.2-Klein needs Apple Silicon or Linux with CUDA 13.
- **Linux / Windows** — the CLI and Docker query/synthesis workflows run anywhere Python 3.12+ and Docker run; use Ollama or OpenAI for synthesis. For images, SDXL-Lightning runs on any host (slowly on CPU) and OpenAI needs no host support at all.

---

## CLI workflow

### 1. Clone and install

```bash
git clone https://github.com/Flux-Frontiers/gutenberg_kg
cd gutenberg_kg
poetry install --extras "kgdeps viz viz3d mcp"
gutenkg --help
```

That set is the **recommended default** — everything except dev tooling (KG integrations, visualisation, and the MCP server). A bare `poetry install` gives you the core runtime only; layer in individual extras if you want a leaner install:

| Extra | Installs | Install with |
|---|---|---|
| `kgdeps` | kg-rag (doc-kg and diary-kg are core dependencies, always installed) | `poetry install --extras kgdeps` |
| `viz` | plotly (2-D growth timeline) | `poetry install --extras viz` |
| `viz3d` | pyvista, PyQt5, kgmodule-utils, quiltwright (3-D visualiser + light-field quilts) | `poetry install --extras viz3d` |
| `mcp` | kgmodule-utils[mcp], structlog (MCP server, `gutenkg mcp`) | `poetry install --extras mcp` |
| `chat` | streamlit, httpx, watchdog (reading-room UI) | `poetry install --extras chat` |
| `pov` | quiltwright povgen, kgmodule-utils NumPy-only geometry (analytic POV-Ray output, `gutenkg pov`) — deliberately no PyVista/Qt/GL, so a headless box can install it alone | `poetry install --extras pov` |
| *(none)* | core runtime only | `poetry install` |
| *(everything)* | every extra above | `poetry install --all-extras` |

Dev tooling (pytest, ruff, ty, pre-commit) is **not an extra** — it lives in the *optional* Poetry `dev` group, so it stays out of the published wheel metadata and a bare `poetry install` stays core-runtime-only. `pycode-kg` is in no group at all: this repo *runs* the `pycodekg` CLI and its MCP server but imports neither, so it is a global tool resolved from `PATH`, not a dependency (the `kg` group that once held it is gone). There is no `.[dev]` to pip-install; development needs Poetry. Contributors who want the test/lint toolchain, matching every extra CI's own jobs install:

```bash
poetry install --with dev --extras "kgdeps viz viz3d mcp pov"   # or --with dev --all-extras
pre-commit install
```

`--with dev` alone covers `ruff` and `ty`, but the `pov` extra decides what the local `ty`/`pytest` pre-commit hooks actually check, and dropping it silently narrows what runs locally versus what CI runs on the same command:

- **`pov`** — `tests/test_povscene.py` imports `gutenberg_kg.povscene`, which imports `quiltwright.povgen` at module scope, so without it `pytest` aborts during *collection* rather than skipping. CI's test job runs `poetry install --with dev --extras pov` for this. It matters for `ty` too, not just `pytest`: CI's type-check job installs `--extras pov` specifically because an unresolved import is not a type error, so `ty` reported "All checks passed" on `swept_scene(instance_index=<ndarray>)` sitting against a `Sequence[int]` parameter until the extra made the signature visible. Installing `viz3d` already pulls `quiltwright` transitively and happens to satisfy this too — but `pov` is what CI actually names, and a leaner setup that skips `viz3d` (a real path: `pov` explicitly needs no PyVista/Qt/GL) needs it named explicitly.

The other extras only turn optional-feature tests from skipped into run.

> **Watch for a stale venv.** Because the `dev` group is *optional*, a plain `poetry install` in an existing checkout leaves `.venv` without pytest/ruff/ty — and `poetry run pytest` then silently falls through to whatever `pytest` is on your `PATH`, which fails with confusing `ModuleNotFoundError`s. `ls .venv/bin/pytest` to check; re-run the command above to fix.

> **Note** — there are no `full` / `all` aggregate extras. They existed until they were found to be the reason `poetry lock` took over eight minutes: re-listing a package inside an aggregate makes it a second declaration under different markers, and poetry resolves that by throwing away the whole resolution and restarting. Dropping them took a lock from 503s to 11s. Name the extras you want, or use `--all-extras`.

Prefer a plain venv + pip? The same extras work with pip:

```bash
python -m venv .venv
source .venv/bin/activate          # Windows: .venv\Scripts\activate
pip install -e ".[kgdeps,viz,viz3d,mcp]"      # dev tooling is poetry-only: poetry install --with dev
```

#### Using a uv-managed Python

[uv](https://docs.astral.sh/uv/) can supply the interpreter itself: a standalone CPython in `~/.local/share/uv/python`, with `python3.12` linked into `~/.local/bin`. It does not depend on Homebrew, and the image-server venvs already use it when uv is installed (see [Image generation (local)](#image-generation-local)). Poetry still builds `.venv` in the repo (`poetry.toml` sets `in-project = true`); only the interpreter it points at lives under uv.

```bash
uv python install 3.12
rm -rf .venv                     # poetry env use keeps an existing 3.12 venv as is
poetry env use "$(uv python find 3.12 --managed-python --system)"
poetry install --extras "kgdeps viz viz3d mcp"   # or the contributor command above
.venv/bin/gutenkg init           # the spaCy model lives in .venv, so fetch it again
```

`--system` matters: without it `uv python find` returns the project's own `.venv/bin/python3` first. Run this with no virtualenv active (`deactivate`); with `VIRTUAL_ENV` still pointing at the removed `.venv`, `poetry env use` fails with `No such file or directory: 'python'`. Removing that uv Python later (`uv python uninstall 3.12`) breaks every venv built on it until it is rebuilt, exactly as removing a Homebrew Python would.

### 2. Build the knowledge graph

The graph indices are **not committed to git** — they're local build artifacts. Rebuild them from the source Markdown:

```bash
gutenkg ingest --force-build
```

> **Expect 30–45 minutes** for a full rebuild on Apple Silicon (M5 Max ~30 min, Mac mini M4 ~45 min). Individual genres take 30 seconds to 5 minutes.

### 3. Query

```bash
# Semantic search across the locally ingested corpus
gutenkg query "the nature of justice"

# Semantic search within a local genre corpus
gutenkg query "characters who seek revenge" --corpus gutenberg-russian-literature
```

The full command reference is in [`CHEATSHEET.md`](CHEATSHEET.md); pipeline internals are in [`DOWNLOAD_PIPELINE.md`](DOWNLOAD_PIPELINE.md).

---

## Docker workflow

The Docker image extends a KGRAG worker base image with a pre-built corpus bundle (DocKG + DiaryKG indices) baked in. Because the bundle is generated locally, you need the CLI installed first.

### 1. Install the CLI and build the bundle

```bash
git clone https://github.com/Flux-Frontiers/gutenberg_kg
cd gutenberg_kg
poetry install --extras "kgdeps viz viz3d mcp"

make build-corpus      # builds DiaryKG indices, then bundles DocKG + diaries (~24 min)
```

`make build-corpus` runs `make build-diaries` first (a prerequisite), then `gutenkg build-corpus`, producing `bundles/gutenberg-all/` (gitignored). `make build-diaries` in turn depends on `make chunk-diaries`, which reconstructs each diary's git-ignored `.diary/` chunk corpus from the committed `<book>.md` — so a fresh clone needs no extra steps. (The chunker uses spaCy; `make bootstrap`, or `gutenkg init` on its own, fetches that model and the embedder.)

### 2. Build the image and bring up the stack

```bash
make build             # docker build -f docker/Dockerfile -t corpus-gutenberg:latest .
make up                # worker (:8000) + chat UI (:8501) + an image server
```

`make up` picks the image backend that this host can actually run: **FLUX** on
`:8090` where mflux is supported (Apple Silicon, or a CUDA 13 Linux box), and
**SDXL-Lightning** on `:8091` everywhere else. Override with
`make up IMAGE_BACKEND=flux|sdxl`. Image generation is optional either way — if
the server fails to start, the worker and chat UI stay up and only the chat UI's
*Render response* button is affected.

`make build` then `make up` is the recommended happy path — it bakes the bundle into the image and brings up the full stack in one command. Fire a one-shot query against the running worker:

```bash
make query Q="What is justice according to Plato?"
```

### Pull a published image instead of building

Steps 1 and 2 build the corpus bundle and the image locally, which takes a
while. A published image skips both:

```bash
make pull-worker-image        # pulls docker.io/egsuchanek/corpus-gutenberg:latest, tags it corpus-gutenberg:latest
make up
```

The image is multi-arch (`linux/amd64` and `linux/arm64`), so it runs on Apple
Silicon and on x86 Linux or Windows, under Docker or Apple `container`
(`RUNTIME=apple`). Nothing in it depends on the runtime or holds a key; endpoints
and keys come from `docker/.env` when the container starts. Use another
registry with `REGISTRY_IMAGE=...`.

The download is about 3 GB, most of it the corpus bundle. Both runtimes fetch
only the platform this machine runs. With Apple's tool the Makefile asks for
that: a plain `container image pull` fetches both platforms, about 6 GB.

#### Publishing the worker image (maintainers)

`make publish-worker-image` builds every platform in `PLATFORMS` (default
`linux/amd64,linux/arm64`) and pushes one image index to `REGISTRY_IMAGE`. The
image carries the whole corpus bundle, about 2.2 GB compressed per platform.
The two bundle layers hold the same files but differ in bytes, so the registry
stores both.

Publish with Docker:

```bash
make build-corpus                        # if books were added; after text edits, make refresh-text
make publish-worker-image RUNTIME=docker
```

**The security scan is part of every publish.** Dependabot reads the lock
file, not the image, so it cannot see the Debian packages or anything `pip`
resolves during the build.

1. Build the image without the cache, and scan it:

   ```bash
   make rebuild
   make scan-image
   ```

2. Fix every finding in the Dockerfile and repeat step 1. The scan lists only
   vulnerabilities that have a fix. One is a known false alarm: `pip` lists an
   old setuptools among its bundled packages, but does not include the
   vulnerable module.
3. Start the image and run a few searches.
4. Publish with `make publish-worker-image RUNTIME=docker`. It also builds without the cache, because
   a cached layer keeps the old packages.
5. Scan what was pushed, on both platforms:

   ```bash
   make scan-image SCAN_IMAGE=registry://docker.io/egsuchanek/corpus-gutenberg:latest
   ```

   The publish resolves packages again, so it can differ from step 1. If
   the scan finds something to fix, fix it and publish again.

Docker Desktop already holds the Docker Hub login (browser sign-in), and a
`docker-container` buildx builder named `gutenkg-multiarch` is created on
first use. Its amd64 half is emulated, so the build is slow.

The amd64 half needs Rosetta, not QEMU. Under QEMU, Python crashes while
loading torch in the step that pre-downloads the embedding model, before any
download starts:

```text
qemu: uncaught target signal 11 (Segmentation fault) - core dumped
... did not complete successfully: exit code: 139
```

Before publishing:

- In Docker Desktop > Settings > General, turn on "Use Rosetta for x86_64/amd64
  emulation on Apple Silicon". It can be on and still not in use: on
  2026-11-17 it was on, but after a Docker Desktop restart amd64 ran under
  QEMU. Turning it off, applying, then on again and applying fixed it.
- Check which emulator handles amd64:

  ```bash
  docker run --rm --privileged alpine sh -c \
    'mount -t binfmt_misc binfmt_misc /proc/sys/fs/binfmt_misc 2>/dev/null; ls /proc/sys/fs/binfmt_misc'
  ```

  A `rosetta` entry means Rosetta. An `x86_64` entry pointing at
  `/usr/bin/qemu-x86_64` with no `rosetta` entry means QEMU, and the build will
  crash.
- Give Docker Desktop at least 12 GB (Settings > Resources). The 1.39.0 image
  was published with 12 GB. The [Small Macs](#small-macs-16-24-gb) advice to
  run Docker at about 4 GB is for serving the worker, not for building it;
  raise it to publish and lower it after.

Each push moves the tag to the new image, and Docker Hub keeps the one it
replaced, untagged, with its own copy of the corpus: about 6 GB per publish.
So after a successful push the target deletes the replaced image
(`scripts/prune_hub_image.py`), through Docker Hub's registry API, which can
delete an image nothing references but cannot list untagged ones. It needs a
Docker Hub personal access token with Read, Write and Delete:

```bash
export DOCKERHUB_USERNAME=<your-docker-hub-user>
export DOCKERHUB_TOKEN=<personal-access-token>
```

Without them the publish still succeeds and prints that the old image was
kept; delete it later under the repository's **Image Management** on
hub.docker.com. To see what a prune would delete without deleting it:
`python3 scripts/prune_hub_image.py prune <image> <old-digest> --dry-run`.

`RUNTIME=apple` builds both platforms faster (Rosetta for amd64), but pushing
from it did not work on 2026-09-24: the upload runs in Apple's background
service, which could not read the registry login from the keychain. If you
try it anyway:

- With two-factor authentication on Docker Hub, the password must be a
  Personal Access Token with Read & Write (Account settings > Personal access
  tokens); the account password is refused.
- Give the username as a flag, one command at a time:
  `container registry login --username <your-docker-hub-user> docker.io`. Pasting several
  lines at the interactive prompt stores the next line as the username.
  `container registry list` shows what was saved.
- A built image can be pushed again without rebuilding:
  `container image push docker.io/egsuchanek/corpus-gutenberg:latest`.
- If a build then fails with `COPY ... not found`, or "transferring context"
  stops well short of the usual ~5.7 GB, the builder VM is wedged from an
  earlier failure: `container builder stop && container builder delete`, then
  build again.

Check the result with `docker buildx imagetools inspect
docker.io/egsuchanek/corpus-gutenberg:latest`; it should list `linux/amd64`
and `linux/arm64`.

### 3. Lighter setups and lifecycle

```bash
make run         # worker only, on http://localhost:8000
make chat        # worker + Streamlit chat UI on http://localhost:8501 (no image server)
make stop        # shut everything down
make logs        # follow worker logs
```

### Make targets reference

| Target | Does |
|---|---|
| `make bootstrap` | check requirements, install what is missing, fetch models; `DRY_RUN=1` reports only, `YES=1` skips the questions, `DEV=1` adds the contributor toolchain, `CLI_ONLY=1` skips the container check |
| `make chunk-diaries` | re-chunk `.diary/` from committed `<book>.md` (always `--force`, so a parser change propagates) |
| `make build-diaries` | rebuild `.diarykg/` indices (depends on `chunk-diaries`; prerequisite for `build-corpus`) |
| `make build-corpus` | rebuild the DocKG + diary bundle (~24 min) |
| `make check-library` | check the built bundle's verse numbers, spacing and word index; runs before every image build |
| `make stale-books` | list books whose text is newer than their index, and a stale bundle |
| `make refresh-text GENRE="..."` | after text changes: force-rebuild those genres' indices, full `build-corpus`, Swift packs, image under every runtime, web catalog |
| `make build` | build the Docker image (bakes the bundle in) |
| `make run` | start the worker on `:8000` |
| `make chat` | start worker + chat UI on `:8501` |
| `make image-server` | start imagewright's FLUX image server on `:8090` (isolated `.venv-image`; needs mflux — see below) |
| `make image-agent-install` | run the FLUX image server as the LaunchAgent `local.gutenkg-image`: starts at login, restarts if it exits (macOS; run `make image-server` once first) |
| `make image-agent-uninstall` | stop the LaunchAgent and remove it |
| `make sdxl-server` | start imagewright's SDXL-Lightning image server on `:8091` (isolated `.venv-sdxl`; runs anywhere) |
| `make sdxl-fetch` | pre-download the SDXL weights (~7 GB) without starting the server |
| `make up` | start everything (worker + chat + whichever image server this host supports) |
| `make query Q="…"` | fire a one-shot query against the running worker |
| `make logs` | follow worker logs |
| `make stop` | shut everything down |
| `make kill` | force-remove the worker and chat containers under both Docker and Apple `container`, plus the image servers |
| `make down-all` | `make kill`, then stop Apple's container services and quit Docker Desktop |
| `make clean` | remove the Docker image |
| `make scan-image` | list known vulnerabilities in the image that have a fix; part of every publish |
| `make publish-worker-image` | build `linux/amd64` + `linux/arm64` and push to `REGISTRY_IMAGE` |
| `make pull-worker-image` | pull the published image and tag it locally, instead of building |

---

## Connecting a local LLM (optional)

Local synthesis and image generation reach a model server on the host. From inside Docker, the host is `host.docker.internal`. oMLX and Ollama are the local options; OpenAI and Anthropic, below, need only a key.

### oMLX (Apple Silicon, recommended)

Start oMLX on **port 8080** (8000 is taken by the worker):

```bash
omlx serve --port 8080                  # serves the models in ~/.omlx/models
```

The oMLX app keeps its port in `~/.omlx/settings.json` (`server.port`), and
its default is 8000, the worker's port, so `make up` then fails with "port is
already allocated" or "address already in use". Quit the app, set `"port":
8080` there, and relaunch it. Under `RUNTIME=apple` the containers reach
the host over vmnet, so oMLX must listen on `0.0.0.0` (`--host 0.0.0.0`), not
`127.0.0.1`.

Then copy and edit the environment file:

```bash
cp docker/.env.example docker/.env
```

Set in `docker/.env`:

```bash
VLLM_ENDPOINT_URL=http://host.docker.internal:8080/v1
VLLM_MODEL=Qwen3-8B-MLX-4bit
VLLM_API_KEY=sk-your-omlx-api-key     # from ~/.omlx/settings.json → auth.api_key
```

`VLLM_MODEL` must be a model oMLX actually serves; list them with
`curl -H "Authorization: Bearer <key>" http://localhost:8080/v1/models`.

If oMLX has API key verification on and this key is empty or wrong, oMLX
answers 401, synthesis fails, and the chat UI's model list comes up empty.
`python scripts/rotate_omlx_key.py` writes one new random key (or `--key
sk-...`) to both `~/.omlx/settings.json` and `docker/.env`; quit oMLX first,
since the app can write its settings back on exit. Restart the worker
(`make down && make up`) after changing `docker/.env`.

**Changing the key in the oMLX app changes only oMLX's copy.** Put the same key
in `docker/.env` and restart the worker, or every answer fails with 401.
Search keeps working, `make check-models` still says `ok` (it does not test the
key), and the reply's `synthesis_error` suggests a memory problem. The worker's
log has the real reason:

```bash
docker logs gutenberg-worker 2>&1 | rg "Invalid API key"      # Docker
container logs gutenberg-worker 2>&1 | rg "Invalid API key"   # Apple
```

#### Choosing a model

[Models](MODELS.md) lists every model the project uses. The quickest way to set
this up is `make models`. It picks the answer model and the
[moot model](MODELS.md#moots) that fit this Mac's memory, downloads them into
oMLX and sets them as the worker's defaults.
It works with oMLX only, on Apple Silicon. Install oMLX, start it on port 8080 (see
above), and set `VLLM_API_KEY` in `docker/.env` to its key before you run it.
With oMLX not running, it downloads the models and writes `docker/.env` without
testing them.

```bash
make models                 # pick from this Mac's memory
make models DRY_RUN=1       # show what it would do
make models TIER=medium     # small | medium | large | xl
make models MODEL=Qwen/Qwen3-8B-MLX-4bit   # any MLX repo on Hugging Face
make models IMAGES=openai   # render images with OpenAI instead of FLUX
make down && make up        # then restart the stack
```

It downloads each model into `<org>/<name>` under the directory oMLX scans (the
first of `model.model_dirs` in `~/.omlx/settings.json`, else `~/.omlx/models`)
and has oMLX rescan its models; a model oMLX already serves is not downloaded again. It then sends
each one short request, so a model oMLX refuses to load fails here with oMLX's own
message and `docker/.env` is left as it was. Next it writes `VLLM_MODEL`,
`MOOT_MODEL` and `IMAGE_IDLE_UNLOAD_S` to `docker/.env`, after backing the file
up, and downloads the FLUX image model (4.6 GB) unless it is cached or you passed
`IMAGES=openai`. Last, it pulls the worker image. It reports Docker's memory and oMLX's memory guard but
does not change them. The tiers are in `scripts/model_tiers.json`:

| Tier | Memory | Answer model | Size | Basis |
| --- | --- | --- | --- | --- |
| small | 16 GB or less | `Qwen3-8B-MLX-4bit` | 4.1 GB | estimate |
| medium | 18-24 GB | `Qwen3-8B-MLX-4bit` | 4.1 GB | measured on a 24 GB Mac |
| large | 32-36 GB | `Qwen3-8B-MLX-4bit` | 4.1 GB | estimate |
| xl | 48 GB or more | `Qwen4-35B-A3B-oQ4e-mtp` | 35.2 GB | measured on 64 GB Macs |

`VLLM_MODEL` does two jobs: it writes answers, and it rewrites passages into
image prompts before FLUX renders them. A request can name another model
(the `model` field); the Knowledge Press app and the chat UI send the
model they answer with to the rewrite too. Everything else, including
`gutenkg imagine` and the MCP image tools, uses this one. The default,
`Qwen3-8B-MLX-4bit`, fits any Apple Silicon Mac. On a Mac with
more memory, a larger model gives more faithful answers and pictures.

| Model ID in oMLX | Weights | Answer | Image rewrite | Notes |
| --- | --- | --- | --- | --- |
| `Qwen3-4B-Instruct-2507-MLX-8bit` | 4 GB | 5-12 s | 1-2 s | Adds interpretation the passages do not support. Ignores the rewrite prompt's accuracy rules: Lot's wife stands beside the pillar of salt instead of becoming it. |
| `Qwen3-8B-MLX-4bit` (default) | 4 GB | 2-6 s | 1-4 s | The default, and the `make models` choice up to 36 GB. A thinking model; the worker turns thinking off. Follows the accuracy rules: Lot's wife becomes the pillar. Fits beside FLUX on a 24 GB Mac, with little to spare; see [Small Macs](#small-macs-16-24-gb). |
| `Jundot--Qwen3.6-35B-A3B-oQ4e-mtp` | 20 GB | 2.5-7 s | 1-2 s | Mixture of experts: 35B parameters, 3B active per token, so it runs at small-model speed. Follows the accuracy rules. Fastest answers measured. |
| `Qwen3.8-27B-oQ4e-mtp` (Jundot) | 16 GB | 6-11 s | about 9.5 s | Most faithful pictures, slowest rewrite. |
| `Qwen3.8-27B-4bit` | 15 GB | 12-18 s | about 7 s | Same quality as the Jundot build, slower. |

Measured 2026-11-17 on an M5 Max: five questions answered by the worker, one
run each, plus four answers rewritten and rendered through FLUX.2 klein.
Answer times include retrieval. Treat them as a ranking, not a benchmark.

`Qwen4-35B-A3B-oQ4e-mtp`, now the choice for 48 GB or more, came later. Over 20
questions through the worker on a 64 GB M4 Pro (2026-12-25) it gave the main
fact in 18 and took 8.2 s an answer; Qwen3.6-35B-A3B gave it in 17 and took
5.9 s. Qwen4 writes longer answers.

The answer models were compared again on 2026-12-27, on a 64 GB M5 Max, with 44
diary questions whose dates are known and 20 answers written three times:

| Model | Right day found, of 44 | Main fact in the answer, of 60 | Median answer | Memory |
| --- | --- | --- | --- | --- |
| `Qwen3-8B-MLX-4bit` | 35 | 52 | 6.1 s | 4.6 GB |
| `Qwen3.8-27B-4bit` | 35 | 57 | 15.3 s | 16.9 GB |
| `Qwen4-35B-A3B-oQ4e-mtp` | 40 | 58 | 5.6 s | 37.0 GB |

The 27B was the choice for 32-36 GB until then. It found no more days than the
8B and took 2.5 times as long.

Size the model to memory. The weights must fit beside the FLUX image server
(4.6 GB of weights, but 12-15 GB in memory once it has rendered), the worker
container's VM and macOS:

- **36 GB or less:** `Qwen3-8B-MLX-4bit`, the default. Measured on 24 GB; 16 GB is an estimate from its size.
  On 32 GB a 27B model also fits, or Qwen3.6-35B-A3B if images are rendered elsewhere.
- **48 GB or more:** `Qwen4-35B-A3B-oQ4e-mtp` with FLUX on the same Mac. Fully loaded it
  takes 37 GB; when that does not fit, oMLX reads part of it from SSD and it
  holds about 23 GB. Measured on 64 GB; 48 GB is an estimate.

The 32 GB line is an estimate from the weight sizes. If oMLX starts swapping,
answers slow from seconds to minutes; drop to a smaller model.

The same test on two Macs, 2026-11-17: one question ("pillar of salt") through
the worker, a rewrite of the Lot passage, and a 1024x1024 FLUX render. The
M5 Max times are a second, warm run; the first run, which loads the model, took
4-18 s per answer. The 24 GB Mac is an M4 Pro (Babbage) with FLUX loaded.

| Model | M5 Max: answer / rewrite / render | 24 GB M4 Pro: answer / rewrite / render | Lot's wife |
| --- | --- | --- | --- |
| `Qwen3-4B-Instruct-2507` | 3.2 / 1.5 / 4.8 s | 9.6 / 3.0 / 34.9 s (4-bit build) | Stands beside the pillar |
| `Qwen3-8B-MLX-4bit` | 2.0 / 1.2 / 4.8 s | 5.1 / 3.4 / 40.6 s | Becomes the pillar |
| `Qwen3.8-27B-4bit` | 11.1 / 6.6 / 6.0 s | refused: 15.7 GB, 14.1 GB free | Becomes the pillar |
| `Qwen3.6-35B-A3B-oQ4e-mtp` | 2.1 / 1.1 / 5.7 s | refused: 21.6 GB, 14.4 GB free | Becomes the pillar |

On the 24 GB Mac the 8B and FLUX fit together with little to spare. FLUX
renders there are seven to eight times slower than on the M5 Max; the language
model steps are two to three times slower. On a large Mac, Qwen3.6-35B-A3B answers and
rewrites as fast as the 8B and writes the most complete prompts. The 27B is the
slowest at every step.

A correct prompt does not guarantee a correct picture. With the same seed,
FLUX drew a woman beside the pillar for two of the three prompts that turned
her into it; only the 27B's render showed her as the pillar.

#### Small Macs (16-24 GB)

oMLX will not load a model that does not fit in the memory left over. It
refuses with a clear message, which the worker now reports as
`synthesis_error` (it used to return an empty answer with no error). What is
left over depends mostly on two other programs:

- **The FLUX image server** loads its model on the first render. It held
  12-15 GB from then on until it was restarted. `IMAGE_IDLE_UNLOAD_S` now
  unloads it after that many idle seconds; `make models` sets 300 on every
  Mac, and the next render loads it again.
- **Docker's VM** keeps the memory it has used, even when the containers are
  idle. With Docker Desktop set to 7.7 GB, the VM held about 10.7 GB of the
  Mac's memory. Set it to about 4 GB (Docker Desktop > Settings > Resources).

Free memory in this order: Docker's VM, then FLUX, then a smaller model.
Stop containers that are not part of GutenbergKG too.

Measured 2026-11-17 on a 24 GB Mac with these settings: the GPU memory limit
raised to 21 GB (`sudo sysctl iogpu.wired_limit_mb=21504`, which lasts until
the next restart), Docker's VM at 3.7 GB, and oMLX's memory guard on
"balanced". Each answer was the same diary question, through the worker.

| What | Time | Memory free | Swap used |
| --- | --- | --- | --- |
| 8B answer, first (loads the model) | 6.0 s | 65% | 0.9 GB |
| 8B answer, repeated | 2.2 s | 65% | 0.9 GB |
| FLUX render, first (loads FLUX) | 52 s | 28% | 6.5 GB |
| 8B answer with FLUX loaded | 3.3 s | 27% | 7.2 GB |
| FLUX render, second | 77 s | 22% | 6.9 GB |

Answers stay fast with FLUX loaded. Renders do not: the second was slower
than the first, because the Mac was swapping. On the same Mac:

- **`Qwen3.8-27B-4bit` (15.7 GB) was refused.** oMLX had 4.5 GB for it with
  FLUX loaded and Docker at 7.7 GB, and 12.8 GB once FLUX was unloaded.
- **Qwen3.6-35B-A3B (21.6 GB) cannot run on 24 GB at all.** It is larger than oMLX's
  whole 21 GB limit.

For a larger model on a 24 GB Mac, render images with OpenAI
(`make models MODEL=mlx-community/Qwen3.8-27B-4bit IMAGES=openai`, with
`OPENAI_API_KEY` set) and leave the FLUX server stopped. This has not been measured.

Moots use `MOOT_MODEL` on oMLX, or `Qwen4-35B-A3B-oQ4e-mtp` when it is empty.
That model does not fit on these Macs, so `make models` also downloads
`gemma-4-12B-it-4bit` (6.7 GB) and sets `MOOT_MODEL` to it. It has not been
measured on a Mac this small. See [Moots](MODELS.md#moots).

The 27B and A3B models are thinking models. The worker turns thinking off
for oMLX, so they answer directly. Check what oMLX serves before setting
`VLLM_MODEL`, using the `curl` command above.

### Ollama (cross-platform)

```bash
ollama serve
ollama pull qwen3:4b
```

Set in `docker/.env`:

```bash
OLLAMA_ENDPOINT=http://host.docker.internal:11434/v1
```

### OpenAI (cloud — fully supported)

The OpenAI provider path works end to end — both **synthesis** and **image generation** — with no local model server at all. The endpoints and model IDs have sensible defaults (`https://api.openai.com/v1`, `gpt-4o-mini` for text, `gpt-image-1` for images), so the **only required variable is your API key**:

```bash
# docker/.env  — minimal OpenAI setup
OPENAI_API_KEY=sk-...
```

With just `OPENAI_API_KEY` set:

- **Synthesis** — select **OpenAI** in the chat UI's Provider dropdown (or send `"backend": "openai"` to the worker). Uses `gpt-4o-mini` unless you pick another model.
- **Image generation** — pick **OpenAI** in the chat UI's or the app's **Image backend** picker, or leave it on **Auto**, which uses OpenAI images whenever the provider is OpenAI and the local image server for oMLX or Ollama. To make OpenAI the worker's default for every client, the iOS and macOS apps included, set `WORKER_IMAGE_BACKEND=openai` in `docker/.env` and restart the worker. No `make image-server` needed.

```bash
# docker/.env  — OpenAI for both text synthesis and image generation
OPENAI_API_KEY=sk-...
WORKER_IMAGE_BACKEND=openai   # route images to gpt-image-1 (default is local mflux-serve)
# Optional override:
IMAGE_MODEL=gpt-image-1       # image model (default gpt-image-1)
```

The text model is chosen per request: pick it in the chat UI's model list, or
send `"model"` to the worker.

With `WORKER_IMAGE_BACKEND=openai`, every client that does not name a backend
gets `gpt-image-1`, and OpenAI bills each image. A 1024x1024 image takes about
50 s. To go back to the local server, set `WORKER_IMAGE_BACKEND=mflux-serve` and
recreate the worker (see [API keys and `docker/.env`](#api-keys-and-dockerenv)).

With no key set, the chat UI's **OpenAI** image option is unavailable; the worker reports it as not available. The key is read by the worker, so the `gutenkg imagine` CLI does not use it: that command always calls an image server (`make image-server` or `make sdxl-server`).

Because OpenAI is a cloud API, it is the **one path that needs nothing installed locally at all** — no Apple Silicon, no oMLX, no local image server. It is not the only cross-platform option, though: Ollama covers text synthesis on Linux and Windows, and SDXL-Lightning covers images (below).

### Anthropic (cloud, synthesis only)

The Anthropic provider answers with Claude. It covers text synthesis, not images, and needs no local model server. The only required variable is your API key:

```bash
# docker/.env  -- Anthropic for text synthesis
ANTHROPIC_API_KEY=sk-ant-...
```

Select **Anthropic** in the chat UI's Provider dropdown, or send `"backend": "anthropic"` to the worker. The model is chosen per request and defaults to `claude-opus-5-5`.

For images, **Auto** uses the local image server when it is up. To use `gpt-image-1` instead, set `OPENAI_API_KEY` and pick **OpenAI** in the **Image backend** picker.

Anthropic is selected per request only:

- Do not set `SYNTH_BACKEND=anthropic`. The worker's default backend reads the `VLLM_*` values, so it would send Claude requests to your oMLX endpoint.
- `gutenkg converse` does not accept it. Its `--backend` takes `omlx`, `ollama` or `openai`.

### Image generation (local)

Two local servers, both [imagewright](https://github.com/Flux-Frontiers/imagewright)'s (`imagewright serve`), each isolated in its own venv so its dependencies never touch the main Poetry environment:

| Server | Port | Start with | Runs on |
|---|---|---|---|
| FLUX.2 (mflux) | `8090` | `make image-server` | Apple Silicon, or Linux with CUDA 13 — mflux needs `mlx`, and there is no Windows wheel |
| SDXL-Lightning (diffusers) | `8091` | `make sdxl-server` | anywhere — the SDXL server resolves `cuda → mps → cpu`, so it works on CPU too, just slowly |

`make up` picks for you: FLUX where mflux is supported, SDXL everywhere else. Force one with `make up IMAGE_BACKEND=flux` or `IMAGE_BACKEND=sdxl`; asking for FLUX on a host that cannot run it now fails with a message naming the requirement instead of a pip resolution error.

**The venvs (`.venv-image`, `.venv-sdxl`).** With uv on `PATH` they are built with `uv venv --seed --managed-python`: uv's own standalone CPython, independent of Homebrew, and no `ensurepip`. Without uv, `python3.13` or `python3.12` is used, never a bare `python3`. A venv on the wrong Python or without pip is rebuilt, and if the build fails the target fails instead of starting nothing. `VENV_PYTHON=3.13` picks the version; `VENV_UV_FLAGS=` lets uv use a system Python too.

**SDXL downloads weights on first run** — SDXL base, the fp16-fix VAE and the Lightning UNet come to roughly 7 GB, cached under `~/.cache/huggingface`. Run `make sdxl-fetch` to get that out of the way before starting the stack. Once cached, `SDXL_OFFLINE=1` makes the server refuse network access entirely.

Point the worker at whichever is running via `GUTENKG_IMAGE_ENDPOINT` in `docker/.env` (`http://host.docker.internal:8090` for FLUX, `:8091` for SDXL) — `make up` sets this automatically — or leave it blank to disable image rendering. See [`CHEATSHEET.md § Corpus-Grounded Image Generation`](CHEATSHEET.md).

> **Two different `IMAGE_BACKEND`s.** As a *Make* variable
> (`make up IMAGE_BACKEND=sdxl`) it selects which local image **server** to
> start — `flux` or `sdxl`. Inside the worker, `IMAGE_BACKEND` is the backend
> it generates through — `mflux-serve`, `mflux-local`, or `openai`. Because
> `make` exports a command-line variable, `docker/.env` sets the worker's value
> as `WORKER_IMAGE_BACKEND`, and compose and `RUNTIME=apple` pass it into the
> container as `IMAGE_BACKEND`.

#### SDXL on Windows

The SDXL server runs on Windows, but `make sdxl-server` does not: it assumes a POSIX venv layout and shell. Start it by hand from the repo root in PowerShell:

```powershell
python -m venv .venv-sdxl
.venv-sdxl\Scripts\python -m pip install -r docker\requirements-sdxl.txt
$env:SDXL_SERVER_HOST = "0.0.0.0"
.venv-sdxl\Scripts\imagewright serve --backend sdxl   # listens on :8091
```

The plain `torch` wheel pip installs on Windows is CPU-only, which works but is slow. With an NVIDIA GPU, install a CUDA build of torch first, using the command [pytorch.org](https://pytorch.org/get-started/locally/) gives for your CUDA version; the server then picks `cuda` on its own. A worker in Docker Desktop reaches it at `http://host.docker.internal:8091`.

---

## API keys and `docker/.env`

Keys (`OPENAI_API_KEY`, `ANTHROPIC_API_KEY`, `VLLM_API_KEY`, `IMAGE_API_KEY`,
`HANDLER_SECRET`) go in `docker/.env`, which git ignores. `docker/.env.example`
is the tracked template and holds placeholders only.

**Keys are applied when the container starts, not when the image is built.**
Compose's `environment:` block and the `RUNTIME=apple` recipe's `-e` flags read
`docker/.env` at start. The image build copies only `pyproject.toml`,
`README.md`, `src/gutenberg_kg/` and the corpus bundle, and the Hugging Face
token reaches the build as a BuildKit secret, which is not written to any layer.
An image from `make build` holds no keys and is safe to push to a registry.

Two ways a key can still leak:

- `docker commit` of a running container makes an image that includes that
  container's environment. Push only images from `make build`.
- `docker inspect` / `container inspect` of a running container prints its
  environment, keys included.

**After editing `docker/.env`, recreate the worker.** No rebuild is needed:

```bash
docker compose -f docker/docker-compose.yml up -d worker            # Docker
container delete -f gutenberg-worker && make run RUNTIME=apple      # Apple
```

`make run RUNTIME=apple` leaves a running worker alone, so without the
`delete` it keeps the old environment. A rebuild (`make build`) is only needed
when the code or the corpus bundle changes.

---

## Serving phones and other devices on your LAN

The iOS and macOS apps talk only to the worker; the worker calls the LLM and
image servers on the Mac. Set the app's worker URL to
`http://<your-mac>.local:8000` or `http://<LAN-IP>:8000`. `localhost` on a
phone is the phone.

Checklist on the Mac that runs the worker:

1. **The worker listens on the LAN.** It answers only this Mac by default.
   Set `WORKER_BIND=0.0.0.0` in `docker/.env`, then restart it (`make run`,
   or `make up`). Anyone on the network can then use the worker, so do this
   on a network you trust. `HANDLER_SECRET` guards it, but the apps send the
   secret only when launched with it in their environment (an Xcode scheme),
   so it locks out a phone installed normally; `MOOT_TOKEN` guards only the
   live-moot ops.
2. **One container runtime.** With Docker Desktop and Apple's container
   services both running, other devices can ping the Mac but every TCP
   connection to it hangs. `make run`, `make chat` and `make up` refuse to
   start in that state; `make down-all` stops both runtimes.
3. **Host services listen on `0.0.0.0`.** Under `RUNTIME=apple` the containers
   reach oMLX (`:8080`), Ollama (`:11434`) and the image server (`:8090`) over
   vmnet, which a `127.0.0.1` listener does not accept.
4. **The oMLX key matches.** If oMLX verifies API keys, `VLLM_API_KEY` must be
   its key; otherwise synthesis fails with 401.
5. **No stale VPN DNS.** A VPN that was uninstalled or stopped (Tailscale, for
   one) can leave its DNS server set on the Wi-Fi service, which slows or
   breaks name lookups. Check with `networksetup -getdnsservers Wi-Fi`; clear
   with `sudo networksetup -setdnsservers Wi-Fi Empty`.
6. **Browsers on other devices are allowed origins.** A phone that opens the
   forest's dev server as `http://<your-mac>.local:5173` sends that origin,
   which the worker's default `GUTENKG_CORS_ORIGINS` does not include, so
   live moots fail while every other op works. Add it in `docker/.env`:
   `GUTENKG_CORS_ORIGINS=http://localhost:5173,http://<your-mac>.local:5173,https://flux-frontiers.github.io,kp-forest://forest`.
   Vite itself refuses unknown host names; start the dev server with
   `__VITE_ADDITIONAL_SERVER_ALLOWED_HOSTS=<your-mac>.local`.

From the phone, open `http://<LAN-IP>:8000/health` in Safari. A
`{"detail":"Not Found"}` page means the network path works and the problem is
in the app; turn on the app's Local Network access in iOS Settings. A page that
never loads means the network path is broken; work through the checklist.

---

## Environment variables — full reference

All variables are **optional** unless noted; defaults target a pure-local Apple Silicon setup. In Docker, set them in `docker/.env` (copied from `docker/.env.example`). The worker reaches host services via `host.docker.internal`.

### Worker / core

| Variable | Default | Purpose |
|---|---|---|
| `GUTENBERG_ROOT` | `/workspace/gutenberg` | Path to the corpus bundle inside the container. |
| `EMBED_MODEL` | `BAAI/bge-small-en-v1.5` | Sentence-transformer model for query embedding. |
| `HANDLER_SECRET` | *(empty)* | If set, every request must include `{"secret": "<value>"}`. |
| `SYNTH_MAX_K` | `12` | Max passages fed to the synthesizer per request. |
| `KGRAG_ENDPOINT` | `http://localhost:8000` | Chat UI → worker URL (set to `http://gutenberg-worker:8000` in compose). |
| `HF_HUB_OFFLINE` / `TRANSFORMERS_OFFLINE` | `1` (set in Dockerfile) | Force offline mode — no HuggingFace calls at runtime. |

### Text synthesis

Provider is chosen per-request (chat UI Provider dropdown / `"backend"` field). The default backend when none is specified is read from `SYNTH_BACKEND`. The generic `SYNTH_*` variables override the provider-specific ones.

| Variable | Default | Applies to | Purpose |
|---|---|---|---|
| `SYNTH_BACKEND` | `omlx` | all | Default backend: `omlx`, `ollama`, or `openai`. |
| `SYNTH_ENDPOINT` | — | omlx | Endpoint override (falls back to `VLLM_ENDPOINT_URL`). |
| `SYNTH_API_KEY` | — | omlx, openai | Key override (falls back to `VLLM_API_KEY` / `OPENAI_API_KEY`). |
| `SYNTH_MODEL` | — | omlx | Model override (falls back to `VLLM_MODEL`). |
| `VLLM_ENDPOINT_URL` | `http://localhost:8080/v1` | omlx | oMLX / vLLM OpenAI-compatible endpoint. |
| `VLLM_API_KEY` | — | omlx | Bearer token for oMLX (omit for Ollama). |
| `VLLM_MODEL` | `Qwen3-8B-MLX-4bit` | omlx | oMLX model ID, for answers and image-prompt rewrites. See [Choosing a model](#choosing-a-model). |
| `OLLAMA_ENDPOINT` | `http://localhost:11434/v1` | ollama | Ollama OpenAI-compatible endpoint (no key needed). |
| `OPENAI_API_KEY` | — | openai | **Required for the OpenAI path.** Endpoint defaults to `https://api.openai.com/v1`, model to `gpt-4o-mini`. |
| `ANTHROPIC_API_KEY` | -- | anthropic | **Required for the Anthropic path.** Model defaults to `claude-opus-5-5`. Select per request; do not use `anthropic` as `SYNTH_BACKEND`. |

### Image generation

Backend is chosen by `IMAGE_BACKEND` inside the worker, set from `WORKER_IMAGE_BACKEND` in `docker/.env`. A request's `image_backend` (the chat UI's OpenAI provider sends `openai`) overrides it. `mflux-serve` (default) and `mflux-local` are Apple-Silicon-only; `openai` works anywhere.

| Variable | Default | Applies to | Purpose |
|---|---|---|---|
| `WORKER_IMAGE_BACKEND` → `IMAGE_BACKEND` | `mflux-serve` | all | `mflux-serve` (HTTP), `mflux-local` (in-process MLX), or `openai`. |
| `IMAGE_ENDPOINT` | `http://localhost:8090` | mflux-serve | mflux-serve base URL (compose maps `GUTENKG_IMAGE_ENDPOINT` → this). |
| `GUTENKG_IMAGE_ENDPOINT` | `http://localhost:8090` | mflux-serve | Canonical endpoint var used by `gutenkg imagine` and compose. |
| `IMAGE_MODEL` / `GUTENKG_IMAGE_MODEL` | `flux2-klein-4b` (serve) · `mlx-community/flux2-klein-4b-4bit` (local) | mflux | Image model override. |
| `IMAGE_STEPS` / `GUTENKG_IMAGE_STEPS` | `4` | mflux | Inference steps (ignored for OpenAI). |
| `IMAGE_API_KEY` | — | openai | Key override (falls back to `OPENAI_API_KEY`). |
| `OPENAI_API_KEY` | — | openai | Key for `gpt-image-1` when the backend is `openai`. |

### `gutenkg imagine` CLI (local Apple Silicon path)

The local `gutenkg imagine` command (outside Docker) and the MCP image tools rewrite the passage with the same server, model and key as written answers: the `SYNTH_*` and `VLLM_*` variables above. With neither `SYNTH_MODEL` nor `VLLM_MODEL` set, the rewrite uses `Qwen3-8B-MLX-4bit`. When oMLX checks API keys, set `VLLM_API_KEY` in the shell that runs the command. The image step reads its own `GUTENKG_*` variables:

| Variable | Default | Purpose |
|---|---|---|
| `GUTENKG_IMAGE_ENDPOINT` | *(empty: probe ports 8090, 8091)* | Image server to call. The CLI and the MCP tools never generate in-process; with no server answering they stop with "No image server found". |
| `GUTENKG_IMAGE_STEPS` | `4` | Inference steps sent with each request. |
| `GUTENKG_IMAGE_SIZE` | `1536x1024` | Image size sent with each request. |

### Image server (`make image-server`)

The FLUX server is imagewright's, started as `imagewright serve --backend flux`
from `.venv-image`. It reads these variables; the full list is in
`imagewright.flux_server`.

| Variable | Default | Purpose |
|---|---|---|
| `MFLUX_SERVER_HOST` | `127.0.0.1`; `make image-server` and the LaunchAgent set `0.0.0.0` | Bind host. |
| `MFLUX_SERVER_PORT` | `8090` | Bind port. |
| `IMAGE_MODEL` / `GUTENKG_IMAGE_MODEL` | `mlx-community/flux2-klein-4b-4bit` | FLUX model the server loads. |
| `IMAGE_PRELOAD` | `0` | Set to `1` to load the FLUX model at startup instead of first request. |
| `IMAGE_IDLE_UNLOAD_S` | `0` | Unload the model after this many idle seconds; `make` reads it from `docker/.env`. |
| `IMAGE_OUTPUT_DIR` | `imagewright_images` in the system temp folder | Where `response_format=filepath` images are written. |

The SDXL server (`make sdxl-server`, `imagewright serve --backend sdxl`) reads
`SDXL_SERVER_HOST` and `SDXL_SERVER_PORT` (default `8091`) the same way, plus
`SDXL_MODEL`, `SDXL_BASE`, `SDXL_OFFLINE` and `MPS_DTYPE`.

To keep the FLUX server running on a Mac, run `make image-server` once to build `.venv-image`, then `make image-agent-install`. That installs the LaunchAgent `local.gutenkg-image`, which starts the server at login and restarts it if it exits; it logs to `~/Library/Logs/gutenkg-image.log`. While it is installed, `make down` and `make kill` stop the server only until launchd restarts it, and `make image-server` leaves it alone. `make image-agent-uninstall` stops it and removes the agent.

---

## Troubleshooting

| Symptom | Fix |
|---|---|
| `docker compose` not found | Install Docker Compose v2 (bundled with recent Docker Desktop / Engine). The legacy `docker-compose` v1 is not used. |
| `make build` fails on `COPY bundles/gutenberg-all/` | Run `make build-corpus` first — the bundle must exist before the image build. |
| Synthesis returns errors / empty | Check the worker's log for `Invalid API key` first (see the 401 row below). Then confirm your LLM server is running and `VLLM_ENDPOINT_URL` / `OLLAMA_ENDPOINT` in `docker/.env` is reachable from the container. |
| Worker can't reach host LLM | Use `host.docker.internal`, not `localhost`, in the endpoint URLs. The compose file adds the required `extra_hosts` entry. |
| Slow first query in Docker | The embedding model is pre-downloaded at build time and runs offline (`HF_HUB_OFFLINE=1`); the first request still warms the model into memory. |
| Image generation unavailable on Linux/Windows | FLUX.2-Klein / MLX image generation is Apple-Silicon-only. Use SDXL-Lightning (`make sdxl-server`) or OpenAI (`WORKER_IMAGE_BACKEND=openai`). |
| Changed `docker/.env`, nothing changed | Recreate the worker; see [API keys and `docker/.env`](#api-keys-and-dockerenv). |
| Synthesis fails with 401 from oMLX, or the chat UI lists no models | `VLLM_API_KEY` is empty, the example placeholder, or wrong while oMLX verifies keys. `python scripts/rotate_omlx_key.py` sets one key in both places; see [oMLX](#omlx-apple-silicon-recommended). |
| `make up`: "ports are not available … 127.0.0.1:8000 … address already in use" | Something else holds the worker's port, usually oMLX on its default 8000. `lsof -nP -iTCP:8000 -sTCP:LISTEN` names it; move oMLX to 8080. |
| Image generation fails with "Network is unreachable" | Nothing is listening on the image port (`:8090` FLUX, `:8091` SDXL); Docker Desktop reports a closed host port this way. Check with `lsof -nP -iTCP:8090 -sTCP:LISTEN`, then `make image-server` and read its error. |
| Phone or another Mac cannot reach the worker | See [Serving phones and other devices on your LAN](#serving-phones-and-other-devices-on-your-lan). |
| `make up` stops with "is running. With both container runtimes up" | The other runtime is running. `make down-all`, then `make up`. |
| Every `docker` command fails with HTTP 500 | Docker Desktop's backend outlived its engine. Quit Docker Desktop, `pkill -x com.docker.backend`, reopen it. |

---

*Author: Eric G. Suchanek, PhD · Flux-Frontiers, Liberty TWP, OH*
