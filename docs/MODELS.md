# Models

Every model GutenbergKG uses, what it does, and how to install it. If you add,
replace or delete a model, update this page. `scripts/check_pins.py` fails when
a default model is missing from it.

## What the worker needs on Apple Silicon

| Job | Default model | Download | Setting | Install |
| --- | --- | --- | --- | --- |
| Answers, and rewriting a passage into an image prompt | `Qwen3-8B-MLX-4bit` | 4.4 GB | `VLLM_MODEL` in `docker/.env` | `make models` |
| Moots, 48 GB or more | `Qwen4-35B-A3B-oQ4e-mtp` | 35.2 GB | `MOOT_MODEL` in `docker/.env` | `make models` |
| Moots, under 48 GB | `gemma-4-12B-it-4bit` | 6.7 GB | `MOOT_MODEL` in `docker/.env` | `make models` |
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

| Tier | Memory | Answer model | Moot model | Download |
| --- | --- | --- | --- | --- |
| small | 16 GB or less | `Qwen3-8B-MLX-4bit` | `gemma-4-12B-it-4bit` | 11.1 GB |
| medium | 18-24 GB | `Qwen3-8B-MLX-4bit` | `gemma-4-12B-it-4bit` | 11.1 GB |
| large | 32-36 GB | `Qwen3.8-27B-4bit` | `gemma-4-12B-it-4bit` | 22.8 GB |
| xl | 48 GB or more | `Qwen3.6-35B-A3B-oQ4e-mtp` | `Qwen4-35B-A3B-oQ4e-mtp` | 57.4 GB |

To use the 8B on a larger Mac, name it with `MODEL=` as shown above; this also
makes it the moot model. For speed and quality measurements, see
[Choosing a model](INSTALLATION.md#choosing-a-model).

Before you delete a model from oMLX, check that `docker/.env` does not name it.

## Moots

`make models` downloads the moot model for this Mac's memory and names it in
`MOOT_MODEL`. When `MOOT_MODEL` is empty, moots use `Qwen4-35B-A3B-oQ4e-mtp`, which
needs a Mac of 48 GB or more.

The Qwen4 build ships Python code for its tokenizer. If oMLX refuses to load it,
turn on **Trust Remote Code** in the model's settings in oMLX, which lets that
code run, and run `make models` again.

Measured 2026-12-26 on a 64 GB M4 Pro, six moots of eight turns per model:

| Model | Turn, median | Exact quotes, first draft | Turns left ungrounded | In memory |
| --- | --- | --- | --- | --- |
| `Qwen4-35B-A3B-oQ4e-mtp` | 6.8 s | 113/133 (85%) | 8/48 (17%) | 22.7 GB |
| `Qwen3.8-27B-4bit` | 28.6 s | 117/142 (82%) | 12/48 (25%) | 16.2 GB |
| `gemma-4-12B-it-4bit` | 13.9 s | 139/163 (85%) | 15/48 (31%) | 6.7 GB |
| `Qwen3.5-9B-MLX-4bit` | 12.8 s | 162/252 (64%) | 30/48 (62%) | 6.2 GB |
| `Qwen3-8B-MLX-4bit` | 10.3 s | 6/38 (16%) | 35/48 (73%) | 4.4 GB |

- An ungrounded turn failed the citation and quote check even after its retry.
- The first three are too close to rank on exact quotes.
- The 8B often put a whole reply in quotation marks, which counts as one
  misquote.
- oMLX kept part of Qwen4 on SSD: a full load needs 37 GB and it allowed 34.1.
- Gemma has not been measured on a Mac of 16 or 24 GB.

### Compare moot models

`scripts/bench_moot_models.py` holds the same six moots with each model you
name, and reports how fast each is and how accurately it quotes. It scores the
first draft of every turn, before a moot retries it or corrects its quotes. It
changes no setting. Run it in the project's environment, with the worker and
oMLX running, and with the models already in oMLX:

```bash
python scripts/bench_moot_models.py --out ~/moot-bench \
    --model gemma-4-12B-it-4bit --model Qwen4-35B-A3B-oQ4e-mtp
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

Not yet compared, for a 24 GB Mac: `Jundot/Qwen4-35B-A3B-oQ2.5h-mtp`, 15.1 GB
with SSD N-gram Offload. It is a tight fit: oMLX had about 14 GB free on the
24 GB Mac, so stop FLUX and shrink Docker's VM. It needs oMLX 0.8.6rc2 or later
and **Trust Remote Code** turned on in the model's settings, which runs Python
code from the model's repository.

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
