# Second blind diary test: rules fixed before any question was written or scored

- Questions: 392 random diary days (seed 20261231; 230 Pepys, 120 Evelyn, 42 Boswell). None was used in the 47-, 50- or 140-question sets or their alternate judgments, or appeared in a fine-tuning example. Eight writers see only the diary text, not the models, the purpose or any search result. A writer may skip a day with nothing distinctive.
- Checks before scoring: ids and evidence quotes only. No question is changed or dropped because of a search result.
- Search: app-sized diary search in author scope, as in `benchmarks/bench_diary_fusion.py` (30 candidates per channel, 10 returned, int8 vectors, 2026-12-29 pack).
- Main comparison: fine-tuned BGE-small with keyword weight 0.5 against today's app (original BGE-small, weight 1.0). Source-day hits at five, exact McNemar test.
- Pass mark: at least +5.0 points at five, p < 0.05, and no loss at ten.
- Everything else is secondary: hits at one and ten, each diarist, and the tuned model at weight 1.0.
- The locked settings are not retuned on this set.
- Books are not part of this test and keep the original model and search.
