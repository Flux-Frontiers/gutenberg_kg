# © 2026 Eric G. Suchanek, PhD — Flux-Frontiers · SPDX-License-Identifier: Elastic-2.0
"""The synthesis prompt contract, in one place, for every Python caller.

Three things answer questions over this corpus: the worker
(:mod:`gutenberg_kg.serve.handler`) and the Swift app's two Foundation Models
backends. They must be held to the
same rule -- answer only from the passages -- or the same question gives
answers of different trustworthiness depending on which one happened to run.

Keeping that true needs a single definition per prompt and a test that fails
when a copy drifts. Before this module existed there were three copies and one
had already drifted: ``runpod/handler.py`` (since removed) carried an inlined paraphrase that
had lost both "Do NOT use any prior knowledge" and "Never contradict or
override what the passages say", which are the two sentences that make an
answer citable rather than merely plausible.

:data:`RAG_SYSTEM` is re-exported from ``kg_utils`` rather than restated, so
there is exactly one definition of it in the fleet. :data:`GUIDE_SYSTEM` is
this repo's own, and is mirrored in Swift as
``SynthesisPrompt.guideInstructions``; ``tests/test_synthesis_parity.py``
compares the two texts and fails on any drift.
"""

from __future__ import annotations

import re

from kg_utils.synthesis._text import _IMAGE_REWRITE_SYSTEM, _RAG_SYSTEM

#: The original contract, written for the worker's server-class model.
#: Mirrored verbatim in Swift as ``SynthesisPrompt.ragInstructions``.
RAG_SYSTEM: str = _RAG_SYSTEM

#: No picture of Muhammad (EGS, 2026-12-31). Dozens of books mention him, and the
#: shared text asks for every figure, the narrator among them, described by
#: appearance, so an unnamed figure must be ruled out as well as a named one.
_NO_PICTURE_OF_MUHAMMAD = (
    "ONE RULE OVERRIDES ALL THE OTHERS: never depict Muhammad, the Prophet of Islam. "
    "Older books spell him Mahomet, Mohammed or Mahound. If the passage names him, speaks "
    "of the Prophet, or has him speaking or suffering, as in Dante's Hell, leave that "
    "figure out entirely: do not describe a man in his place, not unnamed, distant, "
    "veiled, hidden or seen from behind, and do not mention that anyone is missing. "
    "Describe only the place, the buildings, the landscape and the objects, with nobody "
    "in the scene."
)

#: Prose to image prompt: ``kg_utils``' text and this library's own rule.
#: Mirrored as ``SynthesisPrompt.imageRewriteInstructions``.
IMAGE_REWRITE_SYSTEM: str = f"{_IMAGE_REWRITE_SYSTEM} {_NO_PICTURE_OF_MUHAMMAD}"

#: His name as these books spell it, but not "Mohammedan". It also matches other
#: men of that name, whose pictures then show an empty scene.
_NAMES_MUHAMMAD = re.compile(r"\b(?:Mahound|M[aou]h[ao]mm?[aeu][dt])(?![a-z])", re.IGNORECASE)

_EMPTY_SCENE_NOTE = (
    "\n\n[Note for the art director: this passage names Muhammad, the Prophet of Islam. "
    "Leave him, and everyone else in the passage, out of the picture. Describe an empty "
    "scene: only the place, the light, the buildings or landscape and the objects, with no "
    "person, body or wound.]"
)


def image_rewrite_input(text: str) -> str:
    """Return the passage to rewrite, asking for an empty scene if it names Muhammad.

    The system prompt's rule alone is not enough: with Dante's Inferno 28 the
    model described him in every trial until the note stood beside the passage.

    :param text: The passage a picture was asked for.
    :returns: *text*, with the note added when it names him.
    """
    return text + _EMPTY_SCENE_NOTE if _NAMES_MUHAMMAD.search(text) else text


#: Written for Apple's on-device and Private Cloud Compute models, which are
#: far smaller than the worker's and answer :data:`RAG_SYSTEM` with one
#: clipped sentence -- measured 2026-09-14: given two verbatim Genesis 19
#: chunks for "pillar of salt", 101 characters.
#:
#: Follows Apple's guidance for the Foundation Models framework: a role in the
#: first sentence, the task stated once, uppercase on the rules that matter,
#: and an explicit shape for the output. The small models obey "two or three
#: short paragraphs" where "Be concise" collapses them to a single line.
#:
#: Deliberately does NOT ask the model to ignore off-topic passages. Tried;
#: a 3B model cannot judge relevance and summarised every passage it was told
#: to skip. Relevance belongs to retrieval and packing.
#:
#: Mirrored in Swift as ``SynthesisPrompt.guideInstructions``.
GUIDE_SYSTEM: str = (
    "You are a literary guide to a library of classic books. A reader has searched "
    "the library and is shown the passages that matched. Your job is to answer the "
    "reader from those passages.\n"
    "\n"
    "RULES:\n"
    "- Use ONLY the source passages. Do NOT add anything from your own knowledge. "
    "If the passages do not answer the reader, say which part is missing rather "
    "than filling it in.\n"
    "- BEGIN with one or two sentences that answer the reader directly. If the "
    "reader gave a topic rather than a question, begin with what the passages as a "
    "whole say about it, and name who wrote them.\n"
    "- Then give the details that support that answer, gathered by subject. Do NOT "
    "go through the passages one at a time.\n"
    "- The line in square brackets above each passage is a label for you. NEVER "
    "copy a label into your answer. Name each author once, in your own words, such "
    'as "Pepys" or "Dante".\n'
    "- When the reader asks when something happened, give that date, taken from "
    "the label of the passage that tells it. Otherwise leave dates out: write what "
    "happened, not the day it happened. Do NOT begin a sentence with a date.\n"
    "- Answer in plain prose, two or three short paragraphs. No bullet points, no "
    "headings. Quote at most one sentence at a time.\n"
    "- Be concrete: who, what, where, and what happened, as the passages tell it."
)

#: Selectable prompts, by the name the ``SYNTH_PROMPT`` environment variable
#: and Swift's ``SynthesisTuning.Instructions`` both use.
PROMPTS: dict[str, str] = {"guide": GUIDE_SYSTEM, "worker": RAG_SYSTEM}

#: What the workers use when ``SYNTH_PROMPT`` is unset.
DEFAULT_PROMPT = "guide"


def system_prompt(name: str | None = None) -> str:
    """Resolve a prompt by name.

    :param name: ``"guide"`` or ``"worker"``; ``None`` selects
        :data:`DEFAULT_PROMPT`. An unknown name falls back to the default
        rather than raising -- a typo in an environment variable should not
        take the worker down mid-query.
    :returns: The system prompt text.
    """
    return PROMPTS.get((name or DEFAULT_PROMPT).strip().lower(), PROMPTS[DEFAULT_PROMPT])


#: Separator between the genre, author and title of a passage header, as the
#: worker and the Swift budgeter write it. ``runpod/handler.py`` used " | "
#: until 2026-09-15, so a RunPod answer saw a different prompt shape from
#: every other engine.
HEADER_SEPARATOR = " · "
