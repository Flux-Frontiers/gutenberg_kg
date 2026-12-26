#!/usr/bin/env python3
# © 2026 Eric G. Suchanek, PhD — Flux-Frontiers · SPDX-License-Identifier: Elastic-2.0
"""Compare oMLX models as moot speakers: speed, and how accurately they quote.

Every model holds the same moots (same books, topics and settings) through the
real moot code. The models run one at a time, each loaded fresh and unloaded
after.

Quotes are scored on each turn's first draft. A finished moot cannot show how
well a model quotes: a draft that fails the grounding check is retried, and
every quote still wrong is then replaced or unquoted (serve/entmoot.py).

It needs the worker, for retrieval, and this Mac's oMLX. It changes no setting:
docker/.env and MOOT_MODEL are left alone. Finished moots are saved in --out,
so a run that stops carries on where it left off.

    python scripts/bench_moot_models.py --out /tmp/moots \\
        --model gemma-4-12B-it-4bit --model Qwen4-35B-A3B-oQ4e-mtp
"""

from __future__ import annotations

import argparse
import contextlib
import json
import math
import re
import statistics
import sys
import time
import urllib.error
from pathlib import Path

import httpx
import setup_models
from kg_utils.synthesis import TextBackend, TextConfig, TextSynthesizer
from kg_utils.worker import WorkerClient, WorkerError

from gutenberg_kg.cli.cmd_converse import _machine_description
from gutenberg_kg.serve import entmoot

#: The moots every model holds: two catalog keys and a topic. They cover
#: philosophy, fiction, science and two dated diaries.
MOOTS = [
    ("philosophy/Meditations", "philosophy/The Prince", "virtue"),
    (
        "diaries/The Diary of Samuel Pepys — Complete",
        "diaries/The Diary of John Evelyn — Volume 2",
        "the Great Fire of London",
    ),
    ("american-literature/Walden", "philosophy/The Wealth of Nations", "labour"),
    (
        "natural-history/On the Origin of Species — Charles Darwin",
        "science-fiction/Frankenstein",
        "the origin of life",
    ),
    (
        "american-literature/Moby Dick",
        "natural-history/The Voyage of the Beagle — Charles Darwin",
        "the sea",
    ),
    ("philosophy/The Art of War (Sun Tzu)", "english-literature/The War of the Worlds", "war"),
]


class RecordingSynth(TextSynthesizer):
    """The moot's own synthesizer, keeping each call's reply, time and token counts.

    :param config: The oMLX configuration.
    """

    def __init__(self, config: TextConfig) -> None:
        super().__init__(config)
        self.calls: list[dict] = []
        self._response = None

    def _client(self):
        client = super()._client()
        create = client.chat.completions.create

        def keep(**kwargs):
            self._response = create(**kwargs)
            return self._response

        client.chat.completions.create = keep
        return client

    def complete(self, messages, **kwargs):
        """Complete as the parent does, and append the call to :attr:`calls`."""
        self._response = None
        start = time.perf_counter()
        text = super().complete(messages, **kwargs)
        call = {"text": text, "seconds": time.perf_counter() - start}
        if self._response is not None:
            usage = self._response.usage
            call["cut_off"] = self._response.choices[0].finish_reason == "length"
            call["tokens"] = usage.completion_tokens if usage else None
            # oMLX adds its own decode rate; other servers leave it out.
            call["tokens_per_second"] = getattr(usage, "generation_tokens_per_second", None)
        self.calls.append(call)
        return text


def _tagged_passages(text: str, end: int) -> list[str]:
    """The ``sN`` tags of the first citation at or after ``end``."""
    group = entmoot._TAG_GROUP.search(text, end)
    return [t for t in entmoot.parse_tags(group.group()) if t.startswith("s")] if group else []


def score_draft(
    text: str,
    passages: list[entmoot.Passage],
    pool: list[entmoot.Passage],
    others: dict[int, str],
    own: dict[int, str],
) -> dict:
    """Count the quotes in a first draft by how close they are to the source.

    ``exact``, ``near``, ``unmarked`` and ``invented`` count quotes of 3 or more
    words given as the speaker's own book. A near quote is one a moot would
    correct to the source's words. An unmarked quote is really from an earlier
    turn but lacks its ``[oN]`` tag. An invented one matches neither.

    :param text: The model's first reply for the turn.
    :param passages: The passages given this turn.
    :param pool: Every passage the speaker's book has returned in the moot.
    :param others: The other book's turns so far, turn number -> text.
    :param own: The speaker's own earlier turns, turn number -> text.
    :returns: ``exact``, ``near``, ``unmarked``, ``invented``; ``right_tag``, the exact quotes
        whose tag names a passage that holds them; ``turn_quotes`` and
        ``turn_quotes_exact`` for ``[oN]`` quotes; ``examples`` of the misses;
        and ``passed``, whether the draft needed no retry.
    """
    grounding = entmoot.check_grounding(text, passages, pool, others, own)
    flat = text.translate(entmoot._QUOTE_CHARS)
    spans = [s for s in entmoot._quote_spans(flat) if len(s[0].split()) >= entmoot._QUOTE_MIN_WORDS]
    by_tag = {p.tag: entmoot._normalize(p.content) for p in passages}
    turns = [entmoot._normalize(t) for t in (*others.values(), *own.values())]
    score = {"exact": 0, "near": 0, "unmarked": 0, "invented": 0, "right_tag": 0, "examples": []}
    for quote, (_, _, end) in zip(grounding["quotes"], spans, strict=True):
        if quote["source"] != "own":
            continue
        if quote["found"]:
            score["exact"] += 1
            cited = [by_tag[t] for t in _tagged_passages(flat, end) if t in by_tag]
            score["right_tag"] += entmoot._quote_in(quote["text"], cited)
            continue
        closest, ratio = entmoot.best_span(quote["text"], [p.content for p in pool])
        if ratio >= entmoot.SNAP_MIN_RATIO:
            kind = "near"
        else:
            kind = "unmarked" if entmoot._quote_in(quote["text"], turns) else "invented"
        score[kind] += 1
        score["examples"].append(
            {"kind": kind, "quote": quote["text"], "closest": closest, "ratio": round(ratio, 3)}
        )
    score["turn_quotes"] = grounding["other_quotes_total"] + grounding["self_quotes_total"]
    score["turn_quotes_exact"] = grounding["other_quotes_found"] + grounding["self_quotes_found"]
    score["passed"] = entmoot._passes(grounding)
    return score


def hold_moot(client, synth: RecordingSynth, model: str, moot: tuple, turns: int) -> dict:
    """Hold one moot and score every turn.

    :param client: The worker client.
    :param synth: The recording synthesizer.
    :param model: The model id.
    :param moot: Two catalog keys and a topic, as in :data:`MOOTS`.
    :param turns: Turns in the moot.
    :returns: The transcript as ``gutenkg converse --out`` writes it, with a
        ``bench`` list of one record per turn.
    :raises entmoot.MootError: When the model returns nothing.
    """
    book_a, book_b, topic = moot
    session = entmoot.Moot(
        client, synth, [book_a, book_b], topic, turns, model=model, model_name=model
    )
    transcript = session.start()
    bench = []
    while not session.done:
        before = list(transcript.utterances)
        first_call = len(synth.calls)
        start = time.perf_counter()
        said = session.next_turn()
        seconds = time.perf_counter() - start
        calls = synth.calls[first_call:]
        # A summary call may come first; the turn's own drafts are the last ones.
        draft = calls[-said.attempts]
        pool = session._pools[said.speaker]
        passages = [
            entmoot.Passage(r["tag"], r["label"], r["node_id"], pool[r["node_id"]].content)
            for r in said.retrieved
        ]
        score = score_draft(
            draft["text"] or "",
            passages,
            list(pool.values()),
            {u.turn: u.text for u in before if u.speaker != said.speaker},
            {u.turn: u.text for u in before if u.speaker == said.speaker},
        )
        bench.append(
            {
                "turn": said.turn,
                "seconds": seconds,
                "model_seconds": sum(c["seconds"] for c in calls),
                "first_draft": draft["text"],
                "words": len(said.text.split()),
                "retried": said.attempts > 1,
                "grounded": said.grounded,
                "calls": [{k: v for k, v in c.items() if k != "text"} for c in calls],
                **score,
            }
        )
    return {**transcript.to_dict(), "bench": bench}


def wilson(hits: int, total: int) -> tuple[float, float]:
    """The 95% Wilson interval of a rate.

    :param hits: Successes.
    :param total: Trials, at least 1.
    :returns: The interval's low and high ends.
    """
    z, p = 1.96, hits / total
    middle = p + z * z / (2 * total)
    spread = z * math.sqrt(p * (1 - p) / total + z * z / (4 * total * total))
    scale = 1 + z * z / total
    return (middle - spread) / scale, (middle + spread) / scale


def _rate(hits: int, total: int, *, interval: bool = False) -> str:
    """``hits/total (rate)``, with the 95% interval when asked."""
    if not total:
        return "none"
    text = f"{hits}/{total} ({hits / total:.0%}"
    if interval:
        low, high = wilson(hits, total)
        text += f"; {low:.0%}-{high:.0%}"
    return text + ")"


def report(results: list[dict], machine: str, turns: int) -> str:
    """Write the comparison as Markdown.

    :param results: One dict per model: ``model``, ``load``, ``error`` and ``moots``.
    :param machine: The machine the models ran on.
    :param turns: Turns per moot.
    :returns: The report.
    """
    lines = [
        "# Moot model comparison",
        "",
        f"{machine}. {turns} turns per moot. Quotes are scored on first drafts, before a moot's",
        "retry and correction. Ranges are 95% intervals.",
        "",
        "| Model | Moots | Turn, median | Turn, slowest | Tokens/s | Load | Memory "
        "| Exact quotes | Near | Unmarked | Invented | Right passage cited | Drafts passed | Ungrounded turns "
        "| Cut off | Words/turn |",
        "|" + " --- |" * 16,
    ]
    for r in results:
        rows = [t for m in r["moots"] for t in m["bench"]]
        if not rows:
            continue
        calls = [c for t in rows for c in t["calls"]]
        rates = [c["tokens_per_second"] for c in calls if c.get("tokens_per_second")]
        kinds = ("exact", "near", "unmarked", "invented")
        exact, near, unmarked, invented = (sum(t[k] for t in rows) for k in kinds)
        quotes, n = exact + near + unmarked + invented, len(rows)
        load = r["load"]
        lines.append(
            "| "
            + " | ".join(
                [
                    f"`{r['model']}`",
                    str(len(r["moots"])),
                    f"{statistics.median(t['seconds'] for t in rows):.1f} s",
                    f"{max(t['seconds'] for t in rows):.1f} s",
                    f"{statistics.median(rates):.0f}" if rates else "-",
                    f"{load['seconds']:.0f} s" if load else "-",
                    f"{load['bytes'] / 1e9:.1f} GB" if load and load["bytes"] else "-",
                    _rate(exact, quotes, interval=True),
                    _rate(near, quotes),
                    _rate(unmarked, quotes),
                    _rate(invented, quotes),
                    _rate(sum(t["right_tag"] for t in rows), exact),
                    _rate(sum(t["passed"] for t in rows), n),
                    _rate(sum(not t["grounded"] for t in rows), n),
                    _rate(sum(bool(c.get("cut_off")) for c in calls), len(calls)),
                    f"{statistics.mean(t['words'] for t in rows):.0f}",
                ]
            )
            + " |"
        )
    for r in results:
        if r["error"]:
            lines += ["", f"**`{r['model']}` stopped:** {r['error']}"]
    for r in results:
        misses = [e for m in r["moots"] for t in m["bench"] for e in t["examples"]]
        if misses:
            lines += ["", f"## Misquotes by `{r['model']}`", ""]
            lines += [
                f'- {e["kind"]}: "{e["quote"]}"; closest in the book: "{e["closest"]}"'
                for e in misses[:12]
            ]
    return "\n".join(lines) + "\n"


def load_fresh(omlx, model: str) -> dict:
    """Load a model that is not already in memory, and time it.

    :param omlx: A ``setup_models.OMLX``.
    :param model: The model id.
    :returns: ``seconds`` to load and ``bytes`` in memory as oMLX counts them.
    :raises urllib.error.HTTPError: When oMLX refuses the model.
    """
    unload(omlx, model)
    start = time.perf_counter()
    omlx._call("POST", f"/v1/models/{model}/load", {}, timeout=1800)
    seconds = time.perf_counter() - start
    status = omlx._call("GET", "/v1/models/status")["models"]
    size = next((m.get("actual_size") for m in status if m["id"] == model), None)
    return {"seconds": seconds, "bytes": size}


def unload(omlx, model: str) -> None:
    """Take a model out of memory; one that is not loaded is left as it is."""
    try:
        omlx._call("POST", f"/v1/models/{model}/unload", {}, timeout=120)
    except urllib.error.HTTPError as exc:
        if exc.code != 400:  # 400: not loaded
            raise


def _omlx_error(exc: urllib.error.HTTPError) -> str:
    """oMLX's own message for a refused request."""
    try:
        body = json.loads(exc.read())
    except ValueError:
        return f"HTTP {exc.code}"
    error = body.get("error")
    return body.get("detail") or (error or {}).get("message") or f"HTTP {exc.code}"


def run_model(client, omlx, model: str, moots: list[tuple], turns: int, out: Path) -> dict:
    """Hold every moot with one model, reusing those already saved.

    :param client: The worker client.
    :param omlx: A ``setup_models.OMLX``.
    :param model: The model id.
    :param moots: The moots to hold.
    :param turns: Turns per moot.
    :param out: This model's folder.
    :returns: ``model``, ``load``, ``error`` (or ``None``) and ``moots``.
    """
    out.mkdir(parents=True, exist_ok=True)
    result = {"model": model, "load": None, "error": None, "moots": []}
    load_file = out / "load.json"
    if load_file.exists():
        result["load"] = json.loads(load_file.read_text())
    synth = RecordingSynth(
        TextConfig(backend=TextBackend.OMLX, endpoint=f"{omlx.base}/v1", api_key=omlx._key)
    )
    loaded = False
    try:
        for i, moot in enumerate(moots, start=1):
            path = out / f"moot-{i}.json"
            if path.exists():
                result["moots"].append(json.loads(path.read_text()))
                continue
            if not loaded:
                print(f"{model}: loading", flush=True)
                loaded = True
                result["load"] = load_fresh(omlx, model)
                load_file.write_text(json.dumps(result["load"]))
            start = time.perf_counter()
            held = hold_moot(client, synth, model, moot, turns)
            path.write_text(json.dumps(held, indent=2, ensure_ascii=False) + "\n")
            result["moots"].append(held)
            print(
                f"{model}: moot {i}/{len(moots)}, {time.perf_counter() - start:.0f} s", flush=True
            )
    except urllib.error.HTTPError as exc:
        result["error"] = _omlx_error(exc)
    except urllib.error.URLError as exc:
        result["error"] = f"oMLX stopped answering: {exc.reason}"
    except entmoot.MootError as exc:
        result["error"] = str(exc)
    finally:
        if loaded:
            with contextlib.suppress(urllib.error.URLError):
                unload(omlx, model)
    if result["error"]:
        print(f"{model}: stopped: {result['error']}", file=sys.stderr)
    return result


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument(
        "--model", action="append", required=True, help="an oMLX model id; repeat to compare"
    )
    parser.add_argument("--out", type=Path, required=True, help="folder for moots and report.md")
    parser.add_argument("--turns", type=int, default=8, help="turns per moot (default 8)")
    parser.add_argument(
        "--moots",
        type=int,
        default=len(MOOTS),
        choices=range(1, len(MOOTS) + 1),
        help=f"hold only the first N moots (default {len(MOOTS)})",
    )
    parser.add_argument("--worker", default="http://localhost:8000", help="worker URL")
    args = parser.parse_args(argv)
    if args.turns < 2:
        parser.error("--turns must be at least 2")
    moots = MOOTS[: args.moots]

    try:
        omlx = setup_models.OMLX()
        served = omlx.models()
    except (OSError, ValueError) as exc:
        print(f"error: cannot reach this Mac's oMLX: {exc}", file=sys.stderr)
        return 1
    models = []
    for wanted in dict.fromkeys(args.model):
        found = setup_models.resolve_served_id(served, wanted)
        if found is None:
            print(
                f"error: oMLX does not have {wanted}; it has: {', '.join(served)}", file=sys.stderr
            )
            return 1
        models.append(found)

    args.out.mkdir(parents=True, exist_ok=True)
    settings_file = args.out / "settings.json"
    settings = {"turns": args.turns, "machine": _machine_description()}
    if settings_file.exists() and json.loads(settings_file.read_text()) != settings:
        print(
            f"error: {args.out} holds a run with other settings; use a new --out", file=sys.stderr
        )
        return 1
    settings_file.write_text(json.dumps(settings) + "\n")

    env = setup_models.ENV_FILE.read_text() if setup_models.ENV_FILE.exists() else ""
    client = WorkerClient(args.worker, setup_models.env_value(env, "HANDLER_SECRET"))
    try:
        for book_a, book_b, topic in moots:
            for key in (book_a, book_b):
                if not client.query(topic, corpus=key, k=1).get("hits"):
                    print(f"error: the worker found nothing in {key}", file=sys.stderr)
                    return 1
        results = [
            run_model(client, omlx, m, moots, args.turns, args.out / re.sub(r"[^\w.-]+", "_", m))
            for m in models
        ]
    except (WorkerError, httpx.HTTPError) as exc:
        print(f"error: the worker at {args.worker} failed: {exc}", file=sys.stderr)
        return 1

    text = report(results, settings["machine"], args.turns)
    (args.out / "report.md").write_text(text)
    print(f"\n{text}\nReport and moots: {args.out}")
    return 1 if any(r["error"] for r in results) else 0


if __name__ == "__main__":
    raise SystemExit(main())
