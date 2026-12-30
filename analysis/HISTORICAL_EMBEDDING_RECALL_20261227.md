# Embedding models for historical diary retrieval

**2026-12-27 | GutenbergKG / Knowledge Press**

## Recommendation

Keep BGE-small as the production embedder for now, and improve diary recall with deterministic means only. **Design constraint (EGS, 2026-12-27):** the premise of this system is deterministic knowledge retrieval, so text written by a model does not go into the index. That sets the day-line approach aside even though it measures best, and it counts against the answer-model date planning the worker runs before diary search today. The deterministic options, in order: a better fixed encoder, lexical matching used as a rescue for rare words, and rule-based analysis of the question. The most promising practical model challenger is Snowflake Arctic-Embed-m-v1.5 at 384 or 256 dimensions, fed raw passage text and its query instruction. Across the 47 known-date questions it raises dense top-ten coverage from 34 to 38-40 (5 gained and 1 lost at 384 dimensions int8, 6 gained and none lost at 256), and the 256-dimensional representation reduces vector storage by a third. With plain lexical fusion the top-ten gain shrinks to one question, while the top-five gain stays at 4 to 5. Its model weights are approximately three times larger than BGE-small; the day-line approach showed a comparable or greater improvement using the existing embedder, but it is set aside under the constraint above. E5-small-v2 is the only same-size model that matches or beats the shipped one (34-36 vs 34 at ten and 29-34 vs 29 at five, depending on input and encoding). Adopting Arctic-m is more than a model swap: its gain needs raw passage text and a query instruction, and the pipeline provides neither today (see Storage and migration). BGE-base improves early ranking but has the same top-ten coverage as the shipped model. The compact Granite, GTE-small and Arctic-s models do not improve dense coverage.

**Correction, 2026-12-27.** The first version of this report scored Arctic-m on the structured DocKG input (`KIND`/`NAME`/`FILE` header), which costs that model about six questions at five and four at ten, and described its gain as modest. The rows are now labeled by input, and the raw-text rows were added from a second harness that reproduces the original rows to within one question (`~/daylines_test/embed_recon_20261227/recon.py` and `recon2.py`; ranks in `final_ranks.json`, log in `recon.log`).

**Update, 2026-12-29: blind test result.** Keep BGE-small with keyword search. On 140 new diary questions Arctic-m and the small re-sorter (MiniLM) both did worse than BGE-small with keyword search, so the case for Arctic-m above no longer holds. The large re-sorter, bge-reranker-v2-m3, put a right answer in the top five for 108 questions against 91. It was the one model worth trying (since dropped, see below). This replaces the advice below to try the small model. See [Blind diary test](#blind-diary-test-added-2026-12-29).

**Correction, 2026-12-29.** The keyword baseline in these tests is not what the worker does today: its diary search uses BGE-small alone. In the worker's own code the right day is in the top five for 66 of the 140 questions. Filtering by the diarist's name and adding keyword matching brings that to 89 with no new model, and re-sorting on top brings it to 104. The first two are being added to the worker; the re-sorter was dropped, to keep the worker and the app alike. See [The re-sorter in the real worker](#the-re-sorter-in-the-real-worker-added-2026-12-29).

**Earlier the same day.** On 166 book questions Arctic-m roughly ties the shipped BGE-small, and raw text, its best diary input, gives no reliable gain there. The recommendation to keep BGE-small stands. See [Book comparison on RELiC quotations](#book-comparison-on-relic-quotations-added-2026-12-29).

Re-sorting BGE-small's results with a second model helps diaries but not books: the right day is in the top five for 32 (small model) or 36 (large model) of 47 questions, against 26 with BGE-small plus keyword search. Try the small model on diaries only, on the blind question set. The diary pack has also changed since the tables in this report were made: dense BGE-small now scores 23 at five and 29 at ten, not 29 and 34. See [Re-sorting BGE-small results](#re-sorting-bge-small-results-added-2026-12-29).

Do not promote any candidate solely on these results. The recommended next gate is a blind question set with independent relevance judgments, scored beside the existing 47-question regression set, comparing the current pack with (a) Arctic-m at 256 and 384 dimensions, if model conversion and on-device latency are acceptable, and (b) rescue-only lexical matching on the current encoder. A rule-based spelling list and WordNet synonyms were built and tested; neither adds anything on these questions (see Period spelling list and lexical rescue).

## Evidence from earlier work

- The April 22 [DocKG embedding comparison](embedder_benchmark_20260422_235957.md) compared MPNet, MiniLM and BGE-small over eight literary works and five broad themes. It measured average returned similarity and included scores inherited by graph neighbors, without relevance judgments. Different embedding models have different cosine distributions, so the result establishes neither relative recall nor passage relevance.
- The April 28 [PyCodeKG embedder summary](../../pycode_kg/analysis/embedder_benchmark_summary.md) favored BGE-small over Nomic and larger BGE on its hybrid score. Its five Pepys passages were queries against a Python codebase, intentionally out of domain. The experiment cannot adjudicate historical passage recall.
- October 29 [MemoryKG measurements](../../kgrag_priv/docs/MEMORYKG_ADVERTISE_PLAN_2026-10.md) supported BGE-small over MiniLM on most memory benchmarks, including LoCoMo and LongMemEval top-1. These are useful fleet evidence and a separate task.
- The December 23 [Diary Answers Plan](../../kgrag_priv/docs/KNOWLEDGE_PRESS_DIARY_ANSWERS_PLAN.md) directly compared 15 historical diary questions. The relevant day reached the top five for BGE-small 8/15, BGE-base 8/15 and BGE-large 11/15. Large recovered the buried cheese and last entry. Eric rejected large for the app and build; base remained open. Adding the BGE query instruction did not help the initial experiment.
- The December 24 test of modern-language day lines on 47 queries improved right-day top-ten coverage from 32/47 to 41/47 on the original pack, and improved evidence in the ten passages sent to the model from 32/47 to 39/47 using one line per piece. Cutting notes alone reduced these measures; cut plus lines regained much of the retrieval benefit. The lines and note cut remain a proposed combined change. The 32 additional questions were written after the lines were generated, a stronger test than the original 15 used to shape the approach. The archived artifacts are `~/daylines_test/score_all4.log`, `passage_one1.log` and `passage_one0.log`.
- The December 26 [journal](../../kgrag_priv/journal/2026-12-26.md) records the deployed worker improvement (PR #337, 1.47.1). Showing actual retrieved dates to the model raised right-day evidence in twelve passages from 24 to 35 of 44 for Qwen3 8B and 32 to 37 for Qwen4. The on-device variant did not justify shipping. These improvements establish that search policy and evidence delivery matter independently of the embedder.

## Literature survey

| Research | Relevance to our corpus |
|---|---|
| [Thakur et al., BEIR (2021)](https://arxiv.org/abs/2104.08663) | Across heterogeneous tasks, BM25 is a robust zero-shot baseline. Late interaction and reranking perform strongly at increased computational cost. Keep lexical retrieval available. |
| [Muennighoff et al., MTEB (2023)](https://arxiv.org/abs/2210.07316) | Embedding quality depends on task and domain. Use retrieval scores for candidate selection, then evaluate dated evidence against the corpus. |
| [Robertson & Willett, Historical word forms (1992)](https://www.sigmod.org/publications/dblp/db/conf/sigir/RobertsonW92.html) and [Koolen et al., historical document retrieval (2006)](https://drops.dagstuhl.de/entities/document/10.4230/DagSemProc.06491.3) | Historical spelling and vocabulary changes create a particular retrieval problem. Historical variants and query expansion are well-motivated. The latter work studied historical Dutch. |
| [Manjavacas & Fonteyn, MacBERTh (2021)](https://aclanthology.org/2021.nlp4dh-1.4/) | Pretraining on English from 1450–1950 improves several historical NLP tasks. MacBERTh is a possible backbone for a historical retriever trained contrastively on modern questions and historical passages. Its pretrained masked-language-model checkpoints alone do not establish retrieval quality. |
| [Thai et al., RELiC (2022)](https://aclanthology.org/2022.acl-long.517/) | 78,000 quotations paired with critical discussion from literary texts. A task-trained dense retriever improves on baselines; expert-labeled analysis shows that interpreting literary evidence is difficult. Directly relevant to broader Gutenberg theme queries. |
| [Günther et al., Late Chunking (2024)](https://arxiv.org/abs/2409.04701) and [ConTEB (2025)](https://arxiv.org/abs/2505.24782) | Context-sensitive passage vectors can help when an isolated short fragment has pronouns or a missing antecedent. Test author/date/day context or adjacent passages without replacing source citations. |
| [BRIGHT (2024)](https://arxiv.org/abs/2407.12883) | Retrieval requiring reasoning remains difficult for leaderboard-leading general embeddings; query reasoning can help. Relevant to abstract themes and historical causal questions. |

### Candidate models

| Model | Parameters | Dimensions | Deployment considerations |
|---|---:|---:|---|
| [BGE-small-en-v1.5](https://huggingface.co/BAAI/bge-small-en-v1.5) | 33M | 384 | Current MIT-licensed BERT/WordPiece/CLS/Core ML pipeline. Original MTEB retrieval 51.68. |
| BGE-base / large v1.5 | 109M / 335M | 768 / 1024 | Same architecture family; larger vector stores and model weights. Large original MTEB retrieval 54.29. |
| [Granite-small-English-R2](https://huggingface.co/ibm-granite/granite-embedding-small-english-r2) ([report](https://arxiv.org/abs/2508.21085)) | 47M | 384 | Apache-2.0, ModernBERT, 8K context, new tokenizer. IBM reports English MTEB v2 retrieval 53.9 for both this and BGE-small; strong long-document results. Core ML parity and latency need measuring. |
| [Snowflake Arctic-Embed-s](https://huggingface.co/Snowflake/snowflake-arctic-embed-s) ([report](https://arxiv.org/abs/2405.05374)) | 33M | 384 | Apache-2.0, BERT-based, original MTEB retrieval 51.98; query instruction. |
| [E5-small-v2](https://huggingface.co/intfloat/e5-small-v2) | 33M | 384 | Same BERT/WordPiece vocabulary as BGE-small; mean pooling and `query: `/`passage: ` prefixes, so the Core ML graph and both encode paths change. |
| [Snowflake Arctic-Embed-m-v1.5](https://huggingface.co/Snowflake/snowflake-arctic-embed-m-v1.5) | 109M | 768 (Matryoshka 256) | Apache-2.0, BERT/CLS. Published original MTEB retrieval 55.14 full, 54.2 at 256 dimensions. At 256 dimensions it requires less vector storage than our current encoder, despite larger weights. |
| [Qwen3-Embedding-0.6B](https://huggingface.co/Qwen/Qwen3-Embedding-0.6B) ([paper](https://arxiv.org/abs/2506.05176)) | 596M | 1024 (truncatable) | Apache-2.0, task-instructed query, long context, decoder-based last-token pooling. English MTEB v2 retrieval 61.83 in the model card. Server-side quality candidate; weight size and conversion are substantial. |
| [EmbeddingGemma 2](https://gemma.ai/models/embeddinggemma/model-card-v2/) ([paper](https://arxiv.org/abs/2610.37364)) | 270M text encoder | 768 (truncatable) | New 2026 on-device model with 8K context and task prefixes. Worth revisiting for platform-supported inference, but requires compatible tokenizer, runtime and model terms. |
| [Jina v5 text small](https://huggingface.co/jinaai/jina-embeddings-v5-text-small) | 677M | 1024 (truncatable) | Strong 2026 retrieval results, substantial model size, published weights CC BY-NC; commercial licensing would have to be addressed. |

The two versions of MTEB have different task sets. Scores are model-card-reported nDCG@10. Compare only within a benchmark version and use our measured dated-evidence hit rates for the diary decision.

## New evaluation methodology

The experiment reads the December 24 Swift diary pack at GutenbergKG commit `900809a2`, with 33,616 searchable passages across Pepys (23,572), Evelyn volumes 1 and 2 (3,532 and 3,461), and Boswell (3,051). The pack excludes 1,131 mostly-editorial chunks. Mixed notes and year-end bookmarks may still be searchable. The pack SHA-256 is `2071e090526c6b29451f72213fc5db500917add5f93dd8e66d8aa351c542d73d`; vectors SHA-256 is `5275e475470fd489a0ca7b4f6b643bea95f88104aac89bcdffbf933535965386`.

The question set is the original 15 from `~/daylines_test/embtest.py` and the independent 32 from `~/daylines_test/newq.py`. Queries use the text as archived, with author scope (both Evelyn volumes, Boswell for Johnson). The target is any searchable passage of the annotated day or date range. The resulting hit rate measures dated evidence. Passage-level all-relevant recall requires explicit passage judgments, and a passage on the correct date may still fail to answer. Each model embeds every eligible passage afresh, with the existing DocKG canonical input (`KIND`, `NAME`/`TITLE`, `FILE`, text capped at 1,024 characters) or raw passage text as labeled. The current int8 sidecar is also directly tested. The canonical text rebuild had mean cosine 0.999009 against the first 64 shipped vectors. Similarities use normalized vectors and exhaustive dot products with no ANN. All comparisons use consistent author scope, no graph expansion, no answer-model or date guesses, and no prompt assembly.

The lexical baseline uses the existing FTS5 Porter/Unicode index; the full query phrase is tried first, then OR terms. Hybrid uses RRF with k=60, combining the first 100 results per channel. The two ranks recorded are the first passage with a gold date, and the first distinct day with a gold date. This benchmark isolates retrieval. The app's output limits, day grouping, date picking and synthesis can change downstream scores. The 47 cases overlap prior development and serve as a regression set. Timings are MPS encoding runs on this Mac with local model caches and include overhead, not mobile latency guarantees.

## Results on all 47 queries

Counts are questions with at least one matching dated passage in the top k; denominators are 47 overall and 32 for the later question set. MRR refers to the first matching dated passage. The hybrid day columns deduplicate dates.

| Model / input | Dense @5 | Dense @10 | Later 32 @10 | Dense MRR | Hybrid passage @10 | Hybrid day @5 | Hybrid day @10 |
|---|---:|---:|---:|---:|---:|---:|---:|
| BGE-small (shipped int8) | 29 | 34 | 24 | 0.471 | 32 | 28 | 33 |
| BGE-small structured | 28 | 34 | 24 | 0.467 | 31 | 28 | 33 |
| BGE-small structured + query instruction | 28 | 33 | 22 | 0.439 | 31 | 27 | 32 |
| BGE-small raw text | 25 | 31 | 21 | 0.415 | 34 | 26 | 34 |
| Granite-small R2 structured | 26 | 29 | 19 | 0.420 | 33 | 28 | 33 |
| Granite-small R2 raw text | 26 | 32 | 20 | 0.420 | 32 | 29 | 32 |
| Arctic-s structured | 26 | 29 | 21 | 0.401 | 31 | 26 | 31 |
| Arctic-s raw text | 28 | 32 | 22 | 0.481 | 33 | 28 | 34 |
| BGE-base structured | 33 | 34 | 24 | 0.502 | 32 | 28 | 34 |
| Arctic-m v1.5 768d structured | 26 | 33 | 24 | 0.454 | 31 | 30 | 31 |
| Arctic-m v1.5 768d int8 structured | 26 | 33 | 24 | 0.440 | 31 | 30 | 31 |
| Arctic-m v1.5 384d structured | 27 | 36 | 26 | 0.457 | 32 | 30 | 33 |
| Arctic-m v1.5 384d int8 structured | 26 | 36 | 26 | 0.443 | 32 | 30 | 32 |
| Arctic-m v1.5 256d structured | 25 | 35 | 27 | 0.422 | 33 | 31 | 33 |
| Arctic-m v1.5 256d int8 structured | 25 | 35 | 27 | 0.419 | 33 | 30 | 33 |
| Arctic-m v1.5 768d raw text | 32 | 39 | 27 | 0.537 | 34 | 31 | 34 |
| Arctic-m v1.5 768d int8 raw text | 33 | 40 | 28 | 0.534 | 34 | 31 | 34 |
| Arctic-m v1.5 384d raw text | 32 | 39 | 27 | 0.563 | 34 | 32 | 34 |
| Arctic-m v1.5 384d int8 raw text | 32 | 38 | 27 | 0.550 | 34 | 32 | 34 |
| Arctic-m v1.5 256d raw text | 33 | 40 | 28 | 0.559 | 34 | 33 | 34 |
| Arctic-m v1.5 256d int8 raw text | 32 | 40 | 28 | 0.553 | 34 | 33 | 34 |
| Arctic-m v1.5 384d raw text, no query instruction | 13 | 17 | 11 | 0.256 | not run | not run | not run |
| E5-small-v2 raw text | 32 | 34 | 24 | 0.492 | 33 | 31 | 33 |
| E5-small-v2 structured int8 | 34 | 36 | 25 | 0.513 | 33 | 30 | 33 |
| GTE-small raw text | 25 | 33 | 23 | 0.395 | 35 | 28 | 35 |
| BGE-large structured | 34 | 38 | 25 | 0.583 | 36 | 31 | 37 |
| Qwen3-Embedding-0.6B raw text | 33 | 39 | 27 | 0.619 | 36 | 30 | 36 |

BM25 alone retrieved the correct date in 24/47 at five and 30/47 at ten. The plain RRF configuration at depth 100 did not improve total coverage over shipped dense search on these questions. Lexical matching is still important for names, literal quotations and targeted historical variants. The fusion weights and candidate depths require tuning on held-out examples. Plain diary search on the Python server is dense cosine, while the native pack search supports lexical fusion and the current worker supplements cosine with its query and date planning.

Input format is model-specific. The structured header helps BGE-small (34 vs 31 at ten) and BGE-base, and hurts both Arctic models. The Arctic models also depend on their query instruction: without it Arctic-m falls to 17/47 at ten.

On raw text, Arctic-m at 384 dimensions int8 gained five questions and lost one at top-ten compared with the shipped baseline (medway, dover, lowestoft, nell-door and rebuild-plan gained; iona lost). At 256 dimensions int8 it gained six and lost none. At top-five it gained five and lost two at 384, and gained six and lost three at 256. The later 32-question subset gained three and four questions at ten. Plain RRF with BM25 removes most of the top-ten gain (hybrid day at ten 34 vs 33) and keeps the top-five gain (32-33 vs 28), so fusion weights matter as much as the model here. A sign test on 5-1 or 6-0 is suggestive, not conclusive, at this sample size. The hybrid columns for the added rows come from the second harness, which reproduces the original hybrid columns to within one question.

E5-small-v2 has the same size, dimension and WordPiece vocabulary as BGE-small, with mean pooling and `query: `/`passage: ` prefixes. On the structured input at int8 it gained four and lost two at ten, and gained six and lost one at five; the fp32 and raw-text variants score 34-35 at ten and 29-33 at five, so the gain is not robust to configuration. It recovers the cheese (rank 2), last-entry (7) and navy-speech (6) cases together, which no other small model does (Granite finds the cheese only), loses czar and the Pepys fire, and does not recover medway or lowestoft. BGE-large and Qwen3-Embedding-0.6B mark the ceiling at 38-39 of 47 and are too heavy for the app.

BGE-base moves five more questions into the dense top five than freshly embedded BGE-small, with two gains and two losses at ten. It improves Pepys specifically (19/29 vs 17/29), while Evelyn drops (10/13 vs 12/13). Boswell stays 5/5. Arctic-m 384 int8 reaches 20/29 Pepys, 11/13 Evelyn, and 5/5 Boswell on the structured input, and 21/29, 13/13 and 4/5 on raw text; at 256 int8 raw text it reaches 22/29, 13/13 and 5/5. The full evaluation finds no compelling benefit from BGE query prefixing or removing the structured input universally.

### Important failures

| Case | Shipped BGE-small | Granite-small structured | BGE-base structured | Arctic-m 384 int8 raw text | Arctic-m 256 int8 raw text |
|---|---:|---:|---:|---:|---:|
| coronation | 34 | 2 | 5 | 12 | 10 |
| fire-pepys | 5 | 14 | 5 | 7 | 6 |
| medway | 24 | 16 | 17 | 3 | 2 |
| cheese | 409 | 3 | 224 | 169 | 107 |
| tea | 4 | 1 | 1 | 1 | 1 |
| last | 31 | 259 | 21 | 1305 | 1408 |
| wig | 70 | 996 | 40 | 1554 | 845 |
| deb | 346 | 52 | 1135 | 280 | 309 |
| mother | 5 | 21 | 2 | 2 | 6 |
| navy-speech | 233 | 106 | 310 | 24 | 47 |

Granite makes the cheese and coronation queries much easier while sending the wig and last entry further down. Arctic-m on raw text recovers Medway and brings the coronation and cheese closer, while sending the wig and the last entry far down. Domain mismatch is query-specific, so a single generic model can exchange one failure for another.

A second exploratory scored run used 18 hand-read, individually identified passages, from all four diary volumes, with modern paraphrases. The 2,227-candidate pool comprised a fixed-seed random sample of 1,600 passages, all targets and the top 40 full-index BGE-small matches for each query. With fresh raw-text vectors and plain questions, top-ten target hits were BGE-small 9/18, BGE-base 12/18, BGE-large 12/18, MiniLM-L6 7/18. This is a sampled known-item diagnostic, biased toward BGE-small hard negatives, and gives no full-corpus recall estimate. It supports the possibility of more capable encoders and corroborates the earlier large-model test.

A third run used 50 new dated questions (38 Pepys, 12 Evelyn) written as modern paraphrases before any model was scored, over every chunk of the per-diary graphs (24,379 Pepys, 7,143 Evelyn, editorial notes included), raw text, exhaustive search. The right day was in the top five for BGE-small 25/50, E5-small-v2 31, GTE-small 31, Arctic-s 32, BGE-base 35, Arctic-m 37 (13 gained and 1 lost against BGE-small; 36 at 384 dimensions int8), BGE-large 38 and Qwen3-Embedding-0.6B 39. It agrees with the 47-question run on the ordering and on Arctic-m. About two thirds of its questions cover the same events as the 47, so it is a paraphrase check, not an independent sample. BGE-small ran on raw text there, its weaker input, so the gap to the shipped configuration is overstated by about three questions. Script and scores: `~/daylines_test/embed_recon_20261227/bakeoff.py` and `bakeoff_report.json`.

### Historical lexical expansion

A small illustrative FTS5 check used the already-known words of a target diary entry to isolate how much lexical mismatch costs. The correct day was at rank 1 for `"Parmazan cheese"`, rank 6 for `"periwigg-maker"`, rank 1 for `"cup of tee"`, rank 1 for `"keeping of my journal"`, rank 9 for `"Chatham"` in the Medway window, and rank 1 for `"King" AND "crown" AND "sceptre"` for the coronation. These terms were selected after reading the answers; they demonstrate the mechanism and should not be treated as a held-out improvement. In the existing pack some hits can still include editor material. A period spelling dictionary, historical place/person aliases and source-grounded modernization can improve query coverage without additional inference at runtime. Day lines give broader paraphrases than hand-written aliases.

### Period spelling list and lexical rescue (added 2026-12-27)

A spelling list was built with no model: every diary word absent from the system dictionary (`/usr/share/dict/words`, with simple inflections) is rewritten by 24 early-modern spelling rules (final `e`, `ll`, `ck`, `y` for `i`, doubled consonants, `z` for `s` and so on, up to three steps), and kept when it lands on exactly one dictionary word. Of 30,103 distinct words, 9,096 are not in the dictionary and 3,100 map to 2,928 modern words: `periwigg`, `perriwigg` and `perriwig` to periwig, `journall` to journal, `crowne` to crown, `dyet` to diet, `publick` to public, `musick` to music, `chocollatte` to chocolate, `poyson` to poison. Proper nouns produce false matches (`rutland` to outland, `normandy` to normanly) and would need a capitalization filter. It does not reach `Parmazan` (two edits from Parmesan) or `tee` (itself a dictionary word).

The test adds each question word's period forms to the lexical query, on shipped BGE-small with the structured input. Dense alone is 28 at five and 34 at ten of 47.

| Lexical use | Spelling list | Top 5 | Top 10 | Gained at ten | Lost at ten |
|---|---|---:|---:|---|---|
| Plain RRF, every word | no | 27 | 30 | 3 | 7 |
| Plain RRF, every word | yes | 26 | 31 | 3 | 6 |
| Rescue, words in at most 30 passages, 2 slots | either | 28 | 34 | 0 | 0 |
| Rescue, at most 100 passages, 3 slots | either | 29 | 35 | coronation, lowestoft | fire-evelyn |
| Rescue, at most 300 passages, 3 slots | either | 29 | 36 | dover, lowestoft | none |

Rescue means: only question words that are rare in that diarist's text are searched, and their best two or three passages take fixed places inside the top five; everything else stays in dense order. Three findings. Plain rank fusion hurts, as the December 21 test found. Rescue is safe and gains up to two questions at ten with no loss in its best cell; the six cells were chosen after seeing these questions, so that needs the blind set. The spelling list changes nothing in any cell: the misses are not spelling. They are vocabulary and paraphrase (the question says wig and the diary says periwigg; the question says stopped writing and the diary says keeping of my journal), which a spelling list cannot bridge. Event names (Medway to Chatham) would need a small curated alias table.

**WordNet synonyms.** The same test with WordNet 3.0 synonyms (noun and verb senses of each question word, then the spelling list applied to the synonyms) does not help either.

| Lexical use | Senses used | Top 5 | Top 10 | Gained at ten | Lost at ten |
|---|---|---:|---:|---|---|
| Rescue, at most 300 passages, 3 slots | none (baseline above) | 29 | 36 | dover, lowestoft | none |
| Rescue, at most 300 passages, 3 slots | first | 26 | 34 | dover | fire-evelyn |
| Rescue, at most 300 passages, 3 slots | first two | 25 | 33 | none | fire-evelyn |
| Rescue, at most 300 passages, 3 slots | all | 25 | 34 | none | none |
| Rescue, at most 100 passages, 3 slots | first | 27 | 34 | coronation | fire-evelyn |
| Plain RRF, every word | first | 26 | 31 | 3 | 6 |
| Plain RRF, every word | all | 27 | 32 | 3 | 5 |

Synonyms add noise faster than signal: coach brings in handler, manager and train; coronation brings in enthronement and investiture, which the diarists do not use. WordNet also lacks the link that mattered: it lists periwig and peruke as kinds of wig, not as synonyms, so wig expands only to `wigg`. Following kind-of links was not tested and would widen the query further. On this evidence, general-purpose word expansion is not the route; the deterministic gains found so far are the encoder (Arctic-m) and rescue on rare words as written.

Scripts, list and ranks: `~/daylines_test/embed_recon_20261227/spell.py`, `wordnet_test.py`, `period_spelling.json`, `spell_ranks.json`, `wordnet_ranks.json`, `spell.log`.

## Period-specific models (added 2026-12-27)

Two quick checks, both on the shipped diary pack with the structured passage input and plain questions.

**MacBERTh as is.** The historical-English BERT, mean-pooled with no retrieval training, puts the right day in the top ten for 13 of 47 questions (8 of 47 on raw text), against 34 for shipped BGE-small. A masked-language model is not a retriever; it would need contrastive training before it could be compared.

**BGE-small fine-tuned on day lines.** Training pairs are 12,621 modern-English day lines from Pepys 1660-1666, each paired with one passage from the roughly 900-character piece it was written from; Qwen3-Embedding-0.6B picks the passage within that piece. Loss is multiple-negatives ranking (in-batch negatives, scale 20), batch 64, AdamW 2e-5, two epochs (395 steps), all weights updated.

| Test | Base | Tuned, 1 epoch | Tuned, 2 epochs |
|---|---:|---:|---:|
| Held-out day lines, Pepys 1667-69 (n=1000), day in top 10 | 74.5% | 89.0% | 90.1% |
| Held-out day lines, Evelyn (n=1000), day in top 10 | 91.9% | 98.2% | 98.4% |
| Held-out day lines, Boswell (n=1000), day in top 10 | 93.1% | 95.8% | 96.1% |
| 47 questions, top 5 / top 10 | 28 / 34 | 26 / 31 | 27 / 32 |
| 29 held-out questions (Pepys 1667-69, Evelyn, Boswell), top 5 / top 10 | 16 / 21 | 17 / 19 | 17 / 19 |

The tuned model is much better at matching a modern statement of what happened to the period passage, and the gain carries to years and diarists it never saw. It does not help the question set: on the held-out questions it gains medway and loses czar, gibbons and iona at ten. Two questions is within noise at this sample size, but there is no sign of a gain. The likely reason is the form of the query: day lines are statements ("He buried his cheese and wine in the garden"), while the questions are questions ("When did bury his Parmesan cheese, and why?"). Training on statements teaches the model to match statements.

What this shows: domain fine-tuning of the current 384-dimension model works and generalizes across diarists, so a period-adapted retriever does not need a new architecture, tokenizer or pack format. What it does not show: a gain on real questions. The next test is to train on model-written questions for each piece, mixed with the lines, and to score on a blind question set. The effect on the books is unmeasured; a tuned model re-embeds every book vector too. The held-out day lines were written by the same model as the training lines, which flatters those rows.

Script, log and ranks: `~/daylines_test/embed_recon_20261227/tune.py`, `tune.log`, `tune_ranks.json`.

## Storage and migration

The current Swift manifest reports 393,129 book vectors and 33,616 diary vectors, totaling 426,745. These are the uncompressed stored int8 vector payloads (decimal MB, excluding sidecar header, model package, passage pack and other index overhead).

| Dimensions | All vectors | Diaries only | Relative to 384 |
|---:|---:|---:|---:|
| 256 | 109.25 MB | 8.61 MB | 0.67× |
| 384 | 163.87 MB | 12.91 MB | 1× |
| 768 | 327.74 MB | 25.82 MB | 2× |
| 1024 | 436.99 MB | 34.42 MB | 2.67× |

The existing `BGEEmbedder.mlpackage` uses roughly 63 MiB on disk. A 109M-parameter encoder has roughly 218 MB of FP16 weights before conversion overhead and any model quantization. Reducing vector dimension reduces index storage and similarity calculation but leaves encoder weight count and query inference compute largely unchanged. The base and Arctic-m encoders took about 123 and 140 seconds respectively in this run, compared with 20 seconds for small; they overlapped briefly, so these are rough measurements rather than a controlled throughput comparison. Mobile testing is required. Changing the model requires matching document and query vectors, newly generated corpus packs, tokenizer/CLS/prefix parity, manifest checks, recalibration of cosine floors (and similarity edge thresholds where applicable), and regression across books and other installed packs. Equal dimensionality alone does not imply compatible vectors.

Arctic-m carries two further costs. Its measured gain needs raw passage text, and every passage is embedded through DocKG's `_build_index_text` header today; changing that builder also changes the book vectors, and on books raw text gave Arctic-m no reliable gain (see Book comparison on RELiC quotations). It also needs the query instruction on every query path (the shared `embed_query`, the worker handler and the Core ML export); none applies one now, and without it Arctic-m scores 17/47 at ten. E5-small-v2 likewise needs its `query: ` and `passage: ` prefixes on both sides.

The one-line-per-piece approach adds about 14,048 search rows with the existing model (5.39 MB vector payload at 384 dimensions, plus text), and the previous 35B modernization took 103 minutes for the two-line-per-piece run. The app already groups dates and can use retrieved day IDs to locate original text; each modernization line should retain a stable link to source passages and be excluded from final citation text. Cutting editorial notes independently degraded search because some contained useful modern-language terms. A combined cut-plus-lines build should evaluate both recall and source fidelity.

### Core ML export and timing (added 2026-12-28)

Arctic-m v1.5 was exported with the recipe in `export_embedder.py` (torch 2.7.1, transformers 4.46.3, coremltools 9.0; fp16, 64 tokens, CLS pooling, truncation to 256 or 384 dimensions and L2 normalization folded into the graph). The conversion ran without changes and the output matches PyTorch (cosine 1.000000 on the probe sentence; BGE-small 0.999990). The license is Apache 2.0.

| Model | Package | Neural Engine | GPU | CPU only | First load, Neural Engine |
|---|---:|---:|---:|---:|---:|
| Arctic-m v1.5, 256 or 384 dimensions | 217 MB | 1.46 ms | 1.78 ms | 4.39 ms | 2.5 s |
| BGE-small, shipped package | 66 MB | 0.60 ms | 1.27 ms | 1.80 ms | 1.3 s |

Times are the median of 200 single-query calls after warmup on an Apple M5 Max; the Arctic query includes its instruction prefix. Arctic-m is about 2.5 times slower per query and 3.3 times larger. Query time is unlikely to be the obstacle on an older device; the added 150 MB of app size and memory is the real cost, partly offset at 256 dimensions by about 55 MB less vector storage. The oldest supported iPad has not been measured. Script: `~/daylines_test/embed_recon_20261227/coreml_arctic.py`; the exported packages were not kept.

### Book comparison on RELiC quotations (added 2026-12-29)

This run tests whether the diary gain carries over to books. It uses the 2025 RELiC questions for *The Scarlet Letter*, *The Awakening* and *Frankenstein*: literary criticism with a quotation removed, where the task is to find the passage that holds the quotation. Of 182 questions, 166 map to our passages (51, 60 and 55 by book; 151 distinct quotations). That is four fewer than the 170 source matches listed in the RELiC plan below. No question contains its own quotation.

The passages are the 3,087 chunks of the three books in the current bundle. Search is dense only, exhaustive and limited to the source book. A hit is any chunk that touches the quotation. "Full" questions use all the criticism on both sides of the quotation (median 221 tokens). "Short" questions use only the sentence on each side (median 72 tokens). BGE-small as shipped has the header and no query instruction. All other rows below use the instruction. Freshly embedded BGE-small vectors matched the bundle's stored vectors on a 60-passage check (cosine 1.0).

| Model and input | Full top 5 | Full top 10 | Full top 50 | Short top 5 | Short top 10 | Short top 50 |
|---|---:|---:|---:|---:|---:|---:|
| BGE-small structured, as shipped | 23 | 32 | 63 | 27 | 38 | 69 |
| BGE-small raw text | 22 | 34 | 64 | 26 | 35 | 74 |
| Arctic-m v1.5 384d structured | 26 | 38 | 77 | 28 | 37 | 76 |
| Arctic-m v1.5 256d structured | 27 | 40 | 74 | 30 | 38 | 80 |
| Arctic-m v1.5 384d raw text | 23 | 36 | 60 | 20 | 26 | 69 |
| Arctic-m v1.5 256d raw text | 26 | 32 | 60 | 20 | 33 | 73 |
| BGE-large structured | 31 | 40 | 83 | 29 | 41 | 87 |
| BGE-large raw text | 26 | 34 | 75 | 33 | 42 | 84 |

- **Arctic-m roughly ties the shipped model on books.** Its best row, 256 dimensions structured, gains 19 and loses 11 at ten on full questions (+4.8 points, 95% interval -1.3 to +11.4, McNemar p = 0.20). On short questions it gains 16 and loses 16.
- **The best input differs between books and diaries.** Raw text gave Arctic-m its diary gain. On books, compared with the shipped model at ten, raw-text Arctic-m scores 32 vs 32 (256 dimensions) and 36 vs 32 (384) on full questions, and 33 vs 38 and 26 vs 38 on short ones. Adopting Arctic-m would mean raw text for diaries and the header for books.
- **BGE-large is a quality ceiling, not an app candidate.** Its structured top-50 lead is statistically reliable (McNemar p = 0.002 full, 0.003 short). Its top-ten lead is not.

These results give no book-side reason to change the encoder. They do not include the lexical channel, the whole-library scope or int8 vectors, and the questions are literary criticism, not reader questions. This run covers part of steps 2 and 4 of the RELiC plan below. The script, per-question ranks, full tables and question file (SHA-256 `b95ae8f4...`) are in `~/daylines_test/books_bakeoff_20261229/`.

### Re-sorting BGE-small results (added 2026-12-29)

This run tests whether a cross-encoder, a second model that reads the question and a passage together, can put the right passage higher without changing the index. It takes BGE-small's top 50 and the top 50 from keyword search (BM25), pools them, and re-sorts the pool on raw passage text. The baseline is the same two lists merged by RRF (k=60). It is not the worker's diary search, which has no keyword matching (see The re-sorter in the real worker).

**The diary baseline has changed.** The diary pack of 2026-12-29 leaves the editor's notes out of search and has 32,681 searchable passages, against 33,616 in the pack used for the tables above. Dense BGE-small now scores 23 at five and 29 at ten on the 47 questions, down from 29 and 34, because some of the old hits were the editor's notes. The shipped vectors give the same 23 and 29. Arctic-m 256d int8 on raw text scores 29 and 35 on this pack. Do not compare the diary rows below with the earlier tables.

| Method | Diary top 5 (of 47) | Diary top 10 | Books full top 5 (of 166) | Books full top 10 | Books short top 5 | Books short top 10 |
|---|---:|---:|---:|---:|---:|---:|
| BGE-small dense only | 23 | 29 | 24 | 32 | 28 | 38 |
| Dense + keyword RRF (baseline) | 26 | 32 | 29 | 44 | 35 | 43 |
| Re-sorted by ms-marco-MiniLM-L-6-v2 (23M) | 32 | 36 | 10 | 13 | 22 | 29 |
| Re-sorted by bge-reranker-base | 17 | 27 | 9 | 16 | 26 | 37 |
| Re-sorted by bge-reranker-v2-m3 (568M) | 36 | 38 | 30 | 43 | 39 | 48 |

- **Diaries improve.** Against the baseline at five, bge-reranker-v2-m3 gains 11 and loses 1 (McNemar p = 0.006), and MiniLM gains 7 and loses 1 (p = 0.07). The top-ten gains are not statistically reliable (p = 0.07 and 0.29).
- **Books do not.** bge-reranker-v2-m3 roughly ties the baseline. MiniLM is reliably worse on both question lengths, and bge-reranker-base on full questions.
- **Keyword candidates matter.** The right day is in the dense top 50 for 35 of 47 diary questions, and in the pooled set for 40. That is the ceiling for re-sorting. Re-sorting the dense list alone gives bge-reranker-v2-m3 29 at five and 31 at ten.
- **Cost.** On this Mac's GPU, a diary question with about 93 candidates takes a median 38 ms with MiniLM and 434 ms with bge-reranker-v2-m3. Neither has been converted to Core ML or timed on an iPad.

A re-sorter keeps the design constraint on the index: it writes no text and needs no rebuild. It does add a second fixed model at query time. These 47 questions have been used throughout development, so the gain needed a blind check. MiniLM failed it and bge-reranker-v2-m3 held up (see Blind diary test). bge-reranker-v2-m3 looks practical only on the server. Scripts, scores and candidates are in `~/daylines_test/rerank_20261229/`.

### Blind diary test (added 2026-12-29)

This run repeats the diary comparison on new questions. A script drew 140 diary days at random (80 Pepys, 40 Evelyn, 20 Boswell; seed 20261229), skipping every day used in the 47- and 50-question sets. Four AI agents each wrote questions for a quarter of the days, in modern wording, from the diary text alone. They were not told about the models, the purpose or any search result. The questions are test data only and are not indexed. The rules, the main comparison and the pass mark for MiniLM were fixed before any question was written, and the questions were locked before any method ran.

All methods search the 2026-12-29 pack within one diarist. "Keyword" means merging with the top 50 BM25 results by RRF. The baseline is again BGE-small plus keyword search, not the worker's diary search, which has no keyword matching. The source-day score counts any passage of the day the question was written from. The judged score also accepts a passage from another day that answers the question. Three AI judges read the top five of every method without being told which method found what, and accepted 10 such passages.

| Method | Source day top 5 (of 140) | Source day top 10 | Judged top 5 | Judged top 10 | Judged top 5 gained / lost vs baseline |
|---|---:|---:|---:|---:|---|
| BGE-small + keyword (baseline) | 87 | 104 | 91 | 106 | - |
| BGE-small dense only | 71 | 86 | 73 | 88 | 9 / 27 (p = 0.004) |
| Baseline re-sorted by MiniLM | 83 | 93 | 84 | 94 | 11 / 18 (p = 0.26) |
| Baseline re-sorted by bge-reranker-v2-m3 | 107 | 110 | 108 | 111 | 23 / 6 (p = 0.002) |
| Arctic-m 256d int8 raw text, dense only | 69 | 76 | 70 | 78 | 8 / 29 (p < 0.001) |
| Arctic-m 256d int8 raw text + keyword | 74 | 94 | 78 | 97 | 7 / 20 (p = 0.02) |
| Arctic-m + keyword, re-sorted by MiniLM | 77 | 91 | 79 | 93 | 9 / 21 (p = 0.04) |

- **MiniLM fails.** The pass mark was at least 5 points better at five on both scores, with p < 0.05 on the source day. It scored lower than the baseline on both. Its gain on the 47 questions did not repeat.
- **Arctic-m fails.** With keyword search it finds fewer right days in the top five than BGE-small does. Its dense-only lead on the 47 questions did not repeat either (70 against 73).
- **bge-reranker-v2-m3 holds up.** It gains 12 points at five on the judged score, and no diarist does worse. It was a secondary comparison with no pass mark set in advance. Its top-ten gain is not statistically reliable (p = 0.33).
- **Keyword search matters.** Without it, BGE-small drops from 91 to 73 at five.

Limits: AI agents wrote and judged the questions, and wrote them while looking at the answer, which may favor keyword matching. Real readers' questions may differ. Rules, questions, marks and scripts are in `~/daylines_test/blind_20261229/`.

### The re-sorter in the real worker (added 2026-12-29)

This run sends the same 140 blind questions through the worker's own `handler()`, on a copy of the 2026-12-29 bundle, with `corpus` set to `diary` and 12 results. It corrects an assumption in the two sections above: **the worker's diary search has no keyword matching.** It ranks by BGE-small similarity alone, across all four diaries, so the RRF baseline above is better than what the worker does today.

The variants replace only the diary search function, inside the test. "Name filter" limits the search to the diarist named in the question, using the worker's existing `diarist_slugs`; 124 of the 140 questions name one. "Keyword" adds BM25 from the `nodes_fts` index already present in each diary graph, merged by RRF. Each channel supplies 50 candidates. A hit is any passage of the source day.

| Worker diary search | Top 5 (of 140) | Top 8 | Top 12 | Top 5 gained / lost vs today | Median search time |
|---|---:|---:|---:|---|---:|
| As it is today | 66 | 77 | 82 | - | 32 ms |
| + bge-reranker-v2-m3 | 90 | 95 | 99 | 29 / 5 (p < 0.001) | 213 ms |
| + name filter | 72 | 82 | 86 | 6 / 0 (p = 0.03) | 24 ms |
| + name filter + keyword | 89 | 101 | 105 | 32 / 9 (p < 0.001) | 76 ms |
| + name filter + keyword + bge-reranker-v2-m3 | 104 | 107 | 110 | 40 / 2 (p < 0.001) | 456 ms |

- **The name filter and keyword matching come first.** Together they take the top five from 66 to 89 with no new model and no index rebuild, about what the re-sorter gives alone (90).
- **The re-sorter still adds to that.** On top of both, it gains 22 and loses 7 at five (p = 0.008).
- **The re-sorter needs Metal.** These times are from the worker code running directly on this Mac, on the GPU. The worker normally runs in a Linux container, which cannot reach Metal. One route is for the container to call a re-sort endpoint on the host. oMLX has one (`/v1/rerank`). Run through it, the last row scores the same (104, 107 and 110) at a median 639 ms, and the second row the same at 300 ms.

Limits: search only. When a written answer is requested, the answer model also plans the diary search and picks entries. That path was not tested, so these gains may be smaller there. The run was not in the protocol fixed for the blind test, and it reuses the same questions. Script and ranks: `worker_test.py` and `worker_ranks.json` in `~/daylines_test/blind_20261229/`.

**Decision (EGS, 2026-12-29): no re-sorting.** Most readers use the app, which already has the name filter and keyword matching. The re-sorter is 2.3 GB, too large to ship in the app, and using it only in the worker would make the two give different answers. The worker instead gets the app's diary search. It differs from the test's variant: the diarist's name is taken out of the words, each channel supplies three times the number of results asked for, and one word index covers all the diaries. On the 140 blind questions it scores 86 at five, 101 at eight and 108 at twelve, with a median search time of 62 ms. Its top 12 share 96% of their passages with a search of the app's diary pack by the exporter's Python copy of the app's search. The keyword matches agree on 139 of 140 questions; most of the difference is likely the pack's int8 vectors.

## Decision criteria

1. Keep the current model and compare the current pack with the deterministic candidates (Arctic-m, rescue-only lexical matching, rule-based question analysis) on the 47 stable queries and a fresh, blind set of 100–200 cases. Day lines are out of scope under the design constraint. Include exact quotations, names, spelling variants, events, implicit descriptions, dates, multi-date questions and cross-diarist questions. Use individually judged supporting passages and explicit relevant date sets. For the rest of Gutenberg, execute the RELiC evaluation plan below using both published candidate pools and the actual GutenbergKG packs.
2. Measure candidate passage Recall@50, gold-date hit@5/10, evidence passage Recall@10 and nDCG@10, and final grounded answer/date accuracy with the app and worker. For paired comparisons use per-query bootstrap intervals or McNemar tests on binary hit outcomes. Include prompt budget, distractor count and quoted-source integrity. Use the same query phrasing and scope for model comparisons.
3. If a new embedder is still attractive, test Arctic-m at 256 and 384 dimensions, and E5-small-v2 as the same-size option, each with its best input format and query prefix and with the same lexical/planning channels. The Core ML export and Mac timing are done (see Core ML export and timing); test quality parity, query latency, memory and pack size on the oldest supported iPad. Promote only with a materially better evidence result on the blind set (target at least +5 percentage points at top ten), no important regression by author or literary genre, and acceptable measured device resources. A server-only Qwen3-Embedding quality ceiling is an optional diagnostic, given its heavier encoder.
4. (Gray area under the design constraint: the index would hold only source text and the encoder is fixed at query time, but model-written training pairs shape the encoder. EGS to decide.) If substantial historical-language misses persist, train or distill a retrieval-specific 384-dimensional encoder with modern question / authentic historical passage pairs and hard negatives from adjacent entries, similar events and other diarists. Hold out entire works and time ranges. Contrastive training, using historical pretraining as a possible starting point, is better motivated than replacing the current model with a generic masked-language encoder. The first check (see Period-specific models) confirms that fine-tuning BGE-small transfers across diarists, and that the training queries must be questions, not statements. A small cross-encoder reranker can improve server-side ordering when candidate recall is already adequate.

No production indexes or application files were changed by these experiments. New model weights were downloaded to the local Hugging Face cache.

## RELiC evaluation plan (added 2026-12-27)

### Published benchmarks and verified overlap

| Dataset | Scope | Role in the evaluation |
|---|---|---|
| [RELiC (ACL 2022)](https://aclanthology.org/2022.acl-long.517/) ([data](https://drive.google.com/drive/folders/1A-UhzFdeLiEuTa6cvwSmHKMc1gSBvEGB), [code and schema](https://github.com/martiansideofthemoon/relic-retrieval)) | Approximately 78,000 examples across 79 works, with book-disjoint training, validation and test splits | Larger-scale replication and eventual domain-adaptation study; original test answers are evaluated by the authors' submission procedure. |
| [BIRCO-Relic-Test](https://huggingface.co/datasets/mteb/BIRCO-Relic-Test) ([BIRCO paper](https://arxiv.org/abs/2402.14151)) | 100 literary-analysis queries with approximately 50 judged candidates each, available as an MTEB retrieval task | Fast, controlled model comparison with published candidate lists and relevance labels. |
| [Long-context RELiC (ACL 2025)](https://arxiv.org/abs/2506.03090) ([CSV](https://github.com/katherinethai/long_context_relic/blob/main/data/long_context_relic_acl.csv), [evaluation code](https://github.com/katherinethai/long_context_relic)) | 292 human-verified examples across seven works, with explicit gold quotations | Independent evaluation of our existing book passages and full-library search. |

The 2025 CSV was downloaded and checked against our source Markdown. Whitespace, punctuation and case were normalized, retaining letters and digits. Normalized exact substring matches were found for the following books.

| Work | Published examples | Source quotation matches |
|---|---:|---:|
| [The Scarlet Letter](../corpus/american-literature/The%20Scarlet%20Letter/) | 65 | 53 |
| [Frankenstein](../corpus/science-fiction/Frankenstein/) | 56 | 56 |
| [The Awakening](../corpus/american-literature/The%20Awakening%20(Chopin)/) | 61 | 61 |
| **Total** | **182** | **170** |

The other four works are The Great Gatsby (60), What Maisie Knew (31), Ethan Frome (12) and Brave New World (7), which were absent from our corpus at the time of the check. The 12 unmatched Scarlet Letter quotations require edition/alignment investigation. The 170 matches establish source-level ground truth. Chunk-level labels still need to be constructed, including quotations that cross our chunk boundaries.

### Implementation sequence

1. **Freeze the input data and protocol.** Download the official 2025 CSV and the BIRCO queries, corpus and qrels into a gitignored benchmark cache. Record upstream repository or Hugging Face revision, SHA-256, download date, citation and dataset terms. Record the GutenbergKG Git commit, per-book source hashes, Swift pack and vector hashes, model revisions, query instructions, tokenizer revision, pooling and vector dimensions. Select the 170 already matched examples by stable upstream UUID, preserve all 12 unmatched examples in an alignment audit, and freeze the evaluation set before any retrieval tuning. Keep public test labels out of prompts, enrichment inputs and training data. **Verify** 292 CSV rows, 182 in-scope rows, 170 exact source matches, and 100 distinct BIRCO query IDs; account for any changes if upstream data has been revised.

2. **Build quotation-to-chunk judgments.** Implement `benchmarks/prepare_relic.py` to map the CSV book identifier to the corpus catalog's stable book key, locate each normalized gold quotation in the source while retaining the mapping to original character offsets, and join the source spans to indexed passage IDs and offsets from the frozen pack. Record all valid occurrences of repeated quotations and all chunks intersecting a gold span. A query succeeds on full-quotation evidence only when the union of retrieved chunk intervals covers one complete occurrence; separately report whether any supporting chunk is retrieved. Inspect the 12 unmatched quotations for edition differences using a documented, independently reviewed fuzzy matching threshold. Preserve ambiguous cases separately and include only validated alignments in the scored set. Persist UUID, book ID, quote spans, relevant passage IDs, coverage and exclusion reason in JSONL. **Verify** the selected passage IDs exist in the current pack, cover the correct source text, and round-trip to the original quotation. Report counts of multi-chunk quotations, repeated occurrences and any unresolved cases. Treat benchmark coverage and retrieval recall as distinct measures.

3. **Run the compact published benchmark first.** Implement `benchmarks/bench_relic.py` with a BIRCO mode or use the published MTEB `BIRCO-Relic` task. Use the original candidate pool for each query and the official relevance labels; validate the candidate restrictions if running through MTEB. Compare shipped BGE-small, BGE-base, Granite-small-English-R2, Arctic-Embed-s, E5-small-v2 and Arctic-Embed-m-v1.5 (768, 384 and 256 dimensions). Include model-specific query prefixes and required normalization. Collect Recall@1/5/10, MRR, nDCG@10, per-query results and model timing. Also compare the same int8 encoding used in our deployed packs to float32 for the shortlisted models. **Verify** all systems evaluate the same 100 queries and published candidate pools, scoring one known-answer and one failure case manually. Record all results and defer model selection until the full evaluation is complete.

4. **Benchmark GutenbergKG end to end at the retrieval layer.** For each aligned 2025 example, build the query from the supplied prefix and suffix with a neutral missing-quote marker. Supply the source book through the existing book filter for the book-scoped experiment. In the whole-library experiment supply the title as query context and allow every eligible book passage to compete. Use the current production pack as the primary BGE-small baseline. Measure exhaustive dense search, production FTS5/BM25, dense plus BM25 with production RRF, and existing graph expansion with fixed relation/hop and context budgets. Run both scopes using identical questions, chunk IDs, filters and candidate budgets for each configuration. With shortlisted embedders, generate scratch vectors for the identical frozen passage set and use the same search path. Evaluate Recall@50 for initial candidates, supporting-chunk hit@1/5/10, full-quotation coverage@5/10, nDCG@10, MRR and latency. For the whole-library run also record wrong-book hits and candidate counts. **Verify** the BGE-small pack baseline reproduces normal query rankings for the same inputs and filters, and confirm at least ten individual cases against the original source and expected span coverage.

5. **Measure graph and context effects.** For the same seeds, compare no graph expansion with supported structural expansion (`NEXT`, `CONTAINS`) and semantic expansion (`SIMILAR_TO`) under the same final passage/token budget. Score retrieval before and after expansion, and the original passages actually passed to the synthesizer. On a fixed, independently selected sample, measure whether the generated response correctly identifies or quotes the supporting primary text with source attribution. Compare against the 2025 paper's long-context results only where task, scoring and inputs are comparable; report retrieval metrics separately from generation accuracy. **Verify** expansion never receives the gold passage ID as an input, and quantify relevant passages gained and displaced at the same budget.

6. **Publish reproducible results and make a decision.** Write a machine-readable run manifest, per-query CSV/JSONL with retrieval ranks and coverage, and a Markdown summary under `analysis/`, including scope, per-book scores, query type, passage length, encoding dimension, int8/fp32, paired wins/losses, bootstrap confidence intervals and elapsed times. Compare literary results to the 47 diary regression cases and the fresh historical test specified above. Only advance an embedder for production conversion with a material improvement on independent evidence retrieval (the existing +5 percentage point top-ten target), acceptable results in both book-scoped and whole-library search, and no meaningful regression in diary evidence or source fidelity. Before migration, verify Core ML/query parity, storage, latency and memory on the oldest supported device. Retain the current production build while evaluation proceeds in scratch packs.

### Deliverables and acceptance

- `benchmarks/prepare_relic.py` and `benchmarks/bench_relic.py` with documented CLI options and reproducible run commands.
- A versioned dataset manifest and alignment audit, with downloaded third-party data kept in the ignored cache and all published test examples reserved for evaluation. If domain training follows, use appropriate licensed training data and book-disjoint validation, checking overlap between the three RELiC variants to avoid treating derivative examples as independent evidence.
- Per-query results and an analysis report covering BIRCO plus both GutenbergKG search scopes, dense/hybrid/graph comparisons, and parity checks for shortlisted models.
- A recommendation based on evidence recall, ranking, source coverage and deployment cost, with the diary and literary gates evaluated together.

**Status:** benchmark data and source-level overlap verified. Alignment scripts, formal runs and migration decision remain pending.

## Per-question dense ranks

These ranks are from the full 33,616-vector pack, with author scope, for the main model alternatives. The Arctic-m columns use raw passage text with the query instruction (revised 2026-12-27; they previously showed the structured-input run). All questions use the archived wording and dates. The first 15 rows are the original cases; the next 32 were written after the previous day-line build.

| Question | Author | Target day/range | BGE-small int8 | Granite-small structured | BGE-base structured | Arctic-m 384 int8 raw text | Arctic-m 256 int8 raw text | E5-small-v2 structured int8 |
|---|---|---|---:|---:|---:|---:|---:|---:|
| coronation | Samuel Pepys | 1661-04-23 | 34 | 2 | 5 | 12 | 10 | 11 |
| fire-pepys | Samuel Pepys | 1666-09-02 | 5 | 14 | 5 | 7 | 6 | 14 |
| medway | Samuel Pepys | 1667-06-10–1667-06-14 | 24 | 16 | 17 | 3 | 2 | 42 |
| cheese | Samuel Pepys | 1666-09-04 | 409 | 3 | 224 | 169 | 107 | 2 |
| fire-evelyn | John Evelyn | 1666-09-02–1666-09-07 | 9 | 2 | 1 | 1 | 1 | 3 |
| tea | Samuel Pepys | 1660-09-25 | 4 | 1 | 1 | 1 | 1 | 3 |
| harrison | Samuel Pepys | 1660-10-13 | 2 | 2 | 3 | 2 | 2 | 2 |
| midsummer | Samuel Pepys | 1662-09-29 | 1 | 1 | 1 | 1 | 1 | 1 |
| plague | Samuel Pepys | 1665-06-07 | 1 | 9 | 1 | 1 | 1 | 1 |
| last | Samuel Pepys | 1669-05-31 | 31 | 259 | 21 | 1305 | 1408 | 7 |
| wig | Samuel Pepys | 1663-11-03 | 70 | 996 | 40 | 1554 | 845 | 22 |
| frost-fair | John Evelyn | 1684-01-01–1684-02-08 | 2 | 2 | 2 | 3 | 3 | 2 |
| evelyn-son | John Evelyn | 1658-01-27 | 2 | 3 | 2 | 1 | 1 | 1 |
| cromwell | John Evelyn | 1658-10-22–1658-11-22 | 7 | 20 | 19 | 7 | 7 | 4 |
| flora | Boswell | 1773-09-12–1773-09-13 | 1 | 1 | 1 | 1 | 1 | 1 |
| women-stage | Samuel Pepys | 1661-01-03 | 1 | 35 | 1 | 1 | 1 | 1 |
| romeo | Samuel Pepys | 1662-03-01 | 1 | 1 | 1 | 1 | 1 | 1 |
| deb | Samuel Pepys | 1668-10-25 | 346 | 52 | 1135 | 280 | 309 | 67 |
| tom-death | Samuel Pepys | 1664-03-13–1664-03-18 | 1 | 28 | 1 | 1 | 1 | 5 |
| dover | Samuel Pepys | 1660-05-25 | 68 | 16 | 43 | 3 | 1 | 16 |
| comet | Samuel Pepys | 1664-12-15–1664-12-27 | 1 | 1 | 1 | 1 | 1 | 1 |
| coach | Samuel Pepys | 1668-11-28–1668-11-30 | 120 | 70 | 118 | 39 | 74 | 71 |
| katherine | Samuel Pepys | 1669-02-23 | 1 | 1 | 2 | 1 | 1 | 1 |
| mother | Samuel Pepys | 1667-03-27 | 5 | 21 | 2 | 2 | 6 | 2 |
| transfusion | Samuel Pepys | 1666-11-14–1666-11-16 | 1 | 1 | 1 | 1 | 1 | 1 |
| lowestoft | Samuel Pepys | 1665-06-08 | 22 | 45 | 41 | 4 | 3 | 54 |
| newcastle | Samuel Pepys | 1667-04-26–1667-05-01 | 1 | 1 | 4 | 1 | 1 | 1 |
| gold | Samuel Pepys | 1667-10-10–1667-10-11 | 1 | 5 | 1 | 1 | 1 | 1 |
| vane | Samuel Pepys | 1662-06-14 | 7 | 4 | 7 | 8 | 8 | 2 |
| stonehenge | Samuel Pepys | 1668-06-11 | 370 | 64 | 67 | 37 | 82 | 283 |
| navy-speech | Samuel Pepys | 1668-03-05 | 233 | 106 | 310 | 24 | 47 | 6 |
| nell-door | Samuel Pepys | 1667-05-01 | 87 | 12 | 1 | 7 | 6 | 4 |
| turner | Samuel Pepys | 1664-01-21 | 2 | 6 | 3 | 1 | 1 | 4 |
| watch | Samuel Pepys | 1665-05-13 | 1 | 10 | 1 | 4 | 4 | 2 |
| restoration | John Evelyn | 1660-05-29 | 2 | 2 | 2 | 1 | 1 | 2 |
| charles-death | John Evelyn | 1685-02-04–1685-02-06 | 1 | 1 | 1 | 1 | 1 | 1 |
| william-lands | John Evelyn | 1688-11-01–1688-11-08 | 4 | 13 | 5 | 2 | 5 | 5 |
| czar | John Evelyn | 1698-01-30–1698-06-09 | 7 | 1 | 1 | 8 | 5 | 352 |
| mary-death | John Evelyn | 1685-03-07–1685-03-16 | 5 | 2 | 4 | 1 | 1 | 1 |
| storm | John Evelyn | 1703-11-21–1703-11-27 | 1 | 1 | 1 | 1 | 1 | 1 |
| rebuild-plan | John Evelyn | 1666-09-13 | 80 | 334 | 36 | 2 | 3 | 30 |
| gibbons | John Evelyn | 1671-01-18 | 3 | 4 | 25 | 3 | 3 | 4 |
| monmouth | John Evelyn | 1685-07-15 | 8 | 3 | 4 | 10 | 8 | 3 |
| iona | Boswell | 1773-10-19–1773-10-20 | 3 | 14 | 4 | 15 | 9 | 2 |
| st-andrews | Boswell | 1773-08-18–1773-08-19 | 1 | 1 | 3 | 2 | 2 | 1 |
| monboddo | Boswell | 1773-08-21 | 1 | 1 | 1 | 1 | 1 | 1 |
| buchan | Boswell | 1773-08-24 | 1 | 1 | 1 | 2 | 3 | 1 |
