"""What this worker adds to the shared diary planner.

:mod:`kg_utils.retrieval.diary_plan` turns a reader's question into a search plan
and picks the entries that answer it. The prompts name this worker's diarists, and
the diaries a question picks come from the names in the question itself: asked to
choose one, the model also picked Pepys for questions that named nobody.
"""

from __future__ import annotations

import re

from kg_utils.retrieval import diary_plan
from kg_utils.retrieval.diary_plan import DiaryPlan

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

PICK_SYSTEM = """You choose the diary entries that answer a reader's question. You get \
the question and a JSON list of entries a search found. Each has an id, the date the \
diarist wrote it, the diarist and the start of its text. Judge each entry by what its \
text says, not by the date you expect.
Return JSON only: {"ids": [ids of the entries that answer the question, best first, at \
most 5]}. Return {"ids": []} when none of them does."""


def diarist_slugs(question: str) -> frozenset[str]:
    """The diaries whose author the question names.

    :param question: The reader's question.
    :returns: ``DIARY_META`` slugs; empty when the question names no diarist.
    """
    words = set(re.findall(r"[a-z]+", question.lower()))
    authors = {author for name, author in _DIARIST_NAMES.items() if name in words}
    return frozenset(slug for slug, meta in DIARY_META.items() if meta["author"] in authors)


def plan_diary_query(synth, question: str, model: str | None = None) -> DiaryPlan:
    """Ask the answer model for a plan; never raises.

    :param synth: A kg_utils text synthesizer with ``complete``.
    :param question: The reader's question.
    :param model: The request's model, so no second model loads.
    :returns: The plan; with the diarist filter alone if the model fails.
    """
    return diary_plan.plan_diary_query(
        synth, question, model, system=PLAN_SYSTEM, slugs=diarist_slugs(question)
    )


def pick_diary_entries(
    synth, question: str, hits: list[dict], model: str | None = None
) -> list[int]:
    """Ask the answer model which of the found entries answer; never raises.

    :param synth: A kg_utils text synthesizer with ``complete``.
    :param question: The reader's question.
    :param hits: Diary hits with ``kg_name``, ``timestamp`` and ``content``.
    :param model: The request's model, so no second model loads.
    :returns: Positions in ``hits`` of the picked entries, best first; empty
        if the model picks none or fails.
    """
    diarists = {slug: meta["author"] for slug, meta in DIARY_META.items()}
    return diary_plan.pick_diary_entries(
        synth, question, hits, model, system=PICK_SYSTEM, diarists=diarists
    )
