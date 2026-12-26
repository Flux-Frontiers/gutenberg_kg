"""Turn a reader's question into a search plan for the diaries.

The diarists write in their own period wording, never name themselves and never
use modern names for events, so "what did Pepys see during the Great Fire of
London?" sits far from Pepys's own entry for 2 September 1666 ("Jane called us
up ... a great fire") in embedding space.  Measured on five questions with
known dates (2026-12-21), neither a BM25 channel nor whole-entry vectors moved
the right entries into the top ten.  What did:

* a **date range** for the event the question names, used as a filter -- the
  answer model knows the Great Fire began on 2 September 1666;
* a **diarist filter** when the question names one, so a Pepys question is not
  answered from Evelyn;
* a few **phrases in period wording**, searched alongside the question.

The model supplies the phrases and the dates. The diarist comes from the names
in the question itself: asked to choose one, the model also picked Pepys for
questions that named nobody.

The dates are a guess, made before the model has seen an entry, and a wrong
guess used as a filter hides the right day.  On 44 questions with known dates
(2026-12-25) the guessed range missed the day 17 times with Qwen3 8B and 6
times with Qwen4 35B.  So the guess is no longer a filter.  The search without
dates and the search inside the guessed dates are woven into one list, the
model is shown each entry with **the date it was written**, and it picks the
entries that answer.  Those days lead the results.  The right day reached the
first 12 passages for 35 of 44 questions with the 8B (24 before) and 36 with
Qwen4 (32 before).

Pure functions, so they test without the handler's startup.
"""

from __future__ import annotations

import json
import re
from dataclasses import dataclass, field
from datetime import date

from gutenberg_kg.diary_meta import DIARY_META

PLAN_SYSTEM = """You turn a reader's question into searches over old English diaries: \
Samuel Pepys (1660-1669), John Evelyn (1620-1706) and James Boswell's tour of the \
Hebrides with Samuel Johnson (1773).
The diarists write in the first person, in their own period wording, and never name \
themselves or use modern names for events.
Return JSON only: {"queries": [3 short phrases a diarist might have written about \
this, in period wording, no diarist names], "date_from": "YYYY-MM-DD" or null, \
"date_to": "YYYY-MM-DD" or null}.
Give dates only when the question points to a known event or period; keep the range \
tight but wide enough to cover it."""

#: Names in a question that pick a diary, matched as whole words.  Johnson is
#: Boswell's subject, so his name picks the Hebrides journal too.
_DIARIST_NAMES: dict[str, str] = {
    "pepys": "Samuel Pepys",
    "evelyn": "John Evelyn",
    "boswell": "James Boswell",
    "johnson": "James Boswell",
}

_MAX_QUERIES = 3
_MAX_QUERY_CHARS = 200

PICK_SYSTEM = """You choose the diary entries that answer a reader's question. You get \
the question and a JSON list of entries a search found. Each has an id, the date the \
diarist wrote it, the diarist and the start of its text. Judge each entry by what its \
text says, not by the date you expect.
Return JSON only: {"ids": [ids of the entries that answer the question, best first, at \
most 5]}. Return {"ids": []} when none of them does."""

#: Entries shown to the model, and how much of each.  Forty entries of 300
#: characters are about 4,500 tokens, inside the smallest worker model's window.
PICK_CANDIDATES = 40
_PICK_CHARS = 300
_MAX_PICKS = 5
#: Places the picked days may take; the rest stay with the woven list, so a
#: wrong pick cannot empty the results.
PICK_LEAD = 8


@dataclass(frozen=True)
class DiaryPlan:
    """What to search the diaries for, and where.

    :param queries: Extra phrases to search alongside the question.
    :param date_from: First day of the range, inclusive, or ``None``.
    :param date_to: Last day of the range, inclusive, or ``None``.
    :param slugs: Diaries to search; empty means all of them.
    """

    queries: tuple[str, ...] = ()
    date_from: date | None = None
    date_to: date | None = None
    slugs: frozenset[str] = field(default_factory=frozenset)

    @property
    def filtered(self) -> bool:
        """Whether the plan narrows the search by date or diarist."""
        return bool(self.date_from or self.date_to or self.slugs)


def diarist_slugs(question: str) -> frozenset[str]:
    """The diaries whose author the question names.

    :param question: The reader's question.
    :returns: ``DIARY_META`` slugs; empty when the question names no diarist.
    """
    words = set(re.findall(r"[a-z]+", question.lower()))
    authors = {author for name, author in _DIARIST_NAMES.items() if name in words}
    return frozenset(slug for slug, meta in DIARY_META.items() if meta["author"] in authors)


def _parse_date(value: object) -> date | None:
    if not isinstance(value, str):
        return None
    try:
        return date.fromisoformat(value.strip()[:10])
    except ValueError:
        return None


def parse_plan(text: str | None, question: str) -> DiaryPlan:
    """Read the model's JSON reply into a plan, keeping only what validates.

    Anything malformed is dropped rather than trusted: no JSON gives a plan with
    the diarist filter alone, a date that does not parse is ignored, and a range
    that runs backwards is dropped whole.

    :param text: The model's reply, or ``None`` when the call failed.
    :param question: The reader's question, for the diarist filter.
    :returns: The plan.
    """
    slugs = diarist_slugs(question)
    data: object = None
    match = re.search(r"\{.*\}", text or "", re.S)
    if match:
        try:
            data = json.loads(match.group(0))
        except ValueError:
            data = None
    if not isinstance(data, dict):
        return DiaryPlan(slugs=slugs)

    raw = data.get("queries")
    queries = tuple(
        q.strip()[:_MAX_QUERY_CHARS]
        for q in (raw if isinstance(raw, list) else [])
        if isinstance(q, str) and q.strip()
    )[:_MAX_QUERIES]
    date_from, date_to = _parse_date(data.get("date_from")), _parse_date(data.get("date_to"))
    if date_from and date_to and date_from > date_to:
        date_from = date_to = None
    return DiaryPlan(queries=queries, date_from=date_from, date_to=date_to, slugs=slugs)


def plan_diary_query(synth, question: str, model: str | None = None) -> DiaryPlan:
    """Ask the answer model for a plan; never raises.

    :param synth: A kg_utils text synthesizer with ``complete``.
    :param question: The reader's question.
    :param model: The request's model, so no second model loads.
    :returns: The plan; with the diarist filter alone if the model fails.
    """
    messages = [
        {"role": "system", "content": PLAN_SYSTEM},
        {"role": "user", "content": question},
    ]
    try:
        text = synth.complete(messages, model=model, max_tokens=300, temperature=0.0)
    except Exception as exc:  # noqa: BLE001 -- a plan is an aid, never a failure
        print(f"[query] diary plan failed, plain search: {type(exc).__name__}: {exc}")
        text = None
    return parse_plan(text, question)


def weave(plain: list, dated: list, n: int) -> list:
    """Two plain items, then one dated, without repeats.

    :param plain: Items found without a date filter, best first.
    :param dated: Items found inside the guessed dates, best first.
    :param n: Most items to return.
    :returns: The woven list; just ``plain`` when ``dated`` is empty.
    """
    out: list = []
    seen: set = set()
    sources = [iter(plain), iter(plain), iter(dated)]
    while len(out) < n:
        before = len(out)
        for source in sources:
            for item in source:
                if item not in seen:
                    seen.add(item)
                    out.append(item)
                    break
        if len(out) == before:
            break
    return out[:n]


def lead_with(first: list, rest: list, k: int) -> list:
    """Put up to ``PICK_LEAD`` of ``first`` ahead of ``rest``, without repeats.

    :param first: The picked items, best first.
    :param rest: The woven list they were picked from.
    :param k: Most items to return.
    :returns: The final order.
    """
    out: list = []
    for item in [*first[:PICK_LEAD], *rest]:
        if item not in out:
            out.append(item)
    return out[:k]


def parse_pick(text: str | None, count: int) -> list[int]:
    """Read the model's picked ids into positions in the list it was shown.

    :param text: The model's reply, or ``None`` when the call failed.
    :param count: How many entries the model was shown.
    :returns: Zero-based positions, best first, without repeats; empty when
        the reply has no usable ids.
    """
    match = re.search(r"\{.*\}", text or "", re.S)
    try:
        ids = json.loads(match.group(0)).get("ids") if match else None
    except (ValueError, AttributeError):
        ids = None
    out: list[int] = []
    for i in ids if isinstance(ids, list) else []:
        if isinstance(i, int) and not isinstance(i, bool) and 1 <= i <= count and i - 1 not in out:
            out.append(i - 1)
    return out[:_MAX_PICKS]


def pick_diary_entries(synth, question: str, hits: list[dict], model: str | None = None):
    """Ask the answer model which of the found entries answer; never raises.

    :param synth: A kg_utils text synthesizer with ``complete``.
    :param question: The reader's question.
    :param hits: Diary hits with ``kg_name``, ``timestamp`` and ``content``.
    :param model: The request's model, so no second model loads.
    :returns: Positions in ``hits`` of the picked entries, best first; empty
        if the model picks none or fails.
    """
    rows = [
        json.dumps(
            {
                "id": i + 1,
                "date": str(hit.get("timestamp") or "")[:10],
                "diarist": DIARY_META.get(hit.get("kg_name", ""), {}).get("author", ""),
                "text": " ".join((hit.get("content") or "").split())[:_PICK_CHARS],
            }
        )
        for i, hit in enumerate(hits)
    ]
    messages = [
        {"role": "system", "content": PICK_SYSTEM},
        {"role": "user", "content": f"Question: {question}\nEntries:\n" + "\n".join(rows)},
    ]
    try:
        text = synth.complete(messages, model=model, max_tokens=200, temperature=0.0)
    except Exception as exc:  # noqa: BLE001 -- a pick is an aid, never a failure
        print(f"[query] diary pick failed, woven order: {type(exc).__name__}: {exc}")
        text = None
    return parse_pick(text, len(hits))
