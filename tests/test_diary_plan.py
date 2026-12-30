"""This worker's side of the diary planner; kg_utils tests the parsing."""

from __future__ import annotations

from datetime import date

from kg_utils.retrieval.diary_plan import DiaryPlan

from gutenberg_kg.serve.diary_plan import (
    PICK_SYSTEM,
    PLAN_SYSTEM,
    diarist_slugs,
    pick_diary_entries,
    plan_diary_query,
)

FIRE = "what did Pepys see and do during the Great Fire of London?"
GOOD = (
    '{"queries": ["the burning of London", "the fire in the city"], '
    '"date_from": "1666-09-02", "date_to": "1666-09-06"}'
)


class _Synth:
    def __init__(self, reply=None, exc=None):
        self.reply, self.exc, self.calls = reply, exc, []

    def complete(self, messages, **kwargs):
        self.calls.append((messages, kwargs))
        if self.exc:
            raise self.exc
        return self.reply


def test_good_reply_gives_phrases_dates_and_diarist():
    plan = plan_diary_query(_Synth(GOOD), FIRE)
    assert plan.queries == ("the burning of London", "the fire in the city")
    assert (plan.date_from, plan.date_to) == (date(1666, 9, 2), date(1666, 9, 6))
    assert plan.slugs == {"pepys-complete"}
    assert plan.filtered


def test_garbage_or_none_keeps_only_the_diarist():
    for reply in (None, "", "no json here", "{not json}", "[1, 2]"):
        assert plan_diary_query(_Synth(reply), FIRE) == DiaryPlan(
            slugs=frozenset({"pepys-complete"})
        )


def test_diarist_from_names_in_the_question():
    assert diarist_slugs("how did Evelyn describe the fire?") == {
        "evelyn-volume-1",
        "evelyn-volume-2",
    }
    assert diarist_slugs("Boswell and Johnson on Skye") == {"johnson"}
    assert diarist_slugs("the plague in London in 1665") == frozenset()
    assert diarist_slugs("Pepys's wife") == {"pepys-complete"}


def test_plan_uses_the_request_model_at_temperature_zero():
    synth = _Synth(GOOD)
    plan_diary_query(synth, FIRE, "Qwen3-8B-MLX-4bit")
    messages, kwargs = synth.calls[0]
    assert messages[0]["content"] == PLAN_SYSTEM
    assert kwargs["model"] == "Qwen3-8B-MLX-4bit"
    assert kwargs["temperature"] == 0.0


def test_a_failing_model_never_raises():
    plan = plan_diary_query(_Synth(exc=RuntimeError("down")), FIRE)
    assert plan == DiaryPlan(slugs=frozenset({"pepys-complete"}))


HITS = [
    {
        "kg_name": "pepys-complete",
        "timestamp": "1660-10-13T00:00:00",
        "content": "I went  out\nto Charing Cross",
    },
    {"kg_name": "evelyn-volume-1", "timestamp": None, "content": ""},
]


def test_pick_shows_each_entry_with_its_date_and_diarist():
    synth = _Synth('{"ids": [1]}')
    assert pick_diary_entries(synth, "Harrison?", HITS, "Qwen3-8B-MLX-4bit") == [0]
    messages, kwargs = synth.calls[0]
    assert messages[0]["content"] == PICK_SYSTEM
    assert '"date": "1660-10-13"' in messages[1]["content"]
    assert '"diarist": "Samuel Pepys"' in messages[1]["content"]
    assert "I went out to Charing Cross" in messages[1]["content"]
    assert kwargs["model"] == "Qwen3-8B-MLX-4bit"
    assert kwargs["temperature"] == 0.0


def test_a_failing_pick_never_raises():
    assert pick_diary_entries(_Synth(exc=RuntimeError("down")), "x", HITS) == []
