# Models

Every model GutenbergKG uses, what it does, and how to install it. If you add,
replace or delete a model, update this page. `scripts/check_pins.py` fails when
a default model is missing from it.

## What the worker needs on Apple Silicon

| Job | Default model | Download | Setting | Install |
| --- | --- | --- | --- | --- |
| Answers, and rewriting a passage into an image prompt | `Qwen3-8B-MLX-4bit` | 4.4 GB | `VLLM_MODEL` in `docker/.env` | `make models` |
| Moots | `Qwen3.8-27B-4bit` | 16.1 GB | `MOOT_MODEL` in `docker/.env` | See [Moots](#moots) |
| Pictures | `mlx-community/flux2-klein-4b-4bit` (FLUX.2 Klein) | 4.6 GB | `IMAGE_MODEL`, read by the image server | `make models` |
| Search | `BAAI/bge-small-en-v1.5` | about 130 MB | Fixed | Included in the worker image |

The text models run in oMLX, which must be installed and running. The image
model runs in the FLUX image server (`make image-server`) and is stored in the
Hugging Face cache, not in oMLX's model folder.

A picture requested from a book passage needs two models: the text model
rewrites the passage, then the image model draws it. The Knowledge Press apps
show an error if either one is missing.

## Check that the models are installed

```bash
make check-models
```

`make up`, `make run` and `make chat` run this check first.

- If oMLX is running without the model that `VLLM_MODEL` or `MOOT_MODEL` names,
  the check prints the missing model and the models oMLX does have, and nothing
  starts. The names must match exactly.
- If oMLX is not running, or the image model is not downloaded, the check
  prints a warning and startup continues.

To start without the check, run `make up SKIP_MODEL_CHECK=1`.

## Change the text model

```bash
make models                                # the choice for this Mac's memory
make models MODEL=Qwen/Qwen3-8B-MLX-4bit   # a specific model
make down && make up
```

`make models` picks from these tiers, which are defined in
`scripts/model_tiers.json`:

| Tier | Memory | Model | Download |
| --- | --- | --- | --- |
| small | 16 GB or less | `Qwen3-8B-MLX-4bit` | 4.4 GB |
| medium | 18-24 GB | `Qwen3-8B-MLX-4bit` | 4.4 GB |
| large | 32-36 GB | `Qwen3.8-27B-4bit` | 16.1 GB |
| xl | 48 GB or more | `Qwen3.6-35B-A3B-oQ4e-mtp` | 22.2 GB |

To use the 8B on a larger Mac, name it with `MODEL=` as shown above; this also
makes it the moot model. For speed and quality measurements, see
[Choosing a model](INSTALLATION.md#choosing-a-model).

Before you delete a model from oMLX, check that `docker/.env` does not name it.

## Moots

When `MOOT_MODEL` is empty, moots use `Qwen3.8-27B-4bit`. `make models` sets
`MOOT_MODEL` to the 8B on Macs with 24 GB or less, where the 27B does not fit.
On larger Macs it leaves `MOOT_MODEL` empty, and on the xl tier it does not
download the 27B. Install `mlx-community/Qwen3.8-27B-4bit` in oMLX, or set
`MOOT_MODEL` to a model you have.

### Compare moot models

`scripts/bench_moot_models.py` holds the same six moots with each model you
name, and reports how fast each is and how accurately it quotes. It scores the
first draft of every turn, before a moot retries it or corrects its quotes. It
changes no setting. Run it in the project's environment, with the worker and
oMLX running, and with the models already in oMLX:

```bash
python scripts/bench_moot_models.py --out ~/moot-bench \
    --model Qwen3.8-27B-4bit --model Qwen4-35B-A3B-oQ4e-mtp
```

For a quick look, add `--moots 2`. A run that stops carries on from its saved
moots when you give the same command again. `report.md` and every moot are in
the `--out` folder.

Read the report in this order:

- **Exact quotes** is the share of quotes copied word for word. When two
  models' ranges overlap, the run has not shown that either quotes better.
- **Unmarked** quotes are words from an earlier turn passed off as the
  speaker's own book.
- **Invented** quotes match neither the book's passages nor an earlier turn.
  The moot takes the quotation marks off both kinds, so the reader loses the
  quote.
- **Turn, median** is what a listener waits for, retries included.

Candidates to compare. None has been measured on moots yet, and the sizes are
the models' weights, so allow a few GB more for the running model:

| Mac | Model | In memory | Notes |
| --- | --- | --- | --- |
| 48 GB or more | `mlx-community/Qwen3.8-27B-4bit` | 16.1 GB | The default now |
| 48 GB or more | `Jundot/Qwen3.8-27B-oQ4e-mtp` | 16 GB | The same model, faster: it answered in 6-11 s against 12-18 s |
| 48 GB or more | `mlx-community/Qwen4-35B-A3B-oQ4e-mtp` | 35.2 GB, or about 22.4 GB with SSD N-gram Offload | See below |
| 24 GB | `Jundot/Qwen4-35B-A3B-oQ2.5h-mtp` | 15.1 GB with SSD N-gram Offload | See below. Tight: oMLX had about 14 GB free on the 24 GB Mac, so stop FLUX and shrink Docker's VM |
| 16-24 GB | `Qwen/Qwen3-8B-MLX-4bit` | 4.4 GB | What `make models` sets now |
| 16-24 GB | `mlx-community/Qwen3.5-9B-MLX-4bit` | 6.0 GB | Made more errors than the 8B in worker answers; its quoting is untested |
| 16-24 GB | `mlx-community/gemma-4-12B-it-4bit` | 6.7 GB | |

The Jundot Qwen4 build needs oMLX 0.8.6rc2 or later and **Trust Remote Code**
turned on in the model's settings, which runs Python code from the model's
repository. SSD N-gram Offload saves 12.8 GB, but oMLX's own code expects about 2.5 times
slower replies with it, so leave it off when the whole model fits.

A model quotes the same on any Mac, so the small models' accuracy can be
measured on a large one. Speed, and whether a model fits, must be measured on
the small Mac.

## Building the corpus

These run on the machine that builds the corpus. `gutenkg init` downloads both.

| Job | Model |
| --- | --- |
| Embedding the text | `BAAI/bge-small-en-v1.5` |
| Splitting diaries into sentences | `en_core_web_sm` (spaCy) |

The corpus and the search query must use the same embedding model. Changing it
means rebuilding the corpus, the worker image and the on-device packs.

## Alternatives

| Provider | Job | Default model | Needs |
| --- | --- | --- | --- |
| SDXL server (`make sdxl-server`) | Pictures without Apple Silicon | `ByteDance/SDXL-Lightning` on `stabilityai/stable-diffusion-xl-base-1.0` | About 7 GB; `make sdxl-fetch` |
| Ollama | Text | `hf.co/unsloth/Qwen3-4B-Instruct-2507-GGUF:Q8_0` | Ollama |
| OpenAI | Text | `gpt-4o-mini` | `OPENAI_API_KEY` |
| OpenAI | Pictures | `gpt-image-1` | `OPENAI_API_KEY` |
| Anthropic | Text | `claude-opus-5-5` | `ANTHROPIC_API_KEY` |

The text defaults for Ollama, OpenAI and Anthropic come from `kgmodule-utils`.
