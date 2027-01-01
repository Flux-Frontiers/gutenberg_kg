# Historical BGE-small LoRA — independent recall evaluation, 2026-12-31

## Decision

Retain the shipped `BAAI/bge-small-en-v1.5` for the current app. The rank-8 fine-tune substantially improves dense-only retrieval of diary evidence, especially Pepys. The app's keyword channel already finds much of that evidence. At the app's candidate budget, the blind diary gain at ten is 1.4 percentage points (95% interval −4.3 to +7.1), below the previously agreed +5-point target. The model shows sufficient promise to retain the checkpoint for a small fusion-calibration experiment before considering a full rebuild. There is no case yet for training a larger model or adding more epochs simply to improve the development score.

**Final result: do not ship this fine-tune.** A keyword weight of 0.5 raised the tuned model's diary results at five by 7.1 points on the 140 questions. On 392 new blind questions the change was -0.5 points (95% interval -4.3 to +3.3). The app keeps the original model and equal weight. See [the second blind test](#second-blind-diary-test-added-2026-12-31).

This report follows the independent tests in [Historical embedding recall](HISTORICAL_EMBEDDING_RECALL_20261227.md). The evaluation is at the passage retrieval layer. No production packs, vectors, models, or search code were changed.

## Training outcome

The run trained rank-8 LoRA adapters (147,456 trainable parameters) in BGE-small-en-v1.5, with 384-dimensional embeddings, 64-token queries, 512-token passage inputs, batch size 32, learning rate 0.0001, seed 42, and two epochs on Metal/MPS. The 6,000 training triplets (4,000 diary, 2,000 literary) contain 1,884 distinct source-anchored questions. The 600 validation triplets include 226 questions, evaluated against 741 candidate passages. Synthetic modern-language questions use source-sentence anchors and reranker-filtered hard negatives.

| Development result | Hit@1 | Hit@5 | Hit@10 | MRR | Training loss |
|---|---:|---:|---:|---:|---:|
| Original BGE-small | 56.2% | 81.0% | 90.3% | 0.667 | — |
| Epoch 1 | 76.5% | 97.8% | 99.1% | 0.856 | 1.027 |
| Epoch 2 (selected) | 78.8% | 98.2% | 99.6% | 0.870 | 0.528 |

The merged model was verified against the adapter model (minimum cosine 1.0 at reported precision). The train and validation file hashes match the training report and preparation manifest. Training source groups are separated from validation groups. The preparation excluded 1,410 protected diary dates and the 11 named RELiC/BIRCO evaluation books from training examples. These controls reduce direct source overlap. The validation result represents a relatively small, synthetic candidate set and is used for checkpoint selection.

## Independent diary results

Both models search the 2026-12-29 pack with editor notes excluded, 32,681 date-bearing chunks. Each query searches its known diarist's passages. Counts are questions retrieving at least one passage from the target source date or date range. The original queries, target dates, and 140 blind questions were frozen before fine-tuning. For the primary comparison, the baseline uses the shipped int8 vectors and the fine-tune uses freshly computed vectors rounded to the same int8 scheme. Both use 64-token queries, canonical DocKG structured passage inputs and normalization. Fresh float32 baseline and shipped int8 vectors had median cosine 0.9990.

| Test | Retrieval | Hit@1 | Hit@5 | Hit@10 | MRR | Δ Hit@10 | Paired p |
|---|---|---:|---:|---:|---:|---:|---:|
| Regression (47) | Dense | 12 → 13 | 23 → 29 | 29 → 33 | .375 → .417 | +8.5 pp | .344 |
| Regression (50) | Dense | 11 → 16 | 25 → 27 | 32 → 32 | .359 → .434 | 0.0 pp | 1.000 |
| Blind (140) | Dense | 49 → 58 | 73 → 93 | 84 → 104 | .432 → .508 | **+14.3 pp** | .00032 |
| Regression (47) | Hybrid RRF, 50/channel | 15 → 14 | 25 → 23 | 32 → 32 | .422 → .405 | 0.0 pp | 1.000 |
| Regression (50) | Hybrid RRF, 50/channel | 14 → 15 | 29 → 31 | 31 → 35 | .421 → .425 | +8.0 pp | .125 |
| Blind (140) | Hybrid RRF, 50/channel | 47 → 52 | 87 → 84 | 104 → 107 | .458 → .486 | +2.1 pp | .629 |
| Blind (140) | Hybrid, prior alternate judgments | 51 → 55 | 91 → 88 | 106 → 111 | .481 → .505 | +3.6 pp | .302 |

Top-ten source-day hits by diarist on the blind questions:

| Diarist | Questions | Original dense | Tuned dense | Original hybrid | Tuned hybrid |
|---|---:|---:|---:|---:|---:|
| Samuel Pepys | 80 | 42 (52.5%) | 58 (72.5%) | 57 | 60 |
| John Evelyn | 40 | 30 (75%) | 32 (80%) | 33 | 33 |
| James Boswell | 20 | 12 (60%) | 14 (70%) | 14 | 14 |

The dense gain on the blind questions is 25 wins and 5 losses at ten, with a paired bootstrap 95% interval of +7.1 to +22.1 percentage points. Pepys alone gains 18 and loses 2, with a +10 to +30 point interval (p = .00040). The other authors have smaller sets and wider intervals. At 50 candidates the dense blind count increases from 112 to 122, and on Pepys from 57 to 68.

Some familiar difficult Pepys questions improve markedly in dense rank (coronation 24 → 5, Parmesan cheese 448 → 4, last entry 12 → 7, mother's death 7 → 3). The Medway raid moves 6 → 17 and the wig question 36 → 53. The tea question remains difficult (765 → 683). The results use the source date as relevance, so individual answer passages warrant examination.

### App-sized hybrid search

This comparison removes the recognized diarist's name from the query, uses phrase-first FTS5/BM25 and unweighted RRF (k=60), limits each channel to 30 candidates, and returns 10. It models the app's search budgets at the passage level. The author scope is supplied by the benchmark for all cases.

| Test | Hit@1 | Hit@5 | Hit@10 | MRR@10 | Δ Hit@10 (95% interval) |
|---|---:|---:|---:|---:|---:|
| Regression (47) | 16 → 15 | 28 → 25 | 32 → 34 | .450 → .420 | +4.3 pp (−4.3, +12.8) |
| Regression (50) | 14 → 15 | 27 → 28 | 34 → 35 | .401 → .412 | +2.0 pp (−6.0, +10.0) |
| Blind (140) | 54 → 54 | 88 → 89 | 106 → 108 | .489 → .500 | +1.4 pp (−4.3, +7.1) |
| Blind (prior alternate judgments) | 57 → 56 | 92 → 94 | 109 → 112 | .509 → .517 | +2.1 pp (−2.9, +7.1) |

The blind primary result has 9 wins and 7 losses (exact paired p = .804). The fixed alternate judgments have 8 wins and 5 losses (p = .581). Pepys gains 2/80 at ten, Evelyn loses 1/40, and Boswell gains 1/20.

The 50-candidate experiment helps explain the small net improvement. Of the 25 new dense top-ten successes, 15 were already successes in the original hybrid, seven are new hybrid successes, and three still miss after fusion. The tuned dense top-five finds the right day in 20 questions missed by its corresponding hybrid top-five. The hybrid top-five independently finds 11 others. An oracle selecting the successful top-ten list for each question would reach 114/140 with the fine-tune, versus 107/140 with the original (this is a diagnostic upper bound, not a deployable method).

(Done for the existing questions; see the follow-up below. The fresh question set was then written and scored; the gain did not repeat.) A useful next experiment is to select a dense/keyword weight and candidate depth using an independent development set, and lock the settings before evaluating a fresh set of real reader questions. The existing 140 questions should now be treated as a regression suite. A greater dense weight might retain more of the improved semantic ranks, while its effect on lexical queries must be measured.

## Independent literary benchmarks

### Published candidate-pool test (BIRCO-RELiC)

All 100 test questions use their official per-query pools of 50–51 candidates, with 5,023 unique candidate texts overall. This is raw passage text and native floating-point cosine, with a passage limit of 512 tokens. Both models score the identical published labels. The query is the critical commentary surrounding a withheld literary quotation.

| Query token limit | Hit@1 | Hit@5 | Hit@10 | MRR | nDCG@10 | Δ Hit@10 (95% interval) |
|---|---:|---:|---:|---:|---:|---:|
| 64 | 1 → 3 | 6 → 10 | 21 → 25 | .077 → .099 | .084 → .113 | +4 pp (−2, +10) |
| 512 | 5 → 4 | 11 → 13 | 19 → 25 | .111 → .117 | .105 → .127 | +6 pp (−2, +14) |

The 512-token result has 11 wins and 5 losses (p = .210). The 64-token result has 7 wins and 3 losses (p = .344). These are encouraging directional results. The absolute retrieval rate remains low. Source: [BIRCO-Relic-Test on Hugging Face](https://huggingface.co/datasets/mteb/BIRCO-Relic-Test), revision `b1f9a25e5ee8733a192b1679764c64e537ec3c61`.

### Aligned 2025 RELiC on actual Gutenberg chunks

The test includes the same 166 aligned query IDs used in the earlier bakeoff, drawn from 182 in-scope source examples. The quotations are in *The Scarlet Letter*, *The Awakening*, and *Frankenstein*, with 151 distinct normalized quotes. The direct book-scoped search tests the 3,087 chunks of these books, filtered to the known source book. The pooled search lets all three books compete. A match counts any chunk intersecting a gold quotation span, and full coverage requires all chunks of at least one complete occurrence. Both int8 systems use canonical passage inputs. Full queries contain both critical-commentary sides with a quote marker. Short queries use the nearest sentence on each side. Query lengths of 64 and 512 are tested to expose truncation effects.

| Scope and query | Hit@1 | Hit@5 | Hit@10 | Hit@50 | MRR | Full quote@10 | Δ Hit@10 |
|---|---:|---:|---:|---:|---:|---:|---:|
| Book, full 64 | 5 → 6 | 14 → 11 | 21 → 20 | 58 → 47 | .065 → .067 | 17 → 17 | −0.6 pp |
| Book, short 64 | 6 → 8 | 23 → 29 | 38 → 38 | 68 → 74 | .091 → .117 | 34 → 35 | 0.0 pp |
| Book, full 512 | 4 → 6 | 23 → 18 | 32 → 30 | 62 → 77 | .083 → .092 | 28 → 30 | −1.2 pp |
| Book, short 512 | 8 → 9 | 28 → 34 | 38 → 43 | 70 → 75 | .111 → .130 | 33 → 37 | +3.0 pp |
| Pooled, full 64 | 5 → 6 | 12 → 11 | 19 → 20 | 47 → 44 | .061 → .065 | 15 → 17 | +0.6 pp |
| Pooled, short 64 | 5 → 7 | 19 → 27 | 31 → 34 | 61 → 72 | .077 → .107 | 29 → 31 | +1.8 pp |
| Pooled, full 512 | 4 → 6 | 19 → 18 | 31 → 30 | 61 → 76 | .076 → .091 | 27 → 30 | −0.6 pp |
| Pooled, short 512 | 7 → 8 | 23 → 32 | 32 → 41 | 65 → 75 | .096 → .118 | 29 → 35 | +5.4 pp |
| Book, hybrid short 64, 30/channel | 9 → 9 | 27 → 29 | 41 → 48 | — | .102 → .107* | 37 → 41 | +4.2 pp |

*MRR@10 on the ten returned hybrid results. The final row has 11 wins and 4 losses (p = .119). The quote-clustered 95% bootstrap interval is approximately 0 to +8.7 points. On the short 512 book-scoped dense result, the interval is −3.0 to +9.0 points (p = .405). Long queries sometimes improve candidate recall at 50 while degrading at ten. Model changes alone do not overcome the difficulty of matching commentary to primary text. Source: [2025 long-context RELiC](https://github.com/katherinethai/long_context_relic).

Per-book top-ten counts on the short queries:

| Book | Questions | Dense 64 | Dense 512 | Hybrid 64, 30/channel |
|---|---:|---:|---:|---:|
| Frankenstein | 55 | 13 → 12 | 12 → 16 | 16 → 20 |
| The Awakening | 60 | 16 → 13 | 16 → 16 | 15 → 18 |
| The Scarlet Letter | 51 | 9 → 13 | 10 → 11 | 10 → 10 |

Quantization accounts for little of the difference. On the blind diaries the fresh original float32 and shipped int8 each find 84 source days in the top ten, and the tuned float32 and int8 find 105 and 104. On the book-scoped short-512 queries, the original float32/int8 both find 38, and the tuned float32/int8 both find 43. The primary comparison therefore reflects the learned representation under the existing storage format.

### Whole-library search

The exhaustive dense search covers 378,240 eligible book chunks. Scratch re-embedding of the entire library with the merged model took 575 seconds on this Mac's MPS device. The shipped vectors and a 64-chunk fresh baseline sample had a median cosine of 0.99902. The same 166 RELiC questions search the entire library with no book filter. The compact questions are evaluated both as written and with the source title supplied in the query.

| Query condition | Hit@1 | Hit@5 | Hit@10 | Hit@50 | MRR | Full quote@10 | Δ Hit@10 (95% interval) |
|---|---:|---:|---:|---:|---:|---:|---:|
| Untitled, 64 tokens | 3 → 7 | 11 → 16 | 15 → 20 | 25 → 45 | .040 → .075 | 13 → 18 | +3.0 pp (−1.2, +7.3) |
| Untitled, 512 tokens | 4 → 6 | 12 → 17 | 17 → 24 | 33 → 49 | .049 → .076 | 14 → 20 | +4.2 pp (−0.6, +9.1) |
| Title supplied, 64 tokens | 10 → 7 | 27 → 26 | 33 → 32 | 71 → 64 | .112 → .103 | 29 → 28 | −0.6 pp (−6.5, +5.4) |
| Title supplied, 512 tokens | 10 → 10 | 29 → 24 | 37 → 39 | 71 → 64 | .112 → .118 | 33 → 33 | +1.2 pp (−4.3, +6.9) |

The fine-tune is more useful when the source book is unspecified (20 additional top-50 hits at the 64-token limit). Supplying the book title dramatically helps both encoders in the top ten. Under that condition the fine-tune has no reliable gain and returns fewer source quotations at 50. The 64-token titled condition has 11 wins and 12 losses at ten, p = 1.000. The existing encoder with title context is the stronger baseline for library queries whose source is known. This confirms the decision to retain the current app encoder.

## Follow-up: diary fusion settings (added 2026-12-31)

This test asks whether a different way of combining dense and keyword results keeps more of the fine-tune's gain. It uses the app-sized diary search above (30 candidates per channel, 10 returned) and reproduces its earlier counts exactly. Fourteen rules were scored for each encoder on the 47+50 regression questions: RRF with keyword weight 0, 0.25, 0.5, 0.75 or 1, and rare-word rescue (words in at most 30, 100 or 300 passages, 1 to 3 slots in the top five). The rule for each encoder was chosen by hits at five plus hits at ten, averaged with adjacent settings. The choice was locked before the 140 questions were scored. The pass mark, also set first and new for this test, was at least +5 points at five over today's app and no loss at ten.

The original encoder kept today's equal weight; a later check of weights 1.5, 2 and 3 found them worse. The tuned encoder chose keyword weight 0.5. Rescue scored below weighted RRF for both encoders.

| Source day | Hit@1 | Hit@5 | Hit@10 | MRR@10 | Change at five (95% interval) | Change at ten (95% interval) |
|---|---:|---:|---:|---:|---:|---:|
| 97 regression, today: original, weight 1 | 30 | 55 | 66 | .425 | - | - |
| 97 regression, tuned, weight 1 | 30 | 53 | 69 | .416 | -2.1 pp (-9.3, +5.2) | +3.1 pp (-3.1, +9.3) |
| 97 regression, tuned, weight 0.5 | 30 | 58 | 69 | .417 | +3.1 pp (-6.2, +12.4) | +3.1 pp (-4.1, +11.3) |
| 140, today: original, weight 1 | 54 | 88 | 106 | .489 | - | - |
| 140, tuned, weight 1 | 54 | 89 | 108 | .500 | +0.7 pp (-4.3, +5.7) | +1.4 pp (-4.3, +7.1) |
| 140, tuned, weight 0.5 | 53 | 98 | 110 | .508 | **+7.1 pp (+1.4, +13.6)** | +2.9 pp (-3.6, +9.3) |

On the 140, the tuned encoder with weight 0.5 gains 15 questions and loses 5 at five (p = .041). With the prior alternate judgments the change at five is also +7.1 points (92 to 102, p = .041). By diarist at five: Pepys 46 to 55 of 80, Evelyn 28 to 31 of 40, Boswell 14 to 12 of 20. Boswell also falls from 15 to 13 at ten, and Pepys falls from 31 to 27 at one.

The mark at five is met. The agreed +5-point target at ten is not. The interval at five does not rule out a gain below 5 points, and the gain on the 97 is less than half as large. The 140 questions suggested this experiment, so this is a regression result, not a blind one. The p values are not corrected for multiple comparisons.

**Sensitivity, checked afterward.** Weights 0.25, 0.5 and 0.75 tie at five on the 97, so 0.5 was picked by the averaging. On the 140 they give 96, 98 and 96 at five, and 110 at ten each. The gain does not depend on the exact weight. The original encoder reaches 92, 89 and 91 at five with the same weights but drops to 101 at ten, so the reweighting helps the tuned encoder more.

**Books.** The diary rule must not be applied to books. With the original encoder on the 166 aligned RELiC questions, weight 0.5 lowers hits at ten from 41 to 35 (4 gained, 10 lost, p = .180) and hits at five from 27 to 26. Books should keep the original encoder, their current vectors and equal weight. Books and diaries share `rrf_fuse`, so a diary weight must be a diary-only parameter, not a change to that function or its constant.

**Mixed searches.** The tuned encoder gives lower cosines. The median best diary score on the 140 questions is 0.568, against 0.659 for the original. Whole-library search compares diary and book cosines directly and uses a rescue tolerance of 0.15 calibrated on the original encoder. Two encoders do not share one cosine scale, so changing the tolerance alone is not enough. A tuned diary encoder would push diary passages down in mixed results until that merge is changed and tested. Questions that name Boswell also search the books, so they would be affected.

Script: [bench_diary_fusion.py](../benchmarks/bench_diary_fusion.py), stages `select`, `confirm`, `books`, `sensitivity` and `blind`. Ranks and locked settings are in `.kgcache/diary_fusion/`.

## Second blind diary test (added 2026-12-31)

This test checks the follow-up's +7.1 points on new questions. A script drew 392 diary days (seed 20261231; 230 Pepys, 120 Evelyn, 42 Boswell). It skipped every day used by an earlier question set and every day that appeared in a fine-tuning example. Eight AI agents each wrote one modern-English search per day from the diary text alone. They were not told about the models, the purpose or any search result. All 392 evidence quotes were found verbatim in the source day. The rules were locked before the questions were written, and the questions before scoring.

The comparison was the tuned encoder with keyword weight 0.5 against today's app. The pass mark was at least +5 points at five with p < 0.05, and no loss at ten.

| 392 questions, source day | Hit@1 | Hit@5 | Hit@10 | MRR@10 | Change at five (95% interval) | Change at ten (95% interval) |
|---|---:|---:|---:|---:|---:|---:|
| Today: original, weight 1 | 177 | 258 | 284 | .537 | - | - |
| Tuned, weight 0.5 (main comparison) | 173 | 256 | 289 | .537 | **-0.5 pp (-4.3, +3.3)** | +1.3 pp (-2.3, +4.8) |
| Tuned, weight 1 (secondary) | 174 | 260 | 295 | .539 | +0.5 pp (-2.8, +3.8) | +2.8 pp (+0.3, +5.6) |

**It fails.** At five the tuned encoder gains 26 questions and loses 28 (p = .892). At ten it gains 29 and loses 24 (p = .583). Both intervals exclude a 5-point gain. By diarist at five: Pepys 131 to 132 of 230, Evelyn 95 to 93 of 120, Boswell 32 to 31 of 42. The gain on the 140 was most likely chance, helped by the experiment having been suggested by those same questions.

The secondary row at weight 1 gains 21 and loses 10 at ten (p = .071), mostly on Pepys (148 to 160 of 230). That is below the +5-point target and does not justify a second encoder, a rebuild and a new mixed-search merge.

Limits: AI agents wrote the questions while looking at the answer, and only the source day counts as right. Today's app also scores higher here (66% at five) than on the 140 (63%).

Questions, source days, rules and hashes are in [benchmarks/blind_20261231/](../benchmarks/blind_20261231/PROTOCOL.md). Ranks are in `.kgcache/diary_fusion/blind.json`. Now that they have been scored, these questions are a regression set.

## Interpretation and limitations

- The 140 blind diary questions were AI-generated from sampled source dates and all searches were author-scoped. Retrieval of any passage on that day is a proxy for evidence recall. The fixed alternate-date judgments predate this fine-tune, and newly surfaced passages have not been judged. Human-written queries and a fresh blinded judging pass would strengthen the evidence.
- The 47- and 50-question sets are regressions from earlier research. The matched 166 RELiC queries are a subset constrained by source-edition alignment. BIRCO's fixed candidate pools and the aligned Gutenberg questions exercise different retrieval conditions, and the literary tests are related benchmarks.
- RRF results simulate the search pool using current packs and canonical utilities. They do not exercise app UI, device Core ML, worker question planning, graph expansion, or generated answers. Whole-library search here tests book chunks, excluding reference material and section vectors, and uses exhaustive dense ranking. Whole-library lexical fusion and wrong-book hit counts were outside this run. Device inference latency, conversion parity, and end-to-end graph effects remain unmeasured.
- Intervals are paired percentile bootstrap, 10,000 replicates with seed 42, sampled by question for diaries/BIRCO and normalized quote cluster for aligned RELiC. Exact McNemar p values are question-level exploratory comparisons, uncorrected for multiple configurations. The independent blind diary dense comparison provides the clearest result. These estimates do not establish an app-wide improvement.

## Reproduction

Benchmark implementation: [bench_finetuned_bge.py](../benchmarks/bench_finetuned_bge.py). It uses local pack files and the earlier frozen questions (47, 50 and 140) under `~/daylines_test/`, plus the published BIRCO snapshot in the scratch cache. Run with the trained merged checkpoint and already downloaded data present:

```bash
HF_HUB_OFFLINE=1 TOKENIZERS_PARALLELISM=false PYTHONUNBUFFERED=1 \
  .venv/bin/python benchmarks/bench_finetuned_bge.py --device mps
HF_HUB_OFFLINE=1 TOKENIZERS_PARALLELISM=false PYTHONUNBUFFERED=1 \
  .venv/bin/python benchmarks/bench_finetuned_bge.py --device cpu --suites deployment library_titled
```

The fusion follow-up needs the cached vectors from the first command:

```bash
for stage in select confirm books sensitivity blind; do
  HF_HUB_OFFLINE=1 TOKENIZERS_PARALLELISM=false \
    .venv/bin/python benchmarks/bench_diary_fusion.py $stage
done
```

Local artifact paths:

- [Training report](../.kgcache/bge_historical_r8/training_report.json) and [triplet manifest](../.kgcache/bge_lora_triplets/manifest.json).
- [Run manifest](../.kgcache/bge_lora_benchmark/benchmark_manifest.json) with the pack manifest and checkpoint SHA-256 `4d55f93f505fa6e46edb43d64352e508575ca1381edfdf54e4eefb316d9c1952`. The local base model snapshot is `5c38ec7c405ec4b44b94cc5a9bb96e735b38267a`.
- Per-query ranks for [diaries](../.kgcache/bge_lora_benchmark/diary.json), [book-scoped and pooled RELiC](../.kgcache/bge_lora_benchmark/relic.json), [BIRCO](../.kgcache/bge_lora_benchmark/birco.json), [app-sized diary hybrid](../.kgcache/bge_lora_benchmark/deployment_diary.json), [app-sized literary hybrid](../.kgcache/bge_lora_benchmark/deployment_relic.json), [whole-library RELiC](../.kgcache/bge_lora_benchmark/relic_library.json), and [title-context whole-library RELiC](../.kgcache/bge_lora_benchmark/relic_library_titled.json).

The run cache holds generated vectors and third-party benchmark data outside version control. It is reusable for further rank-fusion experiments with this exact checkpoint and these pack files.
