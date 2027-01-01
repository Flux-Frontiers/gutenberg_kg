# © 2026 Eric G. Suchanek, PhD — Flux-Frontiers · SPDX-License-Identifier: Elastic-2.0
"""Fine-tune BGE-small for historical passage retrieval with LoRA.

Use source-grounded, independently prepared JSONL triplets. Each row needs
``query``, ``positive``, ``negative`` and ``source_group`` (the source book,
held-out date block or another stable unit of the train/dev split). The
positive and negative are the exact texts to embed, including DocKG's
structured headers if evaluating the existing production input format.
Keep the RELiC test cases and blind diary questions out of both input files.
For example, an illustrative JSONL row is::

    {"query":"A new riding accessory", "positive":"I bought a pair of spurs.",
     "negative":"We went by water to the office.", "source_group":"diary:date-block-A"}

Store that object on one line in the actual JSONL; prepare real positives and
hard negatives from the corpus and supply independent source groups for dev.

Training and dev selection are separate from the production corpus. The
query tokenizer uses the app's 64-token limit; passages use up to 512 tokens.
The output contains a PEFT adapter, a standalone merged SentenceTransformer
checkpoint (384-d, CLS, L2-normalized at retrieval), and a training report.

Install PEFT and Accelerate in an experimental environment with the project's
sentence-transformers and torch versions, for example::

    uv pip install --target /tmp/gutenkg-train-deps --python .venv/bin/python \
        --no-deps 'peft==0.22.0' 'accelerate==1.16.0'
    PYTHONPATH=/tmp/gutenkg-train-deps .venv/bin/python scripts/train_bge_lora.py \
        --train /path/to/train.jsonl --validation /path/to/dev.jsonl \
        --output /tmp/bge-historical-r8 --local-files-only

The merged checkpoint has a new embedding space. Rebuild scratch vectors with
it before comparing retrieval; its vectors cannot be mixed with the shipped
BGE-small vectors.
"""

from __future__ import annotations

import argparse
import hashlib
import json
import random
from collections import defaultdict
from dataclasses import dataclass
from importlib.metadata import version
from pathlib import Path

BASE_MODEL = "BAAI/bge-small-en-v1.5"
DIM = 384
QUERY_LENGTH = 64
PASSAGE_LENGTH = 512


@dataclass(frozen=True)
class Example:
    query: str
    positive: str
    negative: str
    source_group: str


def read_examples(path: Path) -> list[Example]:
    """Load labeled retrieval triplets with line-specific validation.

    :param path: UTF-8 JSONL dataset.
    :returns: Unique triplets in input order.
    """
    rows = []
    with path.open(encoding="utf-8") as source:
        for number, line in enumerate(source, 1):
            if not line.strip():
                continue
            try:
                row = json.loads(line)
                fields = [row[key] for key in ("query", "positive", "negative", "source_group")]
                if not all(isinstance(value, str) and value.strip() for value in fields):
                    raise ValueError("all four fields must be non-empty strings")
                rows.append(Example(*(value.strip() for value in fields)))
            except (ValueError, TypeError, KeyError) as exc:
                raise ValueError(f"{path}:{number}: {exc}") from exc
    if not rows:
        raise ValueError(f"{path}: no examples")
    return list(dict.fromkeys(rows))


def positive_sets(examples: list[Example]) -> dict[str, set[str]]:
    """Collect all labeled positives per query and reject contradictory labels."""
    relevant = defaultdict(set)
    for example in examples:
        relevant[example.query].add(example.positive)
    for example in examples:
        if example.negative in relevant[example.query]:
            raise ValueError(f"Hard negative is also labeled positive for query {example.query!r}")
    return dict(relevant)


def check_split(train: list[Example], validation: list[Example]) -> None:
    """Reject exact train/dev overlap in source groups, queries and positive text."""
    for field in ("source_group", "query", "positive"):
        overlap = {getattr(row, field) for row in train} & {
            getattr(row, field) for row in validation
        }
        if overlap:
            raise ValueError(f"Train/dev overlap in {field} ({len(overlap)} shared values)")
    # Validation positives must also be absent from the training negatives.
    if {row.negative for row in train} & {row.positive for row in validation}:
        raise ValueError("Validation positives occur as training hard negatives")


def embed(encoder, tokenizer, texts: list[str], device, max_length: int):
    """Use the same normalized CLS output as the corpus and Core ML encoder."""
    import torch.nn.functional as F

    tokens = tokenizer(
        texts, padding=True, truncation=True, max_length=max_length, return_tensors="pt"
    ).to(device)
    return F.normalize(encoder(**tokens).last_hidden_state[:, 0].float(), dim=1)


def evaluate(encoder, tokenizer, examples, device, batch_size: int) -> dict[str, float]:
    """Score exact retrieval over the dev set's shared positive/negative pool.

    :returns: Hit@1/5/10, Recall@10 and MRR, averaged over distinct queries.
    """
    import torch

    relevant = positive_sets(examples)
    queries = list(relevant)
    passages = list(
        dict.fromkeys(text for row in examples for text in (row.positive, row.negative))
    )
    encoder.eval()
    with torch.inference_mode():
        docs = torch.cat(
            [
                embed(encoder, tokenizer, passages[i : i + batch_size], device, PASSAGE_LENGTH)
                for i in range(0, len(passages), batch_size)
            ]
        )
        ranks = []
        for i in range(0, len(queries), batch_size):
            batch = queries[i : i + batch_size]
            vectors = embed(encoder, tokenizer, batch, device, QUERY_LENGTH)
            order = (vectors @ docs.T).argsort(descending=True).cpu().tolist()
            for query, indices in zip(batch, order, strict=True):
                ranks.append(
                    [
                        rank
                        for rank, index in enumerate(indices, 1)
                        if passages[index] in relevant[query]
                    ]
                )
    return {
        "hit@1": sum(min(row) <= 1 for row in ranks) / len(ranks),
        "hit@5": sum(min(row) <= 5 for row in ranks) / len(ranks),
        "hit@10": sum(min(row) <= 10 for row in ranks) / len(ranks),
        "recall@10": sum(sum(rank <= 10 for rank in row) / len(row) for row in ranks) / len(ranks),
        "mrr": sum(1 / min(row) for row in ranks) / len(ranks),
    }


def contrastive_loss(encoder, tokenizer, batch, relevant, device):
    """Multiple Negatives Ranking Loss with explicit hard negatives.

    Deduplicate the passage pool and mask other labeled positives for each
    query so they cannot act as false in-batch negatives.
    """
    import torch
    import torch.nn.functional as F

    passages = list(dict.fromkeys(text for row in batch for text in (row.positive, row.negative)))
    positions = {text: index for index, text in enumerate(passages)}
    labels = torch.tensor([positions[row.positive] for row in batch], device=device)
    qvecs = embed(encoder, tokenizer, [row.query for row in batch], device, QUERY_LENGTH)
    dvecs = embed(encoder, tokenizer, passages, device, PASSAGE_LENGTH)
    logits = (qvecs @ dvecs.T) * 20.0
    mask = torch.tensor(
        [
            [text != row.positive and text in relevant[row.query] for text in passages]
            for row in batch
        ],
        dtype=torch.bool,
        device=device,
    )
    return F.cross_entropy(logits.masked_fill(mask, -torch.inf), labels)


def train(args: argparse.Namespace) -> None:
    """Fit LoRA adapters and save the best dev checkpoint plus merged encoder."""
    import torch
    from peft import LoraConfig, TaskType, get_peft_model
    from sentence_transformers import SentenceTransformer
    from transformers import get_linear_schedule_with_warmup

    train_rows = read_examples(args.train)
    dev_rows = read_examples(args.validation)
    check_split(train_rows, dev_rows)
    relevant = positive_sets(train_rows)
    positive_sets(dev_rows)
    if args.output.exists() and (not args.output.is_dir() or any(args.output.iterdir())):
        raise ValueError(f"Output must be a new or empty directory: {args.output}")

    torch.manual_seed(args.seed)
    rng = random.Random(args.seed)
    model = SentenceTransformer(
        args.base_model, device=args.device, local_files_only=args.local_files_only
    )
    device = model.device
    encoder = model[0].auto_model
    tokenizer = model.tokenizer
    base_revision = getattr(encoder.config, "_commit_hash", None)
    if encoder.config.model_type != "bert" or encoder.config.hidden_size != DIM:
        raise ValueError("Expected the 384-dimensional BGE-small BERT architecture")
    pooling = model[1]
    cls_mode = getattr(pooling, "pooling_mode", None)
    if cls_mode is None:
        cls_mode = "cls" if pooling.pooling_mode_cls_token else None
    if cls_mode != "cls" or pooling.pooling_output_dimension != DIM:
        raise ValueError("Expected CLS pooling with 384-dimensional output")

    baseline = evaluate(encoder, tokenizer, dev_rows, device, args.batch_size)
    encoder = get_peft_model(
        encoder,
        LoraConfig(
            task_type=TaskType.FEATURE_EXTRACTION,
            target_modules=["query", "value"],
            r=args.rank,
            lora_alpha=2 * args.rank,
            lora_dropout=0.05,
            bias="none",
        ),
    )
    encoder.print_trainable_parameters()
    params = {name: p for name, p in encoder.named_parameters() if p.requires_grad}
    optimizer = torch.optim.AdamW(params.values(), lr=args.learning_rate, weight_decay=0.01)
    batches = (len(train_rows) + args.batch_size - 1) // args.batch_size
    steps = args.epochs * batches
    scheduler = get_linear_schedule_with_warmup(optimizer, int(0.1 * steps), steps)
    history = []
    best = None
    best_weights = {}
    print(f"Dev baseline: {baseline}", flush=True)
    for epoch in range(1, args.epochs + 1):
        encoder.train()
        rng.shuffle(train_rows)
        total_loss = 0.0
        for start in range(0, len(train_rows), args.batch_size):
            batch = train_rows[start : start + args.batch_size]
            optimizer.zero_grad(set_to_none=True)
            loss = contrastive_loss(encoder, tokenizer, batch, relevant, device)
            if not torch.isfinite(loss):
                raise RuntimeError(f"Non-finite loss at epoch {epoch}, batch {start}")
            loss.backward()
            torch.nn.utils.clip_grad_norm_(params.values(), 1.0)
            optimizer.step()
            scheduler.step()
            total_loss += loss.item() * len(batch)
            batch_number = start // args.batch_size + 1
            if batch_number == 1 or batch_number % 25 == 0 or batch_number == batches:
                print(
                    f"Epoch {epoch}/{args.epochs} batch {batch_number}/{batches} loss={loss.item():.4f}",
                    flush=True,
                )
        metrics = evaluate(encoder, tokenizer, dev_rows, device, args.batch_size)
        record = {"epoch": epoch, "train_loss": total_loss / len(train_rows), **metrics}
        history.append(record)
        print(record, flush=True)
        # Select on dev MRR, retaining the earliest checkpoint on a tie.
        if best is None or record["mrr"] > best["mrr"]:
            best = record
            best_weights = {name: p.detach().cpu().clone() for name, p in params.items()}

    with torch.no_grad():
        for name, p in params.items():
            p.copy_(best_weights[name])
    encoder.eval()
    probes = list(dict.fromkeys(row.query for row in dev_rows))[:4]
    with torch.inference_mode():
        before = embed(encoder, tokenizer, probes, device, QUERY_LENGTH)

    args.output.mkdir(parents=True, exist_ok=True)
    encoder.save_pretrained(args.output / "adapter")
    model[0].auto_model = encoder.merge_and_unload(safe_merge=True)
    model.eval()
    model.save_pretrained(str(args.output / "merged"))
    reloaded = SentenceTransformer(
        str(args.output / "merged"), device=str(device), local_files_only=True
    )
    reloaded.max_seq_length = QUERY_LENGTH
    after = reloaded.encode(probes, normalize_embeddings=True, convert_to_tensor=True)
    parity = torch.nn.functional.cosine_similarity(before, after).min().item()
    if parity < 0.999:
        raise RuntimeError(f"Merged checkpoint failed adapter parity: {parity:.6f}")

    report = {
        "base_model": args.base_model,
        "base_revision": base_revision,
        "versions": {
            package: version(package)
            for package in ("torch", "transformers", "sentence-transformers", "peft", "accelerate")
        },
        "dimension": DIM,
        "query_length": QUERY_LENGTH,
        "passage_length": PASSAGE_LENGTH,
        "rank": args.rank,
        "trainable_parameters": sum(p.numel() for p in params.values()),
        "seed": args.seed,
        "epochs": args.epochs,
        "batch_size": args.batch_size,
        "learning_rate": args.learning_rate,
        "device": str(device),
        "train_examples": len(train_rows),
        "validation_examples": len(dev_rows),
        "validation_queries": len(positive_sets(dev_rows)),
        "validation_candidates": len(
            {text for row in dev_rows for text in (row.positive, row.negative)}
        ),
        "train_sha256": hashlib.sha256(args.train.read_bytes()).hexdigest(),
        "validation_sha256": hashlib.sha256(args.validation.read_bytes()).hexdigest(),
        "dev_baseline": baseline,
        "epochs_history": history,
        "best_epoch": best,
        "merged_min_cosine": parity,
    }
    (args.output / "training_report.json").write_text(json.dumps(report, indent=2) + "\n")
    print(f"Saved {args.output / 'merged'} (merge parity {parity:.6f})", flush=True)


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--train", type=Path, required=True, help="Training triplets JSONL")
    parser.add_argument("--validation", type=Path, required=True, help="Source-disjoint dev JSONL")
    parser.add_argument("--output", type=Path, required=True, help="New checkpoint directory")
    parser.add_argument(
        "--base-model", default=BASE_MODEL, help="BGE-small ID or pinned local snapshot"
    )
    parser.add_argument(
        "--device", choices=("cpu", "cuda", "mps"), default=None, help="Auto-detect by default"
    )
    parser.add_argument("--rank", type=int, default=8)
    parser.add_argument("--epochs", type=int, default=2)
    parser.add_argument("--batch-size", type=int, default=32)
    parser.add_argument("--learning-rate", type=float, default=1e-4)
    parser.add_argument("--seed", type=int, default=42)
    parser.add_argument("--local-files-only", action="store_true", help="Use cached model files")
    args = parser.parse_args()
    if min(args.rank, args.epochs, args.batch_size) < 1 or args.learning_rate <= 0:
        parser.error("Rank, epochs, batch size and learning rate must be positive")
    train(args)


if __name__ == "__main__":
    main()
