# © 2026 Eric G. Suchanek, PhD — Flux-Frontiers · SPDX-License-Identifier: Elastic-2.0
"""Compare dense/keyword fusion rules for diary search, shipped and tuned encoder.

Protocol, fixed before scoring:

- Settings are chosen per encoder on the 47+50 regression questions only.
- Selection score is hits@5 + hits@10, averaged with adjacent grid cells so a
  lone peak does not win; ties go to MRR@10.
- The 140 questions are scored once with the locked settings (``confirm``).
  They inspired this experiment, so that result is a regression check, not a
  blind test.
- Pass mark: tuned encoder with its locked rule against today's app (shipped
  encoder, equal-weight RRF) gains at least 5 points at five and does not lose
  at ten on the source-day score.
- Books keep the shipped encoder and equal-weight RRF. ``books`` checks that
  baseline and shows what the tuned encoder's locked rule would do to them.

``sensitivity`` was added after the 140 were scored. It scores a wider range of
keyword weights on both sets and changes no locked setting.

``blind`` scores the 392 questions written afterward, once, with the locked
settings. Its rules are in ``blind_20261231/PROTOCOL.md``.

Reads packs and cached vectors from ``bench_finetuned_bge.py``; writes only
its own JSON files.
"""

from __future__ import annotations

import argparse
import json
import sqlite3
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

import numpy as np
from bench_finetuned_bge import (
    BASE,
    compare,
    diary_cases,
    encode_queries,
    lexical,
    load_rows,
    quantize,
    rank,
    relic_cases,
    shipped,
    stats,
)
from sentence_transformers import SentenceTransformer

from gutenberg_kg.export_swift import RRF_K, fts_terms
from gutenberg_kg.serve.diary_search import named_diarist

POOL, RETURN = 30, 10
WEIGHTS = (0.0, 0.25, 0.5, 0.75, 1.0)
MAX_DF = (30, 100, 300)
SLOTS = (1, 2, 3)
WIDE = (0.0, 0.25, 0.5, 0.75, 1.0, 1.5, 2.0, 3.0)
TODAY = ("rrf", 1.0, 0)
GRID = [("rrf", w, 0) for w in WEIGHTS] + [("rescue", d, s) for d in MAX_DF for s in SLOTS]


def neighbors(rule):
    """Grid cells adjacent to a rule, itself included."""
    kind, a, b = rule
    axis = WEIGHTS if kind == "rrf" else MAX_DF
    return [
        r
        for r in GRID
        if r[0] == kind and abs(axis.index(r[1]) - axis.index(a)) + abs(r[2] - b) <= 1
    ]


class RareWords:
    """Per-scope passage counts and searches over the pack's word index."""

    def __init__(self, pack, rows, field):
        self.con = sqlite3.connect(f"file:{pack}?mode=ro", uri=True)
        self.lookup = {r["id"]: i for i, r in enumerate(rows)}
        self.where = (
            "FROM passages_fts f JOIN passages p ON p.rowid=f.rowid WHERE passages_fts MATCH ? "
            f"AND p.vector_index IS NOT NULL AND p.editor_note=0 AND p.kind='chunk' AND p.{field}=?"
        )
        self.df = {}

    def count(self, term, scope):
        if (term, scope) not in self.df:
            sql = f"SELECT count(*) {self.where}"
            self.df[term, scope] = self.con.execute(sql, (f'"{term}"', scope)).fetchone()[0]
        return self.df[term, scope]

    def search(self, query, scope, max_df):
        rare = [t for t in dict.fromkeys(fts_terms(query)) if 0 < self.count(t, scope) <= max_df]
        if not rare:
            return []
        sql = f"SELECT p.id {self.where} ORDER BY bm25(passages_fts) LIMIT {max(SLOTS)}"
        found = self.con.execute(sql, (" OR ".join(f'"{t}"' for t in rare), scope))
        return [self.lookup[r[0]] for r in found if r[0] in self.lookup]


def fuse(rule, dense, lex, rare):
    """Apply one fusion rule and return the final passage indices."""
    kind, a, slots = rule
    if kind == "rrf":
        scores = {}
        # Lexical first, as in rrf_fuse, so a tie goes to the exact match.
        for weight, ranked in ((a, lex), (1.0, dense)):
            for r, i in enumerate(ranked):
                scores[i] = scores.get(i, 0.0) + weight / (RRF_K + r)
        return sorted(scores, key=lambda i: -scores[i])[:RETURN]
    pins = [i for i in rare[a][:slots] if i not in dense[:5]]
    rest = [i for i in dense if i not in pins]
    head = 5 - len(pins)
    return (rest[:head] + pins + rest[head:])[:RETURN]


def candidates(pack, rows, field, scopes, queries, matrix, qvecs):
    """The dense, keyword and rare-word lists each rule draws on."""
    values = np.array([r[field] for r in rows])
    words = RareWords(pack, rows, field)
    out = []
    for scope, query, v in zip(scopes, queries, qvecs, strict=True):
        allowed = np.flatnonzero(values == scope)
        sims = matrix[allowed] @ v
        out.append(
            (
                allowed[np.argsort(-sims)[:POOL]].tolist(),
                lexical(pack, rows, query, scope, field, POOL),
                {d: words.search(query, scope, d) for d in MAX_DF},
                float(sims.max()),
            )
        )
    return out


def score(rule, cands, gold):
    return [rank(fuse(rule, *c[:3]), g) for c, g in zip(cands, gold, strict=True)]


def interval(a, b, k):
    d = (np.asarray(b) <= k).astype(float) - (np.asarray(a) <= k)
    draws = np.random.default_rng(42).choice(d, (10000, len(d))).mean(axis=1) * 100
    return [round(float(x), 1) for x in np.percentile(draws, [2.5, 97.5])]


def show(label, ranks, today=None):
    s = stats(ranks)
    text = (
        f"{label:40s} @1 {s['hit@1']:3d} @5 {s['hit@5']:3d} @10 {s['hit@10']:3d} mrr {s['mrr']:.3f}"
    )
    if today is not None:
        for k in (5, 10):
            c = compare(today, ranks, k)
            text += (
                f" | @{k} +{c['gained']}/-{c['lost']} {c['delta_pp']:+.1f}pp "
                f"{interval(today, ranks, k)} p={c['mcnemar_p']:.3f}"
            )
    print(text, flush=True)


def book_check(args, base, lock):
    """Score book search as it is, and as the diary rule would leave it (shipped encoder)."""
    pack = args.pack_dir / "gutenberg.pack"
    rows = load_rows(
        pack,
        "kind='chunk' AND book IN ('The Scarlet Letter','The Awakening (Chopin)','Frankenstein') "
        "AND file_path NOT LIKE '%reference.md'",
    )
    bakeoff = args.history / "books_bakeoff_20261229"
    prior = set(json.loads((bakeoff / "ranks.json").read_text())["uuid"])
    cases = [q for q in relic_cases(rows, bakeoff / "relic.csv") if q["id"] in prior]
    texts = [q["short"] for q in cases]
    scopes = [q["book"] for q in cases]
    qvecs = encode_queries(base, texts, 64)
    # The whole-library word index is slow to search, so run the lookups in parallel.
    with ThreadPoolExecutor(6) as pool:
        lexes = list(
            pool.map(lambda x: lexical(pack, rows, x[0], x[1], "book", POOL), zip(texts, scopes))
        )
    matrix, books = shipped(pack, rows), np.array([r["book"] for r in rows])
    cands = []
    for scope, v, lex in zip(scopes, qvecs, lexes, strict=True):
        allowed = np.flatnonzero(books == scope)
        cands.append((allowed[np.argsort(-(matrix[allowed] @ v))[:POOL]].tolist(), lex, {}))
    gold = [set(q["touch"]) for q in cases]
    today = score(TODAY, cands, gold)
    show("books, today (kept)", today)
    rule = tuple(json.loads(lock.read_text())["tuned"])
    show(f"books, if changed to {rule}", score(rule, cands, gold), today)


def fresh_cases(history):
    """The second blind set: one question per diary day, all days new."""
    folder = history / "blind_20261231"
    days = {d["id"]: d for d in json.loads((folder / "days.json").read_text())}
    return [
        dict(
            set="blind392",
            id=q["id"],
            query=q["question"],
            author=days[q["id"]]["author"],
            windows=[(days[q["id"]]["day"], days[q["id"]]["day"])],
            alternate=[],
        )
        for path in sorted(folder.glob("q_*.json"))
        for q in json.loads(path.read_text())
    ]


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("stage", choices=("select", "confirm", "books", "sensitivity", "blind"))
    p.add_argument("--cache", type=Path, default=Path(".kgcache/bge_lora_benchmark"))
    p.add_argument("--checkpoint", type=Path, default=Path(".kgcache/bge_historical_r8/merged"))
    p.add_argument("--out", type=Path, default=Path(".kgcache/diary_fusion"))
    p.add_argument("--pack-dir", type=Path, default=Path("bundles/gutenberg-all/swift"))
    p.add_argument("--history", type=Path, default=Path.home() / "daylines_test")
    p.add_argument("--device", default="mps")
    args = p.parse_args()
    args.out.mkdir(parents=True, exist_ok=True)
    lock = args.out / "locked.json"
    base = SentenceTransformer(BASE, device=args.device, local_files_only=True)
    if args.stage == "books":
        book_check(args, base, lock)
        return

    pack = args.pack_dir / "diaries.pack"
    rows = load_rows(pack, "kind='chunk' AND timestamp IS NOT NULL")
    confirm = args.stage in ("confirm", "blind")
    if args.stage == "blind":
        cases = fresh_cases(args.history)
    else:
        cases = [
            q
            for q in diary_cases(args.history, rows)
            if args.stage == "sensitivity" or (q["set"] == "blind140") == confirm
        ]
    author = np.array([r["author"] for r in rows])
    day = np.array([r["day"] for r in rows])
    gold = [
        set(
            np.flatnonzero(
                (author == q["author"])
                & np.logical_or.reduce([(day >= lo) & (day <= hi) for lo, hi in q["windows"]])
            ).tolist()
        )
        for q in cases
    ]
    slugs = {a: {r["kg_name"] for r in rows if r["author"] == a} for a in set(author)}
    texts = []
    for q in cases:
        named, words = named_diarist(q["query"])
        texts.append(words if named & slugs[q["author"]] and words.strip() else q["query"])
    tuned = SentenceTransformer(str(args.checkpoint), device=args.device, local_files_only=True)
    encoders = {
        "shipped": (base, shipped(pack, rows)),
        "tuned": (tuned, quantize(np.load(args.cache / "diary_tuned.npy"))),
    }
    scopes = [q["author"] for q in cases]
    cands = {
        name: candidates(pack, rows, "author", scopes, texts, m, encode_queries(model, texts, 64))
        for name, (model, m) in encoders.items()
    }
    for name, c in cands.items():
        top = np.percentile([x[3] for x in c], [10, 50, 90]).round(3).tolist()
        print(f"{name}: best cosine per question, 10/50/90th percentile {top}")

    if args.stage == "sensitivity":
        for confirm in (False, True):
            ii = [i for i, q in enumerate(cases) if (q["set"] == "blind140") == confirm]
            part, want = {n: [c[i] for i in ii] for n, c in cands.items()}, [gold[i] for i in ii]
            today = score(TODAY, part["shipped"], want)
            for name in part:
                for w in WIDE:
                    r = score(("rrf", w, 0), part[name], want)
                    show(f"{len(ii)} questions, {name}, weight {w}", r, today)
        return

    if not confirm:
        for group in ("regression47", "regression50"):
            ii = [i for i, q in enumerate(cases) if q["set"] == group]
            for name in cands:
                r = score(TODAY, cands[name], gold)
                show(f"parity {group} {name}", [r[i] for i in ii])
        locked, table = {}, {}
        for name in cands:
            ranks = {rule: score(rule, cands[name], gold) for rule in GRID}
            hits = {r: sum(x <= 5 for x in v) + sum(x <= 10 for x in v) for r, v in ranks.items()}
            smooth = {r: float(np.mean([hits[n] for n in neighbors(r)])) for r in GRID}
            for rule in GRID:
                show(f"{name} {rule} smooth {smooth[rule]:.1f}", ranks[rule])
            locked[name] = max(GRID, key=lambda r: (smooth[r], stats(ranks[r])["mrr"]))
            table[name] = {str(r): v for r, v in ranks.items()}
        lock.write_text(json.dumps(locked) + "\n")
        (args.out / "select.json").write_text(json.dumps(table) + "\n")
        print("LOCKED", locked)
        return

    locked = {k: tuple(v) for k, v in json.loads(lock.read_text()).items()}
    arms = {
        "today": ("shipped", TODAY),
        "shipped locked": ("shipped", locked["shipped"]),
        "tuned, today's rule": ("tuned", TODAY),
        "tuned locked": ("tuned", locked["tuned"]),
    }
    judged = [g | set(q["alternate"]) for g, q in zip(gold, cases, strict=True)]
    result = {}
    for label, relevant in (("source", gold), ("judged", judged)):
        ref = score(TODAY, cands["shipped"], relevant)
        for arm, (name, rule) in arms.items():
            r = score(rule, cands[name], relevant)
            result[f"{label}|{arm}"] = r
            show(f"{label} {arm} {rule}", r, None if arm == "today" else ref)
    for who in sorted(set(scopes)):
        ii = [i for i, a in enumerate(scopes) if a == who]
        for arm in arms:
            show(f"{who} {arm}", [result[f"source|{arm}"][i] for i in ii])
    show(
        "tuned locked vs shipped locked",
        result["source|tuned locked"],
        result["source|shipped locked"],
    )
    (args.out / f"{args.stage}.json").write_text(
        json.dumps({"ids": [q["id"] for q in cases], "locked": locked, "ranks": result}) + "\n"
    )


if __name__ == "__main__":
    main()
