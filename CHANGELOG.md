# Changelog

All notable changes to GutenbergKG are documented here.

Format follows [Keep a Changelog](https://keepachangelog.com/en/1.0.0/).

---

## [Unreleased]

### Added

- `gutenkg check-library` checks a built bundle's verse numbers, spacing and word
  index against `corpus/`, and `--repair` fixes the first two without a rebuild.
  `export-swift`, `gutenkg bundle image`, `make build` and
  `make publish-worker-image` stop when the check fails.
- *The Myths of the North American Indians* by Lewis Spence (Gutenberg #42390),
  in `world-literature`. The library has 266 books. Its 255 subheadings are
  restored from the Gutenberg HTML edition, page numbers are removed, and a
  labeled note at the top says it is a 1914 retelling with outdated views.

### Changed

- Picture prompts written from a passage no longer describe Muhammad. A passage
  that names him gets an empty scene: the place and the objects, with nobody in
  it. This covers `gutenkg imagine`, the MCP tools and the worker's `rewrite`,
  which the app uses.
- In the whole library, a question that names one diarist no longer searches
  the books, as in the app. The books stay in when the library has one by that
  writer (Boswell) or the diaries have nothing. On 140 blind questions the right
  day is in the top five for 80, from 75, and in the top 12 for 102, from 94.
  These searches take about 60 ms, from about 1.1 s.
- The lock and the worker image's pins move to doc-kg 0.36.0 and kgmodule-utils
  0.42.0. The MCP tools' `query` and `pack` list every direct match before any
  neighbor. The worker has its own search, which is unchanged.

### Fixed

- The worker's `get_chapter` returns a chapter as the source has it. It put a
  blank line between every two chunks, inside paragraphs and verse lines too,
  and repeated the words that two chunks share. `build-corpus` now records the
  source's spacing in the bundle (`chunk_gaps` in `graph.sqlite`). With an
  older bundle the repeats go and the blank lines stay. Diaries are unchanged.
- The King James Bible and Apocrypha show their verse numbers, each verse on
  its own, in Browse and in search results. The library build stripped them from
  the text it stored. The app packs and the web books take the numbers from the
  next library build. Search is unchanged: the vectors and both word indexes
  leave the numbers out.

## [1.51.0] - 2026-12-30

### Changed

- The worker searches the diaries the way the app does. A question that names
  one diarist searches only that writer's diaries, without the name, and
  keyword matches (BM25) are merged with the embedding matches. Before, the
  worker's diary search used embeddings alone. On 140 blind questions the
  right day is in the top five for 86, from 66, and in the top 12 for 108,
  from 82. The word index is built in memory at startup, in about 0.3 s; no
  rebuild is needed.
- The diary planner is the shared one, `kg_utils.retrieval.diary_plan`. The
  worker keeps its prompts and the names that pick a diary. Plans and picks
  are unchanged. The kgmodule-utils floor is 0.41.0.
- A full `build-corpus` no longer deletes `vectors.sqlite` first.
  kgmodule-utils 0.41.0 shrinks the file when it wipes it.
- The worker image, the lock and the minimum versions move to kg-rag 0.30.1 and
  doc-kg 0.35.1. doc-kg 0.35.1 indexes text without verse numbers in a verse
  document. On this library that is five more passages, all in *The Apocrypha*,
  and they appear at the next `make build-corpus`.
- The lock carries imagewright 0.3.0 and quiltwright 0.17.1.

## [1.50.0] - 2026-12-29

### Added

- *The Apocrypha* (King James Version, #124). All 15 books and their 5,705
  verses are in the verse index. The converter missed three headings, and two
  books had no `chapter:verse` numbers, which the verse chunker skips without
  a warning; both were corrected in the text and noted in its `reference.md`.
  No wording was changed. The corpus holds 265 books.
- `gutenkg export-swift --verify` scores 58 labeled questions and reports how
  many put a right passage in the top 10. `labeled_queries.py` holds 47 diary
  questions, each with the day or days that answer it, and 11 of the golden
  queries, each with the book that answers it. The result goes under
  `relevance` in `manifest.json`. It is a report and fails nothing. A question
  whose diary or book is not in the packs is skipped.
- `gutenkg chunk-diaries --search-notes`, or `make build-diaries
  SEARCH_NOTES=1`, leaves the editor's notes in the entry text so they are
  searched too. `.diary_notes.json` records the choice, and `export-swift`
  then marks no passage as a note. It is a build option because a note that
  can be searched needs a vector in every store: it takes effect at the next
  rebuild and export.
- `search_pack` takes `author`, the scope the app uses for a question that
  names one diarist.

### Changed

- **Editor's notes stay in a diary for the reader and are no longer searched.**
  The parser follows the square brackets through each dated entry and takes
  out every note of 40 characters or more, and every Footnote, Sidenote and
  Illustration: 877 in Pepys, 467 in Evelyn, 117 in Boswell. Only the
  diarist's own text is split, embedded and searched. The notes go to
  `.diary_notes.json`, copied into `.diarykg/notes.json`; `export-swift` and
  the worker's diary reader put each one back as a paragraph of its own after
  the passage it was cut from. No searchable passage then holds a note (857
  did). Five entries whose brackets do not pair are corrected by a table; a
  new one fails the parse. No model is involved. Needs the four diaries
  rebuilt and a new export. Of 47 test questions the right day is in the first
  ten for 29, against 32 with the notes searched as they are in 1.49.0
  (measured 2026-12-24).
- KG pins: doc-kg 0.35.0. A chunk or section over 1,024 characters is now
  embedded whole, in overlapping windows, where only its first 1,024
  characters were before. Takes effect at the next full `build-corpus`; 3,245
  of 380,901 book chunks get a new vector, and the few diary chunks that long.
- KG pins: kgmodule-utils 0.41.0, in the lock and the worker Dockerfile.

### Removed

- *The Quran* (Rodwell translation, #2800). The edition mixes the translator's
  preface and notes with the verses, and search returned them as the book's
  own text. The golden query about it is now "What does Confucius say about
  filial piety?".

### Fixed

- **The transcriber's lists of quotable lines are no longer part of Pepys.**
  Each year ended with an "ETEXT EDITOR'S BOOKMARKS" list that joined 31
  December, so a search for a famous line found that day.
- **Text after a date that cannot be is kept.** "31st, Sir Richard Stayner..."
  inside the entry for 20 February 1662 opened a day that does not exist, and
  the text was dropped.
- `gutenkg snapshot save` says when nothing changed and nothing was saved. It
  would have failed with an `AttributeError` once kgmodule-utils 0.41 returns
  no path for an unchanged snapshot.

## [1.49.0] - 2026-12-28

### Added

- `analysis/HISTORICAL_EMBEDDING_RECALL_20261227.md`: a survey and measured
  comparison of embedding models for the diaries. On 47 diary questions
  BGE-small put the right day in the top ten for 34 and Arctic-Embed-m-v1.5
  for 38 to 40. It recommends no model change yet. The dev group gains
  `datasets`, `einops` and `nltk` for its scripts.

### Changed

- `build-corpus` embeds chunks and sections only, the two kinds the worker and
  the app search. Topics, entities, keywords and documents stay in the graph
  but no longer get vectors, which were 47% of the bundle's vector store and
  never read by either. Worker and app search results do not change. The
  local tools that call `DocKG.query` with no kind filter (`gutenkg imagine`,
  the `gutenkg` MCP server) now seed on chunks and sections only and return
  different passages. Takes effect at the next full build; `--update` on an
  older bundle prunes the unused vectors.
- KG pins: doc-kg 0.34.0, diary-kg 0.109.0, kg-rag floor 0.30.0. With
  diary-kg 0.109.0, `build-diaries` embeds chunks only; an existing diary
  index shrinks when rebuilt with `--force`.

### Fixed

- A full `build-corpus` writes a fresh `vectors.sqlite`. It used to drop the
  tables inside the old file, and SQLite keeps a file's size when tables are
  dropped, so a build that wrote fewer vectors left the difference as empty
  space: 581 MB of a 1.33 GB file after the change above. `--update` still
  writes into the existing file. Restart anything that has the bundle open
  after a full build.

## [1.48.0] - 2026-12-27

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

## [1.47.1] - 2026-12-26

### Changed

- **The worker's guide prompt matches The Knowledge Press 2.2.1.**
  `GUIDE_SYSTEM` takes the app's new text: answer first, gather the details by
  subject, never copy a passage's label, and give dates only when the reader
  asks when. Answers are about a quarter shorter on both worker models.
- **The worker's diary search no longer trusts the model's guess at a date.**
  The answer model used to guess the dates a question was about, and the
  search looked only inside them, so a wrong guess hid the right day. Now the
  search without dates and the search inside the guess are woven into one
  list of 40 entries, the model sees each entry with the date it was written
  and picks those that answer, and the picked days lead the results. On 44
  questions with known dates the right day reached the first 12 passages for
  35 with Qwen3 8B (24 before) and 37 with Qwen4 35B (32 before). The pick
  adds about 3 seconds, only to questions that name a diarist or a date.

## [1.47.0] - 2026-12-24

### Changed

- **Editor's notes in the diaries are read but not searched.** `export-swift`
  follows the square brackets through each diary day and marks a passage that
  is nine-tenths or more note (`passages.editor_note`): 1,131 of 34,747. A
  marked passage has no vector and no row in the word index, and stays in the
  pack for the reader. Notes are in modern words, so they came before the
  diary: 14 of the first 20 passages for "the coronation of Charles II". The
  36 days whose brackets do not pair are left as they were. The worker's own
  diary search is unchanged. Needs a new export; no index is rebuilt.
- **The on-device guide describes the `editor_note` column** (#333), in "The
  pack schema" of `docs/ON_DEVICE.md`.
- **kg-rag 0.28.0.** The floor, the lock and the worker image's pin move from
  0.27.0.

### Fixed

- **Long diary days read in order.** A day of more than ten parts was joined
  in name order, so part 10 came before part 2: 160 of the 5,814 days in the
  four diaries. The worker's reader and `export-web-books` now put the parts
  in number order. The indexes do not need a rebuild; the web books need a
  new export.

## [1.46.2] - 2026-12-22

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

## [1.46.1] - 2026-12-21

### Added

- **`export-swift --verify` checks that the packs hold all their text.**
  Each parsed diary entry must be covered by that day's passages in
  `diaries.pack`, and each book by its passages' source slices in
  `gutenberg.pack` (heading lines aside; verse documents verse by verse).
  A gap of 10 or more characters fails the export and is listed in
  `text_gaps.tsv`; the kept share goes into `manifest.json`. The 1.46.0
  export, built with doc-kg 0.32.0, fails it with 1,377 gaps (books kept
  99.976% of their text, diaries 99.879%). With doc-kg 0.32.1 and the
  parser fixes below it passes with no gaps: the four rebuilt diary indexes
  (128 characters left, all in pieces under 10), all 261 books chunked
  afresh, and 15 of the worst books run through the real semantic ingest.
  The earlier checks each stopped one stage short of the shipped files, and
  this one starts from the parsed entries: a word-by-word comparison of each
  diary's text with its entries found the two parser losses below.
- **An audit of every diary parse.** `make audit-diaries` checks Pepys,
  both Evelyn volumes and Boswell: dates inside each diary's span, no date
  repeated or running backwards unless the text prints it so (each such
  case is recorded with its reason), and no paragraph starting with a day
  marker left inside another entry. Pepys is also checked against the
  calendar (every day from 1 January 1660 to 31 May 1669 has an entry or a
  recorded reason for having none) and Boswell's weekdays against 1773. It
  writes each audited entry list (date, source line, content hash) to
  `entries.audit.tsv` beside the diary, and `tests/test_diary_audit.py`
  fails when a parse no longer matches. Run against the old parsers, the
  audit reports 53 unexplained Pepys gaps, 50 missed Pepys day markers and
  10 missed Evelyn entries.
- **A check that the diary chunks keep all the text.** After chunking,
  each entry's chunks, read in order, must give back the parsed entry;
  only pieces under ten characters ("To bed.") may be missing, which
  diary-kg drops as fragments. `gutenkg chunk-diaries` fails a diary
  whose chunks lose or reorder text, and `make audit-diaries` and
  `tests/test_diary_audit.py` check the same on a chunked corpus. Run
  against the last build, it fails 2,931 of 3,411 Pepys entries.

### Changed

- **doc-kg 0.32.1** (lock, Dockerfile and floor). Its chunker dropped any
  piece under 50 characters: closing lines of diary entries ("So to supper,
  prayers, and bed.") and plays' one-line speeches, each under its own
  speaker heading (The House of Atreus lost 6.8% of its text from its
  chunks). Short pieces now join a neighbor. The whole corpus must be
  rebuilt for this to take effect.
- **diary-kg 0.107.0** (lock, Dockerfile and floor). Its chunker took
  `max_chunks_per_entry=0` as a cap: it kept the first chunk, sorted the
  rest by length and dropped the shortest. The four diaries held 86.96%
  of their parsed text (Pepys 85.03%), and about a quarter of Pepys
  entries came out of order. With 0.107.0 they keep all of it. The
  diaries must be rechunked (`make chunk-diaries`, then
  `make build-diaries`) for this to take effect.

### Fixed

- **The diaries keep their footnotes.** The parser cut every bracketed
  note out of the entries: Wheatley's notes in Pepys, Evelyn's numbered
  footnotes (some with whole letters in them) and Boswell's. Each now stays
  in the entry it annotates; only the bare "[4]" markers go. The diaries'
  text the export check compares grows from 6.64 to 7.05 million characters.
- **Evelyn's and Boswell's openings are entries.** Text before the first
  dated entry was dropped. Evelyn's memoir of his birth, parents and
  boyhood (about 1,900 words) now starts on 31 October 1620, the birth date
  it gives, and its year-only paragraphs ("1623.") before 1632 are filed
  under 1 January of that year: Evelyn Volume 1 has 883 entries, up from
  876. Boswell's narrative from the epigraph after the dedication to the
  first dated day (about 3,500 words: Johnson's character, the letters
  that set up the tour, his arrival) is filed under 14 August 1773, the day
  Johnson reached Edinburgh: 89 entries, up from 88.
- **A heading inside a diary entry no longer hides the text after it.**
  The parser joined "### MEDITATION ON A PUDDING" onto the paragraph that
  follows, and DocKG read the whole line as a heading, so Johnson's essay
  (667 characters) was never indexed. Heading markers inside an entry are
  now removed and their words kept. Four entries change: Evelyn 19 November
  1644 and Boswell 5 September, 17 and 24 October 1773.
- **50 Pepys entries were merged into the day before.** The parser missed
  four ways the text marks a day: Pepys's own 2d, 3d, 22d and 23d (40
  entries), a colon ("27th:", 7), no punctuation ("31st Office day.", 2)
  and a stray space ("21 st.", 1). Among them was the coronation of Charles
  II (22 and 23 April 1661), filed under the 21st. Pepys now parses to
  3,411 entries for the 3,439 days from 1 January 1660 to 31 May 1669; the
  rest are days he covered in one entry, a 13-day gap in October 1668, days
  with no entry. Three days the text misnumbers ("4th." for 14 November
  1661, "10th." for 20 May 1662, a second "5th." for 6 December 1664) are
  corrected from a short list keyed by their opening words. "2d" and "6d" are also
  pence, so the old form counts only at the start of a paragraph. The
  diaries index must be rebuilt for the fix to take effect.
- **10 Evelyn entries were merged into the one before or dropped.** The
  parser missed a weekday before the date ("Sunday 7th July, 1650."), day
  ranges ("9th-16th June, 1700.", "8th to 30th November, 1691.", filed
  under the first day) and a feast before the year ("8th February, Ash
  Wednesday, 1665."). Entries under 10 characters ("8th July, 1669.
  Oxford.", "A fast.") were dropped, as was "29th February, 1671.", a day
  1671 did not have; it is now filed under the 28th. Evelyn now parses to
  876 and 1,436 entries (was 875 and 1,427). Boswell needed no change.

## [1.46.0] - 2026-12-21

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

## [1.45.0] - 2026-12-12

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

## [1.44.2] - 2026-12-10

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

## [1.44.1] - 2026-12-09

### Changed

- **The export and the worker take their embedder from kg_utils.**
  `export_swift` (the golden parity file) and the serve worker imported
  `SentenceTransformerEmbedder` from kg-rag's private `kg_rag._embedders`;
  both now import it from `kg_utils.embedder`, the class that builds the
  corpus vectors. `export-swift` no longer needs the `kgdeps` extra for it.
- **`sentence-transformers` is capped below 6.** It came only through doc-kg
  and kgmodule-utils, which leave it uncapped, so a fresh install resolved
  6.x. The lock is unchanged at 5.7.0.

## [1.44.0] - 2026-12-03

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

## [1.43.1] - 2026-11-23

### Security

- **imagewright floor raised to 0.2.0** in `pyproject.toml`,
  `docker/requirements-image.txt` and `docker/requirements-sdxl.txt`, with the
  lock moved to match. imagewright 0.2.0 leaves `ImageConfig.api_key` out of
  the dataclass `repr()`, so printing or logging an image config no longer
  exposes the OpenAI key. It also adds `imagewright service install`; no API
  this repo uses changed.

## [1.43.0] - 2026-11-23

### Changed

- **The worker's image synthesizer is imagewright's.** `serve/handler.py`
  builds it with `imagewright.ImageSynthesizer` and resolves a per-request
  `image_backend` itself, with the same environment variables and fallbacks
  as before. It no longer uses `kg_utils.synthesis`'s image half, which is
  due to be removed from kgmodule-utils.

## [1.42.0] - 2026-11-22

### Changed

- **Dependencies refreshed** (`poetry update`): 29 packages, none of them
  fleet packages. The one major move is smart-open 9.0.4 -> 10.0.0, an
  indirect dependency.

### Removed

- **The `gutenkg-image-server` and `gutenkg-sdxl-server` aliases.** Run
  `imagewright serve --backend flux` or `--backend sdxl`, as `make
  image-server`, `make sdxl-server` and the LaunchAgent already do. A
  LaunchAgent written before 1.41.0 still runs the old command; rewrite it
  with `make image-server` and then `make image-agent-install`.
  `make image-server` no longer installs this checkout into `.venv-image`,
  and `make kill`, `make down` and `make image-agent-install` stop only
  `imagewright serve`.

## [1.41.0] - 2026-11-22

### Changed

- **KG pins:** kg-rag floor 0.19.0 and kgmodule-utils floor 0.31.0
  (pyproject, Dockerfile `KG_RAG_VERSION` and `KGMODULE_UTILS_VERSION`).
- **The image servers are imagewright's.** `make image-server` and
  `make sdxl-server` install
  [imagewright](https://github.com/Flux-Frontiers/imagewright) into
  `.venv-image` and `.venv-sdxl` (from `docker/requirements-image.txt` and
  `requirements-sdxl.txt`) and run `imagewright serve --backend flux` or
  `--backend sdxl`. They answer the same routes with the same bodies on the
  same ports, and FLUX runs on one thread. `make image-agent-install` writes a
  LaunchAgent that runs `imagewright serve`, and `make sdxl-fetch` downloads
  the weights through imagewright. To move a machine, run `make image-server`
  and restart the server; run `make image-agent-install` to rewrite its
  LaunchAgent. Images requested with `response_format=filepath` go to
  imagewright's temporary folder unless `IMAGE_OUTPUT_DIR` is set.
- **`gutenkg-image-server` and `gutenkg-sdxl-server` are aliases of
  `imagewright serve`** for this release, so a LaunchAgent written by an
  earlier release keeps starting a server. They keep the `0.0.0.0` bind
  default and the `MFLUX_SERVER_*` and `SDXL_SERVER_*` variables. In an
  environment without imagewright they exit and name the `make` target that
  rebuilds it. They are removed in the next release. `make kill`, `make down`
  and `make image-agent-install` stop both the aliases and `imagewright serve`.
- **The image client is imagewright.** `gutenkg imagine` and the
  `generate_image` and `corpus_imagine` MCP tools now find an image server
  and send it the request through imagewright, the fleet's image package,
  which is a new core dependency (click, httpx and pillow; no model stack).
  The request body, the `GUTENKG_IMAGE_STEPS` and `GUTENKG_IMAGE_SIZE`
  defaults, and the two ports probed are unchanged, and
  `image_gen.generate_via_server` and `discover_image_endpoint` keep their
  names and signatures. The MCP tools return the image bytes in memory
  instead of leaving a temporary file, and keep shrinking an oversized image
  until it fits the client's limit.
- **Importing an alias needs nothing outside the standard library.** A test
  blocks kgmodule-utils and imagewright and imports both aliases, so a
  `.venv-image` that lacks them still starts far enough to say what to run.

### Removed

- **The built-in FLUX and SDXL servers.** `serve/image_server.py` and
  `serve/sdxl_server.py` hold only the aliases. Their FastAPI apps, request
  models and model loading are gone, with their tests; imagewright's own
  tests cover the same behavior.
- **In-process generation in `image_gen`:** `generate`, `generate_auto`,
  `model_loaded`, `unload_model` and `_load_model`. Generate through an image
  server with `generate_via_server`, or with imagewright's `mflux-local`
  backend.
- **The `image` extra.** Nothing in the package needs FastAPI except the
  worker, whose container installs it; the tests get FastAPI from the `dev`
  group. Drop `--extras image` from install commands.

### Fixed

- **The `mkdocs-build` pre-commit hook passes with mkdocs-material 9.8.**
  Its "MkDocs 2" notice names `NO_MKDOCS_2_WARNING`, which the hook read as
  an unaccepted warning. `scripts/check_docs_build.py` now sets that
  variable for the build.

## [1.40.1] - 2026-11-19

### Changed

- **The logo is redrawn in Art Techno.** The brain is replaced by an open
  book drawn as four traces notched at the gutter, with a die in the gutter
  and a graph fan rising from it. `scripts/build_logo.py` draws the square
  mark, a 64 px icon and a banner as SVG and writes every PNG size under
  `assets/` and `docs/assets/`; the 64 px and smaller sizes, the small badges
  and the docs logo and favicon now come from the icon. The README header
  shows the banner.

- **The banner lettering is larger.** The name is set as large as the
  space beside the mark allows, the part line at the same width, and the pair
  is centered on the banner's height; `scripts/build_logo.py` draws it this
  way and the banner is redrawn.

- **`assets/brand-system/` describes the Art Techno mark.** A new
  `README.md` covers the mark, its files and sizes, how to use it, the
  palette and how to rebuild it. The August 2026 brand board for the brain
  logo moves to `assets/brand-system/archive/2026-08-brain/`, unchanged.

### Removed

- **The RunPod serverless pipeline.** It was never deployed, and since 1.40.0
  the worker no longer uses RunPod's server. Gone: `runpod/` (its Dockerfile,
  handler, build and index-push scripts), `.runpod/` and `docs/RUNPOD.md`.
  `scripts/check_pins.py` now compares three files instead of four, and the
  tests, docs, CI comments and skills that named the RunPod worker are
  updated. The `/runsync` request and reply format is unchanged.
- **`scripts/process_logo.py`**, the raster pipeline for the old brain
  logo. `scripts/build_logo.py` draws the Art Techno logo and writes every
  size, so nothing uses it, and it would overwrite the new files.

### Fixed

- **Four books had chapters as plain text.** A chapter's numeral and title
  sat on plain lines instead of a heading, so each such chapter ran into the
  section before it. *At the Earth's Core* (9 of 15 chapters, which left 9
  story sections instead of 17) and *The Great God Pan* (5 of 8) now have a
  `###` heading per chapter. In *The Food of the Gods* none of the 12
  chapters ("CHAPTER THE FIRST.") were headings; they are now `###` under
  their `##` books, with each chapter's numbered parts moved down to `####`,
  where before all 62 parts sat side by side and their numbers restarted
  without a chapter to tell them apart. In *Second Treatise of Government*
  none of the 19 chapters were headings, so the whole treatise was one
  650-chunk section; each chapter is now a `###` heading. Corpus scans for
  these patterns found no other story chapters; the remaining hits are
  contents lists, an appendix list in *The Travels of Marco Polo* and
  front-matter essays in *Fathers and Sons*, left as they are. The four books
  are re-ingested and the corpus bundle is rebuilt with them.

## [1.40.0] - 2026-11-18

### Changed

- **The worker serves `/runsync` itself instead of through RunPod's local
  test server.** `serve/worker_api.py` is a small FastAPI app that keeps the
  request and reply format: replies to every op and error case were compared
  with the RunPod server's, and the envelope, status codes, validation errors
  and CORS headers match. Differences no client uses: the `id` loses its
  `test-` prefix, and only `/runsync` is served
  (RunPod's `/run`, `/status` and `/stream` are gone). The
  image drops `runpod` and pins the `fastapi` and `uvicorn[standard]` versions
  it used to bring in. `gutenkg-handler` takes `--host` and `--port`, and
  still accepts `--rp_serve_api`, `--rp_api_host` and `--rp_api_port`, so
  compose files and Makefiles already checked out keep working.
- **An exception in the worker no longer sends its traceback to the client.**
  RunPod's server put the error type, message and full traceback in the
  reply, exposing file paths to anyone who can reach the worker. The reply now
  says the worker hit an internal error and names the job; the traceback is
  in the worker's log under that job id. Errors the handler returns, such as
  `book not found`, are unchanged.

### Fixed

- **Renders no longer arrive cut short from an Apple `container` worker.**
  `container`'s port forwarder drops bytes it has not yet relayed when the
  server closes the connection, so 2-9 MB render replies reached slow or
  remote clients truncated (Python `IncompleteRead`, curl error 18). The worker
  now lets the client close first: it holds the end of a `Connection: close`
  reply until the client hangs up (up to 300 s), and keeps idle connections
  open for 300 s instead of uvicorn's 5. `docs/APPLE_CONTAINERS.md` has the
  measurements.
- **`make models` downloads into the directory oMLX scans.** It always used
  `~/.omlx/models`, so with oMLX's `model_dirs` pointed elsewhere the download
  succeeded but the rescan never found it, and the run failed with "oMLX does
  not list ... after the rescan". It now uses the first of `model.model_dirs`
  in `~/.omlx/settings.json`, else `model.model_dir`, else `~/.omlx/models`,
  and checks free space on that volume.
- **`make run RUNTIME=apple` stops early when the worker image is missing.**
  Without a local image, `container run` tried to pull
  `docker.io/library/corpus-gutenberg` and failed with a confusing error. It
  now says to run `make pull-worker-image RUNTIME=apple` or
  `make build RUNTIME=apple`.

### Documentation

- **Publishing the worker image needs Docker Desktop's Rosetta, not QEMU.**
  `docs/INSTALLATION.md` now says so: under QEMU the amd64 half segfaults
  (exit 139) importing torch, and after a restart Docker can fall back to QEMU
  silently. It gives the error text, the off-and-on Rosetta toggle, a binfmt
  check, and Docker at 12 GB or more for publishing (#264).
- **The cheatsheet names the 8B default** and its `omlx serve` line (#263).

## [1.39.0] - 2026-11-17

### Changed

- **The default model is now `Qwen3-8B-MLX-4bit`, replacing
  `Qwen3-4B-Instruct-2507-MLX-8bit`.** They are the same size, but the 8B
  follows the image-rewrite accuracy rules the 4B ignores, and answered faster
  warm on an M5 Max. It is the `small` and `medium` tier in
  `scripts/model_tiers.json`, the compose, Makefile and `.env.example` default,
  and the `gutenkg imagine` rewrite default. Measured on a 24 GB M4 Pro beside
  FLUX; 16 GB is an estimate. `docs/INSTALLATION.md` has the measurements from
  both Macs.
- **The Apple container worker defaults to 4g, up from 2g.** At 2g the VM's
  page cache could not hold the hot part of the 5.9 GB index, so every query
  reread it from disk and searches took 3-8 s. With room for the cache, warm
  searches take 0.5-0.7 s, the same as Docker, while the worker VM costs the
  Mac about 3 GB against Docker Desktop's 12 GB. `docs/APPLE_CONTAINERS.md`
  records the measurements. Docker stays the default runtime.

## [1.38.0] - 2026-11-17

### Added

- **`make bootstrap` can set up the LLM provider.** A new last step sets up
  the provider named with `PROVIDER=omlx|openai|anthropic|none`, or asked for
  on a terminal. For oMLX it checks that oMLX is installed and running, that
  its port matches `VLLM_ENDPOINT_URL` and that `VLLM_API_KEY` is its key, then
  runs `scripts/setup_models.py`. For OpenAI and Anthropic it asks for the key,
  checks it against the provider's model list and writes it to `docker/.env`.
  `docker/.env` is backed up first and keys are never printed. Without a
  provider, as before, the backends are only reported.
- **`make models` sets up the LLM that fits this Mac.** `scripts/setup_models.py`
  picks a tier from the Mac's memory (or `TIER=`, or `MODEL=` for any MLX
  repo) and downloads that tier's model into `~/.omlx/models`. It has oMLX
  rescan (a model oMLX already serves is not downloaded again), then tests
  the model with one short request. Only if that passes
  does it write `VLLM_MODEL`, `MOOT_MODEL` and `IMAGE_IDLE_UNLOAD_S` to
  `docker/.env`, after a backup. A model oMLX refuses fails with oMLX's own
  message and the next tier down. Then it pulls the worker image. Docker's
  memory and oMLX's memory guard are reported, not changed. The tiers live in
  `scripts/model_tiers.json`: the 4B MLX build for 16 GB, `Qwen3-8B-MLX-4bit`
  for 18-24 GB, the 27B for 32-36 GB and A3B for 48 GB or more.
- **The FLUX image server can unload when idle.** `IMAGE_IDLE_UNLOAD_S`
  frees FLUX's 12-15 GB after that many idle seconds; the next render loads it
  again. It is off by default; `make models` sets 300 on Macs of 24 GB or less,
  and `make image-server` and `make image-agent-install` read it from
  `docker/.env`. `/health` now reports `loaded` and `idle_unload_s`.
- **`MOOT_MODEL` picks the moot model on oMLX.** Moots used Qwen3.8-27B-4bit
  unconditionally, which a 24 GB Mac cannot load beside FLUX. Empty keeps the
  27B.
- **The install guide has a "Small Macs (16-24 GB)" section.** It gives
  measurements from a 24 GB Mac: the 8B answers in 2-6 s and stays near 3 s
  with FLUX loaded, while renders slow under swapping. The 27B was refused
  and A3B cannot fit. It also says what to free first.

### Fixed

- **`docker/.env` and its backups are owner-only.** `make bootstrap`,
  `make models` and `scripts/rotate_omlx_key.py` write API keys into
  `docker/.env`, which Docker Compose needs in plain text, and the files were
  readable by every account on the machine (mode 644). They now write it, and
  every backup they make, with mode 600. To fix an existing file:
  `chmod 600 docker/.env docker/.env.bak-*`.
- **kgmodule-utils 0.30.2, and a lock that installs one cuBLAS.** The floor
  rises to 0.30.2 in `pyproject.toml`, `runpod/requirements.txt` and the
  Dockerfile. That release sends each synthesis key only to its own backend.
  The lock is regenerated with Poetry 2.4.3: the previous one, written by
  Poetry 2.5.1, marked the second `nvidia-cublas` and `nvidia-cuda-nvrtc`
  entries for all of Linux, so a Linux x86_64 install from the lock got both
  versions. The worker image was not affected, since it installs CPU torch
  with pip. `tests/test_lock_markers.py` now fails when the lock would
  install two versions of a package on Linux x86_64, macOS arm64 or Windows.
- **A diary-routing test no longer writes to `~/.kgrag`.**
  `test_run_ingest_routes_diaries_to_diary_pipeline` now passes a temporary
  registry path to `run_ingest`, so it no longer creates the real KGRAG
  registry folder, and it passes with no home folder.
- **An LLM that returns nothing is now an error.** When oMLX refused to load
  a model, the worker answered with an empty `synthesis` and no
  `synthesis_error`, because kg_utils turns every backend failure into
  `None`. The worker now reports that the model returned no answer and may
  not fit in memory.
- **`check_pins.py` checks the default model.** The compose file, the
  Makefile, `.env.example` and `image_gen._DEFAULT_VLM_MODEL` must name
  `model_tiers.json`'s default, and the install guide must name every tier's
  model.
- **`make image-agent-install` no longer fails with "Bootstrap failed: 5".**
  It now waits for the old agent to unload before loading the new one.
- **The FLUX image server starts again.** 1.37.0's `image_gen.py` imported
  the shared rewrite prompt at module level, which pulls in kgmodule-utils.
  The image server's `.venv-image` does not install it, so
  `gutenkg-image-server` exited on import and the LaunchAgent restarted it in
  a loop; the apps reported "Network is unreachable" on Render. The import
  now sits inside `vlm_rewrite()`, the only caller, and a test imports
  `image_gen` with kg_utils blocked.

## [1.37.0] - 2026-11-17

### Added

- **The FLUX image server can run as a LaunchAgent.** `make image-agent-install`
  installs `local.gutenkg-image`, which starts `gutenkg-image-server` at login
  and restarts it if it exits; `make image-agent-uninstall` removes it. While it
  is installed, `make image-server` (and so `make up`) does not start a second
  copy.

### Changed

- **kgmodule-utils 0.30.1, and a refreshed lock.** The floor rises to
  0.30.1 for its accurate-scene image rewrite prompt, in pyproject, the
  Dockerfile ARG and `runpod/requirements.txt`. `poetry update` moved 113
  locked packages to current releases (among them huggingface-hub 2.4,
  openai 3.52, torch 2.15 and transformers 5.23); kg-rag, doc-kg and
  diary-kg were already current.
- **The install guide has a model-sizing table.** "Choosing a model" under
  Connecting a local LLM compares the 4B default with Qwen3.6-35B-A3B and
  two Qwen3.8-27B builds: weight size, answer and rewrite times, and which
  follow the image rewrite's accuracy rules. It also gives memory guidance
  for 16-24, 32 and 48 GB Macs. The default stays 4B.
- **`gutenkg imagine` and the MCP image tool use the shared rewrite prompt.**
  `image_gen.py` kept its own copy of the art-director prompt; it now imports
  `IMAGE_REWRITE_SYSTEM`, so the CLI, the MCP server and the worker rewrite
  with the same text. The prompt itself (accurate-scene rules) comes from
  kgmodule-utils.
- **The chat container restarts with Docker**, like the worker
  (`restart: unless-stopped`).

## [1.36.0] - 2026-11-14

### Added

- **Each book in the forest catalog carries its author's voice.**
  `gutenkg export-web-catalog` reads `corpus/authors/voices.json` and writes
  `voice: { gender, accent }` on every book whose author is known, for the
  Knowledge Press forest's read-aloud. 252 of the 265 books have one; the
  rest are "Various" and the Audel handbooks.
- **Each book in `core.pack` carries its author's voice too.**
  `gutenkg export-swift` writes `gender` and `accent` columns on the books
  table from the same `voices.json`, so the app's reader can read a book in
  a voice that matches its author. Both are NULL for an unknown author; an
  app that does not read them is unaffected.
- **Four more authors in the voice table**: Charles Lamb, J. M. Synge,
  Marcus Tullius Cicero and Mary Wortley Montagu, whose author pages were
  newer than the table. Synge's accent is set by hand to `en-GB`: Wikidata
  lists no citizenship for him.

### Changed

- **`voice_for` reads a joint work's authors one by one.** "Alexander
  Hamilton, John Jay, and James Madison" now takes Hamilton's voice, where it
  had none; the same for Dumas and Maquet, the Grimms, and Polo and
  Rusticiano. Moot packs get the same voices.

### Fixed

- **Stale corpus counts in the docs.** The README forest section said 253
  trees and `docs/ingestion-pipeline.md` described a 253-book bundle; both
  now match the 265-book corpus and the current consolidated bundle
  (745,627 nodes). `scripts/sync_corpus_docs.py` now keeps the forest tree
  count and the bundle catalog count in sync, and the `gutenberg-all` row
  in `docs/BUNDLES.md` carries the current book, node and size figures.

## [1.35.0] - 2026-11-10

### Added

- **A literary year for every corpus work.** `corpus/pub_dates.tsv` gives
  each of the 265 works the year it was first published, performed or (for
  ancient and sacred texts) composed, with its source and confidence. It is
  the data behind the Knowledge Press forest's timeline slider.
  `scripts/lookup_pub_dates.py` resolves it from hand dates in
  `corpus/pub_dates_overrides.tsv`, the year each reference summary states,
  and Wikidata (by Gutenberg ebook ID, or by title among the author's works
  found by Gutenberg author ID). A year after the author's death becomes the
  death year; a set's volumes share the first volume's year. No
  `reference.md` is changed.
- **`gutenkg export-web-catalog` writes each book's `year`.** The Knowledge
  Press catalog gains an optional `year` per book, read from
  `corpus/pub_dates.tsv`. A corpus without the table exports as before.

### Documentation

- **Literary years guide** (`docs/PUB_DATES.md`): how each year is resolved,
  the overrides conventions, the confidence breakdown, reviewing conflicts and
  regenerating the table. Linked from the README, the cheatsheet and the
  Knowledge Press page.
- **Interactive literary-years charts in the guide.** `scripts/plot_pub_dates.py`
  writes `docs/assets/literary_years.html` from `corpus/pub_dates.tsv`: works
  by era, each genre's span with one dot per work, the confidence and source
  breakdowns, and the years to review. Plotly, following the site's light or
  dark scheme; `docs/PUB_DATES.md` embeds it.

### Changed

- **kg-rag floor 0.18.2** (pyproject, Dockerfile `KG_RAG_VERSION`, runpod).

## [1.34.1] - 2026-11-07

### Fixed

- **A moot turn with no `[sN]` tag is no longer grounded.** A reply with no
  tags and no quotes passed the grounding check, so the Forest showed a
  paraphrase with no sources as grounded and it was never retried. A turn now
  needs at least one `[sN]` tag naming one of its passages. A turn that only
  quotes the other book with `[oN]` also needs one. Without it, the turn gets
  the reminder retry and is marked ungrounded if it fails again.
- **An `[oN]` tag must name a turn already spoken.** A quote tagged with a
  turn that did not exist, such as `[o9]` in turn 2, was exempt from the
  grounding check, so an invented quote could pass under it. Such a tag now
  fails the turn, as an `[sN]` tag for a passage not given already did.
- **A grounded turn must repeat its own book's words.** A turn with one valid
  tag and an invented paraphrase passed. A turn now needs a quote found in its
  book, or a run of 6 or more words copied from its passages; models often
  copy a line without quote marks, so requiring a quote alone failed 6 of 8
  well-grounded turns in a live moot. The reminder retry now asks for at least
  one quote. In a live Meditations vs The Prince moot on anger, 7 of 8 turns
  were grounded and 3 were retried; the one ungrounded turn misquoted its book.
- **An invented quote cannot pass under an `[oN]` tag.** A quote is tied to
  the first tag after it, so an invented quote placed before a real quote of
  the other book was exempt from the check. An `[oN]` quote found neither in
  the turn it names nor in the speaker's book now counts as a missed quote of
  that book. An honest misquote of the other book now also fails the turn and
  is retried; snapping still corrects it in the transcript.

## [1.34.0] - 2026-11-07

### Added

- **Anthropic as a synthesis provider.** The chat UI's Provider dropdown lists
  Anthropic, and the worker answers with Claude when a request names
  `backend: "anthropic"` (kgmodule-utils 0.30.0). `docker-compose.yml`,
  `make run` and `docker/.env.example` pass `ANTHROPIC_API_KEY` to the worker
  beside `OPENAI_API_KEY`.

### Changed

- **kgmodule-utils floor 0.30.0** (pyproject, Dockerfile
  `KGMODULE_UTILS_VERSION`, runpod). It also makes OpenAI's gpt-5 and later
  models answer: 0.29.2 sent parameters they reject, and only the GPT-4
  family worked. The model list for OpenAI now holds only chat models.
- **The published worker image names its release.** `make publish-worker-image`
  stamps the OCI version and revision labels, so `docker buildx imagetools
  inspect` shows which release and commit an image was built from.

### Fixed

- **Live moots work from the Knowledge Press app by default.** The default
  `GUTENKG_CORS_ORIGINS` in `docker-compose.yml` and `make run` now includes
  `kp-forest://forest`, the origin of the app's Forest tab. Without it, the
  preflight got a 405 until someone edited `docker/.env`.
- **A moot's model failure says what is wrong.** The error told every case to
  check the endpoint. It now separates an endpoint that cannot list its models,
  a model the endpoint does not serve, and a served model that returned nothing.
  This matters on oMLX, where moots ask for `Qwen3.8-27B-4bit` rather than
  `VLLM_MODEL`.

## [1.33.0] - 2026-11-04

### Changed

- **The Knowledge Press app is on the App Store.** Version 1.32.0 was
  accepted for iPhone, iPad and Mac on 2026-11-03. The README and docs that
  called it "in development for App Store deployment" now link to
  [its listing](https://apps.apple.com/us/app/the-knowledge-press/id6812116080).
- **doc-kg floor is 0.30.0** in `pyproject.toml`, the Dockerfile's
  `DOC_KG_VERSION` and `runpod/requirements.txt`. doc-kg 0.30.0 stores each
  chunk as the source text it spans, so a play's speaker cues keep their own
  lines ("DUNCAN." no longer runs on from "battlements."). Chunk ids and
  counts are unchanged. The corpus needs a re-ingest to pick it up.

### Added

- **`gap_after` in `gutenberg.pack`.** `export-swift` records, for each book
  chunk, the source's whitespace between it and the next chunk: spaces
  verbatim, otherwise one newline or two. It is NULL when the chunks overlap
  or a heading sits between them. Browse used to put a blank line at every
  seam, and 236,000 of those seams are really a space or a line break, so
  paragraphs and verse broke in the middle ("And choke their art." / "The
  merciless Macdonwald" is one line of *Macbeth*). The Knowledge Press reader
  reads the column when the pack has it. Filling it reads `corpus/`; an export
  without the corpus leaves it empty. Diaries carry none yet.

### Fixed

- **The worker image no longer ships bundle backups.** `.dockerignore`
  drops `bundles/*/.dockg.bak*` and `bundles/*/swift-*`, which `COPY
  bundles/` had baked in: a 4.3 GB index backup and 678 MB of old Swift packs
  grew the bundle layer from 6.2 GB to 11.6 GB.
- **The web forest's book text no longer repeats a sentence at each seam.**
  `export-web-books` joined a chapter's chunks with a blank line and kept
  both copies of the text two chunks overlap. It now uses `gap_after` and
  drops an overlap when the two chunks' text agrees. Every chapter outside
  the sacred texts is now the source verbatim, apart from 156 that skip a
  heading inside the chapter.

- **Local FLUX image generation works again.** Pillow 13 imports the
  `IntegralLike` alias in its private `PIL._typing` only on Python 3.15+, so
  mflux 0.18, which imports that module, failed on Python 3.12 and every image
  request returned 500. `docker/requirements-image.txt` now floors mflux at
  0.24.0, which no longer imports it.

## [1.32.0] - 2026-11-03

### Added

- **`scripts/rotate_omlx_key.py`: one oMLX API key in both places.** Writes a
  random key (or `--key`) to `auth.api_key` in `~/.omlx/settings.json` and to
  `VLLM_API_KEY` in `docker/.env`, backing up the settings to a timestamped
  `settings.json.bak-*` on each run and never printing the key. It refuses while oMLX is running (port open, or an `omlx` process),
  since the app can write its settings back on exit. A mismatch is what makes
  oMLX answer 401 and the chat UI's model list come up empty.

- **`make bootstrap`: one-command install for a fresh clone.**
  `scripts/bootstrap.py` (stdlib only, so it runs before Poetry or the venv
  exist) checks Python 3.12/3.13, Poetry 2.x, Make and a container runtime,
  installs Poetry when missing (with confirmation), runs `poetry install`,
  `gutenkg init` and seeds `docker/.env` without overwriting it, then reports
  which oMLX, Ollama and OpenAI backends are usable. `DRY_RUN=1` prints every
  action and changes nothing; it ends by printing the next command rather than
  starting the 30-45 minute corpus build. A header records the version,
  git commit, UTC timestamp, host, OS, CPU, memory, free disk and Python.

- **Ten books from the wishlist** (265 after ingest): Gogol's *The Mantle,
  and Other Stories*, the *Letters of the Right Honourable Lady Mary Wortley
  Montagu* (Gutenberg #17520, whose own title initials her name as "Lady
  M—y W—y M—e"), *The Best Letters of Charles Lamb*, Chekhov's *Plays, Second
  Series*, Synge's *The Playboy of the Western World*, the Raven Edition of
  Poe, volumes 2-5 (#2148-2151, beside volume 1 in american-literature), and
  Cicero's *De Officiis*. Gutenberg's only *De Officiis* is the bilingual
  Loeb; the corpus keeps Miller's English and drops the Latin and its
  manuscript-variant notes, which the English embedder turned into search
  noise. Montagu's 58 letters each get a heading (the download had fused
  them into two sections), and stray headings in Synge and Gogol are fixed.
- **`add-book` skill: a structure gate before any build.** Every new book's
  heading outline, section count and language are checked first, with the
  four problems this batch hit and their fixes.

### Changed

- **A uv-managed Python is the suggested interpreter.** `make bootstrap`'s
  hint for an unsupported Python is now `uv python install 3.12` (Homebrew
  only as the fallback when uv is absent), and INSTALLATION.md gains "Using a
  uv-managed Python": how to point Poetry's in-project `.venv` at uv's
  standalone CPython, why `uv python find` needs `--system`, and why
  `poetry env use` fails while `VIRTUAL_ENV` names the removed venv.
  INSTALLATION.md and `docker/.env.example` also say where the oMLX app keeps
  its port (`~/.omlx/settings.json`, default 8000, the worker's) and that
  `VLLM_MODEL` must be a model oMLX serves; three troubleshooting rows cover
  the port clash, the empty model list, and "Network is unreachable" from a
  closed image-server port.

- **INSTALLATION.md no longer says image generation needs a local LLM.** With
  `OPENAI_API_KEY` set, the worker and chat UI generate images with
  `gpt-image-1` and need no local model or image server. `gutenkg imagine`
  still calls an image server, and the page now says so. A new "SDXL on
  Windows" section gives the PowerShell steps, since `make sdxl-server`
  assumes a POSIX shell.

### Fixed

- **`make up` no longer leaves the image server silently down.**
  `image-server`, `sdxl-server` and `sdxl-fetch` built `.venv-image` and
  `.venv-sdxl` with a bare `python3 -m venv`, so a Homebrew 3.14 first on PATH
  gave a venv outside `requires-python`, and a Homebrew whose bundled pip wheel
  the user could not read gave one with no pip. Every later step failed, `make
  up` printed its warning, and the worker reported "Network is unreachable"
  for :8090. A shared `make-venv` recipe now uses `uv venv --seed
  --managed-python` (uv's standalone CPython, independent of Homebrew) when uv
  is on PATH, else python3.13 or python3.12; it rebuilds a venv on the wrong
  Python or without pip, and fails the target if the build does not work.
  `VENV_PYTHON` and `VENV_UV_FLAGS` override the choice.

- **`make bootstrap DEV=1` no longer asks for the retired `kg` group.** The
  group went in #152 (pycode-kg is a global tool), but bootstrap still ran
  `poetry install --with dev,kg`, which stops with "Group(s) not found: kg";
  INSTALLATION.md gave the same command in three places. Both now say
  `--with dev`, and a test checks every group bootstrap names against
  pyproject.

- **A book held in one genre is no longer downloaded again from another
  genre's catalog.** The already-downloaded check (`gutenkg download` and
  `gutenkg ia download`) searched only the target genre, so the
  american-literature catalog re-downloaded Douglass (#23) and Washington
  (#2376), both held in biography. It now searches the whole corpus, and the
  skip records the book in the catalog of the genre that holds it. Without
  `--genre` the check had never matched at all: it looked one level below
  `corpus/`, where there are only genre directories. Those two catalog lines
  are removed.

### Security

- **kgmodule-utils 0.29.2 and quiltwright 0.17.0 are the floors.** Both
  floor Pillow at 13.0.0, so the core install (through
  `kgmodule-utils[synthesis]`) and the `viz3d` and `pov` extras (through
  quiltwright) can no longer resolve Pillow 12.3.0 and its 41 advisories.
  `scripts/check_pins.py --bump` moved the kgmodule-utils floor in
  `pyproject.toml`, the Dockerfile ARG and `runpod/requirements.txt`
  together; the lock follows both. At release, `check_pins.py --bump` also
  moved kg-rag to 0.18.1 in the same three places.

## [1.31.0] - 2026-11-01

A corpus and security release: the catalog IDs checked against Gutenberg's
own catalog, Tolstoy's trilogy completed (255 books), and the two critical
Dependabot alerts cleared. Rebuild the worker image to pick up the new
dependency floors.

### Added

- **`gutenkg download` refuses an ID that names a different book.** A catalog
  or `--title` override was trusted blindly, so a wrong ID downloaded the
  wrong book under the right name: `8799  The Divine Comedy: Purgatorio` in
  `world-literature.txt` would have shelved the Doré *Paradise* as Purgatorio.
  The override is now compared with the title from the ID's metadata, and an
  entry sharing fewer than half its words is refused before any text is
  fetched; a catalog run reports it and carries on. `--dry-run` runs the
  check, and `--no-title-check` (on `download book` and `download catalog`)
  skips it for a deliberate rename.

### Fixed

- **Wrong Gutenberg IDs in the catalogs and wishlist.** Checked against
  Gutenberg's catalog on 2026-10-31. Removed three catalog lines whose IDs
  name other books: `35 Medea` (*The Time Machine*), `1658 The Island of
  Doctor Moreau` (*Phaedo*) and `8799 Purgatorio` (#8800, already held, is the
  complete Cary *Divine Comedy*). The right copies were already held under
  #35451 and #159, and `159`'s title is re-cased to match its directory, which
  clears the one `gutenkg audit` error. In `docs/CORPUS_WISHLIST.md`, 12 of the
  13 unchecked IDs named the wrong book or part of it; each now carries the
  right ID or is marked as not on Gutenberg, and Byron's *Letters and Journals*
  and Mungo Park are checked off, as both are already held.
- **Tolstoy's trilogy is complete.** #2450, held as "Childhood, Boyhood,
  Youth", is *Boyhood* alone; it is renamed `Boyhood (Tolstoy)`, and
  *Childhood* (#2142) and *Youth* (#2637) are added to `russian-literature`.
  The `ancient-classical` catalog line for #47001 is retitled *De Officiis*,
  Gutenberg's own title, so the download title check accepts it.

### Changed

- **kgmodule-utils 0.29.1.** `check_pins.py --bump` moves the floor, lock,
  Dockerfile ARG and runpod pin together. Its two fixes are in the code-KG
  store's symbol-stub resolution (kg_utils #46). The DocKG and DiaryKG
  paths this repo uses are unchanged.
- **Phones and tablets as worker origins (docs).** A browser on another
  device opens the forest's dev server as `http://<your-mac>.local:5173` and
  sends that origin, which the default `GUTENKG_CORS_ORIGINS` does not
  include, so live moots fail while every other op works. The LAN checklist
  in `docs/INSTALLATION.md` gains that step, and `docs/MOOTS.md` notes it
  under the setting (#216).

### Removed

- **`scratch_embed_bench.py`**, a one-off probe of embedding throughput over
  time. Nothing referenced it.

### Security

- **Dependabot alerts cleared in `poetry.lock`.** `pillow` 12.3.0 -> 13.0.0
  (critical: FlashPix heap overflow, plus the 12.x advisories) and `certifi`
  2026.7.22 -> 2026.10.23 (critical: emSign roots with compromised
  intermediates), with `filelock` 3.32.5 -> 4.2.6, `setuptools` -> 84.2.1 and
  `virtualenv` -> 21.15.2. The `pillow` floor moves to `>=13.0.0` in the `chat`
  and `image` extras, the dev group and both image-server requirement files.
  `streamlit` moves to `>=1.66.1` with it: through 1.66.0 it capped
  `pillow<13`.

## [1.30.0] - 2026-10-26

Step 4 of the fleet's MCP centralization (kgrag_priv
`docs/MCP_CENTRALIZATION_PLAN.md`, sweep item 93), with this repo's LanceDB
paths removed. **Needs kgmodule-utils 0.29.0** (for `kg_utils.mcp`), **doc-kg
0.29.0** and **diary-kg 0.101.0**: the KG pins are kgmodule-utils 0.29.0,
doc-kg 0.29.0, diary-kg 0.101.0 and kg-rag 0.18.0, and the `mcp` extra takes
`kgmodule-utils[mcp]`.

### Changed

- **The MCP server is built on `kg_utils.mcp`**, off the standalone `fastmcp`
  package. It now serves the consolidated bundle (`bundles/gutenberg-all`)
  through the fleet's five canonical tools, under the same names as every
  other KG server (`stats`, `query`, `pack`, `get_node`, `neighbors`), with
  DocKG's own hybrid search behind `query` and `pack`, and keeps
  `generate_image` and `corpus_imagine` beside them. The tool list is
  generated from the tools, and `gutenkg mcp --manifest` prints it as JSON
  without opening the bundle. Each session prints the bundle it serves to
  stderr, and **a missing bundle is refused** (`no graph at ...`): build it
  with `gutenkg build-corpus` before serving, including to use the image tools.
- **The `stats` tool reports `kind: "gutenberg"`.** It returns the bundle
  DocKG's stats in the fleet shape (kgrag_priv `docs/FLEET_STANDARDS.md`,
  "KG stats shape") -- `nodes` / `edges` totals with their breakdowns by kind
  and relation, plus `vector_count` -- with `kind` set to the server's own
  kind rather than DocKG's `"doc"`.
- **`gutenkg mcp`** is the MCP command, with the fleet's standard flags
  (`--repo`, `--db`, `--vectors`, `--model`,
  `--transport stdio|streamable-http`, `--host`, `--port`, `--manifest`);
  `--db` defaults to `bundles/gutenberg-all/.dockg/graph.sqlite` under
  `--repo`. `gutenkg-mcp` is the same command. Registering it does not import
  `mcp`.
- The `mcp` extra is `mcp>=1.23.0,<2` and `structlog`; `fastmcp` and its 27
  dependencies are gone from the lock (closes MCP_MIGRATION Phase 4).
- `vector_store.resolve_vectors_path(store_dir)` replaces
  `resolve_vector_paths()`: it returns the `vectors.sqlite` file or `None`.

### Added

- **`docs/MCP.md`**, the MCP server guide (in the docs nav), and a README
  section pointing to it: configuration, options and the seven tools.

### Fixed

- **`make publish-worker-image` no longer leaves the replaced image on
  Docker Hub.** Each push moved `latest` and Docker Hub kept the previous
  image untagged, about 6 GB a publish (`corpus-gutenberg` had reached
  47.5 GB for one live image). The target now records the tag's digest
  before the push and, after it, deletes that image and its platform and
  attestation manifests with `scripts/prune_hub_image.py`, through the
  registry API, which refuses anything still referenced. It needs
  `DOCKERHUB_USERNAME` and `DOCKERHUB_TOKEN` (a personal access token with
  Read, Write and Delete); without them the publish succeeds and says the
  old image was kept. Both runtimes' targets do this.
- **`gutenkg imagine --query` and the `corpus_imagine` tool** opened their
  DocKGs with `lancedb_dir=`, which doc-kg 0.29.0 refuses; a blanket `except`
  turned that into a silent fall back to the raw query, with no corpus text at
  all. They now pass `vectors_path=`, with a test.
- `runpod/handler.py` registered the consolidated DocKG and every diary with a
  `lancedb_path` even when only `vectors.sqlite` existed; it now registers
  `vectors_path`.

### Removed

- **LanceDB reading**, everywhere: the worker's `lancedb/` fallback in
  `serve/handler.py` and `runpod/handler.py` (the image never installed
  LanceDB, so it could not run), `export_swift`'s LanceDB reader and its dual
  `(vectors, lancedb)` lookup, and the registry's `lancedb_path` from ingest.
  `dockg_defect` now reports a LanceDB-only store as a defect, so ingest
  rebuilds it. `build-corpus` still deletes a stale `lancedb/` directory.

## [1.29.0] - 2026-10-22

### Added

- **Live moots: the worker holds a moot for the forest.** Three new worker
  ops let the Knowledge Press Forest hold a moot against a local worker and
  play each turn as it is made: `moot_start` (two catalog keys, topic,
  turns, k, model, temperature) returns the trees with their author voices,
  `moot_turn` speaks one turn and returns it in the moot-pack form,
  `moot_stop` ends it. The worker keeps each moot (`serve/moot_ops.py`):
  at most 4, dropped after 30 idle minutes, the least recently used making
  room. Keeping it there means no passage pools cross the wire, and a
  browser cannot hand the grounding check a doctored pool. The model call
  uses the worker's own backend, so a browser may name a model but not a
  backend. `run_moot` is now a loop over a new `entmoot.Moot` class
  (`start()`, `next_turn()`), so the CLI is unchanged.
- **CORS on the local worker** (`serve/cors.py`), on when
  `GUTENKG_CORS_ORIGINS` is set. `docker compose` and `make run` default it
  to the forest's dev server and the published forest. Tested on 2026-10-21:
  Chrome reaches the worker from both once local network access is allowed;
  Safari only from the dev server, since it blocks `http://localhost` on an
  https page. A new `MOOT_TOKEN` lets the moot ops run without
  `HANDLER_SECRET`, which never reaches a browser.
- The worker image carries `corpus/authors/voices.json` (`GUTENKG_VOICES`),
  so live moots give each tree its author's voice.
- The worker image pins `runpod==1.12.0` (was `>=1.7.0`): the CORS hook
  subclasses its internal `WorkerAPI`.

- **Moots are documented.** A new guide, `docs/MOOTS.md`, covers running
  `gutenkg converse` (what it needs, every option and backend setting), how a
  turn is made (retrieval, the persona and author voice, turn intents,
  grounding, quote snapping), the JSON transcript, playing moots in the
  forest with `export-web-moots`, `author-voices`, and the known limits. The
  README has a moots section and a "Choose a path" row, the docs home and
  `KNOWLEDGE_PRESS.md` link the guide, and the API reference gains pages for
  `serve.entmoot`, `serve.scope`, `export_web_moots` and `author_voices`.

### Changed

- **The worker answers only its own Mac by default.** `docker compose` and
  `make run` published port 8000 on every interface, so anyone on the same
  network could use the worker, and with live moots a browser on the
  published forest could be pointed at it. The port now binds to
  `127.0.0.1`. A new `WORKER_BIND` setting in `docker/.env` restores LAN
  access (`WORKER_BIND=0.0.0.0`) for phones and other devices;
  `docs/INSTALLATION.md` covers it.
- The README describes live moots and `WORKER_BIND`.

### Fixed

- `docs/RUNPOD.md` listed 17 genre slugs; the corpus has 20 (`audel-electric`,
  `diaries` and `horror` were missing).
- `docs/KNOWLEDGE_PRESS.md` said every export command has a `make` target of
  the same name; `export-embedder` has none. It now names the three that do,
  and lists `export-web-moots`.

## [1.28.0] - 2026-10-21

### Added

- **Book-scoped retrieval in the worker.** The `corpus` field now also takes
  a catalog key, `"<genre>/<book>"`, and searches that one book only. A
  `"diaries/<title>"` key searches that one diary's DiaryKG. The scope rules
  live in `serve/scope.py` so they can be tested without starting the worker;
  the RunPod worker (`runpod/handler.py`) uses the same module.
- **`gutenkg converse`** (Entmoot, phases 1 and 2): two books hold a moot,
  seeded with `--topic`. Each tree retrieves only from its own book, answers
  through the local model, and cites its passages with `[sN]` tags. A quote of
  its own book counts when it appears in any passage that book returned during
  the moot; a quote of the other tree is tagged `[oN]` (turn `N`), checked and
  reported separately, and never counts toward grounding. A quote with an
  ellipsis is checked fragment by fragment. The persona asks for at most four
  quoted phrases a turn, and the stats report `quotes_per_turn`. A failed turn
  is retried once, and the same book cannot be seated twice. The default
  model is `Qwen3.8-27B-4bit`; `--model` overrides it. `--out` writes a JSON
  transcript with grounding stats.
- **`gutenkg converse --backend`** picks the model provider, `omlx`, `ollama`
  or `openai`, the same choices the chat app offers, so a moot can run
  without a local model. It defaults to `SYNTH_BACKEND`, then `omlx`. Off
  omlx, the backend's own default model applies unless `--model` names one,
  and `openai` without `OPENAI_API_KEY` or `SYNTH_API_KEY` is a clean usage
  error.
- **Quote snapping in moots.** Every quote left in a moot transcript is now
  verbatim. After the grounding check, each quote of 3 or more words that
  was not found in its source is compared with that source (the speaker's
  passage pool, or the other tree's tagged turn for `[oN]`). When the
  source's words reach a similarity of 0.85 (`SNAP_MIN_RATIO`), they
  replace the quote's; otherwise the quotation marks come off and the words
  stand as paraphrase, as they also do for a missed quote with an ellipsis.
  Grounding is still measured on the model's raw reply, kept as `raw_text`;
  each correction is recorded in the utterance's `snaps`, and the stats add
  `quotes_snapped` and `quotes_unquoted`.
- **Moots print as a conversation.** On a terminal, `gutenkg converse`
  prints each turn as a Rich speech bubble as it arrives: the first book on
  the left in green, the second on the right in magenta, the turn number
  and title in the border in bold italic, quoted words in bold and citation
  tags dimmed, and each tree's name in the text in bold italic in that
  tree's color, so the reader sees who is addressed. The cited sections,
  any ungrounded warning and each snap or unquote go underneath. A header
  rule names the books, topic and model, and a
  grounding table closes the moot. Output that is not a terminal (pipes,
  logs, tests), or any run with the new `--plain`, prints the plain text as
  before.
- **A moot ends with a run summary**: start time, elapsed wall time, the
  average and slowest turn, backend and model, worker, host, machine (CPU
  and RAM), OS, and Python and gutenberg-kg versions. It prints as a table
  on a terminal and as plain lines otherwise, and `--out` records it under
  `run`, with every turn's seconds.
- **Quotes are at least three words.** The persona and the retry reminder
  ask for it, and snapping removes the quotation marks from any shorter
  quote, which is too short to check, so it reads as paraphrase. Every
  unquote now records its `reason` (`not in source`, `ellipsis` or
  `under 3 words`), and the stats count the short ones apart, as
  `quotes_too_short`, so `quotes_unquoted` still means a checked quote that
  failed.
- **Moots have a shape: turn intents.** Each turn is asked to make one
  move (`INTENTS`, scheduled by `turn_intent`): the first opens, each
  book's last turn closes (what it still holds, and what it takes from the
  other), and the turns between rotate through answer, ask a pointed
  question, give an example from the passages, and concede a point before
  pressing. The persona also forbids repeating a sentence already said.
  Each turn's `intent` is recorded in the transcript. On the Aurelius and
  Machiavelli moot this ended the echoed sentences (2 to 0), gave the moot
  a real close, and raised own-book quotes from 19 to 27.
- **Moots bring fresh passages and argue the point.** The strongest matches
  for a topic were the same every turn, so a book repeated its best lines
  (Machiavelli's "to appear merciful is useful" four times in eight turns).
  A book's later retrievals now ask the worker for twice as many hits
  (`FRESH_OVERFETCH`) and put passages it has already cited last, so each
  turn brings new text. The persona no longer calls a book a tree, which
  leaked into speech ("thou art an old tree"); it asks each book to answer
  the point the other just made rather than argue about how it was quoted,
  a tic in which nearly every turn opened "thou misquote me"; and it asks
  for at least one exact quote in every turn, since paraphrase cannot be
  checked.
- **`gutenkg author-voices`** records each author's voice for moots in
  `corpus/authors/voices.json`, beside the author pages and apart from
  ingestion. Gender comes from Wikidata's sex or gender (P21) and a coarse
  accent from country of citizenship (P27): `en-US` for an American
  citizenship (which wins, as for Henry James), `en-GB` for a British, Irish
  or Commonwealth one, and none otherwise, so translated authors keep the
  system's accent. Authors are found through their pages' Wikipedia links in
  batches; the few without one are searched by name and listed for review,
  and placeholders such as `Various` are not looked up. Each entry keeps its
  Wikidata item and citizenship labels for review. Existing entries are kept
  unless `--refresh`, and an entry marked `"source": "manual"` is never
  overwritten. The first run found 133 men, 15 women, 37 American and 57
  British, Irish or Commonwealth authors among 150. `export-web-moots` stamps
  each tree in a moot pack with its author's `voice` (`gender`, `accent`).
- **`gutenkg export-web-moots`** writes `converse --out` transcripts as moot
  packs for the Knowledge Press Forest (`../knowledge_press/web/public/moots/`
  by default, moved by `KNOWLEDGE_PRESS_DIR`, like the other web exports).
  A pack holds what the reader sees: the trees by worker key, the topic,
  date, model and backend, and each turn's corrected text, speaker,
  citations, grounding and corrections. It never carries the raw reply,
  prompts or retrieval queries. The id is a slug of both book names and the
  topic, and `index.json` is merged by id, so re-running a pairing on the
  same topic replaces its pack.
- **A tree speaks in its author's voice.** The persona still makes each
  tree the book, and now adds that it speaks with its author's voice: in
  the first person where the author wrote in the first person, and in the
  author's own style and diction. A book with no named author (an empty
  author, or `Various`, `Anonymous` or `Unknown`) speaks as itself, with no
  voice line and no "by".
- **A tree can quote itself.** `[oN]` now names any earlier turn of the
  moot, the speaker's own as well as the other tree's; turn numbers are
  unique, so the tag stays unambiguous. A quote of the speaker's own turn
  is recorded with source `self` and counted in `self_quotes_found` /
  `self_quotes_total`. Like quotes of the other tree, it never counts toward
  grounding: words spoken in the moot are model-written, not the book.
  Before this, such quotes were rejected, which was the only kind of invalid
  `[oN]` in a 27B test run.

### Fixed

- **A book no longer talks about its passages or claims what it lacks.**
  The persona told a book to "say so plainly" when no passage bore on a
  point, and the model turned that into claims about its whole text,
  saying a figure or event its book does contain "does not appear in my
  passages"; a book sees only part of its text each turn. The persona now
  has the book speak as itself, never mention passages, sources or what it
  was given, never claim its book lacks something, and turn to what it does
  say instead; and never check the other book's quotes against its own,
  which had read as "your citation appears to misquote my source". In
  testing, such talk fell from 11 instances in a moot to none.

## [1.27.1] - 2026-10-20

### Changed

- **KG pin set moved to kg-rag 0.17.2 and diary-kg 0.100.1** by
  `scripts/check_pins.py --bump`, across the pyproject floors, `poetry.lock`,
  the `docker/Dockerfile` ARGs and `runpod/requirements.txt`. Both releases
  carry the pymupdf 2.0 PDF fix; neither changes the index, so the current
  bundle stays valid.

## [1.27.0] - 2026-10-20

### Added

- `gutenkg export-web-books` (also `make export-web-books`) writes each
  book's chapters as `<slug>.json` in the knowledge_press forest's
  `web/public/books/`, from the Swift packs, with chapters built the way the
  worker's `get_chapter` builds them. The published forest on GitHub Pages
  can then read books without a worker.
- `docs/KNOWLEDGE_PRESS.md` describes the readers in the knowledge_press
  repo: the web forest, live, and the iPhone, iPad and Mac app, in
  development for App Store deployment. It lists what each needs from this
  repo. The docs index, Installation, On-device packs, the site nav and the
  README link to it.

### Changed

- Three scripts are now `gutenkg` commands, so they work from an installed
  package and share the CLI's corpus root:
  - `gutenkg stale` (was `scripts/stale_books.py`) lists books whose text is
    newer than their index; `make stale-books` and `make refresh-text` call it.
  - `gutenkg export-web-catalog` (was `scripts/export_web_catalog.py`) writes
    the web forest's catalog, next to `gutenkg export-swift`;
    `make export-web-catalog` calls it.
  - `gutenkg audit --sections` (was `scripts/check_sections.py`) adds the
    oversized-section report to the audit, with `--baseline` and `--csv-out`.
    It is advisory and does not change the audit's exit code.
- **KG pin set moved to kg-rag 0.17.1, kgmodule-utils 0.27.0 and doc-kg
  0.28.0** (#186), by `scripts/check_pins.py --bump` across the pyproject
  floors, `poetry.lock`, `docker/Dockerfile` and `runpod/requirements.txt`.
  None of the three changes the index, so a bundle built on the old set stays
  valid. The PDF fix below moves it again, to 0.27.1 and 0.28.1.
- **Dependencies refreshed to clear 22 Dependabot alerts**: pyjwt 2.15.1,
  urllib3 2.8.0, mcp 1.30.0 and virtualenv 21.14.11 (dev), all transitive.

### Removed

- The SIMILAR_TO cap study's scripts: `setup_similar_to_analysis.py`,
  `run_similar_to_cap_sweep.py`, `run_retrieval_cap_ab.py`,
  `summarize_retrieval_ab.py`, `evaluate_similar_to_value.py` and
  `build_gold_from_retrieval.py`. The cap-8 decision is settled; their
  results stay in `analysis/`.
- `scripts/synth_replay.py` and `scripts/make_tokenizer_fixture.py` moved to
  the knowledge_press repo, the app they serve.
- `scripts/build_corpus_by_genre.py` and `scripts/benchmark_embedders.py`,
  which need LanceDB; the bundle has been sqlite-vec since doc-kg 0.18.0.
- `scripts/catalog.txt`, the pre-genre book list, whose usage line named a
  script that no longer exists, and `scripts/catalogs/science-fiction-additions.txt`,
  whose four IDs are all in the genre catalogs.
- `scripts/make_app_icon.py`, which drew the app's old "G badge" icon into
  `app/`. The app moved to knowledge_press, whose `make icons` renders the
  press-seal icon from SVG.

### Fixed

- **PDF ingest on a fresh install, and the image pins moved with it.**
  kgmodule-utils 0.27.0's `[pdf]` resolved to the empty pymupdf4llm 2.0
  placeholder, leaving no PDF code (kgrag_priv sweep item 86). The KG pin
  set moves to kgmodule-utils 0.27.1 and doc-kg 0.28.1 in the pyproject
  floors, `docker/Dockerfile` ARGs and `runpod/requirements.txt`, via
  `scripts/check_pins.py --bump`; the lock takes pymupdf 2.0.

- Chapter numbers printed as a bare numeral with no period ("I", "II",
  "IV") now become headings. Only three-character numerals such as III and
  XII did before, by way of the ALL-CAPS rule, so chapters like I, II, IV,
  V, X, XL and L merged into the chapter before them. A lone numeral counts
  only as part of a sequence that counts up and may restart at I, so stray
  capitals in plays and dialogues are left alone. Checked against the raw
  text of all 245 Gutenberg books: 25 gain headings (Cellini, My Antonia,
  Tess, The Possessed, the Upanishads and others), no words change in any
  book, and the other 220 convert identically. The 25 books need
  re-downloading and a full `gutenkg build-corpus`.

- The README no longer says the published forest cannot open a book; it
  reads static chapter files and needs no worker.

- **Every corpus-count surface is synced, and a test keeps it that way**
  (#179). At 1.26.0 six files still said 21 genres after the corpus had 20:
  `sync_corpus_docs.py` missed the README's "**N texts in G genres**" wording
  and never touched `docs/index.md`, `docs/CHAT_UI.md`,
  `docs/ingestion-pipeline.md` or the `CITATION.cff` abstract, while
  reporting success. One pattern list now covers README and every surface
  file, and `tests/test_sync_corpus_docs.py` fails if any "N genres" on disk
  sits outside a pattern. `regenerate_corpus_doc.py` ends `docs/CORPUS.md`
  with a newline.

- **Audel volume dates and rights basis** (#185). Vols 8 and 9 now carry
  the 1930 and 1931 dates on their scanned copyright pages instead of the
  Internet Archive's 1929, and every volume's `reference.md` states its US
  public-domain basis (published 1929-1931 with notice, no renewal found in
  the 1956-1970 renewal records). `gutenkg stale` flags all eight volumes;
  they re-ingest at the next corpus rebuild.

## [1.26.0] - 2026-09-28

### Added

- Diaries grow as timelines in `viz3d` and `quilt`. The trunk runs up to the
  diary's last year, and each calendar year forks from it as a limb, turning
  half the golden angle from the one before, so the years climb the trunk in
  a spiral and a year the diarist skipped leaves bare trunk. Each entry hangs
  on its year's limb at its fraction of the year; before, all of a period's
  entries were clustered at the limb tip, about 900 of them for each Pepys
  year. Limbs are sized by the square root of their share of entries, so a
  heavy year no longer wraps the trunk. A one-year diary (the Hebrides
  journal) spaces its parts in file order.
- `gutenkg quilt --still` renders one square PNG of a book's tree, the
  quilt's center view, instead of a full light-field quilt. `--size` sets the
  edge in pixels; `--plain`, `--season` and `--zoom` apply; `--orbit` and
  `--cast` are refused.
- The web catalog export writes two new fields. `book` is the corpus folder
  name the worker looks books up by; for 9 of 253 books it differs from the
  title (The Sea-Wolf is in `The Sea-Wolf (London)`), so the forest could not
  open them. `periods`, on diary books, carries each year's chunk counts in 53
  slices along its limb, so the web forest grows the same diary limbs as
  `viz3d` without the graph.
- `make stale-books` lists books whose text (`*.md` or `reference.md`) is
  newer than their index, and the bundle when a book's index is newer than
  it. It prints the `refresh-text` command for the stale genres and exits 1
  when anything is stale.
- `make refresh-text GENRE="..."` carries changed book text to every local
  surface: it force-rebuilds those genres' indices, runs a full `gutenkg
  build-corpus`, checks with `stale_books.py`, then exports the Swift packs,
  builds the image under every installed runtime and exports the web forest
  catalog. `build-corpus --update` is not enough after a text change: it
  matches on node ids, so an edited book keeps its old vectors. Pushing the
  image to Docker Hub stays a separate step. The author fixes below rewrote
  about 50 `reference.md` files and the OCR fix rewrote the Audel text; this
  release's bundle, packs and image were refreshed that way across 16 genres.

### Fixed

- The worker can browse diaries. `get_chapters` and `get_chapter` looked
  every book up in the consolidated DocKG, which does not hold the four
  diaries, so the forest reader and the Browse page answered "book not found"
  for Pepys, both Evelyn volumes and the Hebrides journal. For diaries they
  now read the book's DiaryKG: one chapter per dated entry, in the same
  scheme as the app's `PassagePack.diaryEntries`.
- Internet Archive text is cleaned properly, and the eight Audel volumes are
  regenerated with it. Hyphenated words were never rejoined, because the
  Archive's OCR ends every line with a space; about 6,800 now are. Running
  titles printed with a page number ("304 Dynamo and Motor Experiments") and
  page numbers such as "4.047" are removed. Drawings and rotated captions
  that OCR read as characters, about 34,000 lines across the set, are removed
  by a new debris filter; lines of this kind fell from 22 to 4 percent, at a
  cost of under 1 percent of real words, mostly labels inside drawings. Every
  IA book's `reference.md` now ends with a Text notes section giving the OCR
  engine, a count for each cleanup step, and what was not repaired. The
  Audel scans are cropped into the binding, so letters are missing at line
  starts and ends; that cannot be fixed from these scans, and
  `docs/IA_OCR_TEXT.md` records the measurements and the other scans that
  were considered. Carry the new text downstream with `make refresh-text
  GENRE=audel-electric` (see Added).
- Books with more than one author are credited to all of them, primary
  author first. Only the first author in Gutenberg's OPDS feed was kept, and
  the feed lists co-authors in reverse, so The Count of Monte Cristo and The
  Three Musketeers were credited to Auguste Maquet instead of Alexandre Dumas,
  The Travels of Marco Polo to Rusticiano da Pisa, Grimms' Fairy Tales to
  Wilhelm Grimm alone, and The Federalist Papers to James Madison alone.
  Authors now come from the RDF record's creators, which leave out
  translators and editors. Born/Died/Wikipedia always describe the first
  author; Monte Cristo's had been Dumas's under Maquet's name.
- Author names read the way readers know them. "Tolstoy, Leo, graf" was
  displayed as "Leo, graf Tolstoy", "Marcus Aurelius, Emperor of Rome" as
  "Emperor of Rome Marcus Aurelius", and "Wells, H. G. (Herbert George)" as
  "H. G. (Herbert George) Wells"; they are now Leo Tolstoy, Marcus Aurelius
  and H. G. Wells. Twenty authors across 39 books changed.
- Internet Archive books have their author. Their `reference.md` records it
  as a Publication Author line, which the parser never read, so the eight
  Audel manuals showed no author (or "Unknown"); they are by Frank D. Graham
  and Theo Audel & Company.
- A book whose Gutenberg record names no author is credited to "Various"
  instead of nobody, so it can be found by author. That covers the five
  sacred texts now in the corpus and any future download like them.
- The Wikipedia link is the English article when Gutenberg has one. Aristotle,
  Dante, Euripides, Hesse, Sun Tzu, Wilde and Zola linked to Greek, Italian,
  German, Chinese or French Wikipedia.
- `gutenkg authors --refresh` works again. It imported a script that no longer
  exists. It now re-fetches the RDF for every book and rewrites each
  `reference.md` Author section from it (leaving the rest of the file alone),
  which is how the corpus picked up the fixes above. `gutenkg authors` lists a
  co-written book under each author and removes pages for authors no longer in
  the corpus: 31 stale pages went.
- The King James Bible (#10) converts to all 66 books. Fifteen books the
  edition titles with a bare name (Ezra, The Proverbs, Ecclesiastes and the
  twelve minor prophets) were not recognized as headings, so their text was
  folded into 2 Chronicles, Psalms and Daniel. 3 John was folded into 2 John
  the same way. The "Otherwise Called:" subtitles of Samuel and Kings no
  longer open a second, mislabeled section, so 1 Samuel's text is no longer
  filed under "The First Book of the Kings". Bare titles count only when at
  least five stand alone in one book, so Hobbes's marginal note "The
  Proverbs" in Leviathan stays body text. The corrected text ships in this
  release; rebuild an existing local index with `make refresh-text
  GENRE=sacred-texts`.
- `gutenkg build-corpus` no longer crashes with `FileNotFoundError` when a
  registered genre (such as `curiosities`) has no directory under `corpus/`.
- An exact-phrase match now wins a reciprocal-rank-fusion tie against the
  dense channel's hit of the same rank. "pillar of salt" has one BM25 hit,
  Genesis 19:26, which tied Ruskin's "pillar of sand" (the dense top hit) at
  1/60 and lost on insertion order. The worker and `export_swift.rrf_fuse`
  change together; the app's Swift `LocalRetrieval.fuse` changes in
  knowledge_press, and `golden.json` needs a fresh `gutenkg export-swift`.

### Removed

- `scripts/resync_catalog_fix.sh`, a one-off resync for an old branch. It
  rebuilt the bundle with `build-corpus --update`, which keeps stale vectors
  for books whose text changed.

## [1.25.0] - 2026-09-26

### Added

- Species bark in `gutenkg pov`. The POV-Ray wood was untextured because a
  `sphere_sweep` has no texture coordinates. It is now a `mesh2` built from
  `kg_utils.viz3d.bark_sweep` and textured with the species' bark
  photograph through quiltwright's `ImageTexture`. The season tints the bark
  as in the web forest (`bark_tint`), relief comes from the photograph's
  brightness, and `PovScene.write` copies the photograph next to the `.pov`.
  The scene declares `#version 3.7`, without which POV-Ray uses its pre-3.7
  lighting and the photograph washes out. `--plain`, or `species_look=False`
  on `tree_pov_scene` and `build_tree_pov_scene`, keeps the analytic sweeps.
  On Hamlet's tree the mesh traces in 0.9 s against 72 s for the sweeps and
  has no seams at the forks.
- Species leaf placement matching the web forest, in both renderers.
  `species_leaf_frames` (in `treegeom`, NumPy only) places each leaf with
  kgmodule-utils' `hang_leaves`: the stalk on the nearest twig, the blade
  pointing out and up, the face toward the sky, sized as the web's
  `emitLeaves` sizes it. `gutenkg pov` draws each leaf as an instanced
  `polygon` of the species' outline, and `species_leaf_glyphs` (the `gutenkg
  quilt` path) uses the same outline and frame. Both previously used
  `leaf_frames`, which set leaves off the wood with a random roll, so many
  showed edge-on. The plain look still uses `leaf_frames` and ellipsoids.
  `species_leaf_glyphs` drops its `cling` and `seed` arguments and adds
  `n_tints`.

### Changed

- `kgmodule-utils` floored at 0.26.0 and `quiltwright` at 0.16.0, for
  `hang_leaves`, `ImageTexture`, `Mesh2(uv=...)` and `PovScene(version=...)`.
  The floor, lock, Dockerfile ARG and runpod requirement moved together, and
  both `quiltwright` entries (`viz3d`, `pov`) resolve to one locked version.

## [1.24.0] - 2026-09-26

### Added

- **Hero trees grow as species.** Each genre maps to one of nine tree
  species (`GENRE_SPECIES`: oak, chestnut, fir, plane, blackthorn, pine,
  birch, willow, poplar — the same mapping as the Knowledge Press web forest),
  and the species' growth habit from `kgmodule-utils` 0.25.0
  (`kg_utils.viz3d.species`) shapes the tree: `ForestLayout` places sections
  and diary limbs inside the species' crown envelope (`crown_sections`,
  `section_cluster`), and `grow_tree_geometry` grows the wood with the
  species' tropism, reach, step, jitter, taper, leader and droop. Each book
  nudges its species a few percent (`book_habit`), so a grove is not a row of
  clones. The book still sets the height, the sections and one crown point
  per chunk; droop carries each chunk with its twig, so every leaf stays on
  the wood. `ForestLayout.book_habits` records the habit each crown was
  placed with, and the tree's title names its species.

- **Textured bark and species leaves on the hero tree** (sweep item 64).
  `build_tree_scene` draws the wood with `kg_utils.viz3d.bark_mesh` -- one
  continuous sweep whose texture coordinates wrap each limb in whole tiles --
  wearing the species' bark (CC0 ambientCG colour maps, the web forest's own,
  shipped in `gutenberg_kg/assets/bark/` with their credits), tiled to the
  image's aspect and to the web's bark scale (`BARK_TILE`). Leaves take the
  species' outline (new `gutenberg_kg.leafshapes`: lobed oak, palmate plane,
  fir and pine needle sprays, ovate leaves of five widths, ported from the
  web's `species.ts`), placed by `species_leaf_glyphs` on the same frames
  `leaf_glyphs` uses and scaled to the ellipsoid leaf's area so the canopy
  keeps its density. `species_look=False`, or `gutenkg quilt --plain`, keeps
  the plain tree. Checked through `render_quilt`: all 48 views of a 16"
  landscape quilt carry the textured wood.

### Changed

- **`kgmodule-utils` 0.25.1**: its blackthorn and fir presets no longer
  grow wandering limbs (the blackthorn's coiled into helices; the fir grew a
  branch back down to its lowest whorl), so those genres' hero trees
  (horror, german-literature; science-fiction, natural-history) come out
  clean. Floor, lock, Dockerfile ARG and runpod requirement moved together
  (`check_pins.py --bump`).
- **`GENRE_TROPISM` now follows the species table**: each genre's upward pull
  is its species' tropism. Trees grow with the whole habit; the table stays
  for callers that only want the tropism.
- **Requires `kgmodule-utils` >= 0.25.1** for the species engine.

## [1.23.0] - 2026-09-25

### Added

- **Knowledge Press Forest (web), three rounds before it moved to
  [knowledge_press](https://github.com/Flux-Frontiers/knowledge_press)** (#162,
  #163, #165; see Removed). Tree growth mirrors the Python viz3d
  (`kg_utils.viz3d.organic.colonize`, `grow_tree_geometry`): every chunk is a
  crown point, and at the Ultra leaf level each of the corpus's ~398k chunks is a
  leaf. Genres grow as five species with CC0 bark on swept meshes, in groves
  packed around the hub. Trees are placed by their wood, not a flat grid: each
  branch keeps 0.6 m of air from every other tree. At the hub stands a corpus
  redwood, 3.4 m of height per doubling of the corpus's chunks (63 m), with one
  limb per book reaching toward that book's tree; a book list (B) jumps to any
  tree. Kepler's *Mysterium Cosmographicum* stands as an exhibit in a roadside
  glade. The ring road is one loop that never crosses itself, with five spokes,
  and the guided tour follows it by pure pursuit. Also: a Web Worker for growth,
  per-grove render chunks, touch layouts, silent mode, a lantern trail that
  clears on arrival, and steering that no longer flips in reverse.

- **`make publish-worker-image` and `make pull-worker-image`: one multi-arch image for
  everyone.** `publish-worker-image` builds `linux/amd64` and `linux/arm64` into one image
  index and pushes it to `REGISTRY_IMAGE` (default
  `docker.io/egsuchanek/corpus-gutenberg`); under `RUNTIME=apple`,
  `container build` runs the amd64 half under Rosetta, and under Docker a
  `docker-container` buildx builder does it. `pull-worker-image` fetches the published
  image and tags it as the local one, so a new machine can skip `build-corpus`
  and `build`. The image holds no runtime-specific settings and no keys, so the
  same image runs under Docker or Apple `container`, on Apple Silicon or x86.
- **Image backend picker in the chat UI and the apps.** A new worker op,
  `image_backends`, reports which image backends the worker can use now: Local
  when its image server answers, OpenAI when it holds a key (the key is never
  returned). The Streamlit sidebar and the app's Settings > Illustrations list
  Auto plus only those. Auto follows the synthesis provider: OpenAI images
  for OpenAI, the local image server for oMLX or Ollama, and the worker's
  default when there is no local server or no provider. A choice the worker
  stops offering falls back to Auto.
- **Worker field in the Streamlit sidebar**, seeded from `KGRAG_ENDPOINT`, to
  match the app's Settings > Worker.
- **Setup docs for keys and LAN serving.** `docs/INSTALLATION.md` now covers
  where keys live and why a built image holds none, recreating the worker
  after a `docker/.env` change, and a checklist for serving the iOS and macOS
  apps from a Mac on the LAN, plus matching troubleshooting rows.
- **`make down-all`, and a guard against running two container runtimes.**
  With Docker Desktop and Apple's container services both running, other
  machines could ping the Mac but every inbound TCP connection hung, so the
  iPhone app could not reach the worker or image server. `make run`, `chat`
  and `up` now refuse to start while the other runtime is up
  (`ALLOW_BOTH_RUNTIMES=1` overrides). `make down-all` runs `make kill`, then
  stops Apple's container services and quits Docker Desktop.
- **`make ios-push-all`: app and corpus to every device in one step** (moved to
  knowledge_press with the apps). It builds
  once, then on each reachable device installs the app, copies the corpus and
  relaunches. `ios-deploy-all` still installs only the app. If a device drops
  off mid-copy, the target records it, moves on to the next device, and exits
  non-zero at the end with the list of devices to retry.

### Changed

- **Fleet dependency floors raised and relocked** (`kgrag_priv` sweep item 46):
  `kgmodule-utils` to `>=0.24.0` and `kg-rag` to `>=0.17.0`, in
  `pyproject.toml`, the Dockerfile ARGs and `runpod/requirements.txt`. The
  lock also moves `quiltwright` to 0.15.1.
- **Floors raised to the latest releases and relocked:** `quiltwright>=0.15.1`,
  `markdown>=3.11`, `plotly>=7.1.0`, `pyvistaqt>=0.13.1`, `streamlit>=1.64`,
  `uvicorn>=0.54.0`. `fastmcp` 4 and `rich` 15 stay behind their major-version
  caps.

### Fixed

- **Houdini's *Miracle Mongers and Their Methods* is now the Project Gutenberg
  edition.** The Internet Archive copy in `curiosities` was raw OCR of a library
  scan: page headers indexed as section headings, words split across line breaks,
  garbled text, a library date-due slip, and no author. It is replaced by
  Gutenberg #435 in `biography`. The IA catalog entry is commented out, so
  `curiosities` is now empty.
- **The worker's default image backend can be set again.** The docs said
  `IMAGE_BACKEND=openai` in `docker/.env` routes images to `gpt-image-1`, but
  neither compose nor `RUNTIME=apple` passed it into the worker, so it always
  used the local server. Both now pass `WORKER_IMAGE_BACKEND` from
  `docker/.env` in as the worker's `IMAGE_BACKEND`, plus `IMAGE_MODEL` and
  `IMAGE_API_KEY`. The new name keeps it apart from the Makefile's flux/sdxl
  `IMAGE_BACKEND`, which `make up IMAGE_BACKEND=sdxl` exports. A request's
  `image_backend` still overrides the default.
- **The MCP image tools called a model this package does not install.**
  `generate_image` and `corpus_imagine` both ran `image_gen.generate()`,
  which loads FLUX.2-Klein through mflux in-process, and mflux is
  deliberately not a dependency (its `transformers` pin conflicts with
  `pycode-kg`). Every call failed with `ModuleNotFoundError`. Both now call
  the running image server over HTTP, resolved as `gutenkg imagine` resolves
  it: `GUTENKG_IMAGE_ENDPOINT`, else the first of ports 8090 and 8091 that
  answers. With neither, the tool fails with "No image server found" and
  names `make up`.
- **`gutenkg imagine --query` no longer leaks a graph connection per diary.**
  The corpus lookup opened a `DocKG` for each diary searched and never closed
  it; it now opens each in a `with` block. In the long-running MCP server
  this was one leaked SQLite connection per diary per call.
- **Image docs match the CLI and the tools again.** `-r` is `--size
  WIDTHxHEIGHT`; the `--ratio 3:2` form the README and cheatsheet showed no
  longer exists and fails. The cheatsheet's MCP tool signatures take `size`,
  not `aspect_ratio`, its MCP config no longer sets model variables that only
  mattered for in-process generation, and `--endpoint` and
  `GUTENKG_IMAGE_ENDPOINT` are documented. `INSTALLATION.md` no longer says an
  empty endpoint means in-process generation.

### Removed

- **The apps moved to their own repo,
  [knowledge_press](https://github.com/Flux-Frontiers/knowledge_press).** The
  iOS/macOS app (`app/`) and Knowledge Press Forest (`web/knowledge-press-forest/`,
  now `web/` there) left with their history, along with the `ios-*` / `mac-*`
  Makefile targets, `.github/workflows/app.yml`, `docs/APP_INTERNALS.md` and
  `tests/test_app_version.py`, which kept the apps on the package's version
  (added this cycle in #161); they now version on their own.
  gutenberg_kg stays the producer: `gutenkg export-swift` and
  `docs/ON_DEVICE.md` (the pack format) remain here. `scripts/export_web_catalog.py`
  (`make export-web-catalog`) and `scripts/make_tokenizer_fixture.py` now write
  into a sibling knowledge_press checkout, or `KNOWLEDGE_PRESS_DIR`.
  `tests/test_synthesis_parity.py` reads the Swift prompts from there too, and
  CI checks knowledge_press out so it keeps running. `LICENSE` now covers the
  whole repository.

## [1.22.2] - 2026-09-21

### Fixed

- **A cast is framed like the window, not at VTK's default FOV.** PyVista's
  `camera_position` is (position, focal point, view up) and carries no view
  angle, so `cast_scene_to_looking_glass`'s fresh off-screen plotter kept
  VTK's default 30 degrees while the window sat at the `RENDER_FOV` of 14
  that **Frame for Render** had set. The subject landed
  tan(15)/tan(7) = 2.2x too small on the panel, about eight scroll-wheel
  steps to undo by hand -- and since Frame for Render is the documented step
  before casting, that was the normal path. `create_forest_visualization`
  does not set the angle, so the cast builder now carries it across.

- **`pycode-kg` leaves the published `kgdeps` extra for the optional `kg`
  Poetry group.** Nothing under `src/` or `app/` imports `pycode_kg`: it is
  the `pycodekg` CLI and MCP server this repo *runs*, served to agents from
  `.venv/bin/pycodekg-mcp` in `.mcp.json`. An extra is published metadata, so
  `pip install gutenberg-kg[kgdeps]` handed every consumer a sibling KG
  package -- and torch and sentence-transformers behind it -- for tooling they
  will never run. `ftree_kg` made the same move for the same reason.

  `kg-rag` stays in `kgdeps` and is correct there: `gutenberg_kg.ingest`,
  `.audit`, `.export_swift` and `.serve.handler` all import it, so it is a
  feature of this package. The two were grouped because their transformers
  floors move together, which is a resolver constraint rather than a reason to
  publish both.

  Verified against the built wheel's `METADATA`, not `pyproject.toml`:
  `pycode-kg` appears nowhere in it, and `Provides-Extra: kgdeps` survives.
  Maintainers now want `poetry install --with dev,kg`; `docs/INSTALLATION.md`
  says so and its extras table no longer advertises `pycode-kg`.

### Changed

- **Fleet dependency floors raised and relocked** (`kgrag_priv` sweep items 46
  and 49): `kgmodule-utils` to `>=0.23.0`, `doc-kg` to `>=0.27.0`, `kg-rag` to
  `>=0.16.0`, `pycode-kg` to `>=0.27.1`, `diary-kg` to `>=0.100.0` (moved
  at release by `scripts/check_pins.py --bump`, in the Dockerfile ARG, the
  runpod floor and the lock as well), `quiltwright` to `>=0.15.0` in both
  places it is declared, and `ruff` from `>=0.4.0` to `>=0.15` inside the
  existing `<0.16` cap. The 2026-09-20 fleet releases put every consumer's
  lock behind them; this is the currency bump that follows.

- **The `kg` Poetry group is gone** (`kgrag_priv` sweep item 50, phase 1).
  It held `pycode-kg`, a tool this repo runs but never imports. Under the fleet's
  "tools are global" rule a tool is installed once with `uv tool` and is
  never a dependency of the repo; 20 of 22 clones were carrying their own
  copy, and every copy was a lock entry that drifted on each release.
  `doc-kg` stays: `build_corpus`, `ingest`, `serve.handler` and
  `cli.cmd_imagine` all import it, so it is a library here, not a tool.
  The import is the test. The `kgdeps` comment in `pyproject.toml` that still
  pointed at the group is corrected (#154).
- **GitHub Actions moved off Node 20** (#149): the workflow actions are on
  their Node 24 majors ahead of GitHub retiring the Node 20 runtime.
- **Corpus snapshots**: the 1.22.0 release snapshot is committed, and one
  snapshot whose key named no commit was pruned (#148).

- **The `kg-rag` pin moved in all four places it lives, not one.**
  `scripts/check_pins.py` caught the other three: `docker/Dockerfile`'s
  `ARG KG_RAG_VERSION` and `runpod/requirements.txt` both still said 0.15.0,
  which would have had the index built by 0.16.0 and read by 0.15.0, and would
  have let `pip install .` silently upgrade past an ARG that then named a
  version no build actually runs. Lock, Dockerfile, pyproject floor and runpod
  now agree.

## [1.22.1] - 2026-09-18

### Changed

- **`kgmodule-utils` floor raised to `>=0.22.0`** (was `>=0.21.0`), and
  `quiltwright` to `>=0.14.1` (was `>=0.7.0`) in both the `viz3d` and `pov`
  extras. 0.22.0 makes the viewer's Cast button sweep quiltwright's standard
  35-degree view cone instead of the preset's full cone, which for the 16"
  landscape is 50 -- wider than reliably fuses, so hard edges ghosted where a
  quilt rendered by `gutenkg quilt` itself held. Nothing in this repo changes;
  the fix arrives through `kg_utils.viz3d.qt.cast_scene_to_looking_glass`,
  which `gutenberg_kg.viz3d` calls.

  Both quiltwright pins move together on purpose: two different floors make
  Poetry lock the package twice under overlapping extra markers, as the
  comment above them records.

  The floor also moves in `docker/Dockerfile`
  (`ARG KGMODULE_UTILS_VERSION`) and `runpod/requirements.txt`. `check_pins`
  caught both -- the index would otherwise be built by 0.22.0 and read by
  0.21.0, and the serverless worker could install a version the package
  rejects.


## [1.22.0] - 2026-09-16

### Added

- **Knowledge Press Forest** (`web/knowledge-press-forest/`): React + Vite +
  `@react-three/fiber` walkable grove, one tree per work. Grove atlas with
  minimap jump, carriage roads, optional ring tour, named signposts,
  space-colonization tree skeletons, day/night toggle persisted with season,
  dismissable book card on phone.
- **`scripts/export_web_catalog.py`**: generates `catalogPart*.ts` from DocKG
  chunk-node counts per book. Make target and
  `tests/test_export_web_catalog.py`.
- **In-app help** (`HelpContent.swift`, `HelpView.swift`): six topics, opened
  from a Settings row, a macOS Help menu item, or a per-section ⓘ. Content is
  data, not layout. `HelpContentTests` fails on unresolvable topic ids, empty
  bodies, unbalanced `**`, a Synthesis control with no paragraph, an
  unnamed engine, privacy-page drift, and guardrail-page drift.
- **Swift/Python synthesis prompt contract**: `gutenberg_kg.synthesis_prompts`
  re-exports `RAG_SYSTEM` and `IMAGE_REWRITE_SYSTEM` from `kg_utils` and adds
  `GUIDE_SYSTEM`. Both handlers select via `SYNTH_PROMPT=guide|worker`
  (default `guide`; unknown values fall back rather than raise).
  `tests/test_synthesis_parity.py` parses the Swift source, compares each
  literal to its Python constant, checks `Budget.worker.maxPassages` against
  `SYNTH_MAX_K`, and fails if a handler re-inlines a prompt. No toolchain,
  corpus or device required; 0.01s.
- **`SynthesisTuning`**: temperature, greedy, per-work cap override,
  instruction set, permissive guardrail — persisted in `UserDefaults`, exposed
  as a Settings section, recorded in every trace. Mac app gains
  `--ask QUESTION [--corpus|--engine|--temperature|--greedy|--cap|--instructions|--permissive]`
  via `make mac-dev`; `scripts/synth_replay.py` replays a trace through
  `/usr/bin/fm`. Measurements in `analysis/SYNTHESIS_TUNING_NOTES.md`.
- **iOS App Store submission support**: corpus bundled as a folder reference
  (743 MB packs, ~296 MB compressed download), opened in place —
  `CorpusPacks.installed()` still prefers Application Support.
  `PrivacyInfo.xcprivacy` (both platforms, declaration CA92.1),
  `ITSAppUsesNonExemptEncryption: false`, `ExportOptions.plist`, and
  `make ios-stage-corpus|ios-unstage-corpus|ios-archive|ios-upload`.
- **`TRADEMARK.md`**: claims names and artwork separately from the code.

### Changed

- **`app/` relicensed to `LicenseRef-Flux-Frontiers-Proprietary`.** Elastic-2.0
  restricts SaaS use but not redistribution, so it did not prevent republishing
  `app/` to the App Store under another name. 64 Swift files change SPDX header
  and name the license file. `app/fm-repro/` stays Elastic-2.0 (it is an Apple
  Foundation Models reproducer). Everything outside `app/` is unchanged;
  root `LICENSE` gains a scope note.
- **License and trademark owner is an individual**, not the `Flux-Frontiers`
  trade name, which cannot hold copyright or be a party to a grant.
  `app/LICENSE` runs to Eric G. Suchanek and to any later assignee.
- **PCC packing and sampling**: per-work cap 2 → 4 (the cap exists for the
  on-device model's repetition looping; the server model does not need it).
  Temperature 0 → 0.2. `SynthesisPrompt` gains `guideInstructions`;
  `ragInstructions` unchanged so engines remain comparable.
- **iOS deployment target 18.0 → 26.0.** `OnDeviceSynthesis` is
  `@available(iOS 26.0)` and `PrivateCloudSynthesis` 27, so iOS 18 builds had
  no answer engine. 26 is also the Apple-Hosted Background Assets floor.
- **Trademark filing planning moved to `kgrag_priv`**; `TRADEMARK.md` and
  `app/LICENSE` stay public.

### Fixed

- **`runpod/handler.py` prompt drift.** Its inlined RAG paraphrase had dropped
  "Do NOT use any prior knowledge" and "Never contradict or override what the
  passages say", and joined passage headers with `" | "` instead of `" · "`.
  In production since it was written; no test covered it.
- **PCC guardrail cut was silent.** The filter fires after text streams, and
  the failure label sat behind an `else` the partial answer never reached.
  `SynthesisFailure.guardrailCutShort` now renders under the text and the trace
  is still written. Catch widened to `LanguageModelError` (macOS 27 throws it
  for both backends; an iOS 26 `GenerationError` catch matched nothing).
- **CI build: `GenerationOptions(sampling:)`, not `(samplingMode:)`.**
  `OnDeviceSynthesis.swift` has no `#if compiler(>=6.4)` gate, so it must build
  against CI's older SDK. Same `SamplingMode` type — label only.
- **`AboutView` reported "Elastic License 2.0"** after the license split.
- **Help sheet Done button did not render**; it was attached outside
  `HelpView`'s own `NavigationStack`.
- **`npm install` failed**: `@react-three/fiber` 9.7 peer-requires react
  `<19.3` and the caret resolved 19.3.0. react/react-dom pinned `~19.2.0`.
  `GENRE_LABELS` keys corrected to real corpus dirs (`spanish`,
  `audel-electric`).
- **Stoic quest rendered as a grove card with no backing book.**

## [1.21.0] - 2026-09-11

### Added

- **The cross-pack merge is gated against the Python reference, on the real
  corpus.** `golden.json` recorded one pack at a time, so the golden gate could
  pass while the app and the worker folded books and diaries differently --
  which is how the round-robin below shipped unnoticed. `build_golden` now
  records the `corpus=all` ranking per query, produced by the worker's own
  `merge_by_rank` from the same per-pack lists it already records, plus
  `rescue_tolerance`. `GoldenParityTests` reproduces that ranking within the
  existing tolerance and asserts the app's constant equals the exporter's by
  name, before any ranking symptom could show a drift. Two new suites sit
  beside it: `CrossPackMergeTests` characterises the merge over synthetic
  lists using measured cosines, and `CrossPackProbeTests` prints the merged
  window for all twelve golden queries against `GUTENBERG_PACKS` -- every
  number in this release's retrieval entries came from it.

- **Source-passage cards say which ones reached the model.** The stats line
  read "3 of 25 in context" and nothing said which three. `SynthesisMetrics`
  gains `packedIds`, in prompt order, and each matching card gets an
  **in context** badge. Cards whose turn recorded nothing -- the worker path,
  where packing happens server-side, and chats saved before this -- stay
  unmarked rather than all reading as left out. The decoder is hand-written so
  a `conversation.json` written before the field existed still opens.

- **Reset search to defaults, in Settings.** Results, Min score and Semantic
  floor could be moved but not put back short of remembering 25, 0.5 and 0.20.
  The numbers now live in `AppModel.SearchDefaults` so the reset restores them
  rather than restating them; the button disables itself when nothing has
  changed. Scope is deliberately untouched: it is persisted because it is a
  lens, not a preference, and a button about sliders must not undo the
  reader's narrowing.

- **`make ios-build` and `make ios-deploy-all`.** A signed device build, and
  an install-and-relaunch across every reachable physical device in one pass.
  The Team ID is resolved from the machine -- a provisioning profile's
  `TeamIdentifier`, falling back to the Developer ID certificate -- rather
  than carried in `project.yml`, which xcodegen wipes anyway. Not from the
  Apple Development certificate: its parenthesised value is the certificate's
  own id, and a build signed against it fails in a way that names neither.

### Changed

- **`corpus=all` ranks across packs on cosine, except where BM25 did the
  finding.** Books and diaries were folded by fused rank alone. Node ids never
  repeat across the two corpora, so every hit scored from exactly one list,
  rank 0 tied rank 0, and the tie broke first-seen -- a strict round-robin.
  Measured on all twelve golden queries, every one gave four diaries exactly
  5 of the top 10, displacing 74 book passages that scored higher; on
  "categorical imperative" the model got Kant interleaved with Pepys on the
  blessing of bells.

  Sorting the union by cosine is the obvious fix and regresses the bug the
  rank merge exists for: a lexically-rescued hit has low cosine by
  construction, and a score sort drops the pillar-of-salt verse entirely. The
  merge now carries which hits BM25 found outside the dense top k; those keep
  their fused rank and everything else competes on cosine, which is directly
  comparable across packs. Then a second half: FTS5 stems "Imperator" and
  "imperative" to one token, and "moral", "duty" and "categorical" all occur
  in diaries, so BM25 rescues plenty that is no literal match. Measured
  against the field's best dense score, every legitimate rescue sits within
  0.141 of it and every rescue that displaced a better passage sits at 0.155
  or beyond; `rescueTolerance` / `RESCUE_TOLERANCE` is 0.15, and a rescue past
  it keeps its hit but loses its pin. Swift and Python change together.

  A rescue's fused rank is a floor, not a slot: it takes the better of that
  and the rank its cosine earns. Pinned to the slot alone, a rescue whose
  fused rank fell past `k` after interleaving sat outside the window while
  weaker unpinned hits filled it -- caught on the worker, where the DocKG's
  FTS rescues different hits than the pack's, holding two *Groundwork*
  passages at 0.766 below two Boswell entries at 0.688.

  Result, top 10 across the twelve queries: diary passages 60 -> 27, cosine
  inversions 197 -> 54, and composition now tracks the question -- none for
  the whiteness of the whale, five for the Great Fire where Pepys and Evelyn
  outscore the books. The verse holds rank 3, exactly where it was. Design
  and every measurement: `analysis/CROSS_PACK_FUSION_PLAN.md`.

- **On-device synthesis stops looping on repeated sources.** Apple's
  on-device model was repeating text verbatim under greedy decoding when
  several packed passages came from the same translation. Temperature moves
  from 0 to 0.2, and `ContextBudgeter` gains `maxPassagesPerSource` (default
  2) so one book cannot dominate the packed context; with that in place
  `Budget.onDevice` goes back to 10 passages, which the budget always had
  room for -- five 500-character passages spent under a quarter of it.

  The cap then needed two corrections of its own. It backfilled: a capped-out
  hit freed its slot and the walk continued, so "categorical imperative"
  retrieved 19 *Groundwork* passages, kept 2, and refilled with the five diary
  entries the merge had just demoted. A capped-out hit now spends its slot;
  the cap thins the top `maxPassages` by rank and reaches no further. And it
  never bound on a diary: keyed by `sourcePath`, and a diary is one file per
  entry, so every Pepys day was its own source. Keyed by title now, which
  still separates the two Divine Comedy translations.

- **The app opens on an empty chat.** Launching reopened the newest saved
  conversation, so a relaunch always landed on the previous session's question
  in front of a reader who came back to ask a different one. That restore was
  a stopgap from before the sidebar existed, and said so; the sidebar reaches
  saved chats now, so a launch reads the list and stops there.

- **KG pins bumped, and the release bumps them before verifying.**
  kgmodule-utils 0.19.1 -> 0.21.0, doc-kg 0.25.0 -> 0.26.0, diary-kg
  0.98.0 -> 0.99.0. `check_pins.py` in the release's verify step only
  confirmed the four pin files agreed with each other; it never moved anything
  to match PyPI, so a release shipped whatever pins were sitting in the repo
  and the next run reported them behind again. The release skill now runs
  `--bump` first.

### Fixed

- **`export-swift --force` deleted the Core ML embedder.** The forced
  re-export cleared every child of its output directory, which is also where
  `export-embedder` writes by default, so `make export-swift` silently
  destroyed `BGEEmbedder.mlpackage`, `vocab.txt` and `embedder.json` -- 66 MB
  that only a separate, pinned toolchain can rebuild -- and left packs whose
  own `manifest.json` declares them unusable without it. The wipe now deletes
  only what the export owns. The instructions that cost the time are fixed
  too: the docstring, the CLI help and the `ImportError` all said
  `poetry run pip install torch transformers coremltools`, which is the one
  thing that cannot work under transformers 5.x; they give the throwaway-venv
  recipe RUNBOOK step 2 had all along.

- **The `ios-*` targets aimed at whichever device was listed first.**
  `devicectl list devices` reports everything ever paired, so the auto-detect
  took a sleeping iPad over the phone on the desk and failed with a
  usage-assertion error that named no device. Resolution now filters on
  `tunnelState`: only `unavailable` is disqualifying, since `disconnected` is
  the resting state of a reachable device between commands. `ios-deploy-all`
  had the same defect in a different form -- it grepped the printed table for
  "available", which a device with a live tunnel does not print -- and so
  found no devices when three were ready.

- **The golden gate misread int8 near-ties as rank drift.** Three diary hits
  for "circles of Hell" at 0.6578 / 0.6577 / 0.6576 -- a tie that numpy's
  argsort and Accelerate's dot product resolve in opposite orders. A plain
  swap is drift 2, inside tolerance, but RRF interleaves a lexical rescue at
  every odd rank, so the outer two swapping read as drift 4. The comment on
  `max_rank_drift` already said a tie swapped is not a ranking fault; the
  check now measures drift to the nearest position held by a tied hit.

- **RUNBOOK: what a stranger has to change, and no team ID in a public repo.**
  Section 6's prerequisites were written from the seat of someone whose App ID
  is already registered; anyone else followed them and failed at provisioning,
  because `com.fluxfrontiers.knowledgepress` is an explicit App ID and unique
  across Apple. A new section says to change `PRODUCT_BUNDLE_IDENTIFIER` first
  and points at `ios-check` / `mac-check` as the no-account thing to try after
  a clone. The team ID, which both Makefile macros resolve at build time
  precisely so it is not written down, was written down in four places; each
  now says `<your-team-id>` and names the command that prints your own.

## [1.20.0] - 2026-09-10

### Changed

- **`gutenkg snapshot save` takes VERSION positionally, and `--key` is gone.**
  Every other KG module in the fleet declares the same argument -- verified in
  `doc_kg`, `pycode_kg`, `memory_kg`, `Metabo_kg`, `tscode_kg`, `ftree_kg` and
  `genealogy_kg` -- and the shared release workflow calls
  `<cli> snapshot save <version> --subject ...` on that basis. This repo took
  `--key` instead, so the documented release step failed here and nowhere else
  with "Got unexpected extra argument". It was inconsistent internally too:
  `snapshot show KEY` and `snapshot diff KEY_A KEY_B` were already positional.

  `--key` shipped in 1.19.0 and is removed rather than deprecated: it was a day
  old, and carrying two spellings of the fleet's own contract is the drift being
  fixed. Anything scripted against it becomes
  `gutenkg snapshot save <version>`. Omitting VERSION still keys on a UTC
  timestamp, which is the right default for a corpus -- the books change when
  something is ingested, not when the repo is tagged. A conformance test asserts
  the usage line so the next drift fails a test rather than a release.

- **Corpus snapshots are tracked in git.** They were excluded by a bare
  `corpus/.snapshots/` rule, which is exactly the pattern every sibling repo's
  `.gitignore` warns against beside its KG-artifact rules ("snapshots/ is
  TRACKED and must never be ignored"). A snapshot exists to be a permanent
  record of the corpus at a tag, which an ignored directory cannot be; this was
  the only repo in the fleet tracking none. The four pre-0.19.0 tree-hash-keyed
  captures stay out by pattern -- their keys name trees that were never
  committed -- and remain on disk.

  The 1.18.0 and 1.19.0 snapshots also recorded `subject: repo:gutenberg-kg`
  while holding corpus metrics. `gutenkg snapshot save` measures the corpus, not
  this package's source, so both are corrected to `corpus:gutenberg`.

### Fixed

- **DiaryKG connections were leaked, one per diary per corpus build.**
  `build_diary_index()` constructed a `DiaryKG` and never released it, and
  `DiaryKG` holds a lazily built `DocKG` and its SQLite connection. diary-kg
  added `close()` in 0.98.0 naming this call site as the reason; the floor here
  has required that release since 2026-09-06, so only the wiring was missing.

  Using it as a context manager also fixes an ordering wrinkle: `_clean_chunk_texts()`
  reopens `graph.sqlite` to rewrite chunk text, and did so while the DiaryKG's
  own connection was still live. It now runs after the store closes. Covered on
  both paths -- a failed rebuild returns a result rather than raising, so
  without this a broken diary's connection leaked for the rest of the run.

- **`site/` is excluded from the repo-root DocKG corpus.** `make docs` renders
  mkdocs into a gitignored `site/`, so the corpus differed between machines
  depending on who last built the docs. Nothing is double-indexed today, since
  `docs/` holds only `.md` and `.png` and mkdocs renders `.md` to `.html` -- but
  mkdocs copies anything it does not render straight through, so the first
  `.txt` or `.pdf` added under `docs/` would be indexed at both `docs/x.pdf` and
  `site/x.pdf`. A duplicate document double-counts in every ranking and returns
  the same passage twice. Same reasoning that already excludes `dist`.

## [1.19.0] - 2026-09-08

### Added

- **Export a chat as Markdown** — through the system share sheet, on all
  three shells. The document carries the questions, the answers, and the
  passages the answers were drawn from, each with its work, author, genre and
  score. That last part is the point: an answer lifted out of this app
  without its evidence is an unattributed paragraph about a book, which is
  the one thing the project exists not to produce. Each turn also records the
  scope it was asked against and which engine wrote it, and the sources line
  distinguishes how many passages were *retrieved* from how many actually
  reached the model -- writing "25 passages" under an answer the on-device
  context could only fit five of would overstate what it rests on. Stopped,
  passages-only, and failed turns export as what they were rather than as
  blank sections. Narrowed deliberately from the plan's "context menu on
  every row": a row carries only a summary, and `ShareLink` needs its item up
  front, so exporting from the list would read a file on the main actor every
  time a menu merely opened. The open chat is already in memory.

- **The conversations list on the Mac and the iPhone** — phase 3 of
  `analysis/CONVERSATIONS_SIDEBAR_PLAN.md`, completing the plan's shells. The
  Mac's sidebar was the settings form: a full column of sliders pinned beside
  what you were reading, with nowhere for past chats to go. Settings moves to
  the standard `Settings` scene, which is what gives Cmd-comma and the app
  menu their ordinary behaviour without wiring either by hand, and the
  sidebar becomes the same one the iPad got in phase 2. Cmd-N starts a new
  chat. The iPhone reaches the identical list from a leading toolbar button,
  in a sheet with New chat at the top; picking a chat loads it and dismisses.
  Its nav title now names the open conversation rather than always reading
  "The Knowledge Press", and its Settings keeps engine and scope, there being
  no sidebar for them to move to. `ConversationListView` gained a
  `Presentation` parameter rather than being duplicated: a sidebar row is a
  destination, carrying a value the selection binding highlights and the
  detail column follows, while a sheet row is a button that loads and closes.
  Grouping, search, swipe-to-delete, and rename are the same code in both.

- **A conversations sidebar on iPad** — phase 2 of
  `analysis/CONVERSATIONS_SIDEBAR_PLAN.md`, and the phase you can see. The
  iPad's tabs are gone: they were the right shape when a chat was a single
  disposable buffer, but now that chats persist the sidebar is what reaches
  them, and Browse is one row in it rather than half the tab bar. The sidebar
  carries New chat, Browse, the answer-engine and corpus-scope pickers, and
  every saved chat grouped Today / Yesterday / Previous 7 days / Older, with
  search over titles. Swipe a row to delete, long-press to rename. Landscape
  shows both columns; portrait collapses the sidebar behind the standard
  toggle, and New chat is in the detail toolbar too so the common action
  never costs two taps there. Scope and engine move *out* of Settings on this
  shell -- one home per control, via `SettingsView(showsEngineAndScope:)` --
  and both pickers are now shared views rather than a second copy, so the
  `onChange` that prewarms the on-device model cannot go missing from one of
  them. Grouping is by calendar day rather than elapsed hours, so a chat from
  23:59 last night reads as "Yesterday" six minutes later instead of "Today"
  for another day; its tests fix `now` at a specific instant, since a suite
  on the real clock would only catch that on an unlucky night. Caught by
  `make ios-check` after `swift build` passed clean: `List(selection:)` with
  a non-optional binding is macOS-only, and the package builds for macOS by
  default, so the Swift suite could never have found it.

- **A resolution setting for rendered illustrations** — Settings ▸
  Illustrations, offering chat.py's three presets pixel for pixel: Preview
  768x512, Standard 1152x768, Full 1536x1024, all 3:2. The choice persists,
  like the corpus scope and the worker address. Until now the app sent no
  size at all, so the worker fell back to its own `1536x1024` default -- the
  largest of the three, on the device least able to wait for it, which is
  what made a render time out on the phone. Nothing in the interface said
  which size was in use, so nothing looked wrong. The default is now Preview,
  matching chat.py's own `index=0`.
- **Chats that survive a relaunch** — phase 1 of
  `analysis/CONVERSATIONS_SIDEBAR_PLAN.md`. The app used to forget every
  conversation the moment it was closed. A conversation is now the existing
  `ChatTurn` values plus a title and timestamps, written as one directory per
  chat under `Application Support/Conversations/` -- plain JSON, readable in
  an editor and pullable with `devicectl device copy from`, the same property
  that let every on-device question in this project be answered so far. The
  turn shape is unchanged for the view code. Illustrations go beside the JSON
  rather than inside it: one measured `imagine` result was 4.2 MB of base64,
  which would make a conversation file unreadable and slow to list. Relaunch
  reopens the most recent chat with its passages, stats line, and any
  illustration; the sidebar that reaches the older ones is phase 2. The three
  "Clear chat" buttons became "Delete conversation" behind a confirmation,
  since they now remove a file rather than clear a screen. A stopped answer
  records `SynthesisFailure.cancelled` ("Stopped.") rather than nothing at
  all -- `isStreaming` is derived from the *absence* of metrics and failure,
  so an unmarked turn would still show a blinking caret when reopened next
  week. Conversations are backed up; the corpus stays excluded, being
  regenerable. Found while building this, both by running the code rather
  than reading it: a passages-only turn was never saved at all, because with
  no synthesis backend the orchestrator finishes without ever emitting the
  `.finished` event the design hung persistence on; and `JSONEncoder`'s stock
  `.iso8601` writes whole seconds, so two chats started in the same second
  read back with identical timestamps and listed in whatever order the
  directory enumerated -- caught by a test that failed roughly one run in
  three, and fixed with fractional seconds plus a total ordering rather than
  by loosening the test.
- **`gutenkg bundle validate`/`resolve`/`export` and `gutenkg export-swift
  --book`/`--genre`/`--spec`** — phases 1 and 2 of selective bundle export
  (`analysis/SELECTIVE_BUNDLE_EXPORT_PLAN.md`). A small TOML spec names a
  subset of the corpus by genre, by book (a catalog key, a Gutenberg
  ebook_id, or a bare directory name unique across genres), or both, plus a
  diary policy and the golden queries the exported pack must answer
  correctly. `bundle resolve` turns that into `<genre>/<book>` catalog
  keys; `bundle validate` checks the spec is well-formed and every selector
  resolved. No fuzzy title matching by design — an ambiguous or misspelled
  selector fails the command rather than picking the wrong book.
  `export-swift` now filters at every stage a subset touches: the catalog,
  the passages, and — required, not optional — the vector scan itself,
  since without it a three-book export still streamed the full ~731K-row
  store. `bundle export SPEC` and `export-swift --spec` run the whole thing
  from a spec in one command; `--book`/`--genre` do the same without one,
  resolved against the bundle's own `catalog.json` rather than the source
  corpus tree, so a downloaded bundle with no `corpus/` beside it still
  works. `--force` now wipes the destination first, so a spec whose book
  set shrank cannot leave the previous run's orphaned packs behind.
- **Fixed while building phase 2:** `diaries = true` in a bundle spec
  resolved to the same empty diary list as `diaries = false` — `diary_dirs`
  is a tuple either way, and Phase 1 only special-cased the explicit-list
  form. It now enumerates every diary under `corpus/diaries/`, the same
  `reference.md`-per-subdirectory layout as any genre.
- **`gutenkg build-corpus --book`/`--spec`/`--diaries`/`--no-diaries`** —
  phase 3: the rebuild path gets the same book-level filtering `export-swift`
  got in phase 2, so a named product can be built from source rather than
  only exported from an existing `gutenberg-all`. A book-filtered build
  targeting the name `gutenberg-all` now refuses without a new
  `--force-overwrite-full`, and `--book` without an explicit `--output`
  refuses too — an auto-derived name would misrepresent a partial selection
  as a complete one. Writes `bundles/<name>/product.json`, a frozen record
  of the resolved selection and per-file checksums, for a book-filtered
  build only. The book-level exclude is a flat set of directory basenames,
  pruned wherever they occur — a real gap in principle if two genres ever
  shared a book directory name, closed in practice (253 unique names
  today) and backstopped by a new hard failure, `assert_selection`, raised
  before any embedding runs if the exclude ever did leak an unselected
  book through. Measured for real rather than assumed: a `--genre
  philosophy` build (39 books) takes 2m 38s, confirming the estimate the
  design's own deferral of a DocKG-slice alternative was resting on.
- **`gutenkg bundle build`/`image`/`make`, `make export-swift`, and a
  parameterized `make build`** — phase 4, the last of the core selective
  bundle export work. `bundle build` runs a spec's rebuild (a no-op for
  `materialize = "none"`), refusing to redo an existing one without
  `--force`. `bundle export` now reads either materialization — a
  rebuild-mode bundle from `bundles/<name>/`, filter-at-export from
  `source_bundle` otherwise — where phase 2 only handled the latter.
  `bundle image` bakes a spec's already-built DocKG into a tagged
  container image and refuses outright for `materialize = "none"`
  (Decision 9: the worker needs a real DocKG root, and an image bake must
  never silently `COPY` the unfiltered source under a product tag).
  `bundle make` runs validate → build → export → optionally image, end to
  end. `make build` gained `SPEC=`/`BUNDLE=` (resolved inside the recipe,
  never at parse time, so a bare `make help` never shells out to the
  resolver) and now tags `$(IMAGE):$(IMAGE_TAG)` instead of always
  `:latest`; `corpus-gutenberg:latest` still means `gutenberg-all`, and
  `make build BUNDLE=<name>` with no `SPEC=` stays a local, unversioned
  convenience. Verified for real, not just by reading the Dockerfile: a
  `philosophy-mini` image built in under two minutes (base layers cached),
  ran, and answered a live query against exactly one book (8,367 vectors,
  1 catalogued book) rather than the full corpus. Found and fixed while
  verifying: a rebuild-mode export was writing `product: null` to its own
  manifest, because the redundant-for-filtering `catalog_keys` it correctly
  skipped passing was also the field gating whether the manifest's identity
  block gets written at all.
- **`docs/BUNDLES.md`, and two committed example specs** — phase 5, closing
  out the selective bundle export design. The operator's guide: filter-at-export
  vs. rebuild, tag policy, the golden-query requirement, rollback (there is no
  rollback command — the point of `product.json` is that none is needed), and
  the measured size/time tables from phases 3 and 4. `bundles/specs/
  philosophy-starter.toml` is the design's own canonical example, committed
  as written. `bundles/specs/shakespeare-demo.toml` exercises all three book
  resolution rules at once (an explicit catalog key, a Gutenberg ebook_id, and
  two bare names) and is `materialize = "none"` — no rebuild, no image.
  `ON_DEVICE.md` and `CHEATSHEET.md` gained short sections rather than
  duplicating this page; the README's "Choose a path" table points here too.
  Caught while writing this, not assumed: one of `shakespeare-demo`'s three
  golden queries, "double, double, toil and trouble" — a line that is in
  `Macbeth` three times, literally — still lost to an unrelated *A Midsummer
  Night's Dream* chunk on the fused ranking for this 4-book pack, and was
  replaced with a query verified to rank the intended play first. The doc
  says so, rather than presenting an unverified query as a working example.
- **A launch splash** — logo, name, and tagline, fading in and holding for
  2.5s before the real UI takes over. Shared between both shells via a new
  `SplashOverlay`, which loads the 1024pt app icon from a copy bundled into
  `KnowledgePressUI`'s own resources rather than either app target's
  `Assets.xcassets`, so one image serves both.
- **An About screen**, reached the standard way per platform rather than
  the same way on both: an "ℹ️ About" row in Settings presents it as a sheet
  on iOS/iPadOS, while macOS replaces the system-supplied "About" command in
  the app menu (`CommandGroup(replacing: .appInfo)`) with a dedicated
  window. Shows the icon, version, tagline, live corpus stats, a link to the
  repo, and the licence line.
- **The iPad gets its own compact shell, not the iPhone's sheet.**
  `AdaptiveRootView` picks a new `PadRootView` for `.pad`: the same
  tabs-plus-toolbar-button layout as the iPhone, but Settings opens as a
  floating `.popover` instead of a sheet — closer to how Files or Notes
  handles a secondary panel on a screen with room to spare, and lighter
  than a permanently-open sidebar the reader is mostly not looking at.
  (An earlier version of this reused `MacRootView`'s full
  `NavigationSplitView` sidebar for the iPad; replaced before ever
  shipping once it read as heavier than the content next to it.)
- **A "🎨 Render" button turns an answer into an illustration**, one tap
  instead of chat.py's two: `AppModel.renderImage(for:)` chains the
  worker's already-implemented `rewrite` and `imagine` ops (`WorkerClient`
  has carried both since before this app existed — nothing had ever called
  them). Always network-only, since there is no on-device image model;
  failure (no worker configured, worker unreachable) shows inline rather
  than being gated on reachability upfront, same as chat.py.
- **"Ask The Knowledge Press" is a real Siri Shortcut.** `AskKnowledgePressIntent`
  runs in-process (`openAppWhenRun`) so it can reach the same live
  `AppModel` the chat UI uses — the installed corpus packs, the on-device
  embedder, whichever answer engine Settings has selected — bridged via a
  `NotificationCenter` post the model listens for. The invocation phrase
  can't embed the question itself (App Intents only allows an
  `AppEntity`/`AppEnum` parameter inside a phrase, since Siri needs a
  bounded vocabulary to match against), so saying "Ask The Knowledge Press"
  triggers it and Siri prompts for the question by voice.
- **Synthesis calls are recorded verbatim.** `SynthesisTrace` writes one JSON
  file per call into `Application Support/Diagnostics`: the session
  instructions, the user prompt with all its packed passages, and the raw
  completion, plus hardware identifier, OS build, timings, and a
  line/unique-line count that makes a repetition loop countable rather than
  a judgement call. Written after `.completed` is yielded, so a failure
  there costs a diagnostic and never an answer. This exists because
  screenshots cannot distinguish "the model was asked something different"
  from "the model answered differently", and that distinction is what
  settled `analysis/FOUNDATION_MODELS_DIVERGENCE_20260907.md`. Currently
  unconditional rather than gated on a setting.

### Changed

- **Default results 10 → 25, semantic floor 0.0 → 0.20.** The per-KG floor
  now discards a genre's hits before fusion when its best match scores
  below 0.20, trading a little breadth for less noise in a wider result set.
- **Settings dropped the "Try asking" section.** The same suggestions still
  appear in the empty chat state (`ChatView.swift`, untouched) — Settings
  does not need its own copy of them.
- **The redundant version/corpus caption is gone from the iPhone chat
  header and from the About build number.** It used to appear twice —
  under the chat title *and* in Settings — and now lives only in About.
  About also no longer shows the build number: `CURRENT_PROJECT_VERSION` is
  hardcoded to `"1"` in both `project.yml` files and nothing increments it,
  so showing it printed "(1)" on every build rather than distinguishing
  anything.
- **Corrected a stale doc comment.** `AppModel` claimed to mirror
  `serve/chat.py`'s Streamlit sidebar defaults; the two had already
  diverged (this app's own k=25/0.5/0.20 vs. chat.py's k=15/0.6/0.3) and
  were never wired together in the first place.
- **The Mac's Settings sidebar can now be collapsed.** `MacRootView` binds
  `NavigationSplitView`'s `columnVisibility` explicitly (still defaulting
  to `.automatic`, unchanged behavior) purely so the built-in sidebar
  toggle appears in the toolbar — the same affordance Xcode, Mail, and
  Notes give a persistent sidebar.
- **Synthesis is deterministic: temperature 0.3 to 0.** Both the on-device
  and Private Cloud backends sampled at 0.3, matching the worker's
  `TextSynthesizer.synthesize_rag`. An answer that restates retrieved
  passages under citation has nothing to gain from sampling, and the
  run-to-run variance made two devices impossible to compare: the same
  question could give a clean synthesis on one and a degenerate repetition
  on the other with nothing actually different between them. Note this now
  diverges from the worker, which still synthesizes at 0.3.

### Fixed

- **The genre scope reset to "all" on every launch.** `AppModel.corpus` was
  a plain stored property with no backing store, the same defect
  `WorkerURLTests` exists to document, left behind in a second property. It
  now persists to `UserDefaults` alongside the worker address. This cost
  more than an ordinary lost preference: an unscoped search spreads the
  on-device context budget across every book plus the diaries, so only a
  handful of the retrieved passages ever reach the model. A reader who had
  narrowed to one genre silently got the worst-performing setting back on
  the next launch, and the only symptom was a worse answer.

- **The Render button's worker call could time out well before the worker
  gave up.** `WorkerClient.imagine()` went through the same 60s default as
  every other call, inherited silently from `URLSession.shared` since
  nothing ever set `timeoutInterval`. The worker's own image backend
  (`kg_utils.synthesis._image.ImageSynthesizer`) allows up to 300s for the
  mflux-serve path — and real generation is already 16s with the GPU
  otherwise idle, so anything sharing the same MPS device (a corpus
  rebuild, another render) pushes it past 60s in practice, not just in
  theory: hit live, mid-corpus-rebuild, the day this shipped. `imagine`
  now defaults to 240s, under the worker's own ceiling rather than racing
  it.
- **`test_viz3d_cast.py` silently stopped testing what it claimed to.**
  `cast_quilt` moved from `quiltwright.lfd` to `quiltwright.bridge` in
  0.11.0 (`lfd` now only re-exports the name), so patching
  `quiltwright.lfd.cast_quilt` no longer intercepted the call
  `save_and_cast_quilt` actually makes — its own module global, unaffected
  by mutating a re-exported copy elsewhere. The mock silently no-op'd
  rather than erroring, so the failure-path test exercised whatever real
  Bridge process happened to be running on the machine instead of a
  simulated failure, passing or failing depending on local state that has
  nothing to do with the code under test. The failure-path test no longer
  mocks at all: it points `cast_quilt` at `http://localhost:1`, a port
  nothing can ever bind without root, so the real `urllib` failure
  `save_and_cast_quilt` is written to catch is the one under test —
  deterministic in CI and on a dev machine with real Bridge running alike,
  and immune to the next internal reorganisation. The success-path test
  still mocks, now for a confirmed reason: probing real Bridge on this
  machine (`quiltwright cast --check`) found it reachable but registering
  zero output devices, and the orchestration call *still returns success*
  in that state — there is no reliable real-hardware path to a genuine
  success signal, so simulating one is the only option, not a shortcut.
- **The Pepys corpus was missing ~500 diary entries and misdated February
  1661.** Two regexes in `diary/parser.py` were at fault. `_CONT_DATE_RE`
  required the period immediately after the ordinal, then an optional
  parenthetical — but the source writes it the other way round
  (`11th (Lord's day).`), so the pattern never matched despite naming that
  exact form in its own docstring. Unmatched date lines are appended to the
  entry in progress rather than opening a new one, so 524 days — essentially
  every Sunday of the diary, plus `(Office day)` and `(Michaelmas day)` — were
  silently glued onto the preceding entry. Separately, `_SECTION_RE` required a
  four-digit second year; of 113 month headers exactly one is abbreviated
  (`FEBRUARY 1660-61`), so all of February 1661 was stamped with January dates
  — 45 entries in a 31-day month, zero in February. Pepys goes from 2,774 to
  3,280 entries over the unchanged 1660-01-01..1669-05-31 span (and to 3,361
  once the `_FULL_DATE_RE` defect below is also fixed). No prose was
  lost (word count moves +0.26%), but per-entry dates and chunk boundaries were
  wrong, and date is the primary retrieval key for a diary KG. Evelyn and
  Boswell were checked and are unaffected.
- **`_FULL_DATE_RE` had never matched anything.** The pattern is assembled by
  implicit concatenation, but only its first fragment is an f-string (it
  interpolates `_MONTH_NAMES`); the rest are plain `r"..."`, so their `{{1,2}}`
  and `{{4}}` were never collapsed to `{1,2}` and `{4}`. The compiled regex read
  "a digit, then one or two literal `{`, then `}`" — unmatchable by any diary
  line. It survived review because `_ABBR_DATE_RE` incidentally covers three of
  the twelve months (`May`, `June`, `July`, whose abbreviations are their full
  names), so those parsed via the fallback while `April 1st.`,
  `September 1st.` and every other spelled-out month opened no entry at all.
  Pepys goes from 3,280 to 3,361 entries; first-of-month entries now appear for
  112 of 113 months rather than a handful. Evelyn and Boswell are unaffected —
  the pattern is Pepys-only, and `_DAY_FIRST_RE` / `_WEEKDAY_RE` escape
  correctly because their brace-bearing fragments are themselves f-strings.
- **Evelyn discarded the later half of every Old Style dual year.**
  `_DAY_FIRST_RE` matched the second half with `(?:-\d{2,4})?` and threw it
  away, keeping the first — but dual years are written only for 1 January to
  24 March, precisely because Old and New Style disagree there, so the later
  half is always the intended year. `3d January, 1665-66.` was stored as 1665,
  and the diary appeared to jump back a year every January. The width was wrong
  too: `17th January, 1696-7.` matched no dual year at all and leaked a literal
  `-7.` into the entry text. Both parsers now share a `_resolve_dual_year()`
  helper that expands any width against the first year. Non-monotonic
  transitions fall from 14 to 1 in Volume 1 and from 36 to 2 in Volume 2; the
  remainder are ordering quirks in the source itself.
- **Every diary's final entry absorbed the book's back matter.** Parsing ran to
  EOF with no end-of-diary sentinel, so the editor's afterword, transcriber's
  notes and appendices were accumulated into the last entry: Pepys' 1669-05-31
  ran to 13,330 words — 48x the median, 1,347 lines — and carried the editor's
  closing essay as though Pepys had written it on his final day. Parsing now
  stops at an explicit end marker (`END OF THE DIARY.`, `THE END`,
  `Transcriber's Note`), guarded behind `in_diary` so Evelyn Volume 2's
  front-matter transcriber's note cannot end the diary before it begins. The
  sentinel deliberately does **not** treat any markdown heading as the end:
  Boswell sets `### ODA` and `### MEDITATION ON A PUDDING` mid-tour, and Evelyn
  Volume 1 sets Latin inscriptions the same way, so that rule would truncate
  both books. Final entries drop to 1.5x, 1.1x and 0.4x the median.
- **`make chunk-diaries` now passes `--force`.** It previously skipped any diary
  with a non-empty `.diary/`, so stage ① (parser → `.diary_source.psv`) never
  re-ran and a parser fix could not reach the data — `build-diaries` would
  rebuild indices from a stale PSV and the run still looked successful. That is
  what hid the entry shortfall above through repeated corpus rebuilds.

## [1.18.1] - 2026-09-06

### Fixed

- **`regenerate_corpus_doc.py`'s `GENRE_ORDER` silently dropped a whole
  genre.** The list is hand-maintained rather than derived from `corpus/`,
  and `curiosities` was never added to it, so `_collect_rows()` walked past
  its directory entirely: `docs/CORPUS.md` reported "252 books across 20
  genres" when `gutenkg audit` confirmed 253 books across 21, all clean. Both
  `GENRE_ORDER` and `GENRE_LABELS` now include it, and a new
  `tests/test_regenerate_corpus_doc.py` asserts every genre directory on disk
  has an entry in `GENRE_ORDER` — confirmed to fail without the fix and pass
  with it, so a future new genre can't vanish from the catalog the same way.

- **Stale corpus counts had spread across five docs and the citation
  metadata.** `README.md`, `docs/index.md`, `docs/CHAT_UI.md`,
  `docs/PARTNERS.md`, `docs/ingestion-pipeline.md` and `CITATION.cff` all
  quoted book/genre totals from before the corpus reached its current 253
  books across 21 genres — some from as far back as 241/20, none caught by
  the v1.18.0 release, which corrected the README/`CITATION.cff` badge
  numbers but not the prose scattered through the rest of the docs. Every
  figure above was cross-checked against `gutenkg audit` (253 books, 0
  warnings, 0 errors), `gutenkg status`, and a plain count of `reference.md`
  files on disk before being corrected, rather than assumed.

## [1.18.0] - 2026-09-06

The corpus now searches and answers on the device. This release adds the
export path that shrinks a 5.7 GB bundle to ~640 MB of SQLite packs, the
Core ML query encoder that keeps the app in the same embedding space, and
three answer engines — on-device, Private Cloud Compute, and the worker.
It also fixes a set of retrieval bugs that returned fluent, ranked, wrong
passages, and closes two resume gates that let half-built stores pass as
complete.

### Added

**On-device search and synthesis**

- **`LocalRetrieval` — the corpus searches itself on the device.**
  `BGEEmbedder` runs the converted `bge-small` on the Neural Engine,
  `VectorIndex` scans memory-mapped vectors with vDSP, `PassagePack` runs
  BM25 over FTS5, and the two channels fuse with the same RRF constant the
  worker uses. With packs installed the app answers and browses with the
  network off.
- **Vectors live in a `<pack>.vectors` sidecar, not a `vec0` table.** iOS
  ships stock SQLite, so a `vec0` table cannot be read without compiling in
  sqlite-vec. The sidecar is a 32-byte header plus row-major rows, memory-
  mapped and multiplied in place, indexed by a dense `passages.vector_index`.
  The header exists so a truncated download is rejected rather than read as
  embeddings.
- **`OnDeviceSynthesis` — grounded answers from Apple Foundation Models.**
  Streams from the ~3B model in iOS 26 / macOS 26. No key, no endpoint,
  nothing leaves the device. `SynthesisPrompt.ragInstructions` is
  `kg_utils.synthesis._text._RAG_SYSTEM` word for word, pinned by a test,
  because drift there silently changes what every answer may say.
- **`ContextBudgeter` — an explicit trade against a ~4,096-token window.**
  Packs best-first, trims at word boundaries, stops when the budget is spent,
  rather than letting the framework truncate silently. Retrieval still returns
  the full `k` for hit cards; the turn's stats line reports "5 of 10 in
  context" when they differ.
- **`PrivateCloudSynthesis` — Private Cloud Compute as a second engine.**
  A peer of `OnDeviceSynthesis`, not a rewrite: both build a
  `LanguageModelSession` and share everything downstream. Offered separately
  (Settings ▸ Answers ▸ **Private Cloud**) because it needs a network
  connection and draws on the user's iCloud quota. In exchange its
  32,768-token window carries 12 passages instead of 5. Gated on
  `compiler(>=6.4)` so the Xcode 26 baseline keeps building; the engine is
  absent until the toolchain catches up.

**Export pipeline**

- **`gutenkg export-swift` — the corpus, small enough for a phone.** Turns
  `bundles/gutenberg-all/` into three SQLite packs plus a manifest and a
  parity file: ~5.7 GB in, ~640 MB out. The reduction is knowing what the
  query path reads — 324K topic/entity/keyword nodes, all 5.1M edges, and the
  embed-text duplicate of every passage stay behind. Vectors re-encode fp32 →
  int8, L2-normalised first so ×127 scaling lands in range instead of
  clipping. Every read is driven by `PRAGMA table_info`, so a column missing
  from one store becomes `NULL` rather than a crash 300,000 rows in.
- **`gutenkg export-embedder` — the query encoder, converted once.** Traces
  `bge-small-en-v1.5` with CLS pooling and L2 normalisation folded into the
  graph, converts to fp16 Core ML, writes the tokenizer vocabulary beside it,
  and checks the result against PyTorch — refusing to ship a model that
  disagrees. `manifest.json` and `embedder.json` name the model at both ends
  and `CorpusPacks` refuses to open when they differ, because that failure has
  no symptom other than bad answers.
- **`gutenberg_kg.serve.fusion`.** Importing `handler` runs its startup, so
  nothing in that module can be unit-tested without loading a model. The
  rank-merge arithmetic is pure, so it lives here and the handler calls in.

**App**

- **An iPhone target sharing every view with the Mac app.** The SwiftUI layer
  moved into a `KnowledgePressUI` library both shells import. `MacRootView`
  keeps the settings sidebar; `PhoneRootView` puts the same controls behind a
  sheet. `BrowseView` became a `NavigationStack` drill — one code path instead
  of two.
- **`RetrievalEngine` and `QueryOrchestrator`.** Retrieval, budgeting and
  synthesis are one streamed pipeline (`QueryEvent`), with the worker behind a
  protocol.
- **Diaries browse by dated entry.** The catalog carries no `file_path` for a
  diary and `diaries.pack` has no `section` rows, so Browse listed the four
  diaries and showed nothing under them. `CorpusStore.diaryIdentity(title:)`
  maps a catalog title to its `kg_name` and each distinct `timestamp` becomes
  one entry — 874, 1,426, 88 and 2,754 across the four. Pepys's 2,754 render
  grouped by year rather than as one flat scroll.

**Tests and corpus**

- **`TokenizerParityTests` — the Swift tokenizer pinned to Python's output.**
  Runs against the real 30,522-token `bge-small-en-v1.5` vocabulary and
  asserts it reproduces `BertTokenizer` exactly across 36 inputs: the twelve
  golden queries plus contractions, accents, punctuation runs, em dashes,
  digits, an over-long word, control characters, CJK, and a string long enough
  to truncate. Runs without a corpus, device or network, so a divergence here
  localises to the tokenizer rather than the Core ML conversion.
  `scripts/make_tokenizer_fixture.py` regenerates the fixture.
- **A Christmas Carol (PG #46)** added to `english-literature` — the edition
  that exercises the `STAVE` heading rule.
- **`make spacy-model`** downloads `en_core_web_sm` when it cannot be loaded.
  It is not installable as an ordinary Poetry dependency, and
  `chunk-diaries` now depends on it. This also un-skips the suite's one
  guarded test (877 passed/1 skipped → 886 passed).

**Snapshots**

- **`snapshot save` gained `--subject` and `--key`.** `capture()` already took
  named `key`/`subject` parameters, but the CLI had no way to reach either, so
  every snapshot's subject could only ever be the `corpus:gutenberg` default.
  `--subject` names what was measured, separate from `version`, which names
  the measuring tool; `--key` snapshots the package against a release tag
  instead of a timestamp. Both stay optional and keep today's behaviour when
  omitted. Four new tests go through the CLI and read what actually landed on
  disk — the default subject reaches the snapshot file and the manifest
  entry, explicit `--subject`/`--key` reach their own fields rather than
  `metrics`, an omitted key is a timestamp rather than a git tree hash, and a
  timestamp key round-trips through `snapshot show` despite its colons.

### Changed

- Assistant turns render progressively instead of behind a blocking spinner.
  The Foundation Models stream yields snapshots of the whole answer rather
  than deltas, so `SynthesisEvent.partial` carries cumulative text and the
  view replaces rather than appends.
- A query in flight can be stopped. Passages already retrieved stay on screen.
- **Embeddings stream to JSONL during ingest.** `build_dockg()` passed the
  cache as `embeddings.json`, and the suffix selects the code path: the
  `.json` branch builds its own `CorpusEmbedder` from the shared embedder's
  name, so a second copy of the model loaded once per book — the double-load
  that causes SIGBUS on MPS. The `.jsonl` branch calls the shared embedder
  directly. On a 9,544-node book, peak RSS drops from +978 MB to +205 MB with
  identical vector counts.
- **Per-book `SIMILAR_TO` discovery** is now explicit in
  `docs/ingestion-pipeline.md`.

### Fixed

**Retrieval**

- **Exact phrases were lost in the export path.** `GraphStore.search_lexical`
  searches the phrase first and only then falls back to an OR of the terms.
  `export_swift` kept the OR and dropped the phrase, and the Swift port
  mirrored it — so "pillar of salt" ran as `"pillar" OR "of" OR "salt"`, and
  "of" matches nearly all 364K passages, diluting BM25 until the verse was
  unreachable. Both sides now do phrase, then OR: the Genesis chunk returns to
  rank 1 from 604th.
- **`LocalRetrieval` re-sorted every result by cosine.** Within one corpus the
  order is already RRF's, and cosine is not what RRF ranked by — a literal
  match floated up by fusion carries a *lower* cosine than the semantic hits
  under it, so re-sorting buried exactly what fusion surfaced.
- **The `all` scope threw away the matches the lexical channel had rescued.**
  A BM25 match owes its rank to the lexical channel *because* the dense
  channel buried it, so its cosine is low by construction: the Lot's-wife
  verse fused to the top of the books at 0.59 where every diary chunk scores
  ~0.70. Sorting the merged list by score dropped it out of the top k
  entirely, and the better the lexical channel worked the more reliably the
  merge undid it. Both corpora now fold together by fused *rank* at the same
  RRF constant, in `LocalRetrieval` and in `handler.query`. `runpod/handler.py`
  is deliberately untouched: it has no lexical channel, so sorting its union
  is coherent.
- **The golden gate could not catch any of the above.** It compared the set of
  returned passages and their scores, so the right passages in the wrong order
  passed — at exactly its own 0.90 tolerance floor. It now also bounds how far
  a shared hit may drift from its reference position (`max_rank_drift`,
  default 2). Deliberately not an exact-order check: the dense channels differ
  in their last bits, so near-ties come back either way round.

**Export**

- **`export-swift` silently dropped 4,601 of 27,462 diary passages.** Diary
  node ids name the entry file but not the book, and every diary numbers from
  `entry_0000` — so merging four diaries into one `passages` table keyed by
  raw id discarded every later diary's colliding rows via `INSERT OR IGNORE`.
  Pepys alone lost 2,927. The pack id is now `<kg_name>:<node_id>`, the insert
  is a plain `INSERT` that fails loudly on any residual collision, and a
  vector can only land on a row from its own KG.
- **`export-swift --verify` compared hybrid search against dense ground
  truth**, reporting recall@10 of 0.567 against its 0.9 threshold when actual
  dense-only int8 recall was 0.958. Every lexical rescue counted as a recall
  miss — including the golden queries chosen because only BM25 finds them.
  Verify now runs `search_pack(..., lexical=False)`, matching its docstring.
- **`export-swift`'s per-KG vector log printed the running total**, so the
  last diary appeared to write 22,861 vectors for 2,784 passages.

**Ingest**

- **Half-built DocKG stores were skipped as complete.** `build_dockg()` writes
  `graph.sqlite` before the vector store, so a run that dies in between leaves
  a valid graph with no vectors. The resume gate checked only
  `is_sqlite_valid(graph.sqlite)`, which passes on that shape — the next run
  printed "already built, skipping" and registered the book with no semantic
  search, surfacing at query time as missing results rather than at ingest
  time as an error. `dockg_defect()` replaces the graph-only probe and checks
  that a vector store exists and holds rows, reading `vec_nodes_rowids` rather
  than the `vec0` virtual table. Verified against all 249 corpus stores with
  no false positives.
- **The same gate was weaker still for diaries.** `build_diary_index()`
  treated a diary as built if `graph.sqlite` merely existed — not readable,
  not complete — so an interrupted run reported "already built" with
  `nodes=0 edges=0`. `.diarykg` has the same on-disk shape as `.dockg`, so
  `dockg_defect()` applies unchanged; a defective store now wipes and
  rebuilds.
- **A failed diary stage reported SUCCESS.** `ingest_diaries()` returns a
  `None` summary when the stage fails outright, and both `print_summary()` and
  `save_summary()` derived status solely from the per-genre failed count — so
  a failed diary stage contributed zero and the run printed "SUCCESS — all
  books ingested" with the genre missing from the report. On 2026-09-05 that
  listed 20 genres instead of 21 and left four `.diarykg` stores at their
  2026-09-01 build. The exit code was correct throughout; nothing a reader saw
  said so. Both functions now take `diary_rc` and refuse to print SUCCESS when
  it is non-zero.
- **Connection and cache leaks on the ingest failure path.** `kg.close()` and
  the `embeddings.json` unlink now run in a `finally`; both were unreachable
  on the exception path.
- **`ImportError`, `AttributeError`, `TypeError` and `NameError` now
  propagate** instead of being caught per book. These mean a bad import or
  signature drift against `doc_kg`, which fails identically for every book, so
  the old handler turned one bug into 249 identical "build failed" lines with
  no traceback. Genuine per-book failures are still caught, and now print a
  traceback unless quiet.

**Conversion and build**

- **`_is_prose_line` rejected lines of exactly 60 characters.** The detector is
  documented as a 60-character bar (`len >= 60`) but checked `len <= 60`, so a
  filled wrap line never counted. A Christmas Carol wraps at 60; Stave I had
  four such lines and none longer, so the cluster split that peels the body's
  `STAVE I` off the contents list never fired and the whole first stave was
  attributed to the preface. Changed to `len < 60`. All 243 cached books
  unchanged; Carol now emits `## STAVE I` through `## STAVE V`.
- **The Swift package would not compile on a Mac.**
  `CorpusStore.matchExpression` chained `query.map` into
  `split(separator:)` and `map(String.init)`; Swift 6.4 will not finish that
  overload set and reports "failed to produce diagnostic for expression". An
  explicit `String` intermediate types each step unambiguously.
- **The Swift tokenizer mis-segmented CJK.** `WordPieceTokenizer` omitted
  BERT's `_tokenize_chinese_chars` pass, so a run of ideographs was one "word"
  and WordPiece prefixed all but the first with `##` — `中` + `##文` where
  Python produces `中` + `文`. Not a crash: a plausible tokenization that sends
  the query elsewhere in the embedding space. The source comment claiming CJK
  "degrades to unknown tokens" was also wrong.
- **Two test messages that would not have compiled.** swift-testing's
  `Comment` is `ExpressibleByStringInterpolation`, not built from a
  concatenation, so the `#expect` failure messages in `TokenizerParityTests`
  and `GoldenParityTests` were type errors.

**Pins**

- **`docker/Dockerfile` and `runpod/requirements.txt` had drifted from
  `pyproject.toml`/`poetry.lock`.** `kgmodule-utils`, `doc-kg` and `diary-kg`
  had moved to `0.19.0`/`0.24.1`/`0.98.0` in the lock, but the Dockerfile ARGs
  and the RunPod requirements still named `0.18.1`/`0.23.0`/`0.97.0` — nine
  mismatches in total, each drifting in one of three ways `check_pins.py`
  distinguishes: an ARG behind pyproject's floor (so `pip install .` silently
  upgrades it past what any build actually ran), the lock ahead of the ARG
  (an index built by one version and read by an older one, which fails
  silently as empty results rather than an error), and the RunPod floor below
  pyproject's (letting the serverless worker install a version the package
  itself rejects). Since `build` depends on `check-pins`, this blocked every
  Docker and Apple container build outright. `kg-rag` was unaffected — it had
  not moved. All four now sit at PyPI latest.
- **`check_pins.py --bump` half-applied when PyPI was partly unreachable.**
  `bump()` aborted only when *every* lookup had failed, so a single
  unreachable package was dropped from the set while the rest moved,
  `poetry lock` ran, and the command reported success on a bump that had left
  one pin behind — the drift the whole-set bump exists to prevent, and which
  its docstring already claimed could not happen. It now refuses outright and
  writes nothing.
- **`_version_key` compared tuples of unequal length**, so `(0, 19)` sorted
  below `(0, 19, 0)` and a `>=0.19` floor read as below a 0.19.0 ARG.
  Components are zero-padded to a common width; padding never truncates, so
  `0.19.0.1` still sorts above `0.19.0`. Latent until now — no pin was
  two-component.
- **`bump_files` rewrote docker-compose.yml's version build args**,
  contradicting the check beside it: any `*_VERSION` there is drift whether
  it agrees or not, because the pins belong only in the Dockerfile.
  Maintaining the copy kept alive what that check rejects. The compose
  rewrite is gone; the compose check is unchanged.

## [1.15.0] - 2026-09-01

### Added

- **`gutenberg_kg.temporal` — a book's publication year, as the shared
  `kg_utils.temporal` contract.** A library is the fleet's clearest
  *year-precision* case. The Internet Archive gives a book a date and
  `gutenberg_kg.ia` already truncates it to the year, because that is honestly
  all the source supports: an 1876 printing is not an event on the 1st of
  January.

  The contract preserves that distinction. `"1876"` stays a year and overlaps
  any query touching 1876 — including a February window, which a silent
  `1876-01-01` would miss entirely. That is the bug this avoids, and a test
  pins it.

  `publication_year()` reads the year from a book's `reference.md` metadata
  sheet; `stamp_publication_year()` writes it onto **every** node of the book's
  graph, not only the document row, because a federated query hits chunks and a
  chunk that cannot say when its book was published drops out of any
  time-scoped query. Existing metadata is merged, never replaced.

  Wired into `build_dockg()`, so books are dated as they are ingested. A book
  with no usable date — common for Gutenberg texts, which carry no IA sheet —
  is left undated rather than guessed at.

- **`gutenkg pov` — the knowledge tree as an analytic POV-Ray scene.** A limb
  becomes a `sphere_sweep` carrying the pipe model's per-node radii, a leaf
  becomes one instance of a single declared ellipsoid, and a spore becomes a
  sphere. Nothing is tessellated, so the file is one to two orders of magnitude
  smaller than the equivalent `mesh2` dump and the silhouettes stay exact at
  any zoom — which is most of the reason to leave VTK in the first place.
  `--render` ray-traces the result straight into a Looking Glass quilt through
  `quiltwright.povray.render_pov_quilt`.

  The two backends are not two trees. `gutenkg quilt` and `gutenkg pov` both
  call `grow_tree_geometry`, so they share one skeleton, one clinging rule and
  one halo; `test_both_backends_grow_the_same_skeleton` pins that they cannot
  drift.

- **A `pov` extra, deliberately apart from `viz3d`.** Composing a scene needs
  the NumPy-only geometry plus `quiltwright.povgen` — no PyVista, no Qt, no GL
  context — so a headless ray-tracing box can install `gutenberg-kg[pov]` and
  nothing else. The claim is tested rather than asserted: a subprocess makes
  `pyvista` and `vtkmodules` unimportable and then writes a scene.

  The geometry is verified by dual render, not by inspection. The same tree
  goes through both backends at a matched camera and the silhouettes are
  compared against a black background: **IoU 0.877**, coverage 1.90% against
  1.76%, bounding boxes within 1–2 px on every edge. IoU is deflated by the
  subject — a canopy is thousands of small disconnected blades, where a pixel
  of misregistration costs far more than on a solid object — so the bounding
  box is what pins the lens. Needs a `povray` binary and a working off-screen
  GL stack; skips without either.

  (Note for anyone reading `sys.modules` to check this: `quiltwright/__init__`
  eagerly imports `lfd`, which imports pyvista *when it happens to be
  installed*, so `povgen` pulls it in through no fault of this package. What
  matters is that the path still works when the rendering stack is absent.)

- **`docs/POVRAY.md`** — the pipeline, the handedness rule, the lighting
  mismatch below, the dials, and the known limits.

- **The ray-traced tree stands on ground, in daylight.** `gutenkg pov` gains
  `--ground`, `--brightness` and `--sky`, and the first two are on by default
  because the defaults they replace produced an unusable picture.

  A finite slab, sized as a multiple of the crown's own width so one value
  suits a sonnet and a nine-year diary, with its top face at `z = 0` where the
  trunk's root node is — the tree stands *on* it rather than hovering over a
  plane parked below. Only the key light casts, so the tree drops one readable
  shadow instead of the three-way overlap a fully casting rig gives. This is a
  deliberate divergence from `build_tree_scene`, which omits its ground because
  it draws an effectively infinite plane and would blow the disparity budget at
  the horizon; a finite slab carries no such cost, and a ray-traced tree
  without a contact shadow reads as floating in a way the rasterised one does
  not, since VTK's headlight casts nothing at all.

  `--brightness` defaults to **2.6**, not 1. A canopy of thousands of small
  blades self-shadows heavily and the wood is dark brown against a dark sky, so
  a unit key renders a tree that is geometrically perfect and visually black —
  which is exactly what the first Pepys render, 9,993 leaves, came out as. The
  ground finish is correspondingly dim: at `diffuse 0.7` against that key the
  slab clipped to a flat lime that pulled the eye straight off the subject.

  The key light is also steeper now — 2.2 up against 1.1 across, where it was
  1.6 against 1.5. A shallow key throws the canopy's shadow so far to one side
  that it reads as a separate object rather than as the tree touching ground.

- **21 tests for the synthesis-model blocklist** (`tests/test_chat_worker_ops.py`).
  `_MODEL_BLOCKLIST` / `_is_synth_model` originated here and were ported to
  `corpus_pepys`, which ended up covering them first; this closes the gap so both
  copies are pinned. The blocklist is the kind of thing that fails quietly when
  it breaks — a reasoning model that slips through emits its chain-of-thought as
  prose into the answer pane, which reads as a bad answer rather than a bad model
  choice, and an embedding model fails the request outright.

  Covers allowed and blocked ids, case-insensitivity, substring matching
  anywhere in a namespaced id, that every pattern is lower-case (`_is_synth_model`
  lowercases the id but not the patterns, so an upper-case entry would silently
  never match), the blocklist contents spelled out so a silent edit shows up as a
  test change, and `_fetch_models` actually applying the filter — including the
  case where the *backend's own default* is blocklisted, which is the one that
  selects itself with no user interaction.

  Verified by mutation rather than by passing: removing `embed` from the
  blocklist fails 7 tests, and dropping the filter line from `_fetch_models`
  fails 3. Suite: 178 → 199.

- **`make sdxl-fetch`** — pre-downloads the ~7 GB of SDXL weights without
  starting the server, so the first `make up` on a fresh machine is not a silent
  long wait. Once cached, `SDXL_OFFLINE=1` makes the server refuse network access.
- **`tests/test_sdxl_server.py` (43 tests)** — the first coverage
  `serve/sdxl_server.py` has had, made possible by the deferred imports below.
  Covers size parsing, step resolution, the offline flag, and the
  `cuda → mps → cpu` fallback, with no stubbing at all. The CI test job installs
  the `image` extra alongside `dev` for the fastapi/pydantic the module needs at
  import; torch and diffusers stay out.

- **`gutenkg quilt --topics`** draws topic nodes as their own blue pollen
  cloud, and **`--leaf-size`** overrides the leaf radius before density
  scaling. The second exists because leaves shrink by the cube root of chunk
  count, so Pepys renders its 18,757 chunks at 0.32x and reads sparse even
  though every chunk has a leaf; `--leaf-size 0.9` thickens that canopy.

- **`scripts/check_pins.py`** — verifies the four cross-pinned KG packages agree
  across every file that names them: `pyproject.toml` floors, `poetry.lock`,
  `docker/Dockerfile` ARGs, and `runpod/requirements.txt`. A prerequisite of
  `make build` in both runtime branches, and a step in the CI lint job.

  The floor comparison is the point. `docker/Dockerfile` pre-installs the pinned
  stack and then runs `pip install .`, which re-resolves against pyproject — so
  an ARG below its floor is silently upgraded rather than failing the build. The
  pin becomes a number no image runs, and nothing anywhere goes red. That is how
  `KGMODULE_UTILS_VERSION` sat at 0.10.0 against a `>=0.11.0` floor unnoticed.

  On its first run it found a second instance of that same drift, which the
  manual audit had missed: `runpod/requirements.txt` also floored
  `kgmodule-utils` at `>=0.10.0`, so the serverless worker could install a
  version the package itself rejects. Fixed alongside.

  Stdlib-only (`tomllib` + `re`, with a local `_version_key` rather than
  `packaging.version`) so a build gate never depends on what the install
  resolved — which also matters for the ordering it tests, since `"0.9.0" >
  "0.11.0"` under a string compare. `corpus_pepys` carries a sibling that
  deliberately omits the floor check: that project is `package-mode = false`
  with no `pip install .` step, so its Dockerfile pins are the last word.

- **`scripts/check_docs_build.py`**, wired into pre-commit. Runs `mkdocs
  build --strict` and fails only on a warning outside two accepted
  categories: cross-links from `docs/*.md` to files outside `docs_dir`
  (valid on GitHub, no target inside the built site), and one griffe
  warning on `GutenbergForestVisualizer` (`viz3d.py`), a
  `param.Parameterized` class whose docstring does not match its
  dynamically-generated `__init__` signature. `docs.yml`'s CI job runs
  plain `mkdocs build` (not `--strict`) for the same two reasons, so a
  broken internal link or a nav entry pointing at a missing file exited 0
  and shipped; `docs.yml` has no `pull_request` trigger, so nothing
  caught it locally. Exits 0 when mkdocs is not installed, since it lives
  in the optional `docs` Poetry group, not `dev`.

### Changed

- **The viewer's cast reads a `CastResult` instead of assembling its own
  status line.** `kgmodule-utils 0.16.0` moved the rest of the cast down a
  layer: `cast_scene_to_looking_glass` now returns `path`, `error`, `elapsed`
  and a ready `message`, so `ForestMainWindow.cast_to_looking_glass` no longer
  carries the three-way branch, the `perf_counter` timing, or the wording
  "(is Bridge running?)" — all of which `pycode_kg`'s viewer had verbatim, and
  which is how the two copies drifted apart when this code lived in both.

  The scene-builder wrapper is gone too. `build_scene` is annotated
  `Callable[[Any], object]` upstream, so `create_forest_visualization` can be
  passed inline as a lambda; the named `-> None` wrapper existed only because
  `ty` rejects a lambda whose body returns a value against a `-> None`
  parameter.

  `QUILT_SPEC` and `CAST_SCALE` are now aliases of the SDK's
  `DEFAULT_QUILT_PRESET` / `DEFAULT_CAST_SCALE`. Neither was ever a claim about
  a corpus — the scale is a fact about Bridge's PNG decode time and the preset
  is which panel is plugged in — so the values live in one place while the
  names stay, because the POV-Ray cast path and the tests read them.

  Floors move to `kgmodule-utils>=0.16.0` in the `viz3d` extra, the Dockerfile
  ARG, and `runpod/requirements.txt`; `scripts/check_pins.py` caught the latter
  two, which is exactly what it is for.

- **A missing optional extra now skips a test module instead of aborting the
  run.** `tests/test_sdxl_server.py` and `tests/test_povscene.py` reach
  `fastapi` and `quiltwright` through the modules under test, both at import
  scope, so a checkout without the `image` / `pov` extras failed during
  *collection* — and a collection error takes down the entire session, not just
  the affected file. The whole suite would report `ModuleNotFoundError:
  fastapi` and stop, which reads as a broken checkout rather than a narrow
  install. Both now `pytest.importorskip` their dependency, the idiom
  `test_cli.py` already used for `kg_rag`. CI installs both extras, so the
  tests still run there.
- **A real `integration` marker, registered.** `test_sdxl_server.py` exercises
  a serving surface rather than a unit, and is marked accordingly, so
  `pytest -m "not integration"` selects the 587 unit tests. Registering it in
  `[tool.pytest.ini_options]` also makes a mistyped marker an error rather than
  a silently-empty run. This replaces a `pytest -m "not slow"` line the
  pyproject header had carried for a long time: no `slow` marker was ever
  defined or applied anywhere in the repo, so that command always ran the
  full suite while appearing to narrow it.
- **One `kgmodule-utils` floor, not two.** `[project].dependencies` still named
  `>=0.13.2` while the `viz3d` and `pov` extras named `>=0.14.0`. Nothing
  mis-resolved — poetry takes the intersection, and the lock has a single
  0.14.0 entry — but `scripts/check_pins.py` deliberately compares the
  *highest* declared floor, on the reasoning that pip resolves against the most
  restrictive. That makes a stale low declaration invisible to the gate: the
  pin table printed `>=0.14.0` and reported "Pins agree" with 0.13.2 sitting
  in the file. Unified at 0.14.0, which is also the current PyPI release.
- **The Dockerfile's cross-pin table is no longer fiction.** It exists so the
  four `==` ARGs can be bumped as a set without reading each package's
  metadata, and three of its four rows were stale — `kg-rag 0.11.0`,
  `doc-kg 0.21.1`, `kgmodule-utils 0.11.0`, against ARGs of 0.12.0, 0.21.2 and
  0.14.0. Refreshed from the published metadata, with a note that the
  transitive floors listed there are *expected* to sit below what the image
  pins, so nobody reads the gap as slack to be taken up. `runpod/requirements.txt`
  carried the same drift in prose (`kg-rag 0.11.0`, a `>=0.10.0`/`>=0.11.0`
  war story written as if current).
- **CI's test job installs `--extras pov`.** `tests/test_povscene.py` imports
  `gutenberg_kg.povscene`, which imports `quiltwright.povgen` at module scope,
  so without the extra collection failed and took the whole job down — 787
  lines of new pov tests never ran. The lock failure above had been masking
  this: the job died at `poetry install` before it reached collection. The
  extra is cheap and headless (NumPy-only geometry plus quiltwright), and the
  tests wanting PyVista `importorskip` it individually. 443 passed, 13 skipped.

- **CI's type-check job installs `--extras pov` too, and a real type error it
  was hiding is fixed.** An unresolved import is not a type error, so with
  quiltwright absent `ty` reported "All checks passed" while
  `povscene.swept_scene(instance_index=...)` was handed an `np.ndarray`
  against a `Sequence[int]` parameter. Installing the extra makes the
  signature visible; the call now passes `.tolist()`. Found by the pre-commit
  hook, not by CI — the local run had the extra installed and CI did not.

- **`viz3d` floors `quiltwright` at 0.5.0, matching `pov`.** It only needs
  0.4.0, but two different floors on one package make Poetry lock it twice
  under overlapping markers — 0.4.0 for `extra == "viz3d"` and 0.5.0 for
  `extra == "viz3d" or extra == "pov"`. `poetry install --extras viz3d` then
  installed both, one over the other. One floor, one locked version.

- **`povscene` composes through `quiltwright.povgen.swept_scene`.** 491 lines
  to 325. The scene assembly written here — prototype `#declare`, one union
  and one texture per foliage colour, the light rig, the ground slab, and the
  order those go in — was never about books, so all of it is upstream now and
  this module keeps only what is: the season's palette, which node kinds
  become spores, the finishes, and the pipe-model radii the sweeps carry.

  Three local pieces went with it, each replaced by the thing it had been a
  copy of. `tree_lights` becomes `lights_from_bounds(up=, rim=)` — the fix
  that made this copy necessary landed upstream, and the third light it
  existed for is now `rim=`. `LEAF_PROTOTYPE` and `_leaf_texture_names` become
  `swept_scene`'s own prototype and colour grouping. The hand-built floor
  becomes `ground_slab`, whose `base=` says where the root is — a swept tube's
  bounds are padded by its radius, so taking the level from the bounds sank
  the floor and stood the tree in a dish.

  `tree_pov_camera` is now two upstream calls: `kg_utils.viz3d.frame_tree` for
  the framing rule — one copy, shared with `gutenkg quilt` — and
  `pov_camera_from_frame` for the handedness conversion.

  The refit caught a real regression on the way. `frame_tree`'s standoff rule
  is a fixed multiple of the subject's height, which is right for PyVista
  because `reset_camera()` re-fits afterwards; POV-Ray has no such pass, so
  the first Pepys render came out cropped top and bottom while all 47 tests
  passed, because a badly-fitted frame is a structurally valid one.
  `frame_tree` gained `fov=`, `tree_pov_camera` passes it, and
  `TestTheLensSetsTheStandoff` now asserts the crown subtends the lens —
  fitting inside it *and* filling most of it, since "contains the subject" is
  also satisfied by standing a mile back. `frame_tree`'s `margin` then leaves
  headroom, because an exact fit puts the crown against the frame edge — and
  on a panel it really is cropped, since the outermost views shear the tree
  sideways out of a frame with no room.

  The second thing only a render showed: **`lights_from_bounds` and
  `frame_tree` disagree about which side the camera is on.** The rig derives
  its key's side from `up` alone, which is `+y` for a `+z`-up scene, and the
  camera stands off along `-y`. Reconciling those two was half of what
  `tree_lights` had been for, and dropping it lit the back of the tree while
  the lens looked at its shadow. The fix is upstream — `key_side=` — and
  `povscene.CAMERA_SIDE` names the constant here, since the side is not a free
  choice but a consequence of `frame_tree`'s rule.
  `test_the_key_light_is_on_the_same_side_as_the_camera` reads the key off the
  emitted file and the camera off `tree_pov_camera`, so the two cannot drift
  apart silently again.

- **`leaf_facing` and `oriented_cluster` now come from the engine.** Both were
  duplicated verbatim in `scene.py` and `pycode_kg/scene3d.py` — pure geometry
  with no book knowledge — and `kgmodule-utils` 0.14.0 owns them. Promoting
  them also *fixed* the copy this repo carried: it raised `ValueError` on an
  empty cluster, because `fibonacci_sphere(0)` returns `[]` and subtracting a
  `(3,)` centre from a `(0,)` array fails to broadcast. `pycode_kg`'s copy
  guarded it and the promoted version keeps that guard, so a section whose
  chunks are all filtered out no longer takes the layout down.

- **The scene layer is split by what it needs, not by what it does.** The
  PyVista-free half moved out of `scene.py` into two modules: `bookgraph.py`
  (corpus discovery, per-book graph loading — plain `sqlite3`) and
  `treegeom.py` (`ForestLayout`, the seasons, `grow_tree_geometry`). `scene.py`
  keeps the PyVista composition and re-exports every public name from both, so
  `from gutenberg_kg.scene import ForestLayout` is unchanged. Without this the
  POV path would drag in VTK to reach a layout that never touches it.

- **`kgmodule-utils[viz3d-render]>=0.14.0`** in the `viz3d` extra, for the
  promoted helpers.

- **`diary-kg>=0.97.0`.** Moved as a set across all four pin sites — pyproject
  floor, `poetry.lock`, `docker/Dockerfile`'s `DIARY_KG_VERSION` ARG, and
  `runpod/requirements.txt` — so `scripts/check_pins.py` stays green and the
  Dockerfile's pinned layer keeps matching what `pip install .` re-resolves to.
  0.97.0 needs `doc-kg>=0.21.2` and `kgmodule-utils>=0.13.2`, both already our
  floors, so nothing else in the resolution moved. It also drops its own `all`
  and `dev` extras in favour of a Poetry group, the same migration this repo
  made — one fewer package advertising a `[dev]` that consumers were never
  meant to install.
- **The depth budget comes from `quiltwright.depth_report` instead of a local
  copy.** `render_quilt` narrows the FOV and dollies back before it sweeps, so
  the ~40-line helper here measured the camera as *framed* rather than as
  *rendered* — the wrong FOV and the wrong focal distance. On Frankenstein at
  `--spec portrait` the focal plane now reads 191.0 units rather than 87.5,
  and nearest-foliage disparity 1.36 px rather than 1.43. pycode_kg had grown
  the same helper independently; it now lives upstream, where it is written
  once and correct once.
- **`quiltwright>=0.4.0`, declared plainly.** The
  `; python_version < '3.13'` marker is gone. It existed only because
  quiltwright pinned `requires-python <3.13` while this project supports
  `<3.14`, which made an unmarked declaration reject the whole resolution.
  0.4.0 widened the ceiling and runs CI on both interpreters, so `gutenkg
  quilt` now works on 3.13 instead of the dependency being skipped there.

- **`make build` authenticates the embedder download to HuggingFace.** The image
  pre-downloads `BAAI/bge-small-en-v1.5` at build time so the container never
  reaches the Hub at runtime, but that download went out anonymously — rate
  limited, and noisy about it: *"You are sending unauthenticated requests to the
  HF Hub."* The token now rides in as a BuildKit secret, which both `docker
  build` and `container build` accept, so it is mounted for exactly one `RUN`
  and never lands in the image or its history the way `--build-arg` would.

  No configuration needed if you have logged in: the Makefile uses `$HF_TOKEN`
  when it is set, otherwise the token `hf auth login` cached in
  `~/.cache/huggingface/token`, otherwise nothing at all — bge-small is public,
  so an anonymous build still works, it is just rate limited. Verified on the
  Apple `container` builder in all three states, and the built image confirms
  the token did not survive: `HF_TOKEN` is unset and `/run/secrets` does not
  exist, while the model cache is present as it should be.

- **`serve/sdxl_server.py` defers torch and uvicorn.** They were imported at
  module scope, so the module could not be imported outside `.venv-sdxl` — which
  is why it had no tests, and why the wheel smoke-test has to skip its entry
  point. torch now loads behind `_torch()` and uvicorn inside `main()`, the same
  deferral `image_gen.py` already uses for mflux. Only an actual render needs
  them. Size parsing and step resolution moved into `_parse_size` / `_steps_for`
  so they are testable and shared between `_load_pipeline` and `_render`;
  `_parse_size` also rejects non-positive dimensions, which the inline version
  accepted.
- **CUDA memory is released after a render**, matching what MPS already did.

- **3-D layout primitives now come from `kg_utils.viz3d`, not
  `pycode_kg.layout3d`.** `Layout3D`, `LayoutNode`, `LayoutEdge`,
  `fibonacci_sphere`, and `fibonacci_annulus` moved into kgmodule-utils 0.11.0,
  which ends an odd dependency: GutenbergKG's 3-D layer was pulling in the
  *code* KG package for what is pure geometry. `ForestLayout` still subclasses
  `Layout3D`, and `LayoutNode` carries an identical field set, so this is an
  import swap rather than a rewrite.

  `viz3d` now declares `kgmodule-utils[viz3d]>=0.11.0` in place of
  `pycode-kg`, and the core floor moves to `>=0.11.0`. `pycode-kg` stays in the
  `kgdeps` extra for its own CLI.

- **Entities and topics are now separate spore clouds.** `show_entities` drew
  `entity`, `topic`, and `keyword` as one gold halo, which conflated what a
  book *names* with what it is *about* and left the blue `KIND_COLOR["topic"]`
  unused since it was defined. They toggle independently; the viewer drives
  both from its single checkbox, so it behaves exactly as before.

- **Spore halos are capped at 200 glyphs.** One glyph per node cannot work at
  corpus scale — Pepys carries 7,065 entities and 7,287 topics against 18,757
  leaves, and the halo buried the tree it exists to annotate. Measured against
  a spore-free Hamlet render, an uncapped halo left 38% of the foliage legible,
  350 left 64%, and 200 leaves ~68%. A halo reads as a cloud rather than a
  count, so a deterministic sample carries the same meaning at a fraction of
  the ink. Spores are also sized against the leaves rather than their own
  count, so the halo always reads finer than the foliage.

  Opacity is not a free dial: below about 0.2 the spores stop being visible
  while still veiling the crown, which is strictly worse than not drawing them.
  Depth peeling was tried and changes nothing — the cost is coverage, not draw
  order.

- **PyCodeKG code-health reports are no longer tracked.** The repo carried them
  under two competing conventions — a version-named `docs/analysis_v1.2.0.md`
  frozen since v1.2.0 and eleven releases stale, and dated
  `analysis/gutenberg_kg_analysis_<date>.md` files. Both describe code that git
  already records, and they regenerate in about six seconds
  (`pycodekg analyze .`), so tracking dated snapshots was pure churn: one past
  release bumped a report as its only doc change. The version-named file is
  deleted, the dated ones are untracked but left on disk, and
  `analysis/gutenberg_kg_analysis_*.md` is now gitignored.

  The experiment results beside them stay tracked deliberately — the
  `similar_to_*` sweeps behind the cap-8 / `discover_similar=False` decision,
  `embedder_benchmark_*`, and `front_matter_assessment.json`. Those cost real
  compute, cannot be regenerated cheaply, and are the evidence for conclusions
  this changelog asserts elsewhere.

- **Docs audit against the shipped v1.14.0 code.** `docs/CHEATSHEET.md` gained
  the two sections the README had been pointing at without them existing —
  **Querying the Corpus** (`gutenkg query`) and **Visualisation and Light-Field
  Rendering** (`gutenkg viz3d`, `quilt`, `viz-timeline`, every option with its
  default) — and its File Layout tree now matches the tree on disk (`scene.py`,
  `layout_organic.py`, `vector_store.py`, `audit.py`, `model_setup.py`,
  `diary/`, `serve/`, six new `cmd_*.py`; `docker/chat.py` and
  `docker/handler.py` moved to `serve/` some releases ago). The vector store is
  described as `vectors.sqlite` (sqlite-vec), not `lancedb/`, in
  `CHEATSHEET.md`, `DOWNLOAD_PIPELINE.md`, `ingestion-pipeline.md`,
  `RUNPOD.md`, and `APPLE_CONTAINERS.md`, and `ingestion-pipeline.md`'s Stage 4
  now records that SIMILAR_TO discovery is off by default and that the FTS5
  lexical index is built in the same phase. `docs/INSTALLATION.md` lists what
  the `viz3d` extra actually installs (kgmodule-utils and quiltwright, not
  pycode-kg) and notes that `gutenkg quilt` needs Python < 3.13.
  `SIMILAR_TO_CAP_RECOMMENDATION.md` carries a status banner: its cap-8 finding
  stands, its default-on recommendation does not. `docs/CHAT_UI.md`'s link to
  `serve/chat.py` now points at `serve/Chat.py`.

- **The GitHub Pages site moved from pdoc to mkdocs-material.**
  mkdocs-material renders the `docs/*.md` guides with navigation, search,
  and theming; mkdocstrings generates the API reference from the package
  docstrings, one page per module under `docs/api/`, each a two-line
  `mkdocstrings :: gutenberg_kg.<module>` stub. `make docs` runs
  `mkdocs build` into `./site`, and a new `make docs-serve` serves it
  locally with live reload. The pdoc logo-copy step and `--logo` flag are
  gone.

  `docs.yml` builds on every push to `main` that touches `docs/**`,
  `src/gutenberg_kg/**`, or `mkdocs.yml`, instead of only on a version
  tag, and drops the pdoc/runpod-only install steps. mkdocstrings imports
  `gutenberg_kg` to read its docstrings, so the docs job installs the
  `chat`, `image`, `mcp`, `viz`, `viz3d`, and `kgdeps` extras; none of
  the documented modules import `gutenberg_kg.serve.handler` or `runpod`,
  so no separate runpod install is needed.

  `mkdocs-material` and `mkdocstrings` live in a new optional `docs`
  Poetry group rather than `dev`; `pdoc` is removed from `dev`, now
  unused.

  `APP_ARCHITECTURE.md` and the two `SIMILAR_TO_CAP` draft documents
  moved from `docs/` to `analysis/`: they are internal drafts, and the
  mkdocs nav lists only `docs/`. `DOWNLOAD_PIPELINE.md`'s
  `docs_dir`-relative links to `src/`, `corpus/`, and `README.md` were
  already 404s on GitHub, which resolves them relative to `docs/`, not
  the repo root; they are now `../`-relative and resolve in both places.

### Removed

- **`docs/NATURAL_TREE_LFD_PLAN.md`**, and the README link to it. The plan
  described the organic tree, the seasons, the Qt-free scene builder, and the
  `quilt` CLI as unbuilt work; all of it shipped in v1.14.0, so the document
  described the code's past as its future. Its §5 also carried a corpus size
  (249 books) the corpus never had. The design rationale that survives
  implementation now lives in the cheatsheet's visualisation section and in the
  docstrings of `layout_organic.py` and `scene.py`; the copy in
  `kgrag_priv/docs/` is untouched, since a grant document cites it there.

- **`docs/release-notes.md`** — stranded at v1.1.0 (May 2026) and unreferenced.
  The release workflow reads the root `release-notes.md`, which is at v1.14.0.

### Fixed

- **Pin drift across the four files that name the KG versions.** The Dockerfile
  ARG sat at `0.16.0` while its own comment block claimed `0.14.0`, and neither
  matched the floor. The Dockerfile states the rule itself — "an ARG below
  pyproject's floor is fiction", because `pip install .` re-resolves past it —
  and records this exact failure happening before at 0.10.0 against a 0.12.1
  floor. `pyproject.toml`'s two `viz3d` extras also still named `0.16.0` while
  the core dependency had moved, so one package was declared at two different
  floors in one file.

> **Unblocked 2026-08-16.** `kgmodule-utils 0.14.0` (`leaf_frames`,
> `limb_paths`, `LEAF_ASPECT`, and the promoted
> `leaf_facing`/`oriented_cluster`) and `quiltwright 0.5.0` (`povgen`,
> `swept_scene`) are both published, so the fourth pin site — `poetry.lock` —
> is relocked and `scripts/check_pins.py` has nothing left to report.
>
> Between the floors landing and the releases existing, `main` was red: the
> lock still recorded 0.13.2 / 0.4.0, so `poetry install` refused with
> "pyproject.toml changed significantly since poetry.lock was last generated"
> and every CI job failed before running a check. Worth remembering as an
> ordering hazard — a floor naming an unreleased version breaks the lock gate
> for every job, not just the ones that use the extra.

- **`tree_pov_camera` frames the tree, not the floor.** It read
  `scene.bounds()`, which was right until the ground became default-on: a slab
  three crown-widths across then dominated the bounds and the tree came out
  small and high in the tile. It now takes the `geometry` that
  `build_tree_pov_scene` already returned for exactly this purpose — the
  docstring said so and the code did not use it — and frames the crown plus the
  root at the origin, which is the whole tree and no floor.

- **The light rig is sized before the ground is laid.** Same root cause from
  the other side: the rig takes its scale from `scene.bounds()`, so building
  the slab first made the "scene radius" the slab's half-diagonal, pushing the
  key light far enough out to flatten the tree and shrink its shadow to
  nothing. Lights are placed first now, and a test pins that adding ground
  leaves every light position untouched.

- **`tree_pov_camera` now returns a camera in POV-Ray coordinates.** It framed
  in the right-handed world the scene is authored in and handed the result over
  unconverted, so the geometry sat at negative `z` while the lens aimed at
  positive `z`. POV-Ray rendered a flawless picture of empty sky.

  Every unit assertion about that camera passed, because they compared
  right-handed bounds against a right-handed camera — self-consistently wrong.
  What found it was a dual render: POV-Ray coverage came back 100% background
  against PyVista's 1.9%. `PovCamera` holds already-converted coordinates —
  `pov_camera_from_plotter` runs `to_pov` over a plotter's position, focal
  point and up vector, and `camera_block` emits verbatim — so the conversion
  belongs here.

  The tests are rebuilt around the emitted file rather than around the bounds
  they were derived from, and `TestDualRender` now renders through this
  function specifically, since the carried-camera comparisons isolate geometry
  and pass regardless of framing.

- **The POV-Ray lighting rig is built for a `+z`-up world.**
  `quiltwright.povgen.lights_from_bounds` assumed `+y` up: its key light sat at
  `+1.6y, -1.4z`, which in this repo's world is level with the trunk and
  *below* the ground — a tree lit from underneath. Found here, fixed there:
  the helper now takes `up=`, so the rig this scene gets is the shared one.

- **SDXL could not run on a machine that had not already cached the weights.**
  `_load_pipeline` hard-wired `local_files_only=True` for the base pipeline, the
  fp16-fix VAE and the Lightning UNet, so a fresh clone failed with a cache miss
  rather than downloading. That became load-bearing when `make up` started
  defaulting to this backend wherever mflux cannot run: the portable option was
  the one that did not work out of the box. Weights are now fetched on first run,
  with `SDXL_OFFLINE=1` restoring the strict behaviour.
- **A future `poetry lock` would have turned the Type Check job red** on five
  findings unrelated to whatever triggered it. The `# ty: ignore[...]` comments
  on pyvista calls in `scene.py` and `cli/cmd_quilt.py` look unused to every CI
  job, because pyvista is in the `viz3d` extra and all three jobs install only
  `dev` — without it ty cannot resolve `plotter`, so it never emits the errors
  those comments suppress. ty 0.0.44 (what the lock pins) reports them as
  warnings and exits 0; 0.0.70 exits 1 on the same five, and the floor is
  `ty>=0.0.41` with no ceiling. Deleting the comments to satisfy CI would have
  broken the check for anyone running `--all-extras`, where pyvista *is* present
  and the suppressions do work — so the rule is silenced in `[tool.ty.rules]`
  instead. Verified clean under both ty versions.

- **`make up` died on any host without Apple Silicon.** `IMAGE_BACKEND` defaulted
  to `flux`, so `up` ran `make image-server` unconditionally — which builds
  `.venv-image` from `docker/requirements-image.txt` and installs mflux. mflux's
  own metadata pins `mlx ; sys_platform == "darwin"` and
  `mlx[cuda13] ; sys_platform == "linux"`, with no Windows entry at all, so on an
  ordinary x86 host the pip install failed and took `up` with it — *after* the
  worker and chat had already started, so the whole stack looked broken when only
  the image backend was unavailable.

  The default is now conditional: FLUX where mflux can run, **SDXL-Lightning**
  everywhere else. That is a real fallback rather than a skip, because
  `gutenberg_kg.serve.sdxl_server` resolves `cuda → mps → cpu` and so runs on any
  host (slowly on CPU, but it runs). On Apple Silicon nothing changes.
  `make up IMAGE_BACKEND=flux|sdxl` still forces either. Asking for FLUX where it
  cannot run now fails with a message naming the requirement and pointing at the
  SDXL alternative, instead of a pip resolution error, and `FORCE_IMAGE_SERVER=1`
  overrides the probe for the CUDA 13 Linux case it cannot detect.

  Starting the image server is also best-effort in both runtime branches now: it
  is one optional button in the chat UI, so its failure warns rather than
  failing a stack whose worker and chat are already serving.

- **SDXL-Lightning was undocumented.** `make sdxl-server` and the `:8091` server
  appeared only in architecture diagrams and file listings — never in
  `docs/INSTALLATION.md`'s target table or its image-generation section. It is
  the only local image backend that runs off Apple Silicon, so the one option a
  Linux or Windows user needs was the one nobody could find. Documented in
  `INSTALLATION.md` and `CHAT_UI.md`, including a table of what each server
  requires.

- **`docs/INSTALLATION.md` called OpenAI "the one provider path that works
  identically on Linux and Windows".** Ollama already covers text synthesis
  there, and SDXL-Lightning covers images; OpenAI's actual distinction is
  needing nothing installed locally. Also flagged the collision between the
  *Make* variable `IMAGE_BACKEND` (`flux`/`sdxl` — which server to start) and the
  *environment* variable of the same name in `docker/.env`
  (`mflux-serve`/`mflux-local`/`openai` — which backend the worker generates
  through). They are unrelated and the Make one is not passed into the container.

Four further defects were surfaced by a consistency audit of `corpus_pepys`,
which used this repo as its reference implementation. Written up in full in
`HANDOFF-corpus-pepys-audit.md`.

- **The chat sidebar crashed with a `KeyError` whenever `HANDLER_SECRET` was
  set.** Two independent causes compounded. First, the secret never reached the
  chat container: `Chat.py` and `pages/1_Browse.py` read `HANDLER_SECRET` and put
  it in every request, but the compose `chat` service and the Apple `chat` target
  both omitted it while their worker counterparts set it. Second, `_fetch_stats`
  and `_corpus_options` built their payloads by hand and never sent it at all, so
  fixing the first alone would not have helped.

  The crash itself came from the error envelope. The worker rejects a bad secret
  with a **200 carrying** `{"error": "unauthorized"}`, so `raise_for_status()`
  does not fire; `_fetch_stats` returned that dict verbatim, it was *truthy*, and
  the sidebar took its success branch straight into `stats['books']`. The
  "corpus stats unavailable — worker offline" fallback was unreachable, because
  it was written for a falsy `{}`. Any worker-side error reproduced it, not just
  an auth failure. `_corpus_options` failed more quietly, collapsing the corpus
  dropdown to `["all", "diary"]` and hiding every genre.

  Both fetches now go through one `_worker_op` helper that sends the secret and
  normalises an error payload to `{}`; the sidebar reads totals with `.get` so a
  partial payload costs a number rather than the page; and both deployment paths
  forward `HANDLER_SECRET`. `pages/1_Browse.py` sends it too — every op on that
  page was returning `unauthorized`, which rendered as an empty corpus rather
  than a rejected request.

- **The Dockerfile pinned `kgmodule-utils` below its own declared floor.**
  `ARG KGMODULE_UTILS_VERSION=0.10.0` against a `>=0.11.0` floor in
  `pyproject.toml` and 0.11.0 in the lock. The Dockerfile's own comment predicts
  the consequence: the later `pip install .` re-resolved and upgraded it, so the
  ARG was fiction — no build ever ran the version it named, the pre-install layer
  fetched that package twice per cold build, and the four `==`-pinned KG packages
  were no longer verified as the set that actually ships. Now 0.11.0.

- **The cross-pin comment block was three releases stale**, naming doc-kg 0.20.0
  and kgmodule-utils 0.9.0 directly above ARGs reading 0.21.1 and 0.11.0. Since
  that block is the documentation of record for why the four move together, a
  stale copy is worse than none. Rewritten from the lock's actual constraints.

- **A failed synthesis threw away a search that had already succeeded.**
  `synthesize_rag` was called unguarded, so an unreachable LLM server, an
  unloaded model or a timeout propagated out of the handler and failed the whole
  request. It is now caught and returned as `synthesis_error` alongside the hits
  — the key `Chat.py`'s "Answer generation failed" branch has always rendered,
  and which was unreachable because nothing ever set it. `corpus_pepys` carried
  the identical dead path and is fixed the same way, so the two workers keep the
  same response contract.

- **CI collection no longer dies when the `viz3d` extra is absent.**
  `tests/test_scene.py`, `tests/test_layout_organic.py`, and
  `tests/test_seasons.py` imported `gutenberg_kg.scene` / `.layout_organic` at
  module scope, and those modules import `pyvista` at module scope in turn. CI
  installs no optional extras, so all three failed at *collection*, which
  aborts the entire run rather than skipping three files — the rest of the
  suite never executed. Each now calls `pytest.importorskip("pyvista")` before
  the import, matching how the suite already guards pyvista inside test
  bodies. Without the extra: 419 passed, 3 skipped; with it: 496 passed.

---

## [1.14.0] - 2026-08-11

### Added

- **Organically grown knowledge trees** (`gutenberg_kg.layout_organic`). Where
  the existing `ForestLayout` places nodes on a golden-angle spiral — right for
  exploring the whole corpus — this module *grows* a skeleton that reaches the
  data. A book's chunk positions become attraction points and the branch
  structure is produced by space colonization (Runions, Lane & Prusinkiewicz
  2007), so every limb is a real structural path document → section → chunk
  cluster and the canopy's shape is the book's shape rather than decoration.
  Branch radii follow the pipe model (da Vinci's rule, exponent 2.2), limbs are
  swept tubes along Catmull-Rom root-to-tip paths, and leaves are glyphed
  (never per-node meshes) with orientation biased away from the trunk.

  Everything is deterministic: `seed_from_slug()` derives a stable 32-bit seed
  from the book slug — Python's salted builtin `hash()` cannot be used for
  geometry that must reproduce between sessions, renders, and printed figures.

  Two departures from textbook colonization, both needed because a book's
  crown is clumpy where a plant's attractor cloud is not. When no attractor is
  within the influence radius, the algorithm as published simply stops — which
  strands the rest of the canopy as a stump under a cloud of unattached
  leaves; instead a limb is bridged across the gap and growth continues. And
  an isolated attractor can stay in range for the entire run yet never win a
  node, because the averaged pull always goes to the crowd — a book's
  one-chunk front-matter sections are exactly that case — so each survivor is
  given its own twig at the end. Every chunk hangs on wood.

- **`gutenkg quilt`** — renders one book's tree as a Looking Glass light-field
  quilt (still or `--orbit` turntable video), off-screen and Qt-free, with
  `--cast` to push the result to Looking Glass Bridge. Presets cover the 16"
  Gen3 Landscape (default), portrait, Go, 27", 32", and 65" devices.

  The **depth budget is printed before every render**, not after: the scene
  bounding box is projected onto the view axis and the near/far disparities are
  reported in pixels. Above roughly 5 px reads soft, past ~8 px ghosts visibly
  — so a blown budget shows up at zero cost instead of after a full quilt
  render.

- **Seasonal foliage** (`SEASONS`, selectable in the viewer and via
  `--season`). Spring/summer/autumn/winter each carry a foliage palette
  sampled per leaf — a canopy varies the way a real one does instead of reading
  as one flat green — plus wood colour and sky gradient. Winter additionally
  drops 90% of the leaves, which is the point: bare wood is where the pipe
  model shows.

- **Viewer controls for the above**: an "Organic tree (one book)" checkbox, a
  season selector, and a "Cast to LG" button that renders the current view as a
  quilt and casts it. Organic mode requires exactly one selected book and says
  so plainly when more are loaded; picking is disabled there, since the scene
  is swept wood and glyphed leaves rather than per-node actors.

- **`tests/test_scene.py`, `tests/test_layout_organic.py`,
  `tests/test_seasons.py`** — 77 tests over the extracted scene builder,
  the growth pipeline (seed stability, crown spacing, colonization,
  pipe radii, sweeps), and the seasonal/leaf-placement geometry. These are
  Qt-free and run headless, which is what the extraction below buys.

- **10 tests in `tests/test_gutenberg.py`** covering the sura heading pattern
  (including the prose cases it must *not* match) and the bilingual heading
  gate, plus end-to-end `text_to_markdown()` checks that a Quran and an
  Analects excerpt now produce sections.

### Changed

- **Scene construction extracted from the Qt viewer into
  `gutenberg_kg.scene`** — corpus scanning, `BookMeta`, `ForestLayout`, glyph
  and edge geometry, `build_forest_scene()`, and the new `build_tree_scene()`
  now compose into a plain `pv.Plotter` with no PyQt import and no
  `QApplication.processEvents()`. Progress reporting is a plain
  `Callable[[str], None]`, so a Qt caller can pump its event loop and a
  headless one can print or ignore.

  `viz3d.py` is now one caller of that module (down ~680 lines) and the
  off-screen quilt renderer is another. Without this split, light-field
  rendering would have needed a live `QApplication`.

- **`quiltwright>=0.3.0` added to the `viz3d` extra**, marker-gated to
  `python_version < '3.13'`: quiltwright pins `requires-python <3.13` while
  this project supports `<3.14`, and without the marker Poetry rejects the
  whole resolution rather than just that package. Drop the marker once
  quiltwright widens its floor.

- **Casting from the viewer renders at half the preset's pixel size**
  (`CAST_SCALE`), giving an exactly-tiling 3840×2160 quilt instead of
  7680×4320. Measured, the local pipeline is only ~1.5 s end to end (scene
  0.4 s, 48 views 0.6 s, PNG 0.6 s) — the wait is Bridge loading a
  33-megapixel PNG, and that cost scales with area, so this quarters it. Files
  written by `gutenkg quilt` stay at full resolution.

  The button also reports four phases (`Cast 2/4 — rendering 48 views at
  480x360...`), disables itself while running, and prints elapsed time, so a
  slow Bridge handoff never looks like a hang.

- **Apple `container` runtime memory caps lowered**: `WORKER_MEM` 8g → 2g,
  `CHAT_MEM` 4g → 512m. The old defaults were unmeasured guesses; the new
  values follow the sibling `corpus_pepys` repo's `container stats`
  measurements for the same worker/chat container shape. Memory is a lazy
  upper bound, not a reservation, so this only lowers the ceiling — override
  with `WORKER_MEM=`/`CHAT_MEM=` if a larger corpus needs more headroom.
  `docs/APPLE_CONTAINERS.md` documents the re-measurement procedure to use
  if that cap is ever hit.

### Removed

- **Routine ingest reports ignored** (`reports/ingest_*.md`). One is written per
  real `gutenkg ingest` run, so partial rebuilds would pile up in every diff.
  They remain good provenance — host, flags, embedder, per-book timings — so
  the ones worth keeping are kept deliberately with `git add -f`; the existing
  full-corpus report stays tracked.

- **Stale LanceDB ignore rules** (`**/.dockg/lancedb*`, `**/.diarykg/lancedb*`)
  dropped from `.gitignore`. The sqlite-vec migration means those directories
  are no longer produced; `renders/` is ignored in their place, since that is
  where `gutenkg quilt` writes.

### Fixed

- **Sacred-text headings were being lost during text→Markdown conversion**,
  collapsing whole works into a single section. Two unrelated causes, both in
  `text_to_markdown()`:

  - **Quran**: none of the 114 sura headings matched a pattern, because Rodwell
    prints a footnote digit against the word or numeral and an edition-order
    marker in brackets — `SURA1 XCVI.-THICK BLOOD, OR CLOTS OF BLOOD [I.]`. All
    2,586 body chunks therefore hung under a section named "PREFACE". A `SURA`
    pattern now covers them; it requires a separator after the numeral so prose
    like "SURA I saw ..." is not promoted to a heading.
  - **Analects**: `BOOK I.  HSIO R.` *did* match, but headings are only honoured
    after a blank line and Legge's bilingual edition prints the Chinese heading
    (`學而第一`) directly above the English one. Every `BOOK` heading in the
    volume was swallowed. A preceding line carrying no Latin letters now counts
    as a break, since it is not prose in these editions.

  Verified against the texts themselves: the Quran goes from 4 headings to 118
  and the Analects from 3 to 26. Heading counts are unchanged on Frankenstein,
  Moby Dick, Pride and Prejudice, Alice, Hamlet, and Tao Te Ching, so the
  relaxed gate does not invent structure elsewhere.

  The two affected books have been re-downloaded and re-ingested, and their
  corrected Markdown is committed: the Quran now carries 120 sections instead
  of 7 (PREFACE drops from 2,586 chunks to 99, and Sura II *The Cow* becomes
  the heaviest limb at 183 — correctly, it is the longest sura) and the
  Analects 28 instead of 8. The diffs are heading lines only, +113 and +21,
  with no body text touched. Other machines need no re-download, since the
  Markdown is tracked; only the gitignored `.dockg/` indices must be rebuilt.

- **`gutenkg ingest --dry-run` no longer writes an ingest report.** A dry run
  changes nothing, so leaving behind a file that says so was the one thing
  reliably filling `reports/` with noise.

---

## [1.13.0] - 2026-08-03

### Added

- **`gutenberg_kg.vector_store.resolve_vector_paths()`** — resolves a KG store
  directory to `(vectors_path, lancedb_path)`, preferring sqlite-vec and falling
  back to LanceDB. Exactly one is non-`None`, so a migrated store never carries
  a stale LanceDB pointer beside its sqlite-vec one.

  The precedence deliberately matches `handler._open_vector_source`, which
  already read on that rule. The bug below was the *read* path and the
  *register* path disagreeing.

- **`tests/test_vector_store.py`**, kept free of any `kg_rag` import so it runs
  in CI — `tests/test_ingest.py` skips wholesale when kg_rag is absent, which is
  how the registration paths went untested.

### Changed

- `dev`'s `pillow` floor raised `>=10.0.0` → `>=10.4.0` to match `chat`/`image`,
  removing the one genuinely divergent duplicate constraint.


- **Dependency floors raised to a co-installable set:** `doc-kg>=0.20.0` and
  `pycode-kg>=0.21.2`, alongside the existing `kg-rag>=0.11.0`. The previous
  floors admitted doc-kg 0.18.x / pycode-kg 0.20.x, which pin `transformers<4.57`
  and so contradict kg-rag 0.11.0's `transformers>=5.5.0`. `runpod/requirements.txt`
  carried the same stale floors and is bumped to match.

- **Container pins are declared once**, in `docker/Dockerfile`'s `ARG` defaults.
  `docker-compose.yml` overrode `KGMODULE_UTILS_VERSION` with `0.4.6` while the
  Dockerfile said `0.5.0`, so a compose-triggered build and `make build`
  produced different images from the same Dockerfile; the `args:` block is gone.
  Because these are `==` pins, a stale one is now a hard resolution failure at
  build time rather than a silent upgrade by the later `pip install .`.

- **`diary-kg>=0.96.0`** (was `>=0.93.2`), bringing it in line with the rest of
  the set — it requires `doc-kg>=0.20.0` and `kgmodule-utils>=0.9.0`, the same
  floors declared above. Functionally it also pins `vector_backend="sqlite-vec"`
  internally and writes `.diarykg/vectors.sqlite` rather than `lancedb/`;
  under 0.93.2 the sqlite-vec output was incidental, produced by doc-kg's old
  `"auto"` default resolving that way rather than by any diary-kg guarantee.

- **`build-corpus` names the sqlite-vec store directly.** doc-kg 0.20.0 accepts
  `vectors_path`, so both `DocKG` constructions now pass it alongside an
  explicit `vector_backend="sqlite-vec"` and no longer pass `lancedb_dir` at
  all. Previously the sqlite-vec path could only be *derived* — `lancedb_dir`
  had to be supplied purely as an anchor whose parent the sidecar hung off
  (`sqlite_vectors_path()`), which meant naming a directory the build never
  created. Matches how diary-kg 0.96.0 drives DocKG.

- **`rich>=14.3.3,<15`** (was `>=13.0.0`), matching the rest of the fleet —
  pycode-kg, kg-rag and diary-kg all require `>=14.3.3`, and every KG package
  caps at `<15`. `runpod/requirements.txt` also moves
  `sentence-transformers>=3.0.0` → `>=5.4.1,<6`, the floor doc-kg 0.20.0 and
  kg-rag 0.11.0 already forced.

### Removed

- **The `full` and `all` aggregate extras.** They were the reason `poetry lock`
  took over eight minutes.

  Re-listing a package inside an aggregate makes it a *second* declaration under
  different markers. Poetry reports that as `Duplicate dependencies … Different
  requirements found` and resolves it by discarding the entire resolution,
  adding an override, and starting over — with the override set accumulating, so
  each restart is a bigger problem than the last. A `-vvv` lock showed **1,278
  restarts across 1,321 solver runs**, 309s of it inside the solver, and *zero*
  package downloads. Twelve packages triggered it.

  Removing the two aggregates takes the lock from **503s to 9.6s**, resolving to
  a byte-identical package set (253 packages before and after).

  The obvious fix — `full = ["gutenberg-kg[kgdeps,viz,viz3d,mcp]"]` — poetry
  rejects outright: `Package 'gutenberg-kg[…]' is listed as a dependency of
  itself`. So there is no way to keep the aggregates and the speed.

  **Migration:** `--extras full` → `--extras "kgdeps viz viz3d mcp"`;
  `.[full]` → `.[kgdeps,viz,viz3d,mcp]`; `--all-extras` is unchanged and now
  covers what `all` did.


- **`_DOCKG_LANCEDB` / `_DOCKG_VECTORS`** module constants in `serve/handler.py`,
  now that the paths are derived. `_DOCKG_VECTORS` was already dead.

- **`docker/Dockerfile.sqlite`** — its premise ("like the main image, but
  sqlite-vec and no LanceDB") is what `docker/Dockerfile` now does by default.
  Nothing built it: no Make target, no CI. It was also a liability — it built
  `FROM egsuchanek/kgrag-worker:latest`, an external base needing a manual
  rebuild and push from the KGRAG repo, and installed everything `--no-deps`, so
  its real dependency set was whatever that base happened to carry (it never
  installed kg-rag or diary-kg at all).

### Fixed

- **`APPLE_HOST_GW` fell back to the wrong vmnet gateway.** The constant was
  `192.168.65.1`, with a comment claiming CLI 0.1.0 used `192.168.64.0/24` and
  1.1.0 moved to `192.168.65.0/24`. That is wrong: the
  `container-network-vmnet` plugin allocates `192.168.64.0/24` — macOS's vmnet
  framework default — verified on CLI 1.1.0 against a network created fresh by
  `container system start`, so it is the current allocation and not a leftover
  from an older CLI. `192.168.65.x` is *Docker Desktop's* gateway subnet, the
  likely source of the number.

  It also contradicted this repo's own `docs/APPLE_CONTAINERS.md`, which
  documents `192.168.64.1` in three places. The docs were right.

  Live detection already covered the normal path, so this only bit on a cold
  start — runtime not yet running, probe returns nothing, constant used. In
  that window every host-facing endpoint (oMLX, Ollama, the image servers)
  pointed at an unreachable address, and the failure was silent: answers came
  back with no synthesis rather than an error. Fixed alongside the same bug in
  `corpus_pepys`.

- **The chat model picker silently reverted to the provider default.** Neither
  the Provider nor the Model selectbox in `serve/Chat.py` carried a `key`, so
  Streamlit derived each widget's identity from its parameters — including
  `options` and `index`. Anything that changed those made it a *new* widget and
  reset the selection: switching provider, or hitting **🔄 Refresh models**,
  which clears the cache and refetches, potentially with a different order or
  `default`.

  The reset was invisible. The sidebar showed the default, and `cfg["model"]`
  carried it into both the query and the image-prompt rewrite — so answers came
  back from a model you had not chosen, with nothing indicating the swap.

  Both selectboxes now use explicit keys (`synth_provider`, `synth_model`) so
  their values live in `st.session_state` and survive reruns. A reconcile step
  runs *before* the Model widget renders: Streamlit raises if `session_state`
  holds a value absent from `options`, which is exactly what a provider switch
  causes, so the stored choice is validated first — kept when still available,
  and replaced by the provider default only when it genuinely vanished.

  Found in `corpus_pepys`, which carries a near-identical copy of this file;
  fixed in both.


- **The image shipped ~3.8 GB of unusable CUDA runtime.** torch's default PyPI
  wheel for `linux/aarch64` is now a CUDA build (`2.13.0+cu130`), pulled in
  transitively via sentence-transformers — so `docker/Dockerfile` installed
  2.9 GB of `nvidia-*` packages plus 652 MB of `triton` into an arm64 image that
  reports `torch.cuda.is_available() == False` under both Docker Desktop and
  Apple's `container`. Nothing in the config asked for this; it arrived when
  torch changed its aarch64 packaging.

  A dedicated `RUN` now installs torch from the PyTorch CPU index before the KG
  stack that pulls it. It must be its own layer: `--index-url` replaces PyPI for
  the whole command and that index does not host kg-rag/doc-kg/diary-kg.
  Not a downgrade — the CPU index carries the same `2.13.0` for cp312 aarch64,
  and the floors it must satisfy are low (`sentence-transformers` needs
  `torch>=1.11.0`, `transformers` `torch>=2.4`), so the later install leaves it
  alone. `nvidia/` 2970 MB → 0, `triton` 652 MB → 0, `torch` 914 MB → 635 MB.

  `runpod/Dockerfile` is deliberately unchanged: RunPod serverless is amd64 on
  real GPUs, where the CUDA build is the correct one.

- **`build-corpus` never removed a pre-migration LanceDB store.** Phase 2 has
  written sqlite-vec since the migration, but nothing deleted the `lancedb/`
  directory beside it, so a freshly rebuilt bundle still carried ~2.8 GB of index
  from an earlier build — and `docker/Dockerfile`'s blanket
  `COPY bundles/gutenberg-all/` baked every byte of it into the image. Reads were
  unaffected (`resolve_vector_paths` and the handler both prefer
  `vectors.sqlite`), so it was pure weight. `run_build_corpus` now purges it,
  `bundle_diaries` skips any `lancedb/` a pre-0.94 diary-kg left behind, and
  `.dockerignore` excludes `**/lancedb` as a pack-time backstop. Build context
  drops 7.8 GB → 5.0 GB.

- **Phase 1 of `build-corpus` left `vector_backend` on `"auto"`** while phase 2
  pinned `sqlite-vec`. `auto` resolves by probing the filesystem, and an existing
  `lancedb/` with no `vectors.sqlite` yet — exactly the state a `--wipe` rebuild
  starts from — resolves to `lancedb`. Latent today (`build_graph` never touches
  the lazy `.index`), but the two phases disagreeing is a trap. Both now pin
  `sqlite-vec`.

- **`.diarykg/corpus` shipped into the image as a dangling symlink.** It is
  DiaryKG's back-pointer to its source `.diary` directory, an absolute host path
  that `bundle_diaries` copies verbatim via `copytree(symlinks=True)`; Docker
  copies symlinks as-is, so it landed in the image pointing at a path that does
  not exist there. Nothing reads it at serve time. Now excluded at pack time.

- **`bundles/` was not gitignored**, despite `build_corpus`'s docstring saying so.
  The `**/.dockg/*.sqlite` rules caught the multi-GB databases by coincidence,
  which left `catalog.json` — and anything a future bundle format adds —
  committable. The whole tree is ignored now.

- **Registration recorded no vector store for migrated KGs.** All four sites
  that build a `KGEntry` probed only for a `lancedb/` directory and passed
  `lancedb_path`, with no `vectors_path` — so against a store that had moved to
  sqlite-vec the probe missed and the entry registered with **both** vector
  columns empty. Silently: `None` is legal for both, so nothing raised, and the
  registry simply lost the pointer.

  Affects `ingest.register_book`, `ingest.register_diary_book`, and the two
  bootstrap entries in `serve/handler.py` (the DocKG bundle one passed
  `_DOCKG_LANCEDB` unconditionally, recording a directory that need not exist).

  Two independent triggers, not one:

  * **Diaries** — diary-kg >=0.96.0 writes `.diarykg/vectors.sqlite` and no
    longer creates `lancedb/`. This was the reported case. (Earlier drafts of
    this note cited ">=0.94.0", a version that was never published — the line
    runs 0.93.2 → 0.93.4 → 0.96.0. Under 0.93.2 the sqlite-vec output came from
    doc-kg's old `"auto"` default resolving that way, not from diary-kg.)
  * **Books** — `build_dockg` constructs `DocKG(book_dir, embedder=...)` with no
    `vector_backend`, leaving it on `"auto"`, which resolves to sqlite-vec for a
    fresh corpus. So *every freshly built book* already wrote `vectors.sqlite`
    and registered nothing, independent of diary-kg. An earlier note in the
    KGRAG TODO judged the book path "correct until doc_kg Phase 4"; that was
    wrong — `auto` had already migrated it.

  `cli/cmd_imagine.py` and `build_corpus.py` are **not** affected despite naming
  `lancedb`: they pass `lancedb_dir=` to `DocKG` on `"auto"`, and `make_backend`
  derives the sidecar as `<lancedb_dir>.parent/vectors.sqlite`, which lands
  exactly on the migrated file. Left alone deliberately.

## [1.12.0] - 2026-07-29

### Added

- **Import-level MCP server tests** (`tests/test_mcp_server.py`). `mcp_server.py`
  builds its `FastMCP` instance and registers both tools at module import, so an
  incompatible `fastmcp` breaks `gutenkg-mcp` at import time. The tests skip when
  the `mcp` extra is absent, but fail — rather than skip — when `fastmcp` is
  present at an incompatible major.

### Changed

- **`fastmcp` bounded to `>=3.0,<4`** (was an unbounded `>=2.0`). GutenbergKG is
  the only KG in the family on the standalone `fastmcp` package rather than the
  SDK's bundled `mcp.server.fastmcp`, so it was untouched by the mcp 2.0 break —
  but it tracks a project that has already shipped 2.x and 3.x on its own
  schedule. The floor moves to `3.0` because that is what the lock already
  resolved to (3.4.4) and what the server is verified against; freezing at `<3`
  would have been a downgrade away from the known-good state. Applies to both the
  `mcp` and `full` extras.

- **Dependency floors lifted to the currently published releases** —
  `kgmodule-utils[synthesis,sqlite-vec]>=0.8.0`, `doc-kg>=0.18.1`,
  `pycode-kg>=0.20.0` (including the three `viz3d`/image extras that still
  floored `0.19.3`); lock regenerated. kgmodule-utils 0.8.0 defaults
  `vector_backend` to `"auto"`: sqlite-vec for fresh or already-migrated
  stores, LanceDB only when an un-migrated store already exists on disk, so
  existing corpora keep working untouched.

### Removed

### Fixed

- **`serve/sdxl_server.py` now imports cleanly in the main env.** The `diffusers`
  imports were at module top-level, so importing the module without the isolated
  `.venv-sdxl` (docs, tests, CLI) raised `ModuleNotFoundError` — the pdoc docs
  build hit this during submodule discovery. The three `diffusers` imports are
  now deferred into `_load_pipeline()` (with an actionable error pointing at
  `make sdxl-server`), mirroring how `image_server.py` defers its mflux import.
  `diffusers` remains isolated in `docker/requirements-sdxl.txt`, not the main
  Poetry env.

## [1.11.0] - 2026-07-24

**Headline — a fully Apple-native, Apple-Silicon, purely local stack.** The
worker and chat services now run end-to-end on Apple's native `container`
runtime (macOS 26, Apple Silicon): no Docker Desktop, no cloud, no external
LLM. Local MLX (oMLX) or Ollama models are reached over the vmnet gateway, and
with container CLI ≥ 1.1.0 the services publish to `localhost` exactly like the
Docker path. `make up RUNTIME=apple` is all it takes.

### Added

- **Apple `container` runtime support** — the local worker/chat stack can now
  run on Apple's native `container` CLI (macOS 26, Apple Silicon) instead of
  Docker Desktop: `make build|run|chat|up|down|logs|clean RUNTIME=apple`.
  The Docker/compose path remains the default and RunPod builds still require
  Docker. Assessment and usage notes in `docs/APPLE_CONTAINERS.md`.
- **`GUTENKG_IN_CONTAINER=1`** baked into both corpus images as an explicit
  in-container marker, since Apple's runtime creates no `/.dockerenv`.
- **`LICENSE`** — the Elastic License 2.0 text now ships in the repo root
  (it was declared in `pyproject.toml` and badged in the README, but the
  file itself was missing; GitHub could not display the license).
- **`docs/PARTNERS.md`** — the full partnership/sponsorship prospectus,
  moved out of the README.
- **`gutenkg query`** — a first-class CLI command for searching the locally
  ingested corpus without Docker. It delegates to `kgrag corpus query`
  (defaulting to the `gutenberg-all` corpus, `-k 8`) and supports `--corpus`,
  `--k`, `--registry`, and `--json`. A missing KGRAG install raises a clear
  `ClickException` instead of a bare `FileNotFoundError`. Wired into the CLI in
  `cli/main.py` and covered by `tests/test_cmd_query.py`.
- **Expected-title relevance gating in `scripts/check_standard_queries.py`** —
  each standard query now carries the work(s) it should surface, and a new
  `--expected-rank` flag (default 3) fails a query unless one of those titles
  appears within the top N hits. This upgrades the check from "did we get any
  hits" to "did we get the *right* book," with a `_has_expected_title` helper
  covered by `tests/test_check_standard_queries.py`.
- **Agent skills** — `.agents/skills/gutenkg/` (CLI reference for downloading,
  ingesting, and managing the corpus) and `.agents/skills/sync-corpus-docs/`
  (keeping README badges and corpus-count surfaces in sync with the live
  corpus).
- **`poetry.toml`** pinning the virtualenv in-project, and a `.codex/`
  gitignore entry for local Codex MCP config.

### Changed

- **README restructured** for readability: "What It Does" now precedes the
  quickstart; a table of contents added; the requirements table collapsed
  to a one-liner pointing at `docs/INSTALLATION.md`; the corpus table
  folded into a `<details>` block sorted by book count; the querying
  section now explains that `dockg`/`kgrag` ship baked-in as dependencies
  and how they relate to `gutenkg` and the chat UI; the partners section
  reduced to a summary linking `docs/PARTNERS.md`; the duplicated
  "No LLM required" paragraph deduplicated. Badges: live CI and Docs
  workflow badges added, decorative DocKG/KGRAG/imagine badges retired,
  license badge now links to the local `LICENSE` file. Corpus figures
  updated to 241 books across 20 genres, with terminal usage leading on
  `gutenkg query`.
- **`scripts/sync_corpus_docs.py`** sorts the README genre table by book
  count (descending, stable ties); `docs/CORPUS.md` keeps the canonical
  `GENRE_ORDER`.
- **Chat UI container detection** (`serve/Chat.py`, `serve/pages/1_Browse.py`)
  now checks `GUTENKG_IN_CONTAINER` in addition to `/.dockerenv`, so
  `host.docker.internal` is selected correctly under either runtime.
- **Docs refreshed to the current corpus and query path.** `INSTALLATION.md`
  now shows `gutenkg query` (replacing the raw `dockg`/`kgrag` invocations),
  `CHAT_UI.md` and `ingestion-pipeline.md` update counts to 241 books / 20
  genres, and the pipeline's static "Corpus at a Glance" table is replaced by a
  routing summary that points to the live `CORPUS.md` catalog.

- **Self-contained worker image** — `docker/Dockerfile` now builds from
  `python:3.12-slim` instead of extending `egsuchanek/kgrag-worker:latest`.
  Everything the worker imports comes from PyPI pins plus this checkout (with
  `libgomp1`/`libglib2.0-0` for the sentence-transformers / lancedb wheels),
  so a clean build no longer depends on a separately-published base image.
  Only the sqlite-vec variant (`docker/Dockerfile.sqlite`) still uses the
  kgrag-worker base.

### Removed

### Fixed

- **Apple `container` port publishing restored.** With container CLI ≥ 1.1.0,
  the worker (`:8000`) and chat UI (`:8501`) are published to the host via
  `--publish` and reachable at `localhost`, matching the Docker path. The
  interim 1.0.x workaround (raw vmnet IPs, since `--publish` was unsupported)
  is no longer needed.
- **Host services reachable from Apple containers.** `host.docker.internal`
  does not resolve on this runtime, so the worker's LLM and image endpoints
  (oMLX `:8080`, Ollama `:11434`, image server `:8090`) are rewritten to the
  vmnet gateway; without this the worker silently saw no LLM.
- **Gateway subnet no longer hardcoded.** Apple's `container` shifts its
  default vmnet subnet across CLI versions (0.1.0 → `192.168.64.0/24`,
  1.1.0 → `192.168.65.0/24`), which silently broke worker→LLM access on
  upgrade. `APPLE_HOST_GW` now auto-detects the gateway from the live
  `default` network, falling back to the current default when the runtime
  isn't up yet.

---

## [1.10.0] - 2026-07-16

### Added

- **`.github/workflows/docs.yml`** — GitHub Pages is now built and deployed
  by CI instead of a committed-HTML branch deploy: builds the pdoc API
  reference (`poetry run make docs`) and publishes via
  `actions/deploy-pages` on every push to `main`. Live at
  https://flux-frontiers.github.io/gutenberg_kg/.

### Changed

- **`make docs` now outputs to a gitignored `site/`** instead of committing
  generated HTML under `docs/`; `docs/` returns to hand-written markdown
  only (44 pdoc HTML files removed). This also fixed the prior deployment,
  which the legacy Jekyll branch-builder failed to process — a literal
  `{{...}}` Plotly template string in `viz_timeline.html` broke Liquid
  parsing, and the publish root had no `index.html`.
- **Docs CI installs every extra pdoc's imports actually need** —
  `dev chat image mcp viz viz3d kgdeps`, plus a plain `pip install runpod`
  (deliberately outside any extra — see the `pyproject.toml` note) and
  `PDOC_ALLOW_EXEC=1` (pdoc sandboxes subprocess execution during import;
  `runpod`'s import-time `cpuinfo` probe crashes on the suppressed output
  on Linux, though not on macOS). `gutenberg_kg.serve.handler` bootstraps
  its full KG registry and embedder at import time, so pdoc — which
  imports every documented module to render it — exercises this whole
  startup path.
- **pdoc's logo now resolves.** `--logo` points at the Pages-absolute URL
  and the real asset (`assets/logos/logo_256.png`) is copied into `site/`
  at build time; the previous `./logo.png` referenced a file that was
  never committed to the repo.
- **`/release` gained a docs-build verification step** — `poetry run make
  docs` now runs as a release gate before tagging, so a broken docs
  environment is caught locally instead of surfacing only after the tag
  reaches `main`.

### Removed

### Fixed

- **`gutenberg_kg/__init__.py` had no module docstring** — since `pdoc`'s
  generated `index.html` redirects here, the docs site's landing page
  rendered empty. Added a docstring describing the project generally
  (it ingests from Project Gutenberg, the Internet Archive, and other
  public-domain sources — not affiliated with or limited to Project
  Gutenberg specifically).
- **`CITATION.cff` was stale** — the abstract still quoted an old corpus
  snapshot (79 works / 9 genres / 448,139 nodes) and listed `lancedb` as a
  keyword after the sqlite-vec migration. Now reads the live corpus totals
  (241 works / 20 genres / 1,270,591 nodes / 5,094,446 edges) and
  `sqlite-vec`. Note: `scripts/sync_corpus_docs.py` doesn't touch this file
  yet, so it will drift again on the next corpus growth — folding it in is
  a follow-up.

---

## [1.9.0] - 2026-07-16

### Added

- **KnowledgePress macOS app (Phase 1 thin client)** — `app/GutenbergKGKit/`,
  a SwiftPM package with two targets: `GutenbergKGKit` (async `WorkerClient`
  for the RunPod worker's `/runsync` ops — `search`, `stats`, `list_genres`,
  `list_books`, `get_chapters`, `get_chapter` — plus typed response models and
  `WorkerError`) and `KnowledgePress` (SwiftUI app: chat view with retrieved-
  passage turns, corpus Browse view, settings sidebar for endpoint/API key).
  Unit tests cover model decoding and the client against a stubbed
  `URLProtocol`. See `app/README.md`; Phase 2 (local Core ML retrieval) is
  next.
- **`docker/Dockerfile.sqlite`** — sqlite-vec-only worker image: installs
  `kgmodule-utils==0.5.0` + `doc-kg==0.18.0` from PyPI plus
  `sqlite-vec==0.1.9`, and bakes only the sqlite-vec stores
  (`vectors.sqlite`) — the ~2.5 GB consolidated LanceDB dir is never sent to
  the image, and per-diary `lancedb/` dirs are stripped after COPY.
- **`scripts/sync_corpus_docs.py`** — one command keeps every public
  corpus-count surface aligned with the live corpus (the KGRAG registry, via
  `corpus_status`): the README badges, the "Corpus at a Glance" table
  (regenerated between `<!-- BEGIN/END corpus-table -->` markers), the intro
  prose, the "query N books" line, the partnership blurb, the BibTeX citation
  note, and `docs/CORPUS.md` (delegated to `regenerate_corpus_doc.py`). Genre
  ordering for the table is shared with CORPUS.md via
  `regenerate_corpus_doc.GENRE_ORDER`. Run with `--check` to report drift and
  exit non-zero (CI / pre-release gate); run with no flag to fix. The release
  version badge is deliberately left to the `/release` workflow.
- **`gutenberg_kg.serve` package** — the serving layer now ships inside the
  installed package instead of loose scripts under `docker/`:
  `serve/handler.py` (RunPod worker), `serve/chat.py` + `serve/pages/`
  (Streamlit UI), and `serve/image_server.py` (FLUX image server).
- **New entry points** — `gutenkg chat` (launches the Streamlit UI via
  `streamlit run` on the packaged app), `gutenkg-handler` (RunPod worker),
  and `gutenkg-image-server` (FLUX server, replaces
  `python docker/image_server.py`).
- **New optional extras** — `pip install 'gutenberg-kg[chat]'`
  (streamlit/httpx/watchdog/pillow) and `[image]`
  (fastapi/uvicorn/pydantic/pillow) mirror the chat and image serve modules.
  runpod is deliberately not an extra (its dependency tree stalls
  `poetry lock`); the RunPod container installs it via
  `runpod/requirements.txt`.
- **`tests/test_cmd_imagine.py`** — covers the `gutenkg imagine` command with
  the endpoint, VLM, and corpus retrieval mocked (no network/GPU/doc-kg): help
  registration, the `_resolve_prompt` prompt-building seam, `_vlm_rewrite`
  fallback, and the end-to-end flow (missing-endpoint usage error, param
  pass-through including `--size`, env-var endpoint, request-failure handling,
  `--open`, and `--corpus-only`).
- **Worker `stats` op + live chat header** — new `stats` op returns
  `{books, genres, diaries, nodes, edges, embed_model}` computed on demand from
  `catalog.json` and the consolidated `graph.sqlite`. `serve/chat.py` now
  fetches its sidebar counts, the intro caption's book count, and the
  corpus-scope dropdown live from the worker (`stats` + `list_genres`) instead
  of hardcoded strings — so adding a book or genre flows into the UI with no
  code change (nodes/edges are omitted from the header, since the served
  consolidated graph deduplicates entities and drops `SIMILAR_TO`, so its
  totals differ from the per-book sum the README reports).

### Changed

- **Vector store migrated LanceDB → sqlite-vec** across the serving and build
  paths. Motivation (see `benchmarks/SQLITE_VEC_RESULTS.md`): the production
  LanceDB IvfFlat index averaged **0.825 recall@10** at default settings
  ("pillar of salt": 0.4), while sqlite-vec brute force is exact (recall 1.0)
  at comparable latency and ~10× smaller (2.5 GB → 1.1 GB fp32 for the full
  688 K-vector store).
  - Both workers (`serve/handler.py`, `runpod/handler.py`) open vector
    sources via `_open_vector_source`: `vectors.sqlite`
    (`kg_utils.vector_backend.SqliteVecBackend`) preferred, LanceDB kept as
    a transition fallback for un-converted corpora — including every diary KG.
  - The LanceDB fallback path gains the **`nprobes(128)` recall stopgap**
    (0.825 → 0.992 recall@10 at ~+5 ms).
  - `build_corpus` phase 3 now builds the bundle with
    `vector_backend="sqlite-vec"` (doc-kg 0.18.0), emitting
    `<bundle>/.dockg/vectors.sqlite`.
  - `runpod/push_indices.sh` excludes `lancedb/` dirs from the rsync
    (~2.3 GB less per deploy); README + `docs/APP_ARCHITECTURE.md` updated —
    the macOS app now reads the *same* `vectors.sqlite` the worker serves.
- **`doc-kg` floor raised `>=0.16.0` -> `>=0.18.0`** and
  **`kgmodule-utils[synthesis]` `>=0.4.6` -> `>=0.5.0`** (`pyproject.toml`,
  `poetry.lock`, `runpod/requirements.txt`; 0.18.0/0.5.0 bring the
  `VectorBackend` seam with the sqlite-vec backend). Docker images pin
  `KGMODULE_UTILS_VERSION=0.5.0` / `DOC_KG_VERSION=0.18.0`.
- `docker/Dockerfile` no longer COPYs `handler.py`/`chat.py`/`pages/`/
  `image_gen.py` into `/app` — the `pip install .` of the repo package carries
  them; `CMD` is now `python -u -m gutenberg_kg.serve.handler`, and the
  compose chat service runs `gutenkg chat --port 8501 --address 0.0.0.0`.
- `make image-server` installs the package (`--no-deps`) into `.venv-image`
  and runs `gutenkg-image-server`.
- **KG dependencies now install from PyPI, not git/local wheels** — the
  Docker image installs `kgmodule-utils[synthesis]==0.4.6` and
  `doc-kg==0.16.0` by version (pre-installed in a cached layer so source-only
  changes don't re-resolve the torch stack), and the RunPod build only builds
  the `gutenberg-kg` wheel locally — `kg-rag>=0.9.1` and the KG packages come
  from `runpod/requirements.txt`. `build_image.sh`/README no longer assume a
  sibling `kgrag/` checkout.
- **`viz3d`/`full`/`all` extras use plain `pyvista`, not `pyvista[jupyter]`** —
  viz3d renders to a desktop Qt window, so the `[jupyter]` trame/browser stack
  was unused and massively bloated `poetry lock`.
- **Image generation takes an explicit `--size WIDTHxHEIGHT`, not `--ratio`** —
  the fixed `_ASPECT_SIZES` lookup (`1:1`, `3:2`, `16:9`, …) is replaced by a
  free-form pixel size parsed by `image_gen._parse_size()`, so any dimensions
  are allowed (default `1536x1024`, overridable via `GUTENKG_IMAGE_SIZE`). The
  `size=` parameter now flows through `generate`, `generate_via_server`,
  `generate_auto`, the `generate_image`/`corpus_imagine` MCP tools, and
  `serve/image_server.py` (which passed `req.size` straight through instead of
  snapping it to the nearest known ratio). `serve/chat.py` drops its now-unused
  `aspect_ratio` plumbing.
- **Worker genre validation derived from the catalog** — `serve/handler.py`'s
  `_ALL_GENRES` was a hardcoded set (missing `horror`, so filtering the chat by
  it would have been rejected as an unknown corpus). It is now populated from
  `catalog.json` at startup, so every genre in the live corpus is accepted as a
  filter automatically.

### Removed

- **`docker/image_gen.py`** — a diverged fork of `gutenberg_kg/image_gen.py`
  (it still read the old `IMAGE_STEPS` env var and lacked the server/VLM
  paths). `serve/image_server.py` now imports the canonical
  `gutenberg_kg.image_gen`; explicit `steps` passing keeps the served
  behaviour identical.

### Fixed

- **Stale corpus counts across README and `docs/CORPUS.md`** — the badges,
  intro prose, "Corpus at a Glance" table, partnership blurb, and citation
  advertised 230 books / 1.2M nodes / 4.9M edges / 19 genres; the live corpus
  is **241 books / 1,270,591 nodes / 5,094,446 edges / 20 genres**. All
  surfaces are now regenerated from live data.
- **Horror genre silently dropped from generated docs** — `regenerate_corpus_doc.py`
  hardcoded a `GENRE_ORDER`/`GENRE_LABELS` list that never included `horror`,
  so its 16 books were omitted from `docs/CORPUS.md` even on regeneration (and
  Science Fiction had drifted 18 → 13). Added the genre; both lists now cover
  the full corpus.
- **Worker crash-loop on the sqlite-vec bundle** — `docker/Dockerfile` (the
  default compose image) installed only `kgmodule-utils[synthesis]`, but the
  baked bundle now ships a `vectors.sqlite` store, so the handler selected the
  `SqliteVecBackend` and died at startup with
  `SqliteVecBackend requires sqlite-vec`, restart-looping the worker (the chat
  UI reported "Cannot connect to worker"). The image now installs
  `kgmodule-utils[synthesis,sqlite-vec]`, matching `Dockerfile.sqlite`.
- **`pyproject.toml` missing the `sqlite-vec` extra** — same root cause as the
  Docker crash-loop above, but for the package itself: a plain `pip install
  gutenberg-kg` / `poetry install` pulled `kgmodule-utils[synthesis]` without
  `sqlite-vec`, so any non-Docker environment (e.g. the macOS app) reading a
  `vectors.sqlite` bundle hit the same `SqliteVecBackend requires sqlite-vec`
  failure. Now depends on `kgmodule-utils[synthesis,sqlite-vec]`.
- **`diaries` genre missing from ingest reports** — `gutenkg ingest` routes
  `diaries` through a separate DiaryKG pipeline (`ingest_diaries()`) that ran
  *before* the main per-genre loop and dropped its results on the floor, so
  the console summary and saved `reports/ingest_*.md` under-reported "Genres
  processed" (19 instead of 20) and omitted the diary books' node/edge counts
  entirely — even though the diaries built and registered successfully.
  `run_build_diaries()`/`ingest_diaries()` now return per-book results as a
  `GenreSummary` that folds into the same report as every other genre.

---

## [1.8.0] - 2026-07-10

### Added

- **`gutenkg init` command** (`src/gutenberg_kg/cli/cmd_init.py`,
  `src/gutenberg_kg/model_setup.py`) — fetches the local ML models (spaCy +
  embedder) the pipeline needs, run once after cloning + `poetry install`. It
  catches a missing model up front instead of failing mid-run during
  `chunk-diaries` / `ingest` / `build-corpus`. Pass `--check` to report model
  status without downloading. Docker builds don't need it — the image
  pre-downloads the embedder at build time.
- **Corpus browser** — a new "Browse" page (`docker/pages/1_Browse.py`) lets you
  list every book by genre and read it chapter by chapter, reconstructed from
  the DocKG section/chunk nodes already baked into the worker's index (no raw
  corpus text needs to ship in the deployed image). Backed by four new
  `docker/handler.py` ops — `list_genres`, `list_books`, `get_chapters`,
  `get_chapter` — served through the existing `/runsync` endpoint alongside
  search. Streamlit's multi-page auto-discovery means `chat.py` itself needed
  no changes; `docker/Dockerfile` now also copies `docker/pages/` into the image.
- **Synthesis model blocklist** (`docker/chat.py`) — reasoning models (e.g.
  Agents-A1, DeepSeek-R1, gpt-oss) and non-chat utility models (document
  converters, embedders) are now filtered out of the model dropdown, since their
  chain-of-thought prose isn't strippable and truncates RAG answers before the
  actual response.
- **Title/content mismatch detection in `gutenkg audit`** (`src/gutenberg_kg/audit.py`)
  — compares each book's `reference.md` title against the quoted title in its
  auto-generated `## Summary` (sourced from the real fetched text) and flags a
  divergence as an error, catching a wrong Gutenberg ID that silently mislabels
  a whole book. A curated `KNOWN_TITLE_VARIANTS` allowlist (by ebook ID) exempts
  legitimate alternate titles/translations (e.g. *The Quran* / *The Koran*,
  *Faust Part I* / *Faust: Der Tragödie erster Teil*) from being flagged.

### Changed

### Removed

### Fixed

- **Corpus relabel/re-fetch for mislabeled books** surfaced by the new audit
  check — wrong-ID or mismatched entries were replaced with the correct text
  across `ancient-classical`, `biography`, `drama`, `english-literature`,
  `german-literature`, `letters`, `russian-literature`, `science-fiction`, and
  `travel` (e.g. *Oresteia (Aeschylus)* → *The House of Atreus* (Agamemnon,
  Libation Bearers, Furies); *A Journey to Other Worlds (Astor)* → *A Journey in
  Other Worlds: A Romance of the Future*). `corpus/authors/` gained ~40 new
  author pages and `docs/CORPUS.md` was regenerated to match.

---

## [1.7.1] - 2026-07-02

### Added

- **`hf-transfer` dependency** — enables accelerated Hugging Face Hub downloads.
- `analysis/gutenberg_kg_analysis_20260703.md` — PyCodeKG architectural analysis
  snapshot (complexity hotspots, module coupling, docstring coverage) captured
  after the docstring pass below.

### Changed

- **Docstring coverage raised from 67.3% to 95.3%** (PyCodeKG-measured). Added
  Google/NumPy `:param:`/`:return:`-style docstrings to ~100 previously
  undocumented functions and methods across `docker/chat.py`, `docker/handler.py`,
  `docker/image_server.py`, `runpod/build_kg.py`, `runpod/handler.py`, and
  `src/gutenberg_kg/{authors,cmd_snapshot,cmd_status,corpus,genres,gutenberg,
  ingest,mcp_server,viz3d,viz_timeline}.py`. Pure documentation insertions — no
  behavioral changes.
- **`kgdeps` extra** now installs `pycode-kg` instead of the already-core
  `doc-kg`/`diary-kg` pins.

---

## [1.7.0] - 2026-06-24

### Added

- **`src/gutenberg_kg/diary_meta.py`** — shared module for diary slug derivation
  (`diary_slug()`) and static author/title/genre metadata (`DIARY_META`). Both
  handler workers now import from this single source of truth; adding a new diary
  requires editing one file only.
- **`docs/RUNPOD.md`** — comprehensive RunPod serverless deployment guide covering
  the two-image architecture, network volume setup, `push_indices.sh` workflow,
  endpoint configuration, request reference, and corpus update procedure.
- **Hybrid (dense + lexical) retrieval in `docker/handler.py`** — a new FTS5/BM25
  channel (`_open_dockg_store`, `_rrf_fuse`) is fused with cosine kNN via
  reciprocal rank fusion (RRF, `k=60`), recovering exact-term matches the embedder
  buries (e.g. "circles of Hell" → Dante's *Inferno*). Both channels honour the
  same genre/content-kind scope, and the semantic floor is now gauged against the
  best *dense* hit only. Degrades gracefully to pure dense ranking when a corpus
  carries no `nodes_fts` index.

### Changed

- **`doc-kg` dependency floor raised to `>=0.16.0`** across all dependency groups
  (`dependencies`, `kgdeps`, `full`, `all`) in `pyproject.toml`, ensuring the
  hybrid FTS5/BM25 lexical-retrieval support is present in the installed doc_kg.
- **Consolidated `build-corpus` no longer discovers SIMILAR_TO edges by default.**
  `BuildCorpusOptions.discover_similar` now defaults to `False`, and the CLI flag
  flipped from opt-out `--no-similar` to an opt-in `--similar/--no-similar` pair
  (default `--no-similar`). The served `docker/handler.py` is semantic-first
  (dense cosine + BM25 RRF) and never traverses the edges table, so the ~800k
  SIMILAR_TO edges a full build produced (245 books × ~2.8k) were pure dead weight
  in the shipped `graph.sqlite`. The cap-8 SIMILAR_TO retrieval gains apply only to
  `DocKG.query()`'s hop-expansion path — per-book `gutenkg ingest` still builds
  cap-8 edges for viz3d arcs and hop queries. Pass `--similar` to opt a consolidated
  bundle back in.
- **README restructured** — Docker local app (`make build-corpus → make build →
  make up → localhost:8501`) promoted to the primary quick-start path; CLI demoted
  to developer/power-user section; RunPod section removed (see `docs/RUNPOD.md`).
- **`runpod/handler.py` rewritten** to use the same direct LanceDB cosine-search
  path as `docker/handler.py` (no KGRAG orchestrator), adding DiaryKG support and
  eliminating the startup hang on large corpora.
- **`runpod/push_indices.sh`** — fixed source path from repo-root `.dockg/` (the
  project documentation KG) to `bundles/gutenberg-all/` (the literary corpus
  bundle); destination corrected to `/workspace/gutenberg_kg/` to match handler
  expectations.
- **`runpod/test_local.py`** — symlink target fixed from repo root to
  `bundles/gutenberg-all/`; added clear error if bundle does not exist.
- **`runpod/requirements.txt`** — pinned to `doc-kg>=0.15.8`, `diary-kg>=0.93.2`,
  `kgmodule-utils>=0.4.3` to match the docker stack.
- **`docker/Dockerfile` installs the local repo package** (`pip install .` of
  `pyproject.toml` + `src/gutenberg_kg`) instead of hot-copying a single
  `image_gen.py` over the PyPI install, so runtime imports always match the
  checkout being built.
- **`src/gutenberg_kg/build_corpus.py` embed path is device-aware** — CPU now
  fans out across `cpu_count/2` worker processes (`.json` cache → doc_kg's
  multi-process `CorpusEmbedder`, with `KG_EMBED_DEVICE=cpu` pinned so workers
  don't each grab the GPU and OOM), while MPS/CUDA keep the single-process
  streaming (`.jsonl`) path. The startup banner reports the resolved mode.

### Removed

- **Mislabeled / duplicate Dante editions in `corpus/world-literature/`** — the
  three entries split across translation fragments were consolidated: *Paradiso*
  → **The Divine Comedy (Cary)**, *Inferno* → **The Divine Comedy (Longfellow)**,
  and the duplicate *Purgatorio* directory dropped.

### Fixed

- **`build-corpus --embed-device auto` now resolves to CPU, not MPS.** The full
  consolidated build embeds 700k+ nodes, and MPS single-process streaming OOMs on
  Apple's unified-memory watermark (`other allocations: ~80 GiB` partway through
  the pass). `auto` now picks the reliable parallel-CPU path; pass
  `--embed-device mps` explicitly only for a small corpus that fits in GPU memory.
- **FTS5 lexical index now rebuilt over the full consolidated graph** at the end
  of `run_build_corpus` (`store.rebuild_fts`), so the handler's hybrid retrieval
  reliably activates instead of depending on the per-strategy-group rebuild; an
  absent `nodes_fts` silently degraded retrieval to dense-only.

---

## [1.6.0] - 2026-06-10

### Added

- **`scripts/check_standard_queries.py`** — a validation harness that runs the
  eight standard chat queries (one per genre plus a diary) against a live worker
  and asserts each returns at least one hit, printing the top results and scores.
- **`full` install extra (recommended)** — installs everything except dev tooling
  (kgdeps + viz + viz3d + mcp) in one step: `pip install -e ".[full]"` or
  `poetry install --extras "full"`.
- **`docs/INSTALLATION.md`** — full prerequisites, platform notes, the complete
  environment-variable reference, and troubleshooting.
- **`docs/CHAT_UI.md`** — walkthrough of the Streamlit *Knowledge Press* chat UI:
  search scopes, controls, synthesis providers, corpus-grounded image rendering,
  and troubleshooting.
- **README** — a `Requirements` table plus split `Quick Start — CLI` and
  `Quick Start — Docker` sections covering the full
  `make build-corpus → build → up → query` flow.
- **MCP servers** — `pycodekg` and `dockg` entries in `.mcp.json` for in-repo
  knowledge-graph tooling.

### Changed

- **Hybrid-retrieval stack pinned to `doc-kg==0.15.8` and `diary-kg==0.93.2`**,
  aligned across the `pyproject.toml` floors, `poetry.lock`, and the
  `docker/Dockerfile` `DOC_KG_VERSION` / `DIARY_KG_VERSION` args. These carry the
  FTS5/BM25 lexical channel + reciprocal-rank fusion that fixes exact-phrase
  queries (e.g. "pillar of salt") for both the book and diary corpora. Previously
  the lock floated below the Docker pins, so `poetry install` silently downgraded
  local dev to an older retrieval stack than the image shipped.
- `poetry.lock` refreshed for the new `full` extra and the pinned KG dependencies.
- `.gitignore` now excludes the local `.mcp.json` (developer-specific server paths).
- **`kgmodule-utils` bumped to `0.4.3`** (pyproject floor, `poetry.lock`, Docker
  `KGMODULE_UTILS_VERSION`, and `docker-compose.yml`) for the image-size fix below.
- **Worker retrieval is now semantic-first** (`docker/handler.py`). Book/genre/
  diary/`all` queries rank chunks by their own cosine distance via a direct
  LanceDB search (`metric("cosine")`, content-kind/genre/`reference.md` filters
  pushed into a pre-filter) instead of `DocKG.query()`'s graph-hop expansion.
  Diaries get the same treatment across their per-book DiaryKG vector tables, so
  the `all` corpus ranks both collections on one comparable scale. The KGRAG
  orchestrator is no longer on the query path. Clean passage text and diary
  timestamps are hydrated from SQLite (the LanceDB `text` column holds prefixed
  embed-text, not the clean passage).

### Removed

- **KGRAG orchestrator from the worker query path** — `handler.py` no longer
  initialises `KGRAG` or routes queries through `query`/`query_corpus`; retrieval
  is served directly from the LanceDB tables (see semantic-first change above).

### Fixed

- **Named-book queries returned zero or wrong hits** (e.g. "What does the Quran
  say about Moses?" surfaced *The Three Musketeers* / *Confucius* and no Quran
  passages, failing the genre check). Root cause: `DocKG.query()`'s hop-1
  expansion made every chunk inherit its seed's distance, collapsing each book
  into a flat score plateau and burying the true top matches below `max_nodes`.
  The semantic-first path ranks each chunk on its own cosine score, so all eight
  standard genre queries now return the correct book on top.
- **`all` corpus surfaced diaries above better book matches** — diary hits came
  through the orchestrator's flat-plateau scoring (~0.88) and out-sorted true
  cosine book scores. Both corpora now share the cosine scale, so books rank
  correctly (e.g. Plato's *Republic* tops a justice query; diaries fall to ~0.62).
- **Image Resolution selector was inert** — the chat UI's Resolution choice
  (Preview / Standard / Full) was displayed in the caption but never sent to the
  image backend, so every render came back at 1536×1024 regardless of selection.
  The selected pixel size is now threaded end-to-end (chat → worker `imagine`
  op → `ImageSynthesizer`) via a new `size` parameter, honored by the mflux
  local and serve backends.

---

## [1.5.0] - 2026-06-08

### Fixed

- **8 corpus books contained completely wrong text due to bad Gutenberg IDs** — catalog
  files held incorrect PG IDs that caused `gutenkg download` to fetch entirely different
  books. Affected titles:

  | Book | Wrong ID (fetched) | Correct ID |
  |---|---|---|
  | Flatland (Abbott) | 11 (Alice in Wonderland) | 201 |
  | A Princess of Mars (Burroughs) | 10662 (The Night Land) | 62 |
  | At the Earth's Core (Burroughs) | 62 (mislabeled; was Princess of Mars) | 123 |
  | The First Men in the Moon (Wells) | 18857 (Journey to Centre of Earth) | 1013 |
  | The Food of the Gods (Wells) | 1635 (Ion, Plato) | 11696 |
  | The Sea-Wolf (London) | 1608 (La Dame aux Camélias) | 1074 |
  | Germinal (Zola) | 5765 (Insectivorous Plants, Darwin) | 56528 |
  | On the Eve (Turgenev) | 11571 (Mr. Punch's History of WWI) | 6902 |

  All 5 catalog files corrected (`science-fiction.txt`, `science-fiction-additions.txt`,
  `american-literature.txt`, `french-literature.txt`, `russian-literature.txt`). Books
  re-downloaded with correct IDs; stale `.dockg/` per-book indices wiped and rebuilt via
  `gutenkg ingest` across all 4 affected genres (8 rebuilt, 59 skipped, 0 failed).

- **`scripts/regenerate_corpus_doc.py`** — refactored `main()` to extract `_collect_rows()`
  and `_render()` helpers; narrowed `except Exception` to `except ImportError` in
  `_gutenkg_version()`; fixed `import-outside-toplevel` lint suppression comment.

- **`docs/CORPUS.md`** — regenerated with provenance block (script, version, timestamp,
  host, elapsed time) at top and as an HTML comment at the bottom.

### Added

- **`gutenkg imagine --endpoint` option** — new CLI flag to specify the image
  server base URL at runtime. Falls back to `GUTENKG_IMAGE_ENDPOINT` env var;
  raises `UsageError` if neither is set.

### Changed

- **`imagine-local` extra removed** — `mflux` and its heavy ML dependencies
  (accelerate, mlx, sentencepiece, opencv-python, piexif, twine, etc.) have
  been dropped from `pyproject.toml` and `poetry.lock`. Local Apple Silicon
  generation was incompatible with the KG embeddings `transformers<4.57` pin.
  Image generation now exclusively targets the `mflux-serve` HTTP endpoint.

- **`gutenkg imagine` now requires an HTTP endpoint** — `cmd_imagine.py`
  replaces the local `image_gen.generate()` call with
  `image_gen.generate_via_server(server_url=endpoint, …)`. The previous
  `mflux` import fallback (with `sys.exit(1)`) is removed.

- **`GUTENKG_IMAGE_ENDPOINT` is now the canonical image endpoint env var** —
  `docker/.env.example` and `docker/docker-compose.yml` updated; `IMAGE_ENDPOINT`
  kept as a backward-compatible alias in Compose so existing deployments are
  unaffected.

- **`kg-rag` dependency moved from GitHub source to PyPI** — `pyproject.toml`
  now pins `kg-rag>=0.9.1` from PyPI; the `git+https://github.com/…` source
  reference is removed. `poetry.lock` updated accordingly.

- **Makefile: `start` added as alias for `up`** — `make start` and `make up`
  both launch the worker + chat Docker stack.

- **README install instructions simplified** — `pip install -e ".[imagine]"` is
  now the correct incantation; references to the removed `imagine-local` extra
  have been removed.

- **`.gitignore`: `.vscode/` excluded** — IDE settings directory added to the
  ignore list so editor-local configs are no longer tracked.

- **`.vscode/settings.json`: pytest args simplified** — removed `--tb=short`
  from `python.testing.pytestArgs`.

---

### Added

- **`kgmodule-utils[synthesis]` integration (v0.4.2)** — both `docker/handler.py`
  and `runpod/handler.py` now delegate synthesis and image generation to `kg_utils`
  rather than maintaining inline implementations:
  - `kg_utils.synthesis.TextSynthesizer` / `text_synthesizer_from_env()` — LLM text
    synthesis (`list_models`, `synthesize_rag`, `rewrite_for_image`) across oMLX,
    Ollama, and OpenAI backends; replaces inline `_synthesize()` / `_list_models()`.
  - `kg_utils.synthesis.ImageSynthesizer` / `image_synthesizer_from_env()` — image
    generation proxy (mflux-serve HTTP); replaces inline `_imagine()`.
  - `kg_utils.retrieval.hit_to_dict` + `attach_content_by_sqlite` — shared hit
    serialization and SQLite content-fetching; deduplicates code across both handlers.
  - `kg_utils.worker.WorkerClient` — HTTP client abstraction used by `chat.py`
    for `query`, `rewrite`, `imagine`, and `list_models`; replaces ad-hoc `httpx`
    calls and inline JSON error parsing.
  - `kg_utils.worker.handle_aux_ops` — dispatches `op=models` and `op=imagine`
    requests in the Docker handler.

- **Multi-provider synthesis** — chat UI sidebar shows a "Provider" dropdown
  (oMLX / Ollama / OpenAI) when synthesis is enabled. The selected backend is
  forwarded to the worker on every `query`, `rewrite`, and `imagine` call.
  Per-request backend routing in `handler.py` via `_synth_for_backend()` /
  `_image_for_backend()`.

- **`OLLAMA_ENDPOINT` and `OPENAI_API_KEY` env vars** — added to
  `docker/.env.example` and `docker/docker-compose.yml`. `OLLAMA_ENDPOINT`
  defaults to `http://host.docker.internal:11434/v1`; `OPENAI_API_KEY` empty
  by default.

- **`imagine-local` optional-dependency group** — `mflux>=0.17.5` split out from
  the `imagine` extra to avoid version conflicts between mflux (`transformers>=5.x`)
  and KG embeddings (`<4.57`). Install with `pip install -e ".[imagine,imagine-local]"`.

- **`docker/requirements-image.txt`** — new isolated requirements file for the
  mflux image server, used by `make image-server` to populate `.venv-image`.

- **`scripts/test_synthesis.py`** — standalone smoke test for `kg_utils.synthesis`
  backends. Tests `list_models`, `synthesize_rag`, and `rewrite_for_image` across
  oMLX (env default), Ollama, and OpenAI independently; connection failures are
  reported and the script continues to the next backend.

- **`docs/KG_UTILS_EXTRACTION_PLAN.md`** — design document for the `kg_utils`
  synthesis/retrieval/worker extraction: module layout, interface contracts, and
  migration plan.

- **`docker/image_gen.py` — standalone image generation module in Docker** — new
  file copied directly into `/app/image_gen.py` inside the container (no
  `gutenberg_kg` package import required). Provides four entry points:
  - `generate()` — local Flux2Klein generation on Apple Silicon via mflux.
  - `generate_via_server()` — HTTP client for a running mflux-serve instance;
    requires only `httpx` + `pillow`, safe from Linux containers.
  - `generate_auto()` — resolves server URL from `IMAGE_ENDPOINT` env var,
    falls back to local generation.
  - `vlm_rewrite()` — rewrites historical corpus text into a visual image-generation
    prompt via an OpenAI-compatible VLM; strips `<think>` blocks before returning.

- **RunPod handler: `corpus` routing** — `handler()` now accepts a `corpus` field
  (`all`, `gutenberg`, or any registered genre slug). Genre queries apply 6× query
  expansion and post-filter by genre tag from the enriched catalog, matching the
  docker handler behavior.

- **RunPod handler: `op=models` operation** — pass `{"input": {"op": "models"}}`
  to list models available at the configured vLLM endpoint without running a query.

- **RunPod handler: `HANDLER_SECRET` authentication** — optional shared secret; when
  `HANDLER_SECRET` is set, all requests must include `{"secret": "<value>"}`.

- **RunPod handler: `_attach_content()` and `_enrich_catalog()`** — post-processing
  pipeline attaches full node text from SQLite (by `node_id`) and joins
  author/title/genre from `catalog.json` onto each hit before synthesis.

- **RunPod handler: `_load_catalog()`** — loads `catalog.json` sidecar at startup
  for O(1) metadata enrichment on every request.

- **RunPod handler: `SYNTH_MAX_K` env var** — caps passages fed to synthesis
  (default 12), preventing context-window overflows for large `k` queries.

- **RunPod handler: timing fields in response** — `search_ms` and `synthesis_ms`
  added to every response payload.

- **Chat UI: global resolution control** — sidebar "Image" section with a
  Preview / Standard / Full selector (replacing the per-result inline aspect-ratio
  selectbox). Each tier maps six aspect ratios to pixel dimensions
  (Preview ~768 px wide, Standard ~1152 px wide, Full ~1536 px wide).

- **Chat UI: timing display** — `search_ms`, `synthesis_ms`, VLM rewrite latency,
  and image generation latency are shown in captions so pipeline bottlenecks are
  immediately visible.

- **`.env.example`: oMLX and Ollama setup instructions** — rewritten with
  step-by-step sections for the two recommended local LLM backends (oMLX on Apple
  Silicon and Ollama cross-platform), including port notes and API-key guidance.

### Changed

- **`docker/image_gen.py` simplified** — `vlm_rewrite()`, `generate_via_server()`,
  and `generate_auto()` removed; those paths now live in `kg_utils.synthesis`.
  The module is now local Apple Silicon generation only (`generate()` via mflux),
  used exclusively by `docker/image_server.py`.

- **`make image-server`** — now creates an isolated `.venv-image` virtual environment
  and installs `docker/requirements-image.txt` before starting `image_server.py`,
  preventing mflux/transformers version conflicts with the main project venv.

- **Chat UI: Save/Render buttons moved to sidebar** — "💾 Save result" and
  "🎨 Render response" now operate on the most recent result from the sidebar
  rather than appearing inline per result card. Image generation and VLM rewrite
  route through `_imagine_via_worker()` and `_rewrite_via_worker()` (no direct
  `image_gen` or `openai` imports in `chat.py`).

- **`VLLM_ENDPOINT_URL` default now includes `/v1` suffix** — updated in
  `docker/.env.example` and `docker/docker-compose.yml`
  (`http://host.docker.internal:8080` → `http://host.docker.internal:8080/v1`).

- **`kgmodule-utils` bumped to `[synthesis]>=0.4.2`** — `pyproject.toml`
  dependency updated from `>=0.2.4` (no extras) to enable `kg_utils.synthesis`,
  `kg_utils.retrieval`, and `kg_utils.worker`. Build arg
  `KGMODULE_UTILS_VERSION: 0.4.2` added to `docker-compose.yml`.

- **`.gitignore` streamlined** — removed framework-specific boilerplate (Django,
  Flask, Scrapy, PyBuilder, Celery, SageMath, pixi, Marimo, LaTeX, Cursor,
  Abstra). Added `.claude/` and `.venv**` to project-local excludes.

- **`docker/Dockerfile`** — `COPY docker/image_gen.py /app/image_gen.py` added so
  the standalone module is available at `/app/image_gen.py` inside the container.
  `chat.py` and `image_server.py` both import it via a `sys.path` insert rather
  than the `gutenberg_kg` package.

- **`IMAGE_ENDPOINT` env var standardised** — renamed from `GUTENKG_IMAGE_ENDPOINT`
  across `docker/chat.py`, `docker/docker-compose.yml`, `docker/handler.py`, and
  the `.env.example`. `IMAGE_STEPS` (not `GUTENKG_IMAGE_STEPS`) is now the
  canonical name in `image_server.py` as well.

- **`docker-compose.yml`: `extra_hosts` added** — `host.docker.internal:host-gateway`
  added to both `gutenberg-worker` and `gutenberg-chat` services so host services
  (oMLX on :8080, mflux-serve on :8090) are reachable from inside the container on
  Linux Docker hosts.

- **Default synthesis model updated** — `Qwen3-8B-MLX-4bit` → `Qwen3-4B-Instruct-2507-MLX-8bit`
  in `docker/handler.py`, `docker/docker-compose.yml`, and `docker/.env.example`.

- **RunPod handler `_synthesize()` reworked** — uses full node content instead of
  summaries; builds richer context headers (genre | author | title); applies
  `SYNTH_MAX_K` cap; supports per-request `model` override; disables thinking mode
  (`think: false`, `enable_thinking: false`); strips `<think>` blocks from output;
  uses `VLLM_API_KEY` (falling back to `RUNPOD_API_KEY`); returns `None` on error
  instead of raising.

- **RunPod handler: `RUNPOD_API_KEY` → `VLLM_API_KEY`** — module-level constant
  renamed; legacy `RUNPOD_API_KEY` env var retained as fallback for backward compat.

- **`runpod/test_local.py`** — `_add_sibling_src_to_path()` helper auto-discovers
  sibling `kgrag/src` trees so the smoke test works outside Docker. Added
  `op=models` and invalid-corpus test cases. Import error surfaces a clear message
  with `pip install` hints.

### Fixed

- **Chat UI `_query_worker()` error parsing** — error responses from the worker may
  carry `{"error": "<json-string>"}` or `{"error": {...}}`. Parser now handles both
  forms (JSON-decode string first, then fall through to dict extraction), preventing
  an `AttributeError: 'str' object has no attribute 'get'` crash on worker errors.

### Added

- **`scripts/bench_synthesis.py` — synthesis latency benchmark** — standalone script
  that hits the RunPod handler's `/runsync` endpoint with `synthesize=true` and
  reports per-query `search_ms`, `synthesis_ms`, and wall-clock time with aggregate
  stats (avg/min/max) and answer length.

- **`IMAGE_STEPS` env var — configurable image inference steps** — replaces the
  hardcoded default of 4 steps in `docker/handler.py`, `docker/image_server.py`,
  and `docker/chat.py`. Propagated through `docker-compose.yml` (`IMAGE_STEPS: ${IMAGE_STEPS:-4}`)
  on both the worker and chat services. Documented in `.env.example` and `.env`.
  - `image_server.py`: `ImageGenRequest` gains `num_inference_steps` field; passed
    to `image_gen.generate()`, falling back to `GUTENKG_IMAGE_STEPS`.
  - `chat.py`: reads `IMAGE_STEPS` and forwards `num_inference_steps` in every
    `/v1/images/generations` POST to the image server.
  - `handler.py`: `IMAGE_STEPS` module-level constant used as default in `_imagine`.

### Added

- **`gutenkg imagine` — corpus-grounded image generation CLI** — new subcommand
  (`src/gutenberg_kg/cli/cmd_imagine.py`) that generates images from a text prompt
  or from corpus content retrieved via DocKG / DiaryKG.
  - `gutenkg imagine "prompt"` — direct text-to-image via local FLUX.2-Klein (MLX).
  - `gutenkg imagine --query "great fire" --book pepys` — retrieves relevant diary
    chunks, rewrites them into a visual scene description via a local VLM (OpenAI-
    compatible, default Qwen3), then generates the image.
  - `--ratio` (default `3:2`), `--seed`, `--steps` (default 4), `--output`, and
    `--open/--no-open` flags round out the options.
  - `--corpus-only` dumps retrieved corpus text without generating; `--no-vlm` skips
    the rewrite step (corpus text passed directly to FLUX).
  - Falls back to the prose `bundles/gutenberg-all/.dockg` bundle if no diary KG
    matches the query.

- **`src/gutenberg_kg/image_gen.py` — image generation library** — module wrapping
  FLUX.2-Klein (mflux / MLX) with three call paths:
  - `generate()` — local generation on Apple Silicon; caches the loaded model
    between calls.
  - `generate_via_server()` — HTTP client for a running `mflux-serve` instance;
    requires only `httpx` + `pillow`, safe from Linux containers.
  - `generate_auto()` — resolves server URL from `GUTENKG_IMAGE_ENDPOINT` env var
    and falls back to local generation.
  - `vlm_rewrite()` — rewrites historical corpus text into a visual image-generation
    prompt via an OpenAI-compatible local VLM; strips `<think>` blocks before
    returning the cleaned prompt.
  - Controlled via `GUTENKG_IMAGE_MODEL`, `GUTENKG_IMAGE_STEPS`, and
    `GUTENKG_IMAGE_ENDPOINT` environment variables.

- **`src/gutenberg_kg/mcp_server.py` — GutenbergKG MCP server** — FastMCP server
  (`gutenkg-mcp` entry point) exposing two tools for Claude Code / Cursor:
  - `generate_image(prompt, aspect_ratio, seed, steps)` — direct text-to-image.
  - `corpus_imagine(query, book, extra_prompt, aspect_ratio, seed, steps)` — corpus
    retrieval + VLM rewrite + image generation in one MCP call.
  Auto-compresses output to JPEG if the PNG exceeds the 5 MB MCP transport limit.

- **`docker/image_server.py` — in-process FLUX image generation server** — thin
  FastAPI wrapper around `image_gen.generate()` that pre-loads the Flux2Klein model
  at startup and keeps it resident between requests. Exposes
  `GET /v1/models` and `POST /v1/images/generations` (OpenAI Images API shape).
  Runs on `:8090` by default; configured via `GUTENKG_IMAGE_MODEL`,
  `GUTENKG_IMAGE_STEPS`, `MFLUX_SERVER_HOST`, and `MFLUX_SERVER_PORT`.

- **`.mcp.json` — project MCP configuration** — declares the `gutenkg` and
  `paperbanana` MCP servers for Claude Code / Cursor; wires `GUTENKG_IMAGE_MODEL`,
  `GUTENKG_IMAGE_STEPS`, VLM provider, and image provider environment variables so
  both servers pick up the correct local endpoints without further user config.

- **`imagine` optional-dependency group** — `mflux>=0.9.0`, `fastmcp>=2.0`, and
  `structlog>=24.0` grouped under `[project.optional-dependencies] imagine`; install
  with `pip install -e ".[imagine]"` or `poetry install --extras "imagine"`. Added
  to `all`.

### Changed

- **`diary-kg` promoted to a core dependency** — `diary-kg>=0.92.6` added to
  `[project.dependencies]`; was previously only in the `kgdeps` extra. Also added
  to `kgdeps` and `all` extras for completeness.

- **`gutenkg-mcp` entry point added** — `pyproject.toml` now registers
  `gutenkg-mcp = "gutenberg_kg.mcp_server:main"` alongside `gutenkg`.

- **`tool.pycodekg.include` extended** — `docker` directory added to the PyCodeKG
  source-scan list so `image_server.py` and other Docker utilities are indexed in
  the code KG.

- **Makefile — image server and `up` targets** — added `IMAGE_SERVER = http://localhost:8090`
  variable, `image-server` target (starts `docker/image_server.py` on `:8090`), and
  `up` target (starts worker + image server + chat UI together). Workflow comment
  block updated to list all entry points.

- **Docker stack updated for image generation** — `docker/Dockerfile`,
  `docker/handler.py`, `docker/chat.py`, and `docker/docker-compose.yml` updated to
  wire the image server into the standalone deployment stack and route image
  generation requests through the handler.

- **Documentation refreshed** — `docs/CHEATSHEET.md`, `docs/DIARY_INGEST_HANDOFF.md`,
  `docs/ingestion-pipeline.md`, and `README.md` updated to document the `imagine`
  command, MCP server setup, and image server workflow.

### Added

- **`gutenkg build-corpus` — consolidated single-index builder** — new subcommand
  that walks the entire `corpus/` tree once and writes a *single* DocKG
  (`graph.sqlite` + `lancedb` + `catalog.json`) to the gitignored
  `bundles/<name>/.dockg/`, rather than the per-book federated indices that
  `ingest` builds. This is the artifact intended for a standalone "pull-and-run"
  Docker image.
  - `--genre` (repeatable) builds a subset (`gutenberg-<genre>`); default is all
    18 genres (`gutenberg-all`). `--output` overrides the bundle name.
  - The walk stays rooted at `corpus/` (subset selection is done via directory
    exclude), so every node's `file_path` stays genre-prefixed — **genre is
    recoverable at query time with no schema change**. `authors/`, `diaries/`,
    and DocKG `SKIP_DIRS` are pruned.
  - A `catalog.json` sidecar maps `<genre>/<book>` → author, title, Gutenberg ID,
    and author dates (parsed from each book's `reference.md` via
    `authors.parse_reference`), letting a handler join author/title onto a hit by
    its `file_path` prefix. Front-matter is already tagged `content_type='reference'`
    for query-time filtering.
  - `--similar-k` (default 8) caps SIMILAR_TO out-edges per chunk; `--no-similar`
    disables discovery — preventing the unbounded edge blow-up of an unconfigured
    corpus-wide build. `--workers`, `--dry-run`, and `--quiet` round out the flags.

- **42 corpus texts across 5 new genres** — biography, drama, letters,
  natural-history, and travel. Each title is stored as a Markdown-converted
  `.md` file plus a `reference.md` metadata stub.

  | Genre | Count | Notable titles |
  |---|---|---|
  | `biography` | 11 | Franklin, Douglass, Rousseau, Augustine, Grant Vol. 1, Henry Adams, Boswell's Johnson |
  | `drama` | 11 | Ibsen (3), Marlowe (2), Shaw (2), Chekhov (2), Wilde, Webster |
  | `letters` | 7 | Byron, Keats, Pliny, Chesterfield, Voltaire, Montagu |
  | `natural-history` | 7 | Darwin × 3 (Origin, Descent, Beagle), Huxley, Faraday, Wallace |
  | `travel` | 6 | Twain, Marco Polo, Isabella Bird, Mungo Park, Dana, Melville |

- **Two-pane Rich display for `gutenkg ingest`** — progress bar (top) and live
  scrolling build log (bottom) replace flat terminal output during corpus builds.
  Uses OS-level `os.dup2` stdout redirect so all output — including Rich `Console()`
  instances inside doc_kg — is captured into the log panel. The progress bar uses a
  yellow colour scheme for accessibility. Refreshes at 4 Hz.

- **`--quiet` flag for `gutenkg ingest`** — suppresses per-book DocKG build output
  (parsing, embedding, and indexing progress bars) while keeping the two-pane overall
  display. Wired through `IngestOptions`, `build_dockg()`, and all three `DocKG` build
  phases (`build_graph`, `build_embeddings`, `build_index_from_cache`).

### Changed

- **`gutenkg ingest` status icons** — replaced double-width Unicode emoji (`✅`, `⚪`,
  `⚠️`) in the job summary box with ASCII tokens (`[ok]`, `[~]`, `[!]`) to prevent
  column misalignment in fixed-width terminal output.

- **`rich` promoted to a core dependency** — `rich>=13.0.0` added to
  `[project.dependencies]`. It was already imported by `gutenkg ingest`'s two-pane
  display but only present transitively.

- **`doc-kg` minimum version raised to 0.15.5** — 0.15.5 is the first release
  that exposes `similar_max_degree` through `DocKG.build_index_from_cache` and
  `DocKG.build_index`; earlier versions silently drop the cap.

- **`docker/handler.py` diary filter** — `corpus=diary` routing added.
  Queries with `corpus=diary` filter results to diary KGs (excluding the main
  `gutenberg` DocKG), with 6× query expansion matching the existing
  `genre_filter` behaviour. Diary result cards now include the diary slug from
  a `_DIARY_META` lookup so the client can display the source diary title.

- **`GENRE_STRATEGY` cleared for sacred-texts** — removed `{"sacred-texts":
  "verse"}` from `build_corpus.py`. Only the KJV Bible (ID 10) uses `N:M`
  chapter:verse format; `VerseChunker` auto-detects it via the >10%-line heuristic.
  All other sacred texts (Quran, Dhammapada, Bhagavad Gita, Tao Te Ching,
  Upanishads, Analects) are prose translations with no verse markers and should use
  semantic chunking. Forcing verse strategy on them produced malformed chunks.

- **README refreshed to v1.4.0** — version badge, corpus totals (245 books /
  18 genres / 1.24M nodes / 5.32M edges), the per-genre table, and the citation
  metadata updated to reflect the expanded corpus.

### Added

- **Standalone Docker image** (`docker/`) — self-contained RunPod/Docker worker
  that bakes the pre-built `bundles/gutenberg-all/` corpus into the image so it
  starts without any network access or corpus build step at runtime.
  - `docker/Dockerfile` — extends `egsuchanek/kgrag-worker` with `doc-kg`,
    `diary-kg`, pre-downloaded `BAAI/bge-small-en-v1.5`, and `HF_HUB_OFFLINE=1`
    so HuggingFace is never reached at inference time.
  - `docker/handler.py` — RunPod/FastAPI handler that registers the consolidated
    DocKG (245 books) and 4 DiaryKG indices on startup; routes `/runsync` and
    `/runsync/query` with optional synthesis via an OpenAI-compatible endpoint.
  - `docker/chat.py` — Streamlit chat UI (The Knowledge Press) wired to the
    worker; genre-filter sidebar, suggested queries, result cards with relevance
    scores, and optional LLM synthesis.
  - `docker/docker-compose.yml` — `gutenberg-worker` service plus optional
    `--profile chat` for the Streamlit UI.
  - `docker/.env.example` — template for `HANDLER_SECRET`, `VLLM_ENDPOINT_URL`,
    `VLLM_MODEL`, and `VLLM_API_KEY`.
  - `Makefile` — `build-corpus / build / run / chat / stop / query / logs`
    targets for the full build-then-run workflow.

- **`gutenkg build-diaries` — diary DocKG index builder** — new subcommand
  (`src/gutenberg_kg/build_diaries.py` + `cli/cmd_build_diaries.py`) that
  builds `.diarykg/` DocKG indices for diary corpora under `corpus/diaries/`.
  Prerequisites the `gutenkg build-corpus` bundle stage, which copies these
  indices verbatim.
  - `--diary NAME` (repeatable) builds a subset; default is all discovered
    diary directories. Must match an exact subdirectory name under
    `corpus/diaries/`.
  - Build flags fixed to match the Docker image: `sentence_group` chunking,
    `--no-similar` (chronologically dense entries produce SIMILAR_TO noise),
    `BAAI/bge-small-en-v1.5` embedding model.
  - Skips diaries with an existing `.diarykg/graph.sqlite`; use `--force` to
    rebuild. `--workers`, `--dry-run`, and `--quiet` match the `ingest` flags.

- **`docs/DIARY_INGEST_HANDOFF.md`** — comprehensive diary ingestion reference
  documenting the `.diary/` chunk format (YAML frontmatter with `timestamp`,
  `category`, `topics`), concrete `dockg build` commands for all four diaries
  (Pepys, Evelyn Vol 1 & 2, Boswell Hebrides), expected node/edge counts, how
  `bundle_diaries()` picks up indices, handler slug derivation, and a
  troubleshooting table. Serves as the handoff document for Docker build agents
  that need to pre-build diary indices from scratch.

- **`gutenberg-diaries` in `GENRE_LABELS`** — diaries are registered as a KG
  corpus but are not in `genres.json` / `ALL_GENRES` (they are built by
  DiaryKG, not the standard Gutenberg pipeline).  Adding the label explicitly
  means `gutenkg status` and snapshot commands show the diary corpus correctly.

### Removed

- **`handoff.md`** — removed stale top-level handoff notes.

### Fixed

- **SIMILAR_TO edge hub-chunk explosion** — `similar_max_degree` was silently
  dropped before reaching the BLAS matmul in `_discover_similar_edges` because
  neither `DocKG.build_index_from_cache` nor `DocKG.build_index` accepted the
  parameter.  Result: uncapped edges produced hub chunks with degree 100+
  (max observed: 111 in Pride and Prejudice), inflating `_semantic_rank_boost`
  to 88× and drowning topical/entity signals.  Fix: wired `similar_max_degree`
  through the full `kg.py` API chain; `gutenkg ingest` now defaults to 8 (the
  evaluated cap); `build-corpus` inherits the same default via
  `BuildCorpusOptions.similar_max_degree`.  Re-evaluated on 12 books / 34
  labeled queries: nDCG +10.3%, MRR +3.4%, Recall +17.7% vs no-SIMILAR baseline
  (previous memory entry of +5.6% was measured against the uncapped bug).
  Requires `doc-kg>=0.15.5`.

- **`gutenkg status` / `snapshot save` under-reporting corpus** — `GENRE_LABELS`
  in `corpus.py` was a hardcoded dict missing all 5 new genres; both commands
  silently reported 203 books / 1,017,563 nodes / 4,427,515 edges instead of the
  correct 245 / 1,236,169 / 5,321,000. Fixed by making `GENRE_LABELS` dynamic:
  it is now built from `genres.ALL_GENRES` (sourced from `corpus/genres.json`),
  so new genres registered via `gutenkg genres add` are automatically visible
  to `status` and `snapshot` without any code change.

- **Three wrong Gutenberg IDs in `science-fiction` catalogs** — wrong texts were
  being downloaded and indexed:
  - *The Lost World*: `29808` → `139`
  - *The Gods of Mars*: `364` → `64`
  - *Pellucidar*: `4358` → `605`

- **RunPod build pod prefers curated catalog files** — `runpod/build_kg.py` now
  checks for `scripts/catalogs/<genre>.txt` before falling back to
  `fetch-genre --max-results 200`, so pod corpora match the local curated set.

- **Sacred-texts catalog corrections** — two corpus entries were wrong and one
  needed a translator label fix:
  - ID 1097 (labelled "Torah / Tanakh") actually downloaded *Mrs. Warren's
    Profession* by George Bernard Shaw — a catalog ID collision. Replaced with
    Dhammapada (ID 2017, F. Max Müller translation), the canonical Buddhist
    wisdom text.
  - ID 2800 (labelled "Quran — Yusuf Ali translation") is the Rodwell
    translation; label corrected to "The Quran (Rodwell translation)".
  - Both corpus folders deleted and re-downloaded with correct content and
    labels; `scripts/catalogs/sacred-texts.txt` updated accordingly.
  - `scripts/catalogs/ancient-classical.txt` comment clarified: Bible KJV (#10)
    lives in sacred-texts, not ancient-classical.

- **`docker/chat` profile missing Python dependencies** — `make chat` failed
  with `exec: "streamlit": executable file not found` because `streamlit` and
  `httpx` (imported by `chat.py`) were absent from the Dockerfile pip install
  line. Both added; image must be rebuilt with `make build`.

---

## [1.3.0] - 2026-05-16

### Added

- **`gutenkg snapshot prune`** — new subcommand that removes vestigial snapshots carrying
  no new metric information. Cleans three categories: metric-duplicates (interior snapshots
  with identical metrics), broken entries (manifest entries whose JSON file is missing), and
  orphaned files (JSON files on disk not referenced by the manifest). Oldest (baseline) and
  newest (latest) snapshots are always kept. `--dry-run` reports what would be removed
  without deleting anything.

- **`gutenkg re-register`** — new CLI command (`cmd_reregister.py` + `run_reregister()` in
  `ingest.py`) that re-registers all built books in the KGRAG registry with the correct
  `kind=gutenberg` without rebuilding DocKGs. Idempotent and safe to run on any machine,
  including fresh clones where the registry is empty. Accepts `--genre`, `--dry-run`, and
  `--registry` flags. Skips books that are already correctly tagged and books with no built
  `.dockg/graph.sqlite`.

### Changed

- **`gutenkg snapshot`** — rewritten to use `GutenbergSnapshotManager` (backed by
  `kg_utils.snapshots.SnapshotManager`). Snapshots are now keyed by git tree hash and
  stored alongside a `manifest.json` index with per-entry deltas vs. previous and baseline.
  Subcommands updated: `save` gains `--force` and `--json`; `list` gains `--branch`,
  `--limit`, and `--json`; `show` is key-addressable (defaults to latest); `diff` accepts
  explicit keys or auto-selects last two, with `--json` output.

- **`tests/test_cmd_snapshot.py`** — fully rewritten for the new `GutenbergSnapshotManager`
  API (37 tests). Covers help text, `list`/`show`/`diff`/`prune`/`save` CLI paths, error
  cases, JSON output, round-trip save→list and save→show flows. Uses a `fake_registry`
  fixture (in-memory SQLite) for `save` tests; all others use a manifest-writing helper so
  no live registry is required.

### Fixed

- **`gutenkg snapshot diff` delta display** — all metrics showed `(+0)` because `_line()`
  looked up the computed delta using `total_books`/`total_nodes` keys while
  `_compute_delta_from_metrics` stores them as `books`/`nodes`. Fixed by computing the
  delta directly as `mb − ma` from the already-fetched metric values, eliminating any
  dependency on delta dict key names.

- **`ingest.py` `register_book`** — changed `KGKind.from_str("doc")` to `KGKind.GUTENBERG`
  so all new ingest runs register books with the correct kind. Previously all 203 Gutenberg
  books were registered as `kind=doc` instead of `kind=gutenberg`.

---

## [1.2.2] - 2026-05-16

### Added

- **`runpod/`** — RunPod serverless deployment package for GutenbergKG semantic
  search. Includes `handler.py` (RunPod serverless handler with KGRAG
  orchestration), `Dockerfile` (bakes `BAAI/bge-small-en-v1.5` into the image
  for cold-start-free embedding), `build_image.sh` (builds local wheels +
  Docker image), `build_kg.py` (remote index builder for RunPod dev pods),
  `push_indices.sh` (rsyncs local indices to Network Volume), `test_local.py`
  (local smoke test without Docker), and `test_input.json` (RunPod local worker
  test payload).

- **`.runpod/hub.json`** — RunPod Hub endpoint metadata for the GutenbergKG
  semantic search worker (name, description, env var schema, resource config).

- **`.runpod/tests.json`** — RunPod Hub automated test cases (stoic virtue,
  redemption in literature, nature of justice).

- **`reports/ingest_2026-05-15_234014.md`** — full ingest report from the
  384-dim index rebuild across all 203 Gutenberg books.

### Changed

- **`ingest.py` — embedder surfaced in job summary** — both the terminal box
  and the saved Markdown report now include an `Embedder:` row showing the
  sentence-transformer model used (e.g. `BAAI/bge-small-en-v1.5`). Captured
  from the first genre's shared embedder; `print_summary` and `save_summary`
  accept a new optional `embed_model` parameter.

- **`pyproject.toml`** — pinned `transformers>=5.8.1` to resolve
  `huggingface-hub 1.x` compatibility; `transformers 5.8.0` incorrectly
  rejected `huggingface-hub>=1.0` at import time.

---

## [1.2.1] - 2026-05-13

### Changed

- **`gutenkg rebuild-indices`** — rewritten to delegate to `ingest.run_ingest()`
  instead of shelling out to `dockg build`. Now honours the same `IngestOptions`
  pipeline as `gutenkg ingest`, adds `--force-build` flag, and skips books whose
  `.dockg/` already exists unless `--force-build` is passed. Removes the old
  `subprocess` + manual loop implementation (~60 lines → ~10 lines).

- **`.claude/skills/gutenkg/`** — Claude Code skill updated to v1.2.1 coverage:
  adds `ia` command group (download/catalog/search/survey), `snapshot` subcommands,
  `status`, `viz3d`, `viz-timeline`, `list-genres`, and `rebuild-indices --force-build`
  to both SKILL.md and references/commands.md. Standard batch workflow now includes
  `snapshot save` step. IA catalog file format documented. Pitfalls section expanded.

---

## [1.2.0] - 2026-05-12

### Added

- **`src/gutenberg_kg/corpus.py`** — new library module that extracts all
  corpus data logic from the CLI layer into a path-parameterised public API.
  Provides `collect_genre_stats`, `corpus_status`, `snapshot_build`,
  `snapshot_save`, `snapshot_list`, `snapshot_show`, `snapshot_diff`, plus
  internal helpers `_sqlite_counts`, `_count_authors`, `_git_info`, and the
  canonical `GENRE_LABELS` mapping. All functions accept explicit path
  arguments so they can be called from CLI, tests, or adapter code without
  depending on package-level constants.

- **`gutenkg viz-timeline`** — interactive Plotly corpus growth chart built
  from saved snapshots. Two modes via `--type`:
  - `2d` (default): 2×2 subplot grid — Books / Authors / Nodes / Edges over
    time, with hover tooltips showing version and commit.
  - `3d`: normalized multi-metric scatter stacked by metric; all four series
    rendered in one scene for cross-metric trend comparison.
  Requires the new `viz` extra (`pip install gutenberg-kg[viz]`). Emits an
  ASCII growth summary table before showing the chart.

- **`viz` optional-dependency group** — `plotly>=5.0.0` for the `viz-timeline`
  command. Install with `pip install -e ".[viz]"` or
  `poetry install --extras "viz"`. Included in `all`.

### Changed

- **`cmd_status.py` refactored** — delegates all data collection to
  `corpus.corpus_status()`; module now contains only Click command wiring,
  Rich table rendering, and README badge patching. Thin wrapper aliases
  (`_collect_genre_stats`, `_count_book_dirs`, `_genre_corpus_name`,
  `_sqlite_counts`, `_GENRE_LABELS`) kept for test-import compatibility.

- **`cmd_snapshot.py` refactored** — delegates snapshot I/O to
  `corpus.snapshot_save/list/show/diff()`; `_SNAPSHOTS_DIR` renamed to
  `SNAPSHOTS_DIR` (public) so tests can monkeypatch it. Thin wrappers
  (`_snapshot_filename`, `_load_snapshot`, `_list_snapshots`) retained for
  test-import compatibility.

- **`pyproject.toml`** — `all` extra reorganized with `# dev / # kgdeps /
  # viz / # viz3d` section comments; `viz` and `viz3d` install lines added
  to the Quick Install header.

### Fixed

- **`tests/test_cmd_status.py` and `tests/test_cmd_snapshot.py` import
  errors** — after the corpus refactor the tests could not import private
  helpers (`_collect_genre_stats`, `_list_snapshots`, etc.) that had moved
  to `corpus.py`. Re-exposed as thin wrappers in the respective CLI modules;
  both test files now collect and pass cleanly (83 tests, 0 failures).

- **`gutenkg status`** — new CLI command that reads live corpus statistics
  directly from the KGRAG registry SQLite without requiring a rebuild.
  Displays a Rich table (with plain-text fallback) of per-genre book,
  node, and edge counts. Options: `--json` (machine-readable output),
  `--update-readme` (patches corpus/node/edge badge URLs in `README.md`
  automatically), `--registry` (override registry path).

- **`gutenkg snapshot` subcommand group** — point-in-time corpus metrics
  snapshots stored in `corpus/.snapshots/` (gitignored). Four subcommands:
  - `snapshot save` — capture current stats; writes timestamped JSON keyed
    by version, branch, and commit. `--output` overrides path; `--print`
    also emits JSON to stdout.
  - `snapshot list` — tabular listing of all saved snapshots.
  - `snapshot show [SNAPSHOT]` — print full JSON for a snapshot (defaults
    to the most recent); accepts a timestamp prefix for selection.
  - `snapshot diff [A] [B]` — compare two snapshots showing Δ books/nodes/
    edges at the total and per-genre level (defaults to last two).

- **`tests/test_cmd_status.py`** — 42 tests covering all pure helpers
  (`_genre_corpus_name`, `_count_book_dirs`, `_sqlite_counts`,
  `_fmt_badge_nodes`, `_update_readme_badges`, `_collect_genre_stats`) and
  CLI integration (help, missing registry, `--json` payload shape and
  totals, author count, `--update-readme` side effect).

- **`tests/test_cmd_snapshot.py`** — 41 tests covering all pure helpers
  (`_snapshot_filename`, `_load_snapshot`, `_list_snapshots`) and CLI
  integration (all four subcommands, error paths, round-trip save→list
  and save→diff flows). Uses `monkeypatch` to redirect `SNAPSHOTS_DIR`
  and `CORPUS_ROOT` to `tmp_path` for isolation.

- **`corpus/.snapshots/` gitignored** — snapshot files live alongside
  `.dockg/` directories but are excluded from version control.

### Changed

- **Corpus stats updated: 178 → 181 books** — README.md badges, prose
  counts, and `docs/CORPUS.md` header updated; per-genre node/edge counts
  refreshed (878,403 nodes, 17,564,366 edges after re-index).

### Fixed

- **Circular import in `cmd_snapshot.py`** — `_collect_genre_stats` was
  imported from `cmd_status` at module level; `main.py` imports both
  modules at startup, creating a load-order cycle. Fixed by lazily
  importing `_collect_genre_stats` inside `_build_snapshot()` and
  defining `_REGISTRY_DEFAULT` locally in `cmd_snapshot.py`.

- **Unused `rich.text.Text` import removed** from `cmd_status.py`
  `_print_rich_table()` (flagged by ruff F401).

- **Corpus expanded to 178 books** — five new Stoic texts added to
  `ancient-classical` and one new Nietzsche work to `philosophy`:
  - *Minor Dialogues, Together With the Dialogue on Clemency* — Seneca
    (Stewart trans.; includes *Of Providence*, *Of Constancy*, *Of Anger*,
    *Of Clemency*)
  - *The Golden Sayings of Epictetus, with the Hymn of Cleanthes* — Epictetus
  - *The Meditations of the Emperor Marcus Aurelius Antoninus* — Marcus Aurelius
    (Long trans.)
  - *The Teaching of Epictetus* — Epictetus
  - *Thoughts of Marcus Aurelius Antoninus* — Marcus Aurelius
  - *The Twilight of the Idols; or, How to Philosophize with the Hammer.
    The Antichrist* — Friedrich Nietzsche
  - Corpus now at 944,384 nodes and 18,443,197 edges

- **`docs/CORPUS.md`** — dedicated 249-line corpus listing (178 books × 13 genres)
  extracted from `README.md` so the master README stays lean; README now links
  to it.

- **`scripts/provenance_verifier.py`** — mechanized 8-word substring verifier
  for the frontier-model provenance experiment. Takes the first 8 words of each
  quoted passage, normalises case and punctuation, and checks against the
  committed corpus files; produces VERIFIED / HALLUCINATED / UNVERIFIABLE
  verdicts.

- **`HANDOFF.md`** — task handoff document describing the provenance verifier
  work item, input files, and expected output format.

- **`.claude/skills/gutenkg/`** — Claude Code skill definition for the gutenkg
  CLI (`SKILL.md` + `references/commands.md`), enabling AI-assisted corpus
  management and ingest workflows directly in the IDE.

- **New author profiles** — 40+ author metadata files added under
  `corpus/authors/` for newly ingested and back-filled authors (Seneca,
  Epictetus, Aeschylus, Aristophanes, Aristotle, Herodotus, Thucydides,
  Ovid, Plutarch, Boethius, Kant, Rousseau, Descartes, Mill, Emerson,
  Wollstonecraft, and more).

- **`viz3d.py` — `GENRE_PALETTE`** — 10-color dark-background-friendly,
  colour-blind-safe genre palette for tree trunk colouring.

- **`viz3d.py` — `_glyph_proto()`** — prototype mesh factory for
  `pv.PolyData.glyph()` batch rendering; replaces the per-node
  `_make_node_mesh()` loop in the main render path.

- **`viz3d.py` — `ForestLayout.branch_lines`** — list of `(axis_pt, tip_pt)`
  tuples populated during `compute()`; drawn as a single flat numpy polydata
  with zero per-line Python objects.

- **`viz3d.py` — `ForestLayout.trunk_genres` / `genre_color_map`** — per-trunk
  genre label and genre→hex-colour mapping for the merged-trunk draw call.

- **`viz3d.py` — `ForestLayout.max_trunk_height`** — cap (default 45 units) so
  no single large book dominates the grove silhouette.

- **Two new ingest reports** — `reports/ingest_2026-05-07_014830.md` and
  `reports/ingest_2026-05-07_020626.md` capturing the Stoic corpus expansion
  runs.

### Changed

- **`gutenkg rebuild-lancedb` → `gutenkg rebuild-indices`** — command and all
  associated help text renamed to a technology-neutral term; `cmd_rebuild.py`
  function renamed from `rebuild_lancedb` to `rebuild_indices`.  Docs and tests
  updated accordingly.

- **`viz3d.py` — ForestLayout grove radii doubled** — `grove_inner_radius`
  default 40 → 80, `grove_outer_radius` 120 → 240; `trunk_scale` 6 → 4.  Gives
  178-book groves room to breathe without overlap.

- **`viz3d.py` — section nodes spiral up trunk (golden-angle branching)**
  — replaces the Fibonacci upper-hemisphere approach: sections are placed along
  the trunk height at a golden-angle offset, producing a real tree branching
  pattern. Trunk-axis → section-tip lines are recorded as `branch_lines` and
  drawn as a single line mesh.

- **`viz3d.py` — glyph rendering replaces per-node mesh loop** — node
  rendering is now O(kinds) Python work rather than O(nodes): positions are
  bucketed per kind, then `pv.PolyData.glyph()` creates one merged mesh per
  kind in a single VTK draw call.  Eliminates the progress-bar loop and
  associated `QApplication.processEvents()` calls during mesh building.

- **`viz3d.py` — genre-colored trunks via merged mesh + `ListedColormap`**
  — all trunk cylinders are merged into a single `pv.PolyData` with a
  `genre_idx` cell scalar; a `ListedColormap` maps indices to genre colours.
  Result: one `add_mesh` call for all trunks regardless of genre count.

- **`viz3d.py` — chunk canopy uses upper-hemisphere cone** — orphan chunks and
  section-child chunks are now placed in the upper hemisphere above their parent
  Z level; reflected if insufficient upper-hemisphere points are available from
  the Fibonacci sample.

- **`viz3d.py` — CONTAINS edges hidden by default** — `show_contains` param
  default changed `True` → `False`; the control panel checkbox initialised
  accordingly. Reduces visual noise on first load.

- **`viz3d.py` — ground plane enlarged** — `i_size` / `j_size` 600 → 1000 to
  match the doubled grove radii.

- **`viz3d.py` — pick handler improved** — trunk clicks navigate to the nearest
  document node (showing book info); status bar messages added for every pick
  outcome; `picker.SetPickFromList(0)` set to enable actor-list picking.

- **`README.md`** — corpus stats updated (175 → 178 books, 850K → 944K nodes,
  16.9M → 18.4M edges); corpus book listing moved to `docs/CORPUS.md`; `kgrag
  synthesize` example added to the query section; "Audel Electric (IA)" genre
  renamed to "Technical Reference (IA)"; DOI badge switched to canonical
  `zenodo.org/badge/doi/` form.

- **`docs/CHEATSHEET.md`** — updated for `rebuild-indices` command; `.dockg/`
  layout comment clarified.

- **`docs/DOWNLOAD_PIPELINE.md`** — `.dockg/` layout comments clarified
  (graph.sqlite → "Graph database"; lancedb → "Vector index (gitignored)").

- **Multiple author profiles updated** — Darwin, Dickens, Dante Alighieri,
  Marcus Aurelius, Epictetus, Nietzsche, Dostoevsky, H.G. Wells, Thoreau,
  Jack London, Jules Verne, Tolstoy, Plato, Victor Hugo, Shakespeare author
  files updated to reflect new works or corrected metadata.

### Fixed

- **`tests/test_cli.py`** — `test_rebuild_lancedb_help` renamed to
  `test_rebuild_indices_help`; command string updated from `rebuild-lancedb`
  to `rebuild-indices` throughout.

---

## [1.1.0] - 2026-05-05

### Added

- **`src/gutenberg_kg/ingest.py` — `run_ingest()` orchestrator** — centralised
  genre-loop, corpus setup, registry management, and summary printing into a
  single public function. `cmd_ingest.py` now calls `ig.run_ingest()` in three
  lines instead of duplicating ~80 lines of logic.

- **`gutenkg download search` — `--subject` and `--language` options** — two
  arguments present in the old argparse layer were missing from the Click CLI.
  Added to `cmd_download.py` and wired through to `gutenberg.run_search()`.

- **Test suite** — four new test modules covering the full library API:
  - `tests/test_gutenberg.py` — 17 tests (metadata fetch, boilerplate strip,
    heading detection, `text_to_markdown`, slugify, idempotence, catalog parsing)
  - `tests/test_ia.py` — 19 tests (search, download, `_coerce_str`,
    `find_text_file`, `write_reference`, `fetch_url` retry)
  - `tests/test_ingest.py` — 9 tests (`run_ingest`, `IngestOptions`,
    `GenreSummary`, `ensure_corpus`, `is_sqlite_valid`)
  - `tests/test_genres.py` — 5 tests (registry load/save, `add_genre`,
    `seed_registry`, fallback defaults)

- **`analysis/gutenberg_kg_analysis_20260505.md`** — PyCodeKG structural
  analysis of the post-refactor codebase (1731 nodes, 1411 edges, 15 modules,
  A/100 quality grade, 93% docstring coverage).

### Changed

- **`src/gutenberg_kg/gutenberg.py`** — removed `import argparse`, five
  `cmd_*` adapter functions, `main()`, and the `if __name__` block (~200 lines).
  Module is now a pure download library; entry point is `gutenkg download`.

- **`src/gutenberg_kg/ia.py`** — same treatment as `gutenberg.py`: removed
  argparse layer, `build_parser()`, `main()`, and `if __name__` (~90 lines).
  Entry point is `gutenkg ia`.

- **`src/gutenberg_kg/cli/cmd_ingest.py`** — collapsed from ~140 lines to ~30.
  Removed duplicated genre loop, corpus setup, and summary printing; delegates
  entirely to `ig.run_ingest()`.

- **`src/gutenberg_kg/cli/cmd_ia.py`** — `ia download --genre` changed from
  `required=True` to `default=None` to match what `ia.download_book()` already
  accepted.

- **Docs updated** — `README.md`, `CHEATSHEET.md`, and `DOWNLOAD_PIPELINE.md`
  updated to remove all script-equivalent blocks and reflect the CLI-only
  interface.

### Removed

- **`scripts/download_gutenberg.py`** — thin wrapper around the old argparse
  `gutenberg.main()`; superseded by `gutenkg download`.
- **`scripts/download_ia.py`** — thin wrapper around `ia.main()`; superseded
  by `gutenkg ia`.
- **`scripts/ingest.py`** — was already broken (called `ingest.main()` which
  never existed); superseded by `gutenkg ingest`.
- **`scripts/rebuild_lancedb.sh`** — covered by `gutenkg rebuild-lancedb`.
- **`scripts/push.sh`** — covered by `gutenkg ingest --push`; contained a
  hardcoded genre list that would have drifted from `corpus/genres.json`.

### Added (corpus & genre registry)

- **Aristophanes** added to the `ancient-classical` genre — three new texts:
  - *The Frogs* (Gutenberg #7998, 77.8 KB standalone)
  - *The Eleven Comedies, Volume 1* (Gutenberg #8688, 499.6 KB — includes *The Wasps*, *The Acharnians*, *The Knights*, *The Clouds*, *Peace*, *The Birds*)
  - *The Eleven Comedies, Volume 2* (Gutenberg #8689, 585.6 KB — includes *Lysistrata*, *Thesmophoriazusae*, *The Frogs* alt. translation, *Ecclesiazusae*, *Plutus*)
  - Ingested as three DocKGs: 11,105 combined nodes, 151,966 combined edges
  - `ancient-classical` corpus now at 12 books, 63,000 nodes, 798,131 edges

- **`audel-electric` genre** — three Audel electric library volumes downloaded
  from Internet Archive and ingested as DocKGs:
  - *Audels Electric Library Vol 1* (IA: `audels-electric-library-vol-1`, 1929) — Fundamental Principles and Rules of Electricity, Magnetism, Armature Winding
  - *Audels Electric Library Vol 2* (IA: `audels-electric-library-vol-2`, 1929) — Dynamos, DC Motors, Construction, Installation, Maintenance
  - *Audels New Electric Library Vol VIII* (IA: `audelsnewelectri008004mbp`, 1962)
  - Ingested: 22,922 nodes, 168,745 edges across 3 books in 44.8s

- **`src/gutenberg_kg/genres.py`** — centralized genre registry backed by
  `corpus/genres.json`. Loads the JSON at import time with built-in defaults as
  fallback; exposes `GUTENBERG_GENRES`, `IA_GENRES`, and `ALL_GENRES`. Provides
  `seed_registry()` and `add_genre()` helpers consumed by the CLI.

- **`gutenkg genres` command group** (`src/gutenberg_kg/cli/cmd_genres.py`) —
  manage the genre registry without editing code:
  - `gutenkg genres init` — seed `corpus/genres.json` from built-in defaults
    (`--force` to overwrite)
  - `gutenkg genres list` — print all registered genres grouped by source
  - `gutenkg genres add <name> --source gutenberg|ia` — append a genre to the
    registry (auto-inits the file if absent)

- **`corpus/genres.json`** — committed registry file seeded with all current
  genres; now the single file to edit when adding a genre.

### Changed

- **Genre lists decoupled from module constants** — `gutenberg.py`, `ia.py`,
  `ingest.py`, and `cli/options.py` all previously contained their own hardcoded
  genre lists (diverging over time). Each now imports from `genres.py`.

- **Documentation updated** — `CHEATSHEET.md`, `README.md`, and
  `DOWNLOAD_PIPELINE.md` updated to document the `gutenkg genres` workflow,
  the `corpus/genres.json` registry, and the new file-layout entries.

### Fixed

- **Internet Archive search API** — `mediatype=texts` is no longer accepted as a
  standalone query parameter by the IA Solr API. Moved it into the Solr query
  string as `AND mediatype:texts`; searches now return results correctly.

---

## [1.0.1] - 2026-05-04

### Added

- **Epictetus** added to the `ancient-classical` genre — *A Selection from the
  Discourses of Epictetus with the Encheiridion* (Gutenberg #10661). Brings the
  Stoic shelf alongside Marcus Aurelius's *Meditations* to two works.

### Changed

- **Full corpus re-indexed** with the new BAAI/bge-small-en-v1.5 embedder.
  Updated corpus stats: **79 books, 448,139 nodes, 4,836,993 edges** (was
  78 books, 445,486 nodes, 4,525,716 edges).
- **Bumped DocKG dependency to 0.13.0** for the bounded SIMILAR_TO graph.
  See "Fixed" below.

### Fixed

- **SIMILAR_TO edge explosion** — under the new embedder, the previous
  threshold-only logic in DocKG produced ~12.4M edges (up from 4.5M) due to
  formulaic prose corpora (Burroughs, Lovecraft, long Russian novels) saturating
  the 0.85 cosine threshold. Patched DocKG to enforce a per-chunk top-k cap
  (default k=5) on SIMILAR_TO edges; corpus now sits at 4.84M edges with bounded
  out-degree, signal-rich similarity links, and ~14% faster ingest. The fix
  required:
  - Implementing the documented-but-dead `similar_k` parameter in
    `doc_kg/index.py:_discover_similar_edges` (was previously labelled
    "unused — kept for API compatibility")
  - Exposing `--similar-k` and `--similar-threshold` flags on `dockg build`
  - Canonicalizing edges to `(min(src,dst), max(src,dst))` so the SQLite
    `(src, rel, dst)` PRIMARY KEY dedupes cross-batch under per-row top-k

---

## [1.0.0] - 2026-05-04

### Added

- **Brand assets** — `assets/gutenberg_logo.png` (RGBA master with real transparency),
  `assets/gutenberg_logo.svg` (true vector via vtracer), and size variants:
  `assets/logos/logo_{32,64,128,256,512}.png` for embedding,
  `assets/badges/badge_{20,40,80,200}.png` for shields and inline badges.
- **`scripts/process_logo.py`** — automated logo pipeline. Removes baked-in
  checkerboard background, produces real RGBA alpha with edge-feathered anti-alias,
  generates all logo/badge size variants, and exports SVG via `vtracer`. CLI flags
  for tuning background threshold and feather radius.
- **Test suite** — `tests/test_authors.py`, `tests/test_cli.py`, `tests/test_options.py`,
  `tests/test_version.py` (65 tests, all passing).
- **CI workflow** — `.github/workflows/ci.yml` runs lint + tests on push/PR.
- **GitHub issue templates** — `.github/ISSUE_TEMPLATE/bug_report.md` and
  `feature_request.md`.
- **Pre-commit hooks** — `.pre-commit-config.yaml` + `.secrets.baseline` for
  ruff, mypy, and detect-secrets enforcement.
- **`.vscode/settings.json`** — pytest configured against the project venv interpreter.
- **README citation section** — BibTeX + APA blocks; centered logo header; refined
  badges (Python 3.12 | 3.13, Elastic-2.0 code, Public Domain texts, v1.0.0,
  corpus stats, DocKG, KGRAG).
- **Dev dependencies** — `pillow`, `scipy`, `vtracer` added for logo processing.
- **Internet Archive ingestion** — `gutenkg ia` CLI group with `search`, `download`,
  `catalog`, and `survey` subcommands. Fetches books from archive.org, converts OCR
  text to structured Markdown (same pipeline as Gutenberg), and deposits under `corpus/`.
- **`scripts/download_ia.py`** — promoted from `audel_kg/` sub-project into the main
  scripts directory as a first-class source alongside `download_gutenberg.py`.
- **`src/gutenberg_kg/cli/cmd_ia.py`** — Click command group for IA operations.
- **`ALL_IA_GENRES`** in `cli/options.py` — separate genre registry for IA-sourced corpora
  (`audel-electric` initial entry).
- **`HANDOFF_IA.md`** — architecture handoff document for the IA integration work.
- **`gutenkg` CLI** — full Click-based command-line interface (`src/gutenberg_kg/`),
  matching the code_kg/doc_kg package pattern. Entry point: `gutenkg`.
  - `gutenkg ingest` — build DocKG indices, register with KGRAG, push per-genre
  - `gutenkg download book/catalog/search/fetch-genre/survey` — all download operations
  - `gutenkg rebuild-lancedb` — rebuild LanceDB vector indices after clone
  - `gutenkg list-genres` — print all known genres
- **`pyproject.toml`** — Poetry package scaffold; `poetry install` installs `gutenkg`
- **`CHEATSHEET.md`** — full quick-reference for all CLI commands and workflows
- **`scripts/ingest.py`** — major upgrade:
  - Rich box-drawing job summary with per-genre breakdown, node/edge counts, timing
  - Auto-saved Markdown reports to `reports/ingest_YYYY-MM-DD_HHMMSS.md`
  - `--push` flag — `git add + commit + push` per genre after ingest
  - `--list-genres` flag
  - `BookResult` and `GenreSummary` dataclasses with timing and graph stats
  - Auto-wipe corrupt/empty `graph.sqlite` before rebuild
  - Wipe `.dockg` before `--force-build` to avoid stale state errors
- **`scripts/download_gutenberg.py`** — major upgrade:
  - `survey` subcommand — scan repo, show `md/ref/kg` status per book by genre
  - `fetch-genre` subcommand — search, confirm, download, report in one step
  - `--genre` flag on `download` and `catalog` — route books into genre subdirectories
  - `--force` flag — re-download even if already present
  - `--dry-run` flag on `download`, `catalog`, `fetch-genre`
  - Idempotent downloads — skip already-present books by default
  - `science-fiction` added to `ALL_GENRES`
- **`scripts/catalogs/science-fiction.txt`** — curated sci-fi catalog (Shelley,
  Wells, Lovecraft, Burroughs, Doyle, Abbott)
- **`scripts/rebuild_lancedb.sh`** — rebuild LanceDB indices after cloning
- **`scripts/push.sh`** — standalone per-genre git push helper (superseded by `--push`)
- **Science-fiction genre** — 14 books ingested (445K nodes, 4.5M edges total corpus)
- **`.gitignore`** — exclude `lancedb/` dirs, `__pycache__`, `.venv/`, build artifacts
- **`.gitattributes`** — LFS tracking scoped to `**/.dockg/graph.sqlite` only
  (removed `.lance`, `.txn`, `.manifest` from LFS — lancedb is now gitignored entirely)
- **`reports/`** — four auto-generated ingest run reports

### Changed

- **`CITATION.cff`** — bumped to version 1.0.0, dated 2026-05-04. Title updated to
  "GutenbergKG: The Knowledge Press"; abstract expanded to cover Internet Archive
  and corpus stats; added `references` block linking DocKG and KGRAG; corrected
  contact email; added explicit `license` field.
- **Re-framed as "The Knowledge Press"** — GutenbergKG is now positioned as a universal
  ingestion engine for digitized text corpora, not a Gutenberg-specific tool. Name is
  unchanged; the metaphor is now explicit: any public domain text source feeds the same
  pipeline.
- **`pyproject.toml`** description updated to "The Knowledge Press -- universal ingestion
  engine for digitized text corpora"; classifier promoted from Alpha to Production/Stable.
- **`gutenkg` CLI help text** updated to reflect the Knowledge Press framing.
- **README.md** — lead paragraph and overview updated for the broader scope; Project
  Gutenberg logo image removed (no affiliation); "Public Domain" badge link changed from
  gutenberg.org to the repo (no implied endorsement).
- **License section** now explicitly states GutenbergKG has no affiliation with or
  endorsement from Project Gutenberg or the Internet Archive.
- LanceDB vector indices are now **local-only** (gitignored). Only `graph.sqlite`
  is committed. Rebuild with `gutenkg rebuild-lancedb` after cloning.
- Git push strategy changed from single monolithic push to **per-genre batched commits**
  via `gutenkg ingest --push`.

### Removed

- **`MANIFESTO.md`** — content consolidated into `README.md` ("Knowledge Press"
  framing).

### Fixed

- `graph.sqlite` corruption crash — `ingest.py` now detects and auto-wipes corrupt
  or empty sqlite files before attempting a build, preventing `sqlite3.DatabaseError`
  on partial builds.
- `--force-build` now wipes `.dockg/` before rebuilding, preventing stale-state errors.
