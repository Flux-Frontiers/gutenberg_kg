# GutenbergKG Cheatsheet

Quick reference for downloading, ingesting, and managing the corpus.

Use the `gutenkg` CLI (after `poetry install`).

> **Planning additions?** See [`CORPUS_WISHLIST.md`](CORPUS_WISHLIST.md) for the curated list of high-priority books organized by genre, with Gutenberg IDs and a checkbox per book. Pre-built catalog files for each genre live in [`scripts/catalogs/`](../scripts/catalogs/).

---

## Installation

```bash
make bootstrap DRY_RUN=1   # check every requirement; changes nothing
make bootstrap             # install what is missing (YES=1 no prompts, DEV=1 dev tools, CLI_ONLY=1 no containers)
make bootstrap PROVIDER=omlx   # also set up the LLM: omlx | openai | anthropic | none
```

Local LLM on Apple Silicon (oMLX installed and running on port 8080):

```bash
make models DRY_RUN=1      # show the tier for this Mac's memory; changes nothing
make models                # download, test, write VLLM_MODEL / MOOT_MODEL / IMAGE_IDLE_UNLOAD_S
make models TIER=medium    # small | medium | large | xl
make check-models          # are the configured models on this Mac? (`make up` runs it)
make down && make up       # restart the stack to use it
```

Or by hand:

```bash
deactivate          # make sure no other venv is active
poetry env use python3.12
poetry install --extras "kgdeps viz viz3d mcp"
gutenkg --help
```

Dev tooling (pytest, ruff, ty, pre-commit) is a Poetry group rather than
an extra, so add `--with dev` if you're working on the repo itself. Full
options: [`INSTALLATION.md`](INSTALLATION.md).

---

## Genres

Genres are stored in `corpus/genres.json`. Add new genres without touching code.

```bash
gutenkg genres init                              # seed corpus/genres.json (first time)
gutenkg genres list                              # show registered genres
gutenkg genres add medieval-lit --source gutenberg   # add a Gutenberg genre
gutenkg genres add my-ia-collection --source ia      # add an Internet Archive genre
```

`genres add` auto-initializes the file if it doesn't exist yet.

---

## Downloading Books

### Search

```bash
gutenkg download search "science fiction"
gutenkg download search --author "Mary Shelley"
gutenkg download search --title "Frankenstein"
gutenkg download search --subject "dystopia" --max-results 10

# Note: Gutenberg's search endpoint is slow — prefer catalogs (see below)
```

### Download a single book

```bash
gutenkg download book 84 --genre science-fiction
gutenkg download book 84 --genre science-fiction --dry-run
gutenkg download book 84 --genre science-fiction --force
```

### Batch download from catalog

Pre-built genre catalogs live in `scripts/catalogs/`. Preferred over search.

```bash
gutenkg download catalog scripts/catalogs/science-fiction.txt --genre science-fiction
gutenkg download catalog scripts/catalogs/science-fiction.txt --genre science-fiction --dry-run
gutenkg download catalog scripts/catalogs/science-fiction.txt --genre science-fiction --force
```

Catalog format: one book per line, `<gutenberg_id>[TAB<optional title>]`. Lines starting with `#` are comments.

A title is checked against the one Gutenberg gives the ID, and an entry that names a different book is refused before it downloads; `--dry-run` runs the same check. Pass `--no-title-check` for a deliberate rename (`download book --title` takes it too).

### Fetch an entire genre in one step

```bash
# Interactive (Enter=yes, n=skip, q=quit)
gutenkg download fetch-genre science-fiction

# Custom search query
gutenkg download fetch-genre science-fiction --query "dystopia"

# Download all without prompting
gutenkg download fetch-genre science-fiction --yes

# Preview only
gutenkg download fetch-genre science-fiction --dry-run
```

Reports saved to `reports/fetch_genre_<genre>_<timestamp>.md`.

### Survey what's downloaded

```bash
gutenkg download survey
gutenkg download survey --genre science-fiction
```

Output shows `md=✓/✗  ref=✓/✗  kg=✓/✗` per book.

---

## Building Knowledge Graphs (Ingest)

### Build all genres

```bash
gutenkg ingest
```

### Build specific genre(s)

```bash
gutenkg ingest --genre science-fiction
gutenkg ingest --genre shakespeare --genre philosophy
```

### Force rebuild (wipes existing .dockg first)

```bash
gutenkg ingest --force-build
gutenkg ingest --force-build --genre american-literature
```

### Build and push to git (per-genre commits)

```bash
gutenkg ingest --push
gutenkg ingest --force-build --push
gutenkg ingest --genre science-fiction --push
```

### Dry run (preview only)

```bash
gutenkg ingest --dry-run
gutenkg ingest --dry-run --push
```

### Re-register with KGRAG (without rebuilding)

```bash
gutenkg ingest --force-register
gutenkg ingest --force-register --genre philosophy
```

Reports are auto-saved to `reports/ingest_YYYY-MM-DD_HHMMSS.md` after every run.

---

## Author Index

Every `reference.md` carries author provenance (Born / Died / Wikipedia /
Gutenberg agent ID). `corpus/authors/` aggregates those per-book facts into
one page per author.

```bash
# Rebuild corpus/authors/ from existing reference.md files
gutenkg authors

# Also re-fetch the RDF and rewrite every reference.md Author section from it
gutenkg authors --refresh

# Preview
gutenkg authors --dry-run
gutenkg authors --refresh --dry-run
```

New downloads already land with full provenance in `reference.md`. Use
`--refresh` for books that predate the RDF fetch, after a transient network
failure, or after a change to how author names are parsed.

---

## After Cloning (Rebuild Indices)

Knowledge graph indices are not committed to git. After cloning, rebuild them:

```bash
gutenkg rebuild-indices
gutenkg rebuild-indices --genre science-fiction
gutenkg rebuild-indices --genre shakespeare --genre philosophy
```

---

## Querying the Corpus

`gutenkg query` searches the locally ingested corpus through KGRAG — no Docker,
no LLM. Run `gutenkg ingest` first so the per-book indices exist and are
registered.

```bash
gutenkg query "the nature of justice"                        # whole corpus
gutenkg query "revenge" --corpus gutenberg-russian-literature  # one genre corpus
gutenkg query "the Great Fire" --k 20                        # results per KG (default 8)
gutenkg query "plague" --json                                # machine-readable
gutenkg query "plague" --registry /path/to/registry.json     # non-default registry
```

| Option | Default | Meaning |
|---|---|---|
| `--corpus` | `gutenberg-all` | Registered corpus to search |
| `--k` | `8` | Results per knowledge graph |
| `--registry` | KGRAG default | Override the local registry path |
| `--json` | off | Emit KGRAG results as JSON |

For an answer synthesized from the passages, use the chat UI or send
`"synthesize": true` to a running worker. A request picks its provider with
`backend`: `omlx`, `ollama`, `openai` or `anthropic`. Cloud providers read
`OPENAI_API_KEY` or `ANTHROPIC_API_KEY` from `docker/.env`. Anthropic works per
request only: do not set `SYNTH_BACKEND=anthropic`. When the model returns
nothing (oMLX refused to load it, or the server is down), the response carries
a `synthesis_error` naming the model, beside the search results.

---

## Two Books in Conversation (Entmoot)

`gutenkg converse` seats two books in a moot. Each speaks only from passages
of its own text, cites them as `[s1]`, `[s2]`, ..., and may quote any earlier
turn `N` of the moot, the other book's or its own, as `[oN]`. Needs a running
worker (for book-scoped retrieval) and a model backend (`--backend`, oMLX by
default). On a terminal each turn prints as a speech bubble as it arrives,
the first book on the left and the second on the right, with its citations
and corrections underneath, then a grounding table and a run summary (elapsed
time, per-turn time, model, machine) at the end; piped or logged output stays
plain text. [Moots](MOOTS.md) explains how a turn is made and grounded, and
how the forest holds live moots against your worker (the `moot_start`,
`moot_turn` and `moot_stop` ops; `GUTENKG_CORS_ORIGINS` and `MOOT_TOKEN`).
On oMLX a moot uses `MOOT_MODEL` from `docker/.env`, or Qwen4-35B-A3B-oQ4e-mtp
when it is empty; `--model` overrides both.

Every quote in the output is verbatim and at least three words long. A quote
the model misremembered is replaced with its source's exact words when it
nearly matches them, and loses its quotation marks when it does not or when it
is too short to check; the run prints each correction. The
grounding rates still measure the model's own replies, which the JSON keeps
as `raw_text` beside the corrected `text` and its `snaps`.

```bash
gutenkg converse "philosophy/Thus Spake Zarathustra" "philosophy/Meditations" \
    --topic "jealousy"                                       # 8 turns
gutenkg converse "<genre>/<book>" "<genre>/<book>" --turns 12 --out moot.json
gutenkg converse ... --model Qwen3-4B-Instruct-2507-MLX-8bit # faster, quotes less reliably
gutenkg converse ... --backend openai                       # no local model needed
```

Book keys are catalog keys, `<genre>/<book>`; a diary is `diaries/<title>`.
Copy them from `catalog.json` or the worker's `list_books` op: the diary
titles contain an em dash.

| Option | Default | Meaning |
|---|---|---|
| `--topic` | none | Subject the moot discusses; anchors every retrieval |
| `--turns` | `8` | Total utterances (2-40) |
| `--k` | `6` | Passages per turn |
| `--backend` | `$SYNTH_BACKEND`, then `omlx` | Model provider: `omlx`, `ollama` or `openai` (needs `OPENAI_API_KEY` or `SYNTH_API_KEY`); `anthropic` is not accepted here |
| `--model` | `$MOOT_MODEL`, then `Qwen4-35B-A3B-oQ4e-mtp` on omlx, else the backend's default | Model id; on omlx `SYNTH_MODEL` does not apply |
| `--temperature` | `0.6` | Sampling temperature |
| `--worker` | `$KGRAG_ENDPOINT` or `http://localhost:8000` | Worker URL |
| `--out` | print only | Write a JSON transcript with grounding stats |
| `--plain` | off | Plain text instead of speech bubbles (automatic when not a terminal) |

---

## On-Device Corpus Packs

Build the SQLite packs the native app searches locally (see
[On-device corpus packs](ON_DEVICE.md)). Run the export from the
gutenberg_kg checkout: it reads `corpus/` for the whitespace between
chunks and stops with an error when the corpus is missing.

```bash
gutenkg export-swift                      # → bundles/gutenberg-all/swift/
gutenkg export-swift --verify             # report int8 recall; fail if a pack loses source text
gutenkg export-swift --dtype float        # exact vectors, ~3x larger
gutenkg export-swift --no-vectors --no-golden   # fast schema-only pass
gutenkg export-swift --book "Pride and Prejudice" --out bundles/demo/swift --force
gutenkg export-swift --spec bundles/specs/philosophy-starter.toml --verify
make export-swift                         # the full corpus, with --verify
```

Produces `core.pack`, `gutenberg.pack` + `gutenberg.vectors`, `diaries.pack` +
`diaries.vectors`, a `manifest.json`, and a `golden.json` parity file. Only
chunk and section nodes are carried over — the query path reads nothing else —
so a 4.9 GB bundle lands under 1 GB.

With `--verify`, the export also checks that every book and every parsed
diary entry is in the packs. A missing piece of 10 or more characters fails
it and is listed in `text_gaps.tsv`; do not stage packs from a failed export.
Before that, `make audit-diaries` checks each diary's parse (dates, entry
counts, `entries.audit.tsv`) and that its chunks keep every entry's text.

`--verify` also scores 58 questions with known answers and reports how many find
a right passage in the top 10. See
[On-device corpus packs](ON_DEVICE.md) for how a question is scored.

The worker searches the diaries by meaning and by matching words, as the app
does. Name one diarist in a question to search only that writer's diaries
([details](CHAT_UI.md#how-the-diaries-are-searched)).

Editors' notes in the diaries are shown to the reader and not searched. To
search them too, rebuild the diaries, the bundle and the packs:

```bash
make build-diaries SEARCH_NOTES=1         # runs chunk-diaries with --search-notes
```

`--book`/`--genre`/`--spec` filter which books' passages and vectors are
carried over — a demo of one book does not need the other 264 books' worth
of index sitting beside it. See [Selective bundles](BUNDLES.md) for the spec
format, and `gutenkg bundle build`/`export`/`image`/`make` for filtering (or
rebuilding) the DocKG itself, not just this export.

The app also needs the query encoder, converted once:

```bash
poetry run pip install torch transformers coremltools   # not project deps
gutenkg export-embedder                                 # → the same directory
```

Copy the whole directory into the app's `Application Support/Corpus`; Settings
▸ Corpus reports what it found.

## Web Forest Catalog

Write the Knowledge Press Forest's book catalog (`catalog.ts` and its parts)
from the per-book graphs. Each book's chunk count sizes its tree. It does not
re-chunk, so run `gutenkg ingest` first.

```bash
gutenkg export-web-catalog --dry-run       # counts only
gutenkg export-web-catalog                 # -> ../knowledge_press/web/src/game/
make export-web-catalog                    # the same; KNOWLEDGE_PRESS_DIR moves the checkout
```

Each book's `year` comes from `corpus/pub_dates.tsv`. Hand dates go in
`corpus/pub_dates_overrides.tsv`; then rerun the resolver (it queries Wikidata
and writes a review TSV, nothing under `corpus/`). See
[Literary years](PUB_DATES.md).

```bash
python3 -I scripts/lookup_pub_dates.py /tmp/pub_dates_review.tsv /tmp/pub_dates_cache.json            # every work
python3 -I scripts/lookup_pub_dates.py /tmp/pub_dates_review.tsv /tmp/pub_dates_cache.json "genre/Book"  # one work
poetry run python scripts/plot_pub_dates.py                                                            # redraw the docs charts
```

The forest's reader reads each book from a static `<slug>.json`, so the
published site needs no worker. `export-web-books` writes them from the Swift
packs, with chapters built as the worker's `get_chapter` builds them. Run
`gutenkg export-swift` first.

```bash
gutenkg export-web-books                   # -> ../knowledge_press/web/public/books/
make export-web-books                      # the same; KNOWLEDGE_PRESS_DIR moves the checkout
```

The forest plays saved moots from `public/moots/`. `export-web-moots` turns
`gutenkg converse --out` transcripts into moot packs: what the reader sees
(the corrected text, citations, speakers), never the raw replies or prompts.
A pack's id is both book names and the topic, so re-running a pairing on the
same topic replaces its pack; `index.json` is merged, not rewritten.

```bash
gutenkg export-web-moots moot.json         # -> ../knowledge_press/web/public/moots/
gutenkg export-web-moots runs/*.json --out /tmp/moots
```

Each tree in a pack carries its author's voice, so the forest can read a
woman's book in a woman's voice and Twain in an American one where the browser
has one. `author-voices` looks the authors up on Wikidata (gender, and an
accent from citizenship: `en-US`, `en-GB`, or none for translated authors) and
writes `corpus/authors/voices.json`. Ingestion does not touch it;
`export-web-catalog` gives each catalog book its author's voice from it, for
the forest's read-aloud, and `export-swift` writes the same voice as `gender`
and `accent` columns in `core.pack`, for the app's reader. Run it again after
adding authors; set an entry's `"source"` to `"manual"` to keep a
correction.

```bash
gutenkg author-voices                      # look up authors not yet in the table
gutenkg author-voices --refresh            # look everyone up again; manual entries stay
gutenkg author-voices --dry-run            # print the table instead of writing it
```

## Visualisation and Light-Field Rendering

`viz3d` and `quilt` need the 3-D extra: `poetry install --extras viz3d`. The
2-D growth timeline at the end of this section needs `--extras viz` instead.

### The interactive forest — `gutenkg viz3d`

```bash
gutenkg viz3d                                    # whole ingested corpus
gutenkg viz3d --corpus corpus --width 1920 --height 1200
```

`viz3d` is still under development. The default schematic forest is hard to
navigate; for a reliable look at one book, filter to it and tick **Organic
tree**, or render it with `gutenkg quilt --book <title> --still`.

Every ingested book (one with a `.dockg/graph.sqlite`) becomes a tree: trunk =
document, branches = sections, leaves = chunks, grouped into genre groves.
Right-click a node to read its text. Two controls in the panel matter most:

- **Organic tree (one book)** — filter to a single book, then tick this to grow
  it by space colonization instead of drawing the schematic spiral. The limbs
  reach the book's own chunks, so the canopy's shape is the book's structure;
  branch radii follow the pipe model. Picking is disabled in this mode — the
  scene is swept wood and batched leaf glyphs, not per-node actors.
- **Cast to LG** — render whatever is on screen as a quilt and send it to
  Looking Glass Bridge (16" Gen3 Landscape, at half resolution for speed).

The season selector applies to the organic tree; `summer` is the default.

### Light-field quilts — `gutenkg quilt`

```bash
gutenkg quilt --book Hamlet                       # 48 views, one 7680x4320 quilt
gutenkg quilt --book Hamlet --season autumn       # spring, summer, autumn, winter
gutenkg quilt --book Hamlet --entities --zoom 1.2 # add the gold entity spores
gutenkg quilt --book Hamlet --spec portrait       # another device preset
gutenkg quilt --book Pepys --orbit 180 --cast     # 180-frame turntable, to the display
gutenkg quilt --book Hamlet --schematic           # the spiral layout instead
gutenkg quilt --book Pepys --still --plain        # one 1600x1600 PNG, no quilt
```

The stereo depth budget is printed **before** every render, so an over-wide
disparity shows up at no cost rather than after all 48 views. A quilt is an
ordinary PNG; nothing here needs a Looking Glass panel except `--cast`.

| Option | Default | Meaning |
|---|---|---|
| `--book` | *(required)* | Title, or a unique fragment of one |
| `--genre` | all | Restrict the book search to one genre |
| `--spec` | `16-landscape` | Quilt preset (`16-landscape`, `16-portrait`, `portrait`, `go`, `27-*`, `32-*`, `65`) |
| `--out` | `renders/quilts` | Output directory |
| `--season` | `summer` | Foliage palette; `winter` drops 90% of leaves, baring the wood |
| `--schematic` | off | Original spiral layout instead of the grown tree |
| `--entities` / `--topics` | off | Gold entity spores / blue topic pollen |
| `--leaf-size` | `0.32` before density scaling | Leaves shrink by the cube root of chunk count; raise for a dense book |
| `--zoom` | `1.0` | Camera dolly after framing — this is what drives depth |
| `--fov` | `14.0` | Per-view vertical FOV; Looking Glass recommends ~14 |
| `--orbit` | `0` | Render a turntable quilt **video** of this many frames |
| `--fps` | `24` | Frame rate for `--orbit` |
| `--cast` | off | Send the finished quilt to Looking Glass Bridge |

Rendering is deterministic: the growth seed comes from the book's slug, so a
book grows the same tree in every session and every render.

### The growth timeline — `gutenkg viz-timeline`

Plots books, authors, nodes, and edges over time from the saved snapshots, so
run `gutenkg snapshot save` at least twice first.

```bash
gutenkg viz-timeline                             # 2x2 Plotly subplot grid
gutenkg viz-timeline --type 3d                   # normalized multi-metric scatter
gutenkg viz-timeline --snapshots path/to/.snapshots
```

---

## Git / Pushing

Pushes are handled automatically by `gutenkg ingest --push` (one commit per genre).
For manual pushes:

```bash
git add corpus/science-fiction/
git commit -m "chore: add science-fiction books"
git push
```

Only source Markdown and `reference.md` files are tracked. Knowledge-graph
artifacts (`.dockg/graph.sqlite` and `.dockg/vectors.sqlite`) are gitignored —
they are regenerable from the source text via `gutenkg ingest --force-build`.

---

## Corpus-Grounded Image Generation

`gutenkg imagine` generates illustrations grounded in the corpus — no cloud
API. It runs a three-stage local pipeline, with the last stage served by a
local image server (`make image-server` on Apple Silicon, `make sdxl-server`
elsewhere):

1. **DiaryKG / DocKG retrieval** — the most relevant passages are pulled from
   the knowledge graph for your query.
2. **VLM rewrite (oMLX)** — a local Qwen3 model rewrites the prose into a
   clean visual scene description (prevents garbled text in the image).
3. **FLUX.2-Klein generation (mflux)** — the scene description is rendered by
   a 4-bit quantised FLUX.2-Klein model (~15–22 s on Apple Silicon).

### Installation

#### 1. Python install

```bash
# Optional: MCP server support (Claude Code / Cursor)
poetry install --extras mcp
```

`gutenkg imagine` needs no extra: it is a client of an image server. The
server is imagewright's, and it is **not** a dependency of this package: mflux
pins a `transformers` version that conflicts with pycode-kg, so
`make image-server` builds an isolated `.venv-image` from
`docker/requirements-image.txt` and starts `imagewright serve --backend flux`
there. Run that once, then use `gutenkg imagine` normally.

To keep the FLUX server running on a Mac, run `make image-agent-install`
after that first `make image-server`. It installs the LaunchAgent
`local.gutenkg-image`, which starts the server at login and restarts it if it
exits. `make image-agent-uninstall` removes it. With `IMAGE_IDLE_UNLOAD_S` set
in `docker/.env` (`make models` sets 300), the server drops FLUX's 12-15 GB
after that many idle seconds and reloads it on the next render; re-run
`make image-agent-install` after changing it.

#### 2. oMLX — local VLM server

oMLX is an OpenAI-compatible local inference server for MLX models. The VLM
rewrite step calls it on `http://localhost:8080/v1`.

Install and start oMLX with a Qwen3 model. `make models` picks one for this Mac's
memory; the default is `Qwen3-8B-MLX-4bit` (see INSTALLATION.md, "Choosing a model"):

```bash
# Install oMLX (requires Python 3.11+)
pip install omlx          # or: pip install git+https://github.com/omlx/omlx

# Start with the model used by gutenkg imagine (adjust path to your MLX model)
omlx serve Qwen/Qwen3-8B-MLX-4bit --port 8080

# Verify it's up (the key is auth.api_key in ~/.omlx/settings.json; without it, 401)
curl -H "Authorization: Bearer <key>" http://localhost:8080/v1/models

# 401 or an empty chat model list: put one new key in ~/.omlx/settings.json
# and docker/.env (quit oMLX first), then relaunch oMLX and `make down && make up`
python scripts/rotate_omlx_key.py
```

> **Tip:** If oMLX is down when you run `gutenkg imagine --query ...`, the VLM
> rewrite step is skipped gracefully and the raw corpus text is passed to FLUX
> instead (use `--no-vlm` to make this explicit).

#### 3. FLUX.2-Klein model

`make models` downloads the image model. Otherwise it downloads from HuggingFace on first use
(4.6 GB, cached to `~/.cache/huggingface/hub/`):

```
mlx-community/flux2-klein-4b-4bit
```

To pre-download manually:

```bash
huggingface-cli download mlx-community/flux2-klein-4b-4bit
```

No HuggingFace account or license acceptance is required for this model.

#### 4. MCP server (optional — Claude Code / Cursor)

The `gutenkg` MCP server serves the consolidated bundle (`bundles/gutenberg-all`)
through the fleet's five canonical tools — `stats`, `query`, `pack`, `get_node`,
`neighbors` — and adds `generate_image` and `corpus_imagine`. Build the bundle
first (`gutenkg build-corpus`): without it the corpus tools return an error.

In Claude Code and Codex, install the `gutenkg` plugin; see
[MCP.md](MCP.md#claude-code-plugin). In another client, install the MCP extra,
then add the server to your `.mcp.json` in the repo root:

```bash
pip install -e ".[mcp]"
```

```json
{
  "mcpServers": {
    "gutenkg": {
      "command": "/path/to/repo/.venv/bin/gutenkg",
      "args": ["mcp", "--repo", "/path/to/repo"]
    }
  }
}
```

Replace `/path/to/repo` with the absolute path to your `gutenberg_kg` checkout.
After saving, reload the MCP server in your editor. `gutenkg mcp --manifest`
prints the tool list as JSON; `gutenkg-mcp` is the same command.

Both tools call a running image server; they never load a model themselves.
Start one with `make up`. The tools use the server `GUTENKG_IMAGE_ENDPOINT`
names, or the first of `http://localhost:8090` and `http://localhost:8091`
that answers. To pin one, add it under `"env"`.

### Basic usage

```bash
# Direct prompt — no corpus lookup
gutenkg imagine "the Great Fire of London at night, oil painting"

# Corpus-grounded — retrieve Pepys diary passages, rewrite via VLM, generate
gutenkg imagine --query "great fire" --book pepys

# Choose output size and quality
gutenkg imagine --query "great fire" --book pepys --size 1536x864 --steps 8

# Save to a specific path instead of a temp file
gutenkg imagine --query "plague in London" --book pepys -o plague.png

# Reproducible output (fixed seed)
gutenkg imagine --query "great fire" --book pepys --seed 42

# Skip VLM rewrite (faster, but raw corpus prose fed to FLUX)
gutenkg imagine --query "great fire" --book pepys --no-vlm

# Inspect the retrieved corpus text without generating
gutenkg imagine --query "great fire" --book pepys --corpus-only
```

### Options

| Flag | Default | Description |
|------|---------|-------------|
| `--query`/`-q` | — | Semantic query into the corpus (DiaryKG or prose DocKG) |
| `--book`/`-b` | — | Restrict corpus search to books matching this substring (e.g. `pepys`, `evelyn`) |
| `--size`/`-r` | `1536x1024` | Output size `WIDTHxHEIGHT`, for example `768x512` or `1536x864` |
| `--endpoint` | `GUTENKG_IMAGE_ENDPOINT` | Image server base URL; probes ports 8090 and 8091 when unset |
| `--steps` | `4` | Inference steps — 4 (fast, ~15 s) · 8 (balanced, ~22 s) · 25 (quality) |
| `--seed`/`-s` | random | Integer seed for reproducible outputs |
| `--output`/`-o` | temp file | Save PNG to this path |
| `--no-vlm` | off | Skip the VLM rewrite step (pass corpus text directly to FLUX) |
| `--corpus-only` | off | Print retrieved corpus text and exit — no image generated |
| `--no-open` | off | Do not open the image after saving |

### MCP tool (Claude Code / Cursor)

The same pipeline is exposed as two MCP tools on the `gutenkg mcp` server,
beside the five canonical corpus tools, configured in `.mcp.json`:

```
generate_image(prompt, size, seed, steps)
    → Direct text-to-image, no corpus lookup.

corpus_imagine(query, book, extra_prompt, size, seed, steps)
    → Retrieve corpus passages → VLM rewrite → FLUX generation.
      extra_prompt appends style/scene notes to the VLM input.
```

In Claude Code chat you can say: *"Create an image of the Great Fire based on
Pepys' description"* and the `corpus_imagine` tool handles the full pipeline.

### Environment variables

| Variable | Default | Description |
|----------|---------|-------------|
| `GUTENKG_IMAGE_ENDPOINT` | unset | Image server base URL for `gutenkg imagine` and the MCP tools; unset probes ports 8090 and 8091 |
| `GUTENKG_IMAGE_MODEL` | `mlx-community/flux2-klein-4b-4bit` | HuggingFace model repo the FLUX image server loads (imagewright reads `IMAGE_MODEL` first) |
| `GUTENKG_IMAGE_STEPS` | `4` | Default inference steps |

---

## Typical Workflows

### Expand the corpus (standard batch cycle)

This is the day-to-day workflow for adding books from the wishlist.

```bash
# 1. Pick books to add — check CORPUS_WISHLIST.md for the curated list
#    Each genre has a pre-built catalog in scripts/catalogs/

# 2. If adding a brand-new genre, register it first (one-time)
gutenkg genres add german-literature --source gutenberg   # Gutenberg source
gutenkg genres add my-ia-collection --source ia           # Internet Archive source

# 3. Download the catalog (run from repo root)
gutenkg download catalog scripts/catalogs/philosophy.txt --genre philosophy

# 4. Ingest — builds DocKG indices + registers with KGRAG
gutenkg ingest --genre philosophy

# 5. Check off completed items in CORPUS_WISHLIST.md

# 6. Refresh the author index
gutenkg authors

# 7. Commit and push
git add corpus/philosophy/
git commit -m "feat: add philosophy wishlist batch"
git push
```

Multi-genre batch (download all, then ingest all at once):

```bash
gutenkg download catalog scripts/catalogs/ancient-classical.txt --genre ancient-classical
gutenkg download catalog scripts/catalogs/french-literature.txt --genre french-literature
gutenkg download catalog scripts/catalogs/russian-literature.txt --genre russian-literature
gutenkg ingest   # rebuilds only what's new; skips already-built books
```

### Add a new genre from scratch

```bash
# 1. Register the genre (no code changes needed)
gutenkg genres add medieval-literature --source gutenberg

# 2. Create a catalog file
#    scripts/catalogs/medieval-literature.txt
#    Format: <gutenberg_id>[TAB<title>]  — see existing files for examples

# 3. Download via catalog
gutenkg download catalog scripts/catalogs/medieval-literature.txt --genre medieval-literature

# 4. Survey what you have
gutenkg download survey --genre medieval-literature

# 5. Build DocKGs and register with KGRAG
gutenkg ingest --genre medieval-literature

# 6. Refresh the author index
gutenkg authors
```

### Rebuild after book text changes

A `--force` re-download, `gutenkg authors --refresh` or a pull can change a
book's text after it was indexed. `build-corpus --update` does not see this: it
matches on node ids, so the edited book keeps its old vectors.

```bash
make check-library                            # gutenkg check-library: verse numbers, spacing, word index; --repair fixes
make stale-books                              # gutenkg stale: names stale books, prints the next command
make refresh-text GENRE="audel-electric"      # indices, full build-corpus, Swift packs, image, web catalog
make scan-image                               # before a publish: fix what it lists
make publish-worker-image                     # only if Docker Hub needs the new image
```

### Rebuild a broken genre

```bash
gutenkg ingest --force-build --genre philosophy
```

### Full corpus rebuild

```bash
gutenkg ingest --force-build
```

### Check ingest status across corpus

```bash
gutenkg download survey
```

### Ship a named subset instead of the full corpus

```bash
gutenkg bundle validate bundles/specs/philosophy-starter.toml
gutenkg bundle make     bundles/specs/philosophy-starter.toml --verify --image
```

Or the same thing through `make` (`SPEC=` resolves inside the recipe):

```bash
make build-corpus SPEC=bundles/specs/philosophy-starter.toml
make export-swift SPEC=bundles/specs/philosophy-starter.toml
make build        SPEC=bundles/specs/philosophy-starter.toml
```

See [Selective bundles](BUNDLES.md) for the spec format, filter-at-export vs.
rebuild, tag policy, and the golden-query requirement.

---

## File Layout

```
gutenberg_kg/
├── corpus/
│   ├── genres.json                         # Genre registry — edit here to add genres
│   ├── <genre>/                            # ancient-classical, philosophy, …
│   │   └── <Book Title>/
│   │       ├── <slug>.md                   # Full text (Markdown)
│   │       ├── reference.md                # Author provenance + Gutenberg metadata
│   │       └── .dockg/                     # Built by ingest (gitignored)
│   │           ├── graph.sqlite            # Graph database
│   │           └── vectors.sqlite          # Vector index (sqlite-vec)
│   ├── diaries/                            # Diary corpora (Pepys, Evelyn, …)
│   │   └── <Diary Title>/
│   │       ├── .diary/                     # Timestamped chunks (built by build-diaries)
│   │       └── .diarykg/                   # DiaryKG indices (gitignored)
│   │           ├── corpus -> ../.diary     # Symlink to chunk directory
│   │           ├── graph.sqlite
│   │           └── vectors.sqlite
│   └── authors/                            # Built by `gutenkg authors`
│       ├── index.md                        # Master alphabetical author table
│       └── <author_slug>/author.md         # Born, died, Wikipedia, works
├── src/gutenberg_kg/
│   ├── __init__.py
│   ├── audit.py                            # Corpus audit checks (gutenkg audit)
│   ├── authors.py                          # Author-index logic
│   ├── build_corpus.py                     # Consolidated bundle build orchestration
│   ├── build_diaries.py                    # Diary ingest + DiaryKG build
│   ├── corpus.py                           # Corpus model
│   ├── export_web.py                       # Web forest catalog (gutenkg export-web-catalog)
│   ├── genres.py                           # Loads genres.json; exposes ALL_GENRES
│   ├── gutenberg.py                        # Project Gutenberg download + RDF
│   ├── ia.py                               # Internet Archive download
│   ├── image_gen.py                        # FLUX.2-Klein wrapper (gutenkg imagine)
│   ├── ingest.py                           # DocKG ingest + KGRAG registration
│   ├── layout_organic.py                   # Space colonization, pipe radii, tube sweep
│   ├── mcp_server.py                       # MCP server (gutenkg mcp / gutenkg-mcp)
│   ├── model_setup.py                      # Local model download (gutenkg init)
│   ├── scene.py                            # Qt-free scene builder + seasons
│   ├── sections.py                         # Oversized-section report (gutenkg audit --sections)
│   ├── library_check.py                    # Is a built bundle fit to ship (gutenkg check-library)
│   ├── stale.py                            # Books whose index predates their text (gutenkg stale)
│   ├── vector_store.py                     # sqlite-vec store resolution
│   ├── viz3d.py                            # 3-D KG visualisation (Qt viewer)
│   ├── viz_timeline.py                     # 2-D timeline visualisation
│   ├── diary/                              # Diary parsing + chunking
│   │   ├── chunk.py
│   │   └── parser.py
│   ├── serve/
│   │   ├── Chat.py                         # Streamlit reading room
│   │   ├── entmoot.py                      # Two books in conversation (gutenkg converse)
│   │   ├── handler.py                      # Query worker (retrieval + synthesis)
│   │   └── pages/1_Browse.py               # Corpus browser page
│   └── cli/
│       ├── main.py                         # gutenkg CLI root group
│       ├── options.py                      # Shared options: REPO_ROOT, CORPUS_ROOT
│       ├── cmd_audit.py                    # gutenkg audit
│       ├── cmd_authors.py                  # gutenkg authors
│       ├── cmd_build_corpus.py             # gutenkg build-corpus
│       ├── cmd_build_diaries.py            # gutenkg build-diaries
│       ├── cmd_chat.py                     # gutenkg chat
│       ├── cmd_chunk_diaries.py            # gutenkg chunk-diaries
│       ├── cmd_converse.py                 # gutenkg converse
│       ├── cmd_download.py                 # gutenkg download *
│       ├── cmd_export_web_catalog.py       # gutenkg export-web-catalog
│       ├── cmd_genres.py                   # gutenkg genres init/list/add
│       ├── cmd_ia.py                       # gutenkg ia *
│       ├── cmd_imagine.py                  # gutenkg imagine (corpus image generation)
│       ├── cmd_ingest.py                   # gutenkg ingest
│       ├── cmd_init.py                     # gutenkg init (local models)
│       ├── cmd_query.py                    # gutenkg query
│       ├── cmd_quilt.py                    # gutenkg quilt (light-field render)
│       ├── cmd_rebuild.py                  # gutenkg rebuild-indices
│       ├── cmd_reregister.py               # gutenkg reregister
│       ├── cmd_snapshot.py                 # gutenkg snapshot
│       ├── cmd_check_library.py            # gutenkg check-library
│       ├── cmd_stale.py                    # gutenkg stale
│       ├── cmd_status.py                   # gutenkg status
│       ├── cmd_viz3d.py                    # gutenkg viz3d
│       └── cmd_viz_timeline.py             # gutenkg viz-timeline
├── docker/
│   ├── Dockerfile                          # Worker + chat image
│   ├── docker-compose.yml
│   ├── requirements-image.txt              # .venv-image: imagewright[serve,flux]
│   └── requirements-sdxl.txt               # .venv-sdxl: imagewright[serve,sdxl]
├── scripts/
│   ├── build_logo.py                       # Draws the Art Techno logo at every size
│   ├── assess_front_matter.py              # Corpus front-matter analysis
│   ├── provenance_verifier.py              # Reference.md provenance checker
│   ├── regenerate_corpus_doc.py            # Regenerates docs/CORPUS.md
│   ├── sync_corpus_docs.py                 # Syncs the README corpus table
│   └── catalogs/                           # Per-genre batch download catalogs
│       ├── science-fiction.txt
│       ├── philosophy.txt
│       ├── ancient-classical.txt
│       ├── english-literature.txt
│       ├── american-literature.txt
│       ├── french-literature.txt
│       ├── russian-literature.txt
│       ├── german-literature.txt
│       ├── sacred-texts.txt
│       └── world-literature.txt            # …and one per remaining genre
├── docs/
│   ├── APPLE_CONTAINERS.md                 # Apple `container` runtime notes
│   ├── APP_ARCHITECTURE.md                 # Worker/chat/query architecture
│   ├── CHAT_UI.md                          # The reading-room chat interface
│   ├── CHEATSHEET.md                       # Command quick-reference (this file)
│   ├── CORPUS.md                           # Full corpus book list by genre
│   ├── CORPUS_WISHLIST.md                  # Curated additions checklist
│   ├── DOWNLOAD_PIPELINE.md                # End-to-end download pipeline reference
│   ├── INSTALLATION.md                     # CLI + Docker installation
│   ├── ON_DEVICE.md                        # On-device corpus packs for the app
│   ├── PARTNERS.md                         # Collaboration and sponsorship
│   ├── SIMILAR_TO_CAP_*.md                 # SIMILAR_TO evaluation record
│   └── ingestion-pipeline.md               # Ingestion pipeline internals
├── reports/
│   └── ingest_YYYY-MM-DD_HHMMSS.md         # Auto-saved ingest reports
├── pyproject.toml                          # Package config + script entry points
└── .gitignore
```
