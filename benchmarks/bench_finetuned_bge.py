# © 2026 Eric G. Suchanek, PhD — Flux-Frontiers · SPDX-License-Identifier: Elastic-2.0
"""Compare the historical LoRA checkpoint and BGE-small on frozen retrieval tests.

Runs the 47 and 50 diary regressions, 140 blind diary questions, 2025 RELiC
book quotations, and BIRCO-RELiC candidate pools. Re-embeds scratch vectors
with the canonical DocKG input and normalizes exactly as the pack search does.
Production packs and indexes are read-only. Outputs per-query ranks as JSON.
"""

from __future__ import annotations

import argparse
import ast
import csv
import hashlib
import json
import re
import sqlite3
import time
from collections import defaultdict
from math import comb
from pathlib import Path

import numpy as np
import pyarrow.parquet as pq
from doc_kg.index import _build_index_texts, _pool_vectors
from sentence_transformers import SentenceTransformer

from gutenberg_kg.export_swift import (
    fts_match_expression,
    fts_phrase_expression,
    read_vector_sidecar,
    rrf_fuse,
)

BASE = "BAAI/bge-small-en-v1.5"
RELIC_BOOKS = {
    "the_scarlet_letter": "The Scarlet Letter",
    "the_awakening": "The Awakening (Chopin)",
    "frankenstein": "Frankenstein",
}


def sha(path: Path) -> str:
    with path.open("rb") as f:
        return hashlib.file_digest(f, "sha256").hexdigest()


def unit(x):
    return x / np.linalg.norm(x, axis=-1, keepdims=True).clip(1e-12)


def quantize(x):
    return unit(np.rint(x * 127).clip(-127, 127).astype(np.float32))


def load_rows(pack, where):
    with sqlite3.connect(f"file:{pack}?mode=ro", uri=True) as con:
        con.row_factory = sqlite3.Row
        return [
            dict(r)
            for r in con.execute(
                "SELECT id,kg_name,author,book,kind,name,node_title AS title,file_path,char_start,"
                "substr(timestamp,1,10) AS day,content AS text,vector_index FROM passages "
                f"WHERE vector_index IS NOT NULL AND editor_note=0 AND {where} ORDER BY id"
            )
        ]


def shipped(pack, rows):
    sidecar, dtype = read_vector_sidecar(pack.with_suffix(".vectors"))
    assert dtype == "int8"
    return unit(np.asarray(sidecar[[r["vector_index"] for r in rows]], dtype=np.float32))


def encode_queries(model, queries, length):
    model.max_seq_length = length
    return model.encode(
        queries, batch_size=64, normalize_embeddings=True, show_progress_bar=False
    ).astype(np.float32)


def encode_passages(model, rows, label, cache=None):
    """Encode canonical windows, then pool each node's vectors as DocKG does."""
    if cache is not None and cache.exists():
        matrix = np.load(cache, mmap_mode="r")
        if matrix.shape != (len(rows), 384):
            raise ValueError(f"Wrong shape for {cache}")
        return matrix
    model.max_seq_length = 512
    out = np.empty((len(rows), 384), np.float32)
    start_time = time.monotonic()
    for start in range(0, len(rows), 2048):
        batch = rows[start : start + 2048]
        windows = [_build_index_texts(row) for row in batch]
        flat = [text for node in windows for text in node]
        vectors = model.encode(
            flat, batch_size=128, normalize_embeddings=True, show_progress_bar=False
        ).astype(np.float32)
        offset = 0
        for i, node in enumerate(windows):
            count = len(node)
            out[start + i] = (
                vectors[offset] if count == 1 else _pool_vectors(vectors[offset : offset + count])
            )
            offset += count
        if (start // 2048 + 1) % 20 == 0 or start + len(batch) == len(rows):
            print(
                f"{label}: {start + len(batch)}/{len(rows)} passages, {time.monotonic() - start_time:.0f}s",
                flush=True,
            )
    out = unit(out)
    if cache is not None:
        with cache.open("wb") as f:
            np.save(f, out)
    return out


def get_q(path, ns):
    """Read the benchmark's data assignments, without running its experiment."""
    for node in ast.parse(path.read_text()).body:
        if isinstance(node, ast.Assign) and any(
            isinstance(t, ast.Name)
            and t.id == "Q"
            or isinstance(t, ast.Tuple)
            and all(isinstance(x, ast.Name) and x.id in ("P", "E") for x in t.elts)
            for t in node.targets
        ):
            exec(compile(ast.Module(body=[node], type_ignores=[]), str(path), "exec"), ns)
    return ns["Q"]


def diary_cases(history, rows):
    ns = {}
    q47 = get_q(history / "embtest.py", ns) + get_q(history / "newq.py", ns)
    q50 = get_q(history / "embed_recon_20261227/bakeoff.py", {})
    blind = history / "blind_20261229"
    days = {d["id"]: d for d in json.loads((blind / "days.json").read_text())}
    frozen = {q["id"]: q for q in json.loads((blind / "lists.json").read_text())}
    judgments = {}
    for path in blind.glob("j_*.json"):
        judgments.update(json.loads(path.read_text()))
    out = []
    for name, q, author, lo, hi in q47:
        out.append(
            dict(
                set="regression47",
                id=name,
                query=q,
                author=author or "James Boswell",
                windows=[(lo, hi)],
                alternate=[],
            )
        )
    for i, (diarist, q, windows, _) in enumerate(q50):
        out.append(
            dict(
                set="regression50",
                id=f"bakeoff{i:02d}",
                query=q,
                author="Samuel Pepys" if diarist == "pepys" else "John Evelyn",
                windows=windows,
                alternate=[],
            )
        )
    for path in sorted(blind.glob("q_*.json")):
        for q in json.loads(path.read_text()):
            if not q["question"]:
                continue
            d = days[q["id"]]
            alternate = []
            for i in judgments.get(q["id"], []):
                expected_day = frozen[q["id"]]["dayof"].get(str(i))
                if (
                    expected_day
                    and i < len(rows)
                    and rows[i]["day"] == expected_day
                    and rows[i]["author"] == d["author"]
                ):
                    alternate.append(i)
            out.append(
                dict(
                    set="blind140",
                    id=q["id"],
                    query=q["question"],
                    author=d["author"],
                    windows=[(d["day"], d["day"])],
                    alternate=alternate,
                )
            )
    return out


def lexical(pack, rows, query, scope, field, limit=50):
    """Use the pack's phrase-first FTS5 search in the fixed evaluation scope."""
    if field not in ("author", "book", None):
        raise ValueError(field)
    lookup = {row["id"]: i for i, row in enumerate(rows)}
    sql = "SELECT p.id FROM passages_fts f JOIN passages p ON p.rowid=f.rowid WHERE passages_fts MATCH ? AND p.vector_index IS NOT NULL AND p.editor_note=0 AND p.kind='chunk'"
    args = []
    if field:
        sql += f" AND p.{field}=?"
        args.append(scope)
    sql += " ORDER BY bm25(passages_fts) LIMIT ?"
    with sqlite3.connect(f"file:{pack}?mode=ro", uri=True) as con:
        for expression in (fts_phrase_expression(query), fts_match_expression(query)):
            if expression:
                found = [
                    lookup[r[0]]
                    for r in con.execute(sql, [expression, *args, limit])
                    if r[0] in lookup
                ]
                if found:
                    return found
    return []


def rank(order, gold):
    return next((i + 1 for i, index in enumerate(order) if index in gold), 999999)


def stats(ranks):
    a = np.array(ranks)
    return {
        **{f"hit@{k}": int((a <= k).sum()) for k in (1, 5, 10, 20, 50)},
        "mrr": float(np.mean(np.where(a < 999999, 1 / a, 0))),
        "n": len(a),
    }


def compare(a, b, k=10):
    a, b = np.asarray(a) <= k, np.asarray(b) <= k
    gain, lost = int((b & ~a).sum()), int((a & ~b).sum())
    n = gain + lost
    p = min(1.0, 2 * sum(comb(n, i) for i in range(min(gain, lost) + 1)) / 2**n) if n else 1.0
    return {"gained": gain, "lost": lost, "mcnemar_p": p, "delta_pp": (gain - lost) / len(a) * 100}


def write(out, label, data):
    (out / f"{label}.json").write_text(json.dumps(data, indent=2, ensure_ascii=False) + "\n")


def diary_test(args, base, tuned):
    pack = args.pack_dir / "diaries.pack"
    rows = load_rows(pack, "kind='chunk' AND timestamp IS NOT NULL")
    cases = diary_cases(args.history, rows)
    author = np.array([row["author"] for row in rows])
    day = np.array([row["day"] for row in rows])
    lexes = [lexical(pack, rows, q["query"], q["author"], "author") for q in cases]
    gold = [
        {
            int(i)
            for i in np.flatnonzero(
                (author == q["author"])
                & np.logical_or.reduce([(day >= lo) & (day <= hi) for lo, hi in q["windows"]])
            )
        }
        for q in cases
    ]
    if not all(gold):
        raise ValueError("Diary test has a source date without an indexed passage")
    actual = shipped(pack, rows)
    b = encode_passages(base, rows, "diary base", args.out / "diary_base.npy")
    t = encode_passages(tuned, rows, "diary tuned", args.out / "diary_tuned.npy")
    print(
        "Diary base vs shipped median cosine",
        float(np.median(np.sum(actual * b, axis=1))),
        flush=True,
    )
    qtexts = [q["query"] for q in cases]
    qbase = encode_queries(base, qtexts, 64)
    qtuned = encode_queries(tuned, qtexts, 64)
    mats = {
        "shipped": (actual, qbase),
        "base_fp32": (b, qbase),
        "tuned_fp32": (t, qtuned),
        "tuned_int8": (quantize(t), qtuned),
    }
    results = {}
    for label, (mat, queries) in mats.items():
        rr = []
        for q, v, relevant, lex in zip(cases, queries, gold, lexes, strict=True):
            scope = np.flatnonzero(author == q["author"])
            order = scope[np.argsort(-(mat[scope] @ v))].tolist()
            hybrid = rrf_fuse(order[:50], lex, 100)
            judged = relevant | set(q["alternate"])
            rr.append(
                {
                    "dense": rank(order, relevant),
                    "hybrid": rank(hybrid, relevant),
                    "dense_judged": rank(order, judged),
                    "hybrid_judged": rank(hybrid, judged),
                    "dense_ids": [rows[i]["id"] for i in order[:10]],
                    "hybrid_ids": [rows[i]["id"] for i in hybrid[:10]],
                }
            )
        results[label] = rr
    write(args.out, "diary", {"cases": cases, "count": len(rows), "results": results})
    for group in sorted({q["set"] for q in cases}):
        indices = [i for i, q in enumerate(cases) if q["set"] == group]
        for mode in ("dense", "hybrid", "hybrid_judged"):
            if mode.endswith("judged") and group != "blind140":
                continue
            a = [results["shipped"][i][mode] for i in indices]
            z = [results["tuned_int8"][i][mode] for i in indices]
            print(group, mode, "base", stats(a), "tuned", stats(z), compare(a, z), flush=True)


def normal(text):
    return re.sub(r"[^a-z0-9]", "", text.lower())


def relic_cases(rows, path):
    """Align published gold spans to the source chunks as in the earlier bakeoff."""
    by_book = defaultdict(list)
    for i, r in enumerate(rows):
        if (
            r["book"] in RELIC_BOOKS.values()
            and r["kind"] == "chunk"
            and not r["file_path"].endswith("reference.md")
        ):
            by_book[r["book"]].append(i)
    layouts = {}
    for book, indices in by_book.items():
        spans, buf, pos = [], [], 0
        for i in sorted(indices, key=lambda i: (rows[i]["file_path"], rows[i]["char_start"] or 0)):
            text = normal(rows[i]["text"])
            spans.append((i, pos, pos + len(text)))
            buf.append(text)
            pos += len(text)
        layouts[book] = ("".join(buf), spans)
    cases = []
    with path.open(encoding="utf-8") as f:
        for row in csv.DictReader(f):
            if row["book_title"] not in RELIC_BOOKS:
                continue
            book, quote = RELIC_BOOKS[row["book_title"]], normal(row["answer_quote_text"])
            text, spans = layouts[book]
            if not quote or quote in normal(row["prefix"] + row["suffix"]):
                continue
            occurrences = []
            major = set()
            for match in re.finditer(f"(?={quote})", text):
                start = match.start()
                overlap = {
                    i: min(end, start + len(quote)) - max(lo, start)
                    for i, lo, end in spans
                    if lo < start + len(quote) and end > start
                }
                if overlap:
                    occurrences.append(list(overlap))
                    major.add(max(overlap, key=overlap.get))
            if not occurrences:
                continue

            def sent(t):
                return [s for s in re.split(r"(?<=[.!?])\s+", t.strip()) if s] or [""]

            cases.append(
                dict(
                    id=row["uuid"],
                    book=book,
                    full=f"{row['prefix']} [quotation] {row['suffix']}",
                    short=f"{sent(row['prefix'])[-1]} {sent(row['suffix'])[0]}",
                    quote_sha=hashlib.sha256(quote.encode()).hexdigest(),
                    occurrences=occurrences,
                    touch=sorted(set(i for o in occurrences for i in o)),
                    major=sorted(major),
                )
            )
    return cases


def relic_rank(mat, qvecs, rows, cases, form, scopes, pack, use_lex):
    books = np.array([r["book"] for r in rows])
    result = {scope: [] for scope in scopes}
    lexes = (
        {
            (scope, i): lexical(pack, rows, q[form], q["book"], "book" if scope == "book" else None)
            for i, q in enumerate(cases)
            for scope in scopes
        }
        if use_lex
        else {}
    )
    for start in range(0, len(cases), 8):
        batch = qvecs[start : start + 8] @ mat.T
        for j, sim in enumerate(batch):
            i = start + j
            q = cases[i]
            for scope in scopes:
                allowed = (
                    np.flatnonzero(books == q["book"]) if scope == "book" else np.arange(len(rows))
                )
                scores = sim[allowed]
                order = allowed[np.argsort(-scores)].tolist()
                rec = {"touch": rank(order, set(q["touch"])), "major": rank(order, set(q["major"]))}
                top10 = set(order[:10])
                rec["full_quote@10"] = int(any(set(x) <= top10 for x in q["occurrences"]))
                if use_lex:
                    h = rrf_fuse(order[:50], lexes[scope, i], 100)
                    rec["hybrid_touch"] = rank(h, set(q["touch"]))
                    rec["hybrid_full_quote@10"] = int(
                        any(set(x) <= set(h[:10]) for x in q["occurrences"])
                    )
                result[scope].append(rec)
    return result


def relic_test(args, base, tuned, full, titled=False):
    pack = args.pack_dir / "gutenberg.pack"
    where = (
        "kind='chunk' AND file_path NOT LIKE '%reference.md'"
        if full
        else "kind='chunk' AND book IN ('The Scarlet Letter','The Awakening (Chopin)','Frankenstein') AND file_path NOT LIKE '%reference.md'"
    )
    rows = load_rows(pack, where)
    path = args.history / "books_bakeoff_20261229/relic.csv"
    cases = relic_cases(rows, path)
    prior = set(
        json.loads((args.history / "books_bakeoff_20261229/ranks.json").read_text())["uuid"]
    )
    cases = [q for q in cases if q["id"] in prior]
    print(
        "RELiC mapped cases", len(cases), "of prior", len(prior), "passages", len(rows), flush=True
    )
    actual = shipped(pack, rows)
    if full:
        # Check the canonical header/window implementation against stored vectors.
        rng = np.random.default_rng(42)
        ii = rng.choice(len(rows), 64, replace=False)
        fresh = encode_passages(base, [rows[i] for i in ii], "book base parity sample")
        print(
            "Full library base parity median",
            float(np.median(np.sum(fresh * actual[ii], axis=1))),
            flush=True,
        )
        t = encode_passages(tuned, rows, "full library tuned", args.out / "all_books_tuned.npy")
        sets = {"shipped": (base, actual), "tuned_int8": (tuned, quantize(t))}
        scopes = ("library",)
    else:
        b = encode_passages(base, rows, "RELiC base", args.out / "relic_base.npy")
        t = encode_passages(tuned, rows, "RELiC tuned", args.out / "relic_tuned.npy")
        print(
            "RELiC base vs shipped median cosine",
            float(np.median(np.sum(actual * b, axis=1))),
            flush=True,
        )
        sets = {
            "shipped": (base, actual),
            "base_fp32": (base, b),
            "tuned_fp32": (tuned, t),
            "tuned_int8": (tuned, quantize(t)),
        }
        scopes = ("book", "pooled")
    records = {}
    for label, (model, mat) in sets.items():
        for length in (64, 512):
            for form in ("short",) if full else ("full", "short"):
                texts = [f"{q['book']}: {q[form]}" if titled else q[form] for q in cases]
                qvec = encode_queries(model, texts, length)
                tag = f"{label}|{length}|{form}"
                # FTS results are independent of the encoder. Use hybrid only for
                # scoped books with short questions, matching the reader's use.
                r = relic_rank(mat, qvec, rows, cases, form, scopes, pack, use_lex=False)
                records[tag] = r
                print(
                    "RELiC",
                    tag,
                    {sc: stats([x["touch"] for x in values]) for sc, values in r.items()},
                    flush=True,
                )
    write(
        args.out,
        "relic_library_titled" if titled else "relic_library" if full else "relic",
        {"cases": cases, "count": len(rows), "results": records, "csv_sha256": sha(path)},
    )


def birco_test(args, base, tuned):
    root = args.out / "birco/data"

    def read(sub):
        return pq.read_table(next((root / sub).glob("*.parquet"))).to_pylist()

    corpus = {x["_id"]: x["text"] for x in read("corpus")}
    queries = {x["_id"]: x["text"] for x in read("queries")}
    qrels = defaultdict(dict)
    for row in read("default"):
        qrels[row["query-id"]][row["corpus-id"]] = float(row["score"])
    ids = list(corpus)
    pos = {pid: i for i, pid in enumerate(ids)}
    result = {}
    for label, model in (("base", base), ("tuned", tuned)):
        docs = encode_queries(model, list(corpus.values()), 512)
        for length in (64, 512):
            qvecs = encode_queries(model, list(queries.values()), length)
            records = []
            for qid, qv in zip(queries, qvecs, strict=True):
                candidates = list(qrels[qid])
                ii = [pos[p] for p in candidates]
                order = np.argsort(-(docs[ii] @ qv)).tolist()
                relevant = {i for i, p in enumerate(candidates) if qrels[qid][p] > 0}
                ranks = [r for r, p in enumerate(order, 1) if p in relevant]
                records.append(
                    {
                        "id": qid,
                        "rank": min(ranks),
                        "recall@10": sum(r <= 10 for r in ranks) / len(ranks),
                        "ndcg@10": sum(1 / np.log2(r + 1) for r in ranks if r <= 10)
                        / sum(1 / np.log2(r + 1) for r in range(1, min(len(ranks), 10) + 1)),
                    }
                )
            result[f"{label}|{length}"] = records
            print("BIRCO", label, length, stats([r["rank"] for r in records]), flush=True)
    write(
        args.out,
        "birco",
        {
            "queries": len(queries),
            "documents": len(corpus),
            "candidate_counts": [len(qrels[q]) for q in queries],
            "results": result,
        },
    )


def deployment_test(args, base, tuned):
    """Fixed production-sized hybrid pools, using the same cached vectors."""
    from gutenberg_kg.serve.diary_search import named_diarist

    p = args.pack_dir / "diaries.pack"
    rows = load_rows(p, "kind='chunk' AND timestamp IS NOT NULL")
    cases = diary_cases(args.history, rows)
    authors = np.array([r["author"] for r in rows])
    days = np.array([r["day"] for r in rows])
    slugs = {
        author: {r["kg_name"] for r in rows if r["author"] == author} for author in set(authors)
    }
    queries = []
    for q in cases:
        named, words = named_diarist(q["query"])
        queries.append(words if named & slugs[q["author"]] and words.strip() else q["query"])
    lexes = [
        lexical(p, rows, text, q["author"], "author", 30)
        for q, text in zip(cases, queries, strict=True)
    ]
    results = {}
    for label, model, matrix in (
        ("shipped", base, shipped(p, rows)),
        ("tuned_int8", tuned, quantize(np.load(args.out / "diary_tuned.npy"))),
    ):
        qvecs = encode_queries(model, queries, 64)
        ranks = []
        for q, v, lex in zip(cases, qvecs, lexes, strict=True):
            scope = np.flatnonzero(authors == q["author"])
            dense = scope[np.argsort(-(matrix[scope] @ v))[:30]].tolist()
            order = rrf_fuse(dense, lex, 10)
            relevant = set(
                np.flatnonzero(
                    (authors == q["author"])
                    & np.logical_or.reduce([(days >= lo) & (days <= hi) for lo, hi in q["windows"]])
                ).tolist()
            )
            ranks.append(
                {
                    "rank": rank(order, relevant),
                    "judged": rank(order, relevant | set(q["alternate"])),
                }
            )
        results[label] = ranks
    write(
        args.out,
        "deployment_diary",
        {"cases": cases, "queries": queries, "results": results, "pool": 30, "return": 10},
    )
    for group in sorted({q["set"] for q in cases}):
        indices = [i for i, q in enumerate(cases) if q["set"] == group]
        print(
            "Deployment diary",
            group,
            {label: stats([r[i]["rank"] for i in indices]) for label, r in results.items()},
            flush=True,
        )

    p = args.pack_dir / "gutenberg.pack"
    rows = load_rows(
        p,
        "kind='chunk' AND book IN ('The Scarlet Letter','The Awakening (Chopin)','Frankenstein') AND file_path NOT LIKE '%reference.md'",
    )
    cases = relic_cases(rows, args.history / "books_bakeoff_20261229/relic.csv")
    prior = set(
        json.loads((args.history / "books_bakeoff_20261229/ranks.json").read_text())["uuid"]
    )
    cases = [q for q in cases if q["id"] in prior]
    books = np.array([r["book"] for r in rows])
    lexes = [lexical(p, rows, q["short"], q["book"], "book", 30) for q in cases]
    results = {}
    for label, model, matrix in (
        ("shipped", base, shipped(p, rows)),
        ("tuned_int8", tuned, quantize(np.load(args.out / "relic_tuned.npy"))),
    ):
        qvecs = encode_queries(model, [q["short"] for q in cases], 64)
        ranks = []
        for q, v, lex in zip(cases, qvecs, lexes, strict=True):
            scope = np.flatnonzero(books == q["book"])
            dense = scope[np.argsort(-(matrix[scope] @ v))[:30]].tolist()
            order = rrf_fuse(dense, lex, 10)
            ranks.append(
                {
                    "rank": rank(order, set(q["touch"])),
                    "full_quote@10": int(any(set(o) <= set(order) for o in q["occurrences"])),
                }
            )
        results[label] = ranks
    write(
        args.out, "deployment_relic", {"cases": cases, "results": results, "pool": 30, "return": 10}
    )
    print(
        "Deployment RELiC",
        {label: stats([x["rank"] for x in r]) for label, r in results.items()},
        flush=True,
    )


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--checkpoint", type=Path, default=Path(".kgcache/bge_historical_r8/merged")
    )
    parser.add_argument("--out", type=Path, default=Path(".kgcache/bge_lora_benchmark"))
    parser.add_argument("--pack-dir", type=Path, default=Path("bundles/gutenberg-all/swift"))
    parser.add_argument("--history", type=Path, default=Path.home() / "daylines_test")
    parser.add_argument("--device", default="mps")
    parser.add_argument(
        "--suites",
        nargs="+",
        choices=("diary", "relic", "birco", "library", "library_titled", "deployment"),
        default=["diary", "relic", "birco", "library"],
    )
    args = parser.parse_args()
    args.out.mkdir(parents=True, exist_ok=True)
    base = SentenceTransformer(BASE, device=args.device, local_files_only=True)
    tuned = SentenceTransformer(str(args.checkpoint), device=args.device, local_files_only=True)
    previous_manifest = args.out / "benchmark_manifest.json"
    past = json.loads(previous_manifest.read_text()) if previous_manifest.exists() else {}
    write(
        args.out,
        "benchmark_manifest",
        {
            "checkpoint": str(args.checkpoint),
            "checkpoint_sha256": sha(args.checkpoint / "model.safetensors"),
            "pack_manifest": json.loads((args.pack_dir / "manifest.json").read_text()),
            "base_model": BASE,
            "query_lengths": [64, 512],
            "suites": sorted(set(past.get("suites", [])) | set(args.suites)),
        },
    )
    for suite in args.suites:
        if suite == "diary":
            diary_test(args, base, tuned)
        elif suite == "relic":
            relic_test(args, base, tuned, False)
        elif suite == "birco":
            birco_test(args, base, tuned)
        elif suite == "library":
            relic_test(args, base, tuned, True)
        elif suite == "library_titled":
            relic_test(args, base, tuned, True, titled=True)
        elif suite == "deployment":
            deployment_test(args, base, tuned)


if __name__ == "__main__":
    main()
