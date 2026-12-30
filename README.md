<p align="center">
  <picture>
    <source media="(prefers-color-scheme: dark)" srcset="https://raw.githubusercontent.com/Flux-Frontiers/gutenberg_kg/main/assets/logos/gutenbergkg_banner.png">
    <img src="https://raw.githubusercontent.com/Flux-Frontiers/gutenberg_kg/main/assets/logos/gutenbergkg_banner_paper.png" alt="GutenbergKG — The Knowledge Press" width="720"/>
  </picture>
</p>

<p align="center">
  <a href="https://github.com/Flux-Frontiers/gutenberg_kg/actions/workflows/ci.yml"><img src="https://github.com/Flux-Frontiers/gutenberg_kg/actions/workflows/ci.yml/badge.svg" alt="CI"/></a>
  <a href="https://github.com/Flux-Frontiers/gutenberg_kg/actions/workflows/docs.yml"><img src="https://github.com/Flux-Frontiers/gutenberg_kg/actions/workflows/docs.yml/badge.svg" alt="Docs"/></a>
  <a href="https://www.python.org/"><img src="https://img.shields.io/badge/python-3.12%20%7C%203.13-blue.svg" alt="Python"/></a>
  <a href="LICENSE"><img src="https://img.shields.io/badge/code-Elastic--2.0-lightgrey.svg" alt="Code License"/></a>
  <a href="https://www.gutenberg.org/"><img src="https://img.shields.io/badge/texts-Public%20Domain-green.svg" alt="Texts License"/></a>
  <img src="https://img.shields.io/badge/version-1.51.0-blue.svg" alt="Version"/>
  <img src="https://img.shields.io/badge/corpus-265%20books-orange.svg" alt="Corpus"/>
  <img src="https://img.shields.io/badge/nodes-1.4M-green.svg" alt="Nodes"/>
  <img src="https://img.shields.io/badge/edges-5.5M-green.svg" alt="Edges"/>
  <a href="https://doi.org/10.5281/zenodo.20045389"><img src="https://img.shields.io/badge/DOI-10.5281%2Fzenodo.20045389-blue.svg" alt="DOI"/></a>
</p>

# GutenbergKG — The Knowledge Press

**A local, source-grounded way to ask better questions of great books.**

GutenbergKG turns public-domain texts into a queryable library of knowledge graphs. Instead of searching for a word in one book at a time, you can explore an idea across works—then read the passages that support what you find.

Ask how Stoics, novelists, and sacred texts treat suffering; find accounts of the Great Fire in Pepys; compare what Rousseau and Thoreau mean by freedom. Retrieval is local and works without an LLM. An optional local or cloud model can turn the retrieved passages into a cited synthesis, but the evidence remains visible and inspectable.

The included corpus contains **265 texts in 20 genres**: literature, philosophy, drama, diaries, sacred texts, travel, natural history, and technical reference. It is a working library, not a benchmark-sized black box.

> **GutenbergKG is for readers, researchers, and builders** who want semantic discovery with a path back to the original text.

## 🌳 New: walk the library as a forest

### Knowledge Press Forest, in your browser

**[Open Knowledge Press Forest](https://flux-frontiers.github.io/knowledge_press/)**. It runs in the browser; there is nothing to install.

Every book in the corpus is a tree, and the 265 trees stand in genre groves. You drive a lantern cart through them, along a ring road that links every grove or off it between the trunks. Each tree is grown from its book's DocKG graph by the same space-colonization rule `gutenkg viz3d` uses, so a book has the same silhouette in both. At the hub stands the corpus redwood, one tree for the whole library, with a limb reaching toward every book.

- **G** opens the grove atlas and **B** lists every book; both jump you there.
- **Q** rides the ring road. The tour stops at each grove and narrates it, as a caption and aloud.
- Type a word (`stoic`, `freedom`, `sea`) in the lantern field to light the groves that match.
- Tap the clock to change the time: the live clock follows your local sun and moon phase, or pick dawn, day, dusk or night. At night the stars and the lantern carry the scene.
- Seasons change the canopy; winter drops it so the wood shows. On a phone, use the on-screen stick.

The public site opens books from static chapter files, so reading needs no worker. Controls, the local worker setup and a map from this repo's Python to the forest's TypeScript are in the forest's [README](https://github.com/Flux-Frontiers/knowledge_press/blob/main/web/README.md). The source lives in the [knowledge_press](https://github.com/Flux-Frontiers/knowledge_press) repo's `web/`, a React + Vite + [`@react-three/fiber`](https://github.com/pmndrs/react-three-fiber) app. To run it locally:

```bash
git clone https://github.com/Flux-Frontiers/knowledge_press
cd knowledge_press && make web-install web-dev
```

The book catalog is generated from the corpus rather than hand-maintained — `gutenkg export-web-catalog` (also `make export-web-catalog`) counts DocKG chunk nodes per book and writes the forest's `src/game/catalogPart*.ts` in a sibling knowledge_press checkout (`KNOWLEDGE_PRESS_DIR` to point elsewhere), so the forest follows the corpus instead of drifting from it. Each book also carries its literary year (first published, performed or composed) from `corpus/pub_dates.tsv`, which drives the forest's timeline; see [Literary years](docs/PUB_DATES.md). `gutenkg export-web-books` (also `make export-web-books`) writes each book's chapters from the Swift packs as `web/public/books/<slug>.json`, which is how the published forest reads books without a worker.

### Moots: books that talk to each other

A moot seats two books and lets them discuss a topic. Each book speaks only from passages of its own text, in its author's voice, and answers what the other just said. A language model writes each turn, and every quotation left in the transcript is checked to be the book's exact words.

In the forest, the **Moots** button plays saved moots: each turn appears as a speech bubble, the speaking tree is ringed in its color, and the turns can be read aloud, in voices matched to each author where the browser has them. Playing a saved moot needs nothing installed.

The same author voices go with every book: `gutenkg export-web-catalog` puts them in the forest's catalog and `gutenkg export-swift` in the app's `core.pack`, so the forest reads each book aloud in a voice that matches its author, and the app's packs carry the same voices for its reader.

To hold a new moot, run `gutenkg converse` against a local worker and a model backend (local oMLX or Ollama, or any OpenAI-compatible host), then export it for the forest:

```bash
gutenkg converse "philosophy/Meditations" "philosophy/The Prince" --topic virtue --out moot.json
gutenkg export-web-moots moot.json
```

The forest can also hold a live moot: choose **Hold a new moot**, pick two books and a topic, and your local worker makes each turn while you watch. It works from the forest's dev server in any browser, and from the published forest in Chrome once you allow local network access.

[Moots](docs/MOOTS.md) covers the options, how a turn is grounded, live moots, and the author voices.

### Books grow into natural-looking trees (in progress)

A knowledge graph does not have to be drawn as a hairball. Each book now grows into a tree, and the growth is structural rather than decorative. The book's text chunks become attraction points and the branches are produced by space colonization (Runions, Lane & Prusinkiewicz, 2007), so every limb is a real path through the graph—document → section → chunk cluster—and the canopy's shape is the book's shape. Branch radii follow the pipe model, so a limb carrying half the text is visibly thicker.

Two books of different structure therefore grow different silhouettes, and a given book grows the same tree every time: the seed comes from its slug, not from Python's per-process `hash()`. Hamlet is 420 chunks carried on 305 limbs.

```bash
gutenkg viz3d                                     # tick "Organic tree", pick a book
gutenkg quilt --book Hamlet --season autumn       # spring, summer, autumn, winter
gutenkg quilt --book Pepys --still                # one 1600x1600 PNG instead of a quilt
```

`gutenkg viz3d` is still under development. Its default view, the schematic forest shown before you tick "Organic tree", is hard to navigate; the organic single-tree view, `quilt` and `--still` are the reliable ways to look at a tree for now.

`--still` renders the quilt's center view once, as a square PNG (`--size` sets the edge in pixels), for a quick look at a tree without a Looking Glass or a 48-view render. `--plain`, `--season` and `--zoom` apply to it as well.

There are four seasons. `--season winter` drops ninety percent of the leaves, which is the point—bare wood is where the pipe model shows.

### If you own a Looking Glass display, cast to it

This is the part that is genuinely new context rather than a nicer picture. A [Looking Glass](https://lookingglassfactory.com/) panel shows a *light field*: dozens of views at once, so the tree has real depth and holds still in space while you move your head around it. No glasses, no headset. Two people can lean over the same tree at the same time and see it from their own angles.

Rendering to one is handled by [quiltwright](https://github.com/suchanek/quiltwright), a separate library for turning ordered sweeps of views into light-field quilts.

```bash
gutenkg quilt --book Hamlet                       # 48 views, one 7680x4320 quilt
gutenkg quilt --book Pepys --orbit 180 --cast     # turntable video, straight to the display
```

Hamlet's 8x6 quilt for the 16" Gen3 Landscape takes about two seconds on an M5 Max. The stereo depth budget is printed before every render, so an over-wide disparity shows up at no cost rather than after all 48 views. The viewer has a **Cast to LG** button that does the same thing for whatever is on screen.

No panel? Nothing is lost. A quilt is an ordinary PNG and the trees above render without any display hardware at all.

`viz3d` and `quilt` need the `viz3d` extra; see the [cheatsheet](docs/CHEATSHEET.md#visualisation-and-light-field-rendering) for every option of `viz3d` and `quilt`.

## What makes it useful

- **Ask across books, not just within them.** Search semantically by theme, scene, question, or concept.
- **Keep the source in view.** Results are ranked passages with their work, author, genre, and path—not an answer detached from its evidence.
- **Run locally.** The query layer is a SQLite graph plus vector index, so retrieval needs no LLM or remote service.
- **Grow the library reproducibly.** The `gutenkg` CLI downloads, cleans, structures, indexes, and registers new texts from Project Gutenberg, Internet Archive, or local Markdown/text files.

Under the hood, each work becomes a [DocKG](https://github.com/Flux-Frontiers/doc_kg) knowledge graph; diary material uses [DiaryKG](https://github.com/Flux-Frontiers/diary_kg), with each diary's parse audited (`make audit-diaries`). [KGRAG](https://github.com/Flux-Frontiers/KGRAG) federates those graphs into genre and corpus-wide search. The app's packs come from `make export-swift`, which fails if they lose any of the books' or diaries' text and reports how many of 58 questions with known answers find a right passage in the top 10. The worker searches the diaries by meaning and by matching words, as the app does, and a question that names one diarist searches only [that writer's diaries](docs/CHAT_UI.md#how-the-diaries-are-searched). Editors' notes in the diaries are shown to the reader but not searched; `make build-diaries SEARCH_NOTES=1` makes them searchable.

## Choose a path

| If you want to… | Start here |
|---|---|
| Walk the corpus as a forest | Open [Knowledge Press Forest](https://flux-frontiers.github.io/knowledge_press/). |
| Have two books discuss a topic | Play a saved moot in the forest, or hold one with `gutenkg converse`. See [Moots](docs/MOOTS.md). |
| Ask the corpus on an iPhone, iPad or Mac | Install [The Knowledge Press](https://apps.apple.com/us/app/the-knowledge-press/id6812116080) from the App Store. See [Knowledge Press apps](docs/KNOWLEDGE_PRESS.md). |
| Explore the library in a browser | Build the local app below, then open the chat UI. |
| Work from the terminal or add texts | Follow the [CLI installation guide](docs/INSTALLATION.md#cli-workflow). |
| Understand a command or corpus-maintenance workflow | See the [cheatsheet](docs/CHEATSHEET.md). |
| See every title in the corpus | Browse [the corpus catalog](docs/CORPUS.md). |
| Understand the retrieval and build architecture | Read the [ingestion pipeline](docs/ingestion-pipeline.md). |
| Ship a named subset instead of the full corpus | See [selective bundles](docs/BUNDLES.md). |

## Run the local reading room

The Knowledge Press is a self-contained Docker app: a query worker, a Streamlit chat interface, and an optional image service. The first build prepares local indices from the tracked source texts; later starts reuse the image.

```bash
git clone https://github.com/Flux-Frontiers/gutenberg_kg
cd gutenberg_kg
make bootstrap DRY_RUN=1  # check requirements and show what it would install
make bootstrap            # install Poetry deps and local models, copy docker/.env
make bootstrap PROVIDER=omlx  # also set up an LLM: omlx | openai | anthropic | none
make build-corpus         # build DocKG + DiaryKG indices (~30 min on Apple Silicon)
make build                # bake the corpus into the Docker image
make chat                 # start the worker and reading room
```

Open **http://localhost:8501** and ask a question. Use `make up` instead of `make chat` to also start the local image service; use `make stop` to shut down services.

For answers written by a local LLM on Apple Silicon, `make models` picks an answer model and a moot model that fit the Mac's memory, downloads them into oMLX, tests them and writes them to `docker/.env` (oMLX must be installed and running). It also has the FLUX image server unload its model after five idle minutes (`IMAGE_IDLE_UNLOAD_S`). If the model returns nothing, the answer carries a `synthesis_error` saying why instead of coming back blank. `make up` and `make chat` first run `make check-models`, which stops when oMLX is running without a configured model. [Models](docs/MODELS.md) lists every model and how to install it.

The bundle and Docker image are large because the corpus and its vector indices travel with the app. That is deliberate: once built, the reading room has no runtime dependency on a hosted corpus.

For prerequisites, non-Apple-Silicon notes, smaller setups, cloud synthesis with OpenAI or Anthropic, and image generation, see [Installation](docs/INSTALLATION.md). For what the interface shows and how it handles sources, see [The Knowledge Press chat UI](docs/CHAT_UI.md).

### Runtime: Docker or Apple `container`

By default the local app runs on Docker. On Apple Silicon with macOS 26 you can skip Docker Desktop entirely and use Apple's native [`container`](https://github.com/apple/container) CLI instead — same `make` targets, one extra variable:

```bash
container system start  # once per boot
make build RUNTIME=apple
make up RUNTIME=apple
```

To make Apple the default, `export RUNTIME=apple` in your shell profile; `RUNTIME=docker` on a command still overrides it. Run one runtime at a time. The worker answers only this Mac unless `WORKER_BIND=0.0.0.0` is set in `docker/.env` (see [serving phones and other devices](docs/INSTALLATION.md#serving-phones-and-other-devices-on-your-lan)); with Docker Desktop and Apple's container services both running, other devices cannot connect to it even then; `make up` refuses to start in that state, and `make down-all` stops both. Setup, caveats, and how the two runtimes differ are covered in [`docs/APPLE_CONTAINERS.md`](docs/APPLE_CONTAINERS.md).

## Manage the library from the terminal

Use `gutenkg` to search the locally ingested corpus—Docker is not required:

```bash
# Search the full corpus
gutenkg query "the nature of justice"

# Search a genre-specific local corpus
gutenkg query "characters who seek revenge" --corpus gutenberg-russian-literature
```

Run `gutenkg ingest` first to build the per-book indices and register them locally.

## Build a library of your own

The project is also an ingestion tool. Add a book, a catalog, an Internet Archive work, or a directory of local Markdown/text; then index it into the same discovery layer.

```bash
# Download and index a known Project Gutenberg work
gutenkg download book 2701 --genre american-literature
gutenkg ingest --genre american-literature

# Inspect what is present and indexed
gutenkg status
```

A title you give an ID, with `--title` or in a catalog, is checked against the one Gutenberg gives it, and an ID that names a different book is refused before any text is fetched. `--dry-run` runs the same check; `--no-title-check` allows a deliberate rename.

The complete workflows—including catalogs, genre management, provenance, and rebuilding after a clone—are in the [CLI cheatsheet](docs/CHEATSHEET.md) and [download pipeline](docs/DOWNLOAD_PIPELINE.md).

## Corpus at a glance

<details>
<summary><b>Full genre breakdown</b> — every genre with book, node, and edge counts, sorted by book count</summary>

<!-- BEGIN corpus-table (generated by scripts/sync_corpus_docs.py — do not edit by hand) -->
| Genre | Books | Nodes | Edges |
|-------|------:|------:|------:|
| Philosophy | 39 | 207,592 | 721,195 |
| English Literature | 38 | 187,151 | 836,712 |
| American Literature | 27 | 110,234 | 389,557 |
| Ancient & Classical | 24 | 123,616 | 473,927 |
| Science Fiction | 16 | 52,001 | 180,043 |
| Horror | 16 | 43,663 | 165,112 |
| Russian Literature | 15 | 98,465 | 451,691 |
| French Literature | 12 | 89,523 | 415,351 |
| Biography | 12 | 74,859 | 293,955 |
| Drama | 12 | 19,680 | 76,246 |
| Letters | 8 | 47,469 | 150,201 |
| Technical Reference (IA) | 8 | 62,020 | 167,707 |
| Natural History | 7 | 44,823 | 157,476 |
| Sacred Texts | 7 | 29,022 | 137,871 |
| Travel | 6 | 57,125 | 197,025 |
| German Literature | 5 | 15,691 | 48,659 |
| World Literature | 4 | 18,541 | 66,008 |
| Diaries | 4 | 89,941 | 448,438 |
| Shakespeare | 4 | 6,271 | 20,974 |
| Spanish Literature | 1 | 11,431 | 52,843 |
| **Total** | **265** | **1,389,118** | **5,450,991** |
<!-- END corpus-table -->

</details>

Browse the complete, title-level [corpus catalog](docs/CORPUS.md); prospective additions live in the [corpus wishlist](docs/CORPUS_WISHLIST.md).

## Corpus-grounded images

On Apple Silicon, `gutenkg imagine` can retrieve passages, turn them into a visual brief, and render an illustration locally. This is an optional creative layer—not a substitute for the source text.

```bash
gutenkg imagine --query "the Great Fire of London" --book pepys --size 1536x864
gutenkg imagine --query "plague in London" --book pepys --corpus-only
```

The second command is a useful way to inspect retrieval without generating anything. Setup and full options are in the [image-generation cheatsheet](docs/CHEATSHEET.md#corpus-grounded-image-generation).

## Give the corpus to an AI agent

`gutenkg mcp` serves the consolidated bundle to Claude Code, Cursor or any MCP
client. Its first five tools -- `stats`, `query`, `pack`, `get_node` and
`neighbors` -- have the same names on every Flux-Frontiers KG server; it adds
`generate_image` and `corpus_imagine`.

In Claude Code, install the `gutenkg` plugin. It brings the server and the
GutenbergKG skill, and runs the globally installed `gutenkg`
(`uv tool install "gutenberg-kg[mcp]"`):

```
/plugin marketplace add Flux-Frontiers/KGRAG
/plugin install gutenkg@flux-frontiers
```

The same plugin installs in Codex:

```bash
codex plugin marketplace add Flux-Frontiers/KGRAG
codex plugin add gutenkg@flux-frontiers
```

```bash
gutenkg build-corpus          # the server reads bundles/gutenberg-all
gutenkg mcp --manifest        # list the tools without opening the bundle
```

Configuration, options and the full tool list are in the
[MCP server guide](docs/MCP.md).

## Project ecosystem

GutenbergKG is one corpus in the broader **Tree of Knowledge**: interoperable, domain-specific knowledge graphs that can be queried independently or together. The underlying projects are [DocKG](https://github.com/Flux-Frontiers/doc_kg) for document graphs and [KGRAG](https://github.com/Flux-Frontiers/KGRAG) for federated retrieval.

We welcome research collaborators, library and digital-humanities partners, and infrastructure sponsors interested in extending access to public-domain knowledge — see [`docs/PARTNERS.md`](docs/PARTNERS.md) for what we're looking for and what partners get. Contact [suchanek@flux-frontiers.com](mailto:suchanek@flux-frontiers.com).

## Citation

If you use GutenbergKG in research, use GitHub’s **Cite this repository** button or [`CITATION.cff`](CITATION.cff).

```bibtex
@software{suchanek2026gutenbergkg,
  author       = {Suchanek, Eric G.},
  title        = {{GutenbergKG}: The Knowledge Press},
  year         = {2026},
  version      = {1.51.0},
  publisher    = {Flux-Frontiers},
  doi          = {10.5281/zenodo.20045389},
  url          = {https://github.com/Flux-Frontiers/gutenberg_kg}
}
```

## License

Two different things live here, under two different terms.

**The texts are public domain.** They were sourced from [Project Gutenberg](https://www.gutenberg.org/) and the [Internet Archive](https://archive.org/); GutenbergKG is an independent project with no affiliation with or endorsement from either organization.

**The engine and tooling are [Elastic License 2.0](LICENSE).** That is the whole repository -- the Python package, the corpus pipeline, the docs. Use it, modify it, redistribute it; you may not offer it as a hosted service.

The Knowledge Press, the iOS and macOS app, and the web forest moved to [knowledge_press](https://github.com/Flux-Frontiers/knowledge_press), which carries their own license terms.

**The names and artwork are licensed by none of the above.** See [TRADEMARK.md](TRADEMARK.md).
