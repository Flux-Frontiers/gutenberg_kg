# © 2026 Eric G. Suchanek, PhD — Flux-Frontiers · SPDX-License-Identifier: Elastic-2.0
"""Prepare historical retrieval triplets from the existing diary day lines and packs.

Select authentic, source-disjoint passages, use a local LLM to write questions
with verbatim supporting spans, then mine two hard negatives per question using
shipped BGE vectors and a local cross-encoder. No model training is performed.
See the output manifest for selection, holdout, and model provenance.
"""

from __future__ import annotations

import argparse
import ast
import hashlib
import json
import random
import re
import sqlite3
import urllib.request
from collections import Counter, defaultdict
from concurrent.futures import ThreadPoolExecutor, as_completed
from datetime import date, timedelta
from pathlib import Path

import numpy as np
from doc_kg.index import _build_index_text
from sentence_transformers import CrossEncoder, SentenceTransformer

from gutenberg_kg.export_swift import read_vector_sidecar

SEED = 42
BGE = "BAAI/bge-small-en-v1.5"
RERANKER = "cross-encoder/ms-marco-MiniLM-L-6-v2"
DIARY_TARGETS = {
    "pepys-complete": (1200, 100),
    "evelyn-volume-1": (300, 40),
    "evelyn-volume-2": (300, 40),
    "johnson": (200, 20),
}
TRAIN_BOOKS = (
    "Adventures of Huckleberry Finn",
    "Moby Dick",
    "The Call of the Wild",
    "The Red Badge of Courage",
    "Uncle Toms Cabin",
    "Walden",
    "Jane Eyre",
    "Great Expectations",
    "Middlemarch",
    "Gullivers Travels",
    "The Picture of Dorian Gray",
    "The Adventures of Sherlock Holmes",
    "Robinson Crusoe",
    "Wuthering Heights",
    "The Time Machine",
    "Candide",
    "Germinal (Zola)",
    "War and Peace",
    "The Brothers Karamazov",
    "The Iliad",
)
DEV_BOOKS = ("The Sea-Wolf (London)", "David Copperfield (Dickens)", "Les Miserables", "The Idiot")
# Published RELiC test works (2022 Table A8) and long-context RELiC works (2025).
# These are never sampled, including as negatives; the 2022 validation works
# are also excluded from the curated book lists above.
RELIC_HOLDOUT = (
    "Pride and Prejudice",
    "Persuasion",
    "Heart of Darkness",
    "The Great Gatsby",
    "Tender Is the Night",
    "The Scarlet Letter",
    "Frankenstein",
    "The Awakening (Chopin)",
    "What Maisie Knew",
    "Ethan Frome",
    "Brave New World",
)


def norm(text: str) -> str:
    """Normalize typography for verbatim evidence and duplicate detection."""
    return " ".join(re.findall(r"\w+", text.casefold(), flags=re.UNICODE))


def jsonl(path: Path):
    with path.open(encoding="utf-8") as source:
        return [json.loads(line) for line in source if line.strip()]


def write_jsonl(path: Path, rows) -> None:
    with path.open("w", encoding="utf-8") as out:
        for row in rows:
            out.write(json.dumps(row, ensure_ascii=False) + "\n")


def holdout_dates(history: Path) -> set[str]:
    """Protect archived benchmark source dates, alternate judgments and ±2 days."""
    ranges = []
    # The 47-question lists are pure assignments; parse without running the benchmarks.
    ns = {}
    for filename in ("embtest.py", "newq.py"):
        tree = ast.parse((history / filename).read_text())
        for node in tree.body:
            if isinstance(node, ast.Assign) and any(
                isinstance(t, ast.Name)
                and t.id == "Q"
                or isinstance(t, ast.Tuple)
                and all(isinstance(x, ast.Name) and x.id in ("P", "E") for x in t.elts)
                for t in node.targets
            ):
                exec(compile(ast.Module(body=[node], type_ignores=[]), filename, "exec"), ns)
        ranges.extend((q[3], q[4]) for q in ns["Q"])
    # The 50-question bakeoff additionally includes a generated list of yearly dates.
    path = history / "embed_recon_20261227/bakeoff.py"
    for node in ast.parse(path.read_text()).body:
        if isinstance(node, ast.Assign) and any(
            isinstance(t, ast.Name) and t.id == "Q" for t in node.targets
        ):
            exec(compile(ast.Module(body=[node], type_ignores=[]), str(path), "exec"), ns)
            ranges.extend((lo, hi) for _, _, windows, _ in ns["Q"] for lo, hi in windows)
            break
    ranges.extend(
        (q["lo"], q["hi"]) for q in json.loads((history / "dates/cases.json").read_text())
    )
    blind = history / "blind_20261229"
    ranges.extend((q["day"], q["day"]) for q in json.loads((blind / "days.json").read_text()))
    lists = {q["id"]: q["dayof"] for q in json.loads((blind / "lists.json").read_text())}
    for path in sorted(blind.glob("j_*.json")):
        for qid, indices in json.loads(path.read_text()).items():
            ranges.extend(
                (lists[qid][str(i)], lists[qid][str(i)]) for i in indices if str(i) in lists[qid]
            )
    # Individually checked passages from the December 27 18-question pilot.
    ranges.extend(
        (d, d)
        for d in (
            "1666-09-04",
            "1665-06-07",
            "1667-04-30",
            "1660-03-26",
            "1665-11-28",
            "1668-11-12",
            "1667-11-25",
            "1667-04-29",
            "1660-02-11",
            "1661-10-01",
            "1656-07-11",
            "1700-09-20",
            "1685-09-15",
            "1685-12-13",
            "1773-10-13",
            "1773-09-08",
            "1773-10-16",
        )
    )
    excluded = set()
    for lo, hi in ranges:
        if not lo or not hi:
            continue
        start, end = (
            date.fromisoformat(lo) - timedelta(days=2),
            date.fromisoformat(hi) + timedelta(days=2),
        )
        excluded.update(
            (start + timedelta(days=i)).isoformat() for i in range((end - start).days + 1)
        )
    return excluded


def good_text(text: str) -> bool:
    """Keep passage-sized authentic prose; remove editorial and catalog material."""
    return (
        100 <= len(text) <= 900
        and len(norm(text).split()) >= 20
        and not re.search(
            r"project gutenberg|etext editor|transcriber.?s note|copyright|\[[^\]]{40,}\]",
            text,
            re.I,
        )
    )


def load_pool(pack: Path, excluded: set[str], rng: random.Random):
    """Load eligible source chunks, assigning diary months and books to disjoint splits."""
    diary = pack.stem == "diaries"
    conn = sqlite3.connect(f"file:{pack}?mode=ro", uri=True)
    conn.row_factory = sqlite3.Row
    rows = [
        dict(r)
        for r in conn.execute(
            "SELECT id,kg_name,book,author,kind,name,node_title AS title,file_path,char_start,"
            "substr(timestamp,1,10) AS day,content AS text,vector_index FROM passages "
            "WHERE kind='chunk' AND editor_note=0 AND vector_index IS NOT NULL ORDER BY id"
        )
        if (
            diary
            and r["day"]
            and r["day"] not in excluded
            and r["kg_name"] in DIARY_TARGETS
            or not diary
            and r["book"] in TRAIN_BOOKS + DEV_BOOKS
            and (r["char_start"] or 0) > 2000
        )
        and good_text(r["text"])
    ]
    conn.close()
    if diary:
        months = defaultdict(Counter)
        for row in rows:
            months[row["kg_name"]][row["day"][:7]] += 1
        held = {}
        for slug, counts in months.items():
            choices = sorted(counts)
            rng.shuffle(choices)
            # Reserve enough chunks for development even in Boswell's short journal.
            select = set()
            total = 0
            minimum = DIARY_TARGETS[slug][1] * 4
            while choices and (len(select) < max(1, len(counts) // 5) or total < minimum):
                month = choices.pop()
                select.add(month)
                total += counts[month]
            held[slug] = select
        for row in rows:
            month = row["day"][:7]
            row["scope"] = row["kg_name"]
            row["source_group"] = f"diary:{row['kg_name']}:{month}"
            row["split"] = "validation" if month in held[row["kg_name"]] else "train"
    else:
        assert not (set(TRAIN_BOOKS + DEV_BOOKS) & set(RELIC_HOLDOUT))
        for row in rows:
            row["scope"] = row["book"]
            row["source_group"] = f"book:{row['book']}"
            row["split"] = "validation" if row["book"] in DEV_BOOKS else "train"
    # Remove repeated raw passages across train/dev, including duplicates with different headers.
    seen = defaultdict(set)
    for row in rows:
        seen[norm(row["text"])].add(row["split"])
    rows = [row for row in rows if len(seen[norm(row["text"])]) == 1]
    sidecar, _ = read_vector_sidecar(pack.with_suffix(".vectors"))
    vectors = np.asarray(sidecar[[row["vector_index"] for row in rows]], dtype=np.float32)
    vectors /= np.linalg.norm(vectors, axis=1, keepdims=True).clip(1e-9)
    return rows, vectors


def select_sources(rows, vectors, history, embedder, rng, oversample=1.15):
    """Select diary passages using same-day day-line alignment and sample books uniformly."""
    by_day = defaultdict(list)
    for i, row in enumerate(rows):
        if row["day"]:
            by_day[(row["kg_name"], row["day"])].append(i)
    lines = [
        (r["kg"], r["day"], r["part"], line)
        for r in jsonl(history / "daylines_all.jsonl")
        if (r["kg"], r["day"]) in by_day
        for line in r["lines"]
        if len(line.strip()) > 20
    ]
    rng.shuffle(lines)
    wanted = {
        (slug, split): int(DIARY_TARGETS[slug][j] * oversample) + 20
        for slug in DIARY_TARGETS
        for j, split in enumerate(("train", "validation"))
    }
    # Use the old day line only as a topic hint. Its original piece boundaries
    # changed in the December 29 pack, so align against the day, then verify
    # questions against the current passage text supplied to the local LLM.
    picked, seen, counts = [], set(), Counter()
    for start in range(0, len(lines), 256):
        if all(counts[k] >= n for k, n in wanted.items()):
            break
        batch = [
            x
            for x in lines[start : start + 256]
            if counts[(x[0], rows[by_day[x[:2]][0]]["split"])]
            < wanted[(x[0], rows[by_day[x[:2]][0]]["split"])]
        ]
        if not batch:
            continue
        queries = embedder.encode(
            [x[3] for x in batch], normalize_embeddings=True, show_progress_bar=False
        )
        for (slug, day, part, line), qvec in zip(batch, queries, strict=True):
            indices = by_day[(slug, day)]
            split = rows[indices[0]]["split"]
            key = (slug, split)
            best = indices[int(np.argmax(vectors[indices] @ qvec))]
            if best in seen or counts[key] >= wanted[key]:
                continue
            seen.add(best)
            counts[key] += 1
            picked.append((best, line, part))
    # Short diaries can have more eligible passages than distinct aligned day-line
    # hits. Supplement with source chunks from the same split, without a hint.
    for key, target in wanted.items():
        available = [
            i for i, row in enumerate(rows) if (row["scope"], row["split"]) == key and i not in seen
        ]
        more = rng.sample(available, min(len(available), max(0, target - counts[key])))
        picked.extend((i, None, None) for i in more)
        counts[key] += len(more)
    print("Diary candidate counts", dict(counts), flush=True)
    return picked


def generate_batch(batch, rows, endpoint, model):
    """Generate natural questions with an exact source sentence as evidence."""
    prompt = (
        "Write one open-ended modern-English search question for each numbered item. "
        "Ask what, who, how, when, where, why, or which; do not write yes/no questions. "
        "Use a distinctive detail that one numbered sentence answers. Do not reveal the answer "
        "in the question or ask about material outside the excerpt. The optional historical "
        "hint is only a guide if supported. Output ONLY lines in this exact format:\n"
        "item-number|answer-sentence-number|question ending in ?\n"
        "For example: 0|1|What caused the diarist to leave the meeting early?\n"
        "If no good question is possible output item-number|SKIP.\n"
    )
    source_sentences = []
    for i, (index, hint, _) in enumerate(batch):
        row = rows[index]
        title = row["author"] if row["day"] else row["book"]
        sentences = [
            text.strip() for text in re.split(r"(?<=[.!?])\s+", row["text"]) if text.strip()
        ]
        source_sentences.append(sentences)
        prompt += f"\nItem {i} ({title})\n" + "\n".join(
            f"{j}: {sentence}" for j, sentence in enumerate(sentences)
        )
        if hint:
            prompt += f"\nHint: {hint}"
    data = json.dumps(
        {
            "model": model,
            "temperature": 0,
            "max_tokens": 1300,
            "messages": [{"role": "user", "content": prompt}],
        }
    ).encode()
    request = urllib.request.Request(endpoint, data, {"Content-Type": "application/json"})
    with urllib.request.urlopen(request, timeout=300) as response:
        output = json.load(response)["choices"][0]["message"]["content"]
    result = []
    for line in output.splitlines():
        match = re.match(r"^\s*(\d+)\s*\|\s*(\d+)\s*\|\s*(.*?)\s*$", line)
        if not match:
            continue
        i, sentence, question = match.groups()
        i, sentence = int(i), int(sentence)
        if i >= len(batch) or sentence >= len(source_sentences[i]):
            continue
        index, hint, part = batch[i]
        quote = source_sentences[i][sentence]
        qn, evidence = norm(question), norm(quote)
        if (
            question.endswith("?")
            and re.match(r"^(what|who|how|when|where|why|which)\b", qn)
            and 5 <= len(qn.split()) <= 40
            and len(evidence.split()) >= 4
            and f" {evidence} " in f" {norm(rows[index]['text'])} "
            and evidence not in qn
        ):
            result.append(
                {
                    "index": index,
                    "query": question,
                    "evidence": quote,
                    "dayline": hint,
                    "part": part,
                }
            )
    return result


def mine(rows, vectors, questions, embedder, reranker, targets, rng):
    """Mine source-disjoint, semantically close negatives and filter by reranker margin."""
    groups = defaultdict(list)
    for i, row in enumerate(rows):
        groups[(row["scope"], row["split"])].append(i)
    query_vectors = embedder.encode(
        [q["query"] for q in questions],
        normalize_embeddings=True,
        show_progress_bar=False,
        batch_size=64,
    )
    pending = []
    for question, qv in zip(questions, query_vectors, strict=True):
        pos = question["index"]
        p = rows[pos]
        group = groups[(p["scope"], p["split"])]
        scores = vectors[group] @ qv
        negatives = []
        for j in np.argsort(-scores)[:150]:
            i = group[j]
            neg = rows[i]
            if (
                i == pos
                or vectors[pos] @ vectors[i] > 0.95
                or norm(question["evidence"]) in norm(neg["text"])
            ):
                continue
            if (
                p["day"]
                and abs((date.fromisoformat(p["day"]) - date.fromisoformat(neg["day"])).days) < 3
            ):
                continue
            if (
                not p["day"]
                and p["file_path"] == neg["file_path"]
                and abs(p["char_start"] - neg["char_start"]) < 1500
            ):
                continue
            negatives.append((i, float(scores[j])))
            if len(negatives) == 8:
                break
        if len(negatives) >= 2:
            pending.append((question, float(vectors[pos] @ qv), negatives))
    print("Questions with candidate negatives", len(pending), flush=True)
    scored = []
    for start in range(0, len(pending), 96):
        batch = pending[start : start + 96]
        pairs = [
            (q["query"], rows[i]["text"])
            for q, _, negs in batch
            for i in [q["index"]] + [n for n, _ in negs]
        ]
        scores = iter(reranker.predict(pairs, batch_size=64, show_progress_bar=False).tolist())
        for question, cosine, negatives in batch:
            positive_score = float(next(scores))
            eligible = [(i, sim, float(next(scores))) for i, sim in negatives]
            # Margin 1 logit keeps negatives hard, but less plausible than the source.
            eligible = [n for n in eligible if n[2] <= positive_score - 1.0]
            if len(eligible) >= 2 and positive_score >= 0:
                scored.append((question, cosine, positive_score, eligible[:4]))
    rng.shuffle(scored)
    result, counts, seen, used = [], Counter(), set(), Counter()
    chosen = []
    for q, cosine, positive_score, negatives in scored:
        p = rows[q["index"]]
        key = (p["scope"], p["split"])
        if counts[key] >= targets[key] or norm(q["query"]) in seen:
            continue
        seen.add(norm(q["query"]))
        counts[key] += 1
        chosen.append((q, cosine, positive_score, negatives))
    # Aim for two negatives per unique question. Use a third/fourth verified
    # hard negative only where a scope has too few independently grounded questions.
    for depth in range(4):
        for q, cosine, positive_score, negatives in chosen:
            p = rows[q["index"]]
            key = (p["scope"], p["split"])
            if depth >= len(negatives) or used[key] >= targets[key] * 2:
                continue
            i, sim, neg_score = negatives[depth]
            neg = rows[i]
            used[key] += 1
            result.append(
                {
                    "query": q["query"],
                    "positive": _build_index_text(p),
                    "negative": _build_index_text(neg),
                    "source_group": p["source_group"],
                    "negative_source_group": neg["source_group"],
                    "split": p["split"],
                    "positive_id": p["id"],
                    "negative_id": neg["id"],
                    "scope": p["scope"],
                    "positive_day": p["day"],
                    "negative_day": neg["day"],
                    "evidence": q["evidence"],
                    "dayline_hint": q["dayline"],
                    "dayline_part": q["part"],
                    "positive_cosine": cosine,
                    "negative_cosine": sim,
                    "positive_reranker": positive_score,
                    "negative_reranker": neg_score,
                }
            )
    print("Accepted triplets:", dict(used), flush=True)

    print("Accepted unique questions:", dict(counts), flush=True)
    return result, counts


def generate_selected(selected, rows, args, stem):
    """Generate and checkpoint questions for one stable source selection."""
    # Stable scratch cache; indices are only reused with this same frozen pool.
    selected_file = args.output / f"{stem}_sources.jsonl"
    selection = [
        {"index": i, "id": rows[i]["id"], "hint": hint, "part": part} for i, hint, part in selected
    ]
    if selected_file.exists() and jsonl(selected_file) != selection:
        raise RuntimeError(
            f"Source selection changed; use a fresh output directory: {selected_file}"
        )
    write_jsonl(selected_file, selection)
    generated_file = args.output / f"{stem}_questions.jsonl"
    generated = jsonl(generated_file) if generated_file.exists() else []
    done = {q["index"] for q in generated}
    missing = [item for item in selected if item[0] not in done]
    with (
        ThreadPoolExecutor(max_workers=args.workers) as pool,
        generated_file.open("a", encoding="utf-8") as dest,
    ):
        futures = [
            pool.submit(generate_batch, missing[i : i + 20], rows, args.endpoint, args.model)
            for i in range(0, len(missing), 20)
        ]
        for k, future in enumerate(as_completed(futures), 1):
            new = future.result()
            for q in new:
                if q["index"] not in done:
                    generated.append(q)
                    done.add(q["index"])
                    dest.write(json.dumps(q, ensure_ascii=False) + "\n")
            dest.flush()
            if k % 10 == 0 or k == len(futures):
                print(
                    f"{stem} generation {k}/{len(futures)} batches; {len(generated)} source-sentence matches",
                    flush=True,
                )
    return sorted(generated, key=lambda q: q["index"])


def supplement(args, domain, excluded, embedder):
    """Generate additional distinct anchors for any scope short of its quota."""
    rng = random.Random(SEED + (domain == "gutenberg"))
    rows, vectors = load_pool(args.pack_dir / f"{domain}.pack", excluded, rng)
    targets = (
        {
            (slug, split): n * 2
            for slug, (a, b) in DIARY_TARGETS.items()
            for split, n in (("train", a), ("validation", b))
        }
        if domain == "diaries"
        else {(book, "train"): 100 for book in TRAIN_BOOKS}
        | {(book, "validation"): 50 for book in DEV_BOOKS}
    )
    previous = jsonl(args.output / f"{domain}_triplets.jsonl")
    existing = Counter((r["scope"], r["split"]) for r in previous)
    deficits = {key: n - existing[key] for key, n in targets.items() if existing[key] < n}
    if not deficits:
        print(f"{domain}: no deficit", flush=True)
        return
    old_ids = {r["id"] for r in jsonl(args.output / f"{domain}_sources.jsonl")}
    selected = []
    for key, deficit in deficits.items():
        available = [
            i
            for i, row in enumerate(rows)
            if (row["scope"], row["split"]) == key and row["id"] not in old_ids
        ]
        selected.extend(
            (i, None, None)
            for i in rng.sample(available, min(len(available), max(25, int(deficit * 0.9))))
        )
    rng.shuffle(selected)
    print(f"{domain} supplement deficits {deficits}; {len(selected)} unused sources", flush=True)
    generated = generate_selected(selected, rows, args, f"{domain}_supplement")
    old_questions = {norm(r["query"]) for r in previous}
    generated = [q for q in generated if norm(q["query"]) not in old_questions]
    reranker = CrossEncoder(RERANKER, device=args.device, max_length=512, local_files_only=True)
    triplets, _ = mine(
        rows,
        vectors,
        generated,
        embedder,
        reranker,
        {key: (n + 1) // 2 for key, n in deficits.items()},
        rng,
    )
    accepted = Counter()
    extra = []
    for row in triplets:
        key = row["scope"], row["split"]
        if accepted[key] < deficits[key]:
            extra.append(row)
            accepted[key] += 1
    write_jsonl(args.output / f"{domain}_supplement_triplets.jsonl", extra)
    print(f"{domain} supplement: {len(extra)} triplets, {dict(accepted)}", flush=True)


def finalize(args, excluded):
    """Merge completed batches and verify every triplet against the frozen source packs."""
    from train_bge_lora import check_split, positive_sets, read_examples

    all_rows = []
    for domain in ("diaries", "gutenberg"):
        base = jsonl(args.output / f"{domain}_triplets.jsonl")
        supplement_path = args.output / f"{domain}_supplement_triplets.jsonl"
        rows = base + (jsonl(supplement_path) if supplement_path.exists() else [])
        conn = sqlite3.connect(f"file:{args.pack_dir / (domain + '.pack')}?mode=ro", uri=True)
        conn.row_factory = sqlite3.Row
        cache = {}
        for row in rows:
            for field in ("positive", "negative"):
                pid = row[field + "_id"]
                if pid not in cache:
                    original = conn.execute(
                        "SELECT kind,name,node_title AS title,file_path,content AS text,"
                        "substr(timestamp,1,10) AS day,book,kg_name,editor_note,vector_index FROM passages WHERE id=?",
                        (pid,),
                    ).fetchone()
                    if (
                        original is None
                        or original["editor_note"]
                        or original["vector_index"] is None
                    ):
                        raise ValueError(f"Missing or ineligible source passage: {pid}")
                    cache[pid] = dict(original)
                original = cache[pid]
                if row[field] != _build_index_text(original) or original["day"] in excluded:
                    raise ValueError(f"Source mismatch or protected date: {pid}")
                if original["book"] in RELIC_HOLDOUT:
                    raise ValueError(f"Published benchmark source leaked: {pid}")
                if field == "positive" and norm(row["evidence"]) not in norm(original["text"]):
                    raise ValueError(f"Evidence not found in source: {pid}")
            if (
                row["positive_reranker"] < 0
                or row["positive_reranker"] - row["negative_reranker"] < 0.999999
            ):
                raise ValueError(f"Insufficient reranker margin: {row['positive_id']}")
        conn.close()
        all_rows.extend(rows)
    expected = {
        (slug, split): n * 2
        for slug, (a, b) in DIARY_TARGETS.items()
        for split, n in (("train", a), ("validation", b))
    }
    expected.update({(book, "train"): 100 for book in TRAIN_BOOKS})
    expected.update({(book, "validation"): 50 for book in DEV_BOOKS})
    actual = Counter((r["scope"], r["split"]) for r in all_rows)
    if actual != expected:
        raise ValueError(
            f"Incomplete evaluation quotas: expected minus actual {dict(Counter(expected) - actual)}"
        )
    random.Random(SEED).shuffle(all_rows)
    train = [r for r in all_rows if r["split"] == "train"]
    dev = [r for r in all_rows if r["split"] == "validation"]
    train_groups = {r[key] for r in train for key in ("source_group", "negative_source_group")}
    dev_groups = {r[key] for r in dev for key in ("source_group", "negative_source_group")}
    if train_groups & dev_groups or {norm(r["query"]) for r in train} & {
        norm(r["query"]) for r in dev
    }:
        raise ValueError("Training and validation overlap in source group or normalized query")
    for filename, rows in (("train.jsonl", train), ("validation.jsonl", dev)):
        write_jsonl(args.output / filename, rows)
    t, v = (read_examples(args.output / name) for name in ("train.jsonl", "validation.jsonl"))
    check_split(t, v)
    positive_sets(t)
    positive_sets(v)
    if len(t) != 6000 or len(v) != 600:
        raise ValueError(f"Unexpected deduplicated triplet counts: {len(t)}, {len(v)}")
    path = args.output / "manifest.json"
    report = json.loads(path.read_text()) if path.exists() else {}
    report.update(
        {
            "train_triplets": len(t),
            "validation_triplets": len(v),
            "train_unique_queries": len({row.query for row in t}),
            "validation_unique_queries": len({row.query for row in v}),
            "train_unique_positives": len({row.positive for row in t}),
            "validation_unique_positives": len({row.positive for row in v}),
            "final_scope_counts": {f"{scope}:{split}": n for (scope, split), n in actual.items()},
            "train_sha256": hashlib.sha256((args.output / "train.jsonl").read_bytes()).hexdigest(),
            "validation_sha256": hashlib.sha256(
                (args.output / "validation.jsonl").read_bytes()
            ).hexdigest(),
            "verified_source_spans": True,
            "source_group_overlap": 0,
            "label_type": "synthetic questions with source-sentence anchors and reranker-filtered negatives",
        }
    )
    path.write_text(json.dumps(report, indent=2) + "\n")
    print(f"Verified and finalized {len(t)} training and {len(v)} validation triplets", flush=True)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--pack-dir", type=Path, default=Path("bundles/gutenberg-all/swift"))
    parser.add_argument("--dayline-dir", type=Path, default=Path.home() / "daylines_test")
    parser.add_argument("--output", type=Path, required=True)
    parser.add_argument("--endpoint", default="http://127.0.0.1:8080/v1/chat/completions")
    parser.add_argument("--model", default="Qwen3-4B-Instruct-2507-MLX-8bit")
    parser.add_argument("--device", default="mps")
    parser.add_argument("--workers", type=int, default=4)
    parser.add_argument("--top-up-domain", choices=("diaries", "gutenberg"))
    parser.add_argument("--finalize-only", action="store_true")
    args = parser.parse_args()
    args.output.mkdir(parents=True, exist_ok=True)
    rng = random.Random(SEED)
    excluded = holdout_dates(args.dayline_dir)
    print(
        f"Protected {len(excluded)} dates across the 47/50/140 sets, alternate judgments and pilot",
        flush=True,
    )
    if args.finalize_only:
        finalize(args, excluded)
        return
    embedder = SentenceTransformer(BGE, device=args.device, local_files_only=True)
    embedder.max_seq_length = 64
    if args.top_up_domain:
        supplement(args, args.top_up_domain, excluded, embedder)
        return
    all_triplets = []
    summary = {}
    for domain in ("diaries", "gutenberg"):
        rng = random.Random(SEED + (domain == "gutenberg"))
        rows, vectors = load_pool(args.pack_dir / f"{domain}.pack", excluded, rng)
        if domain == "diaries":
            targets = {
                (slug, split): n
                for slug, (a, b) in DIARY_TARGETS.items()
                for split, n in (("train", a), ("validation", b))
            }
            selected = select_sources(rows, vectors, args.dayline_dir, embedder, rng)
        else:
            targets = {(book, "train"): 50 for book in TRAIN_BOOKS} | {
                (book, "validation"): 25 for book in DEV_BOOKS
            }
            selected = []
            for key, n in targets.items():
                eligible = [i for i, row in enumerate(rows) if (row["scope"], row["split"]) == key]
                selected.extend(
                    (i, None, None)
                    for i in rng.sample(eligible, min(len(eligible), int(n * 1.15) + 20))
                )
        print(f"{domain}: {len(rows)} eligible chunks; {len(selected)} source passages", flush=True)
        rng.shuffle(selected)
        generated = generate_selected(selected, rows, args, domain)
        reranker = CrossEncoder(RERANKER, device=args.device, max_length=512, local_files_only=True)
        # Deterministic ordering independent of asynchronous completion.
        generated.sort(key=lambda q: q["index"])
        triplets, counts = mine(rows, vectors, generated, embedder, reranker, targets, rng)
        write_jsonl(args.output / f"{domain}_triplets.jsonl", triplets)
        all_triplets.extend(triplets)
        summary[domain] = {
            "target_questions": {f"{k[0]}:{k[1]}": v for k, v in targets.items()},
            "accepted_questions": {f"{k[0]}:{k[1]}": counts[k] for k in targets},
            "generated_questions": len(generated),
        }
        print(f"{domain}: {len(triplets)} triplets", flush=True)
        del reranker
    rng.shuffle(all_triplets)
    train = [r for r in all_triplets if r["split"] == "train"]
    dev = [r for r in all_triplets if r["split"] == "validation"]
    # Apply the exact trainer checks before delivering the files.
    from train_bge_lora import check_split, positive_sets, read_examples

    write_jsonl(args.output / "train.jsonl", train)
    write_jsonl(args.output / "validation.jsonl", dev)
    t, v = (read_examples(args.output / name) for name in ("train.jsonl", "validation.jsonl"))
    check_split(t, v)
    positive_sets(t)
    positive_sets(v)
    assert {r["source_group"] for r in train} & {r["negative_source_group"] for r in dev} == set()
    assert {r["negative_source_group"] for r in train} & {r["source_group"] for r in dev} == set()
    summary.update(
        {
            "seed": SEED,
            "generator": args.model,
            "negative_miner": BGE,
            "reranker": RERANKER,
            "negative_margin_logits": 1.0,
            "holdout_dates": sorted(excluded),
            "relic_holdout_books": RELIC_HOLDOUT,
            "daylines_sha256": hashlib.sha256(
                (args.dayline_dir / "daylines_all.jsonl").read_bytes()
            ).hexdigest(),
            "pack_manifest": json.loads((args.pack_dir / "manifest.json").read_text()),
            "train_triplets": len(t),
            "validation_triplets": len(v),
            "train_sha256": hashlib.sha256((args.output / "train.jsonl").read_bytes()).hexdigest(),
            "validation_sha256": hashlib.sha256(
                (args.output / "validation.jsonl").read_bytes()
            ).hexdigest(),
        }
    )
    (args.output / "manifest.json").write_text(json.dumps(summary, indent=2) + "\n")
    print(
        f"Prepared {len(t)} training and {len(v)} validation triplets in {args.output}", flush=True
    )


if __name__ == "__main__":
    main()
