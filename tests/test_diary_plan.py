"""The answer model's plan for a diary search: parsed strictly, never trusted."""

from __future__ import annotations

from datetime import date

from gutenberg_kg.serve.diary_plan import (
    PICK_LEAD,
    DiaryPlan,
    diarist_slugs,
    lead_with,
    parse_pick,
    parse_plan,
    pick_diary_entries,
    plan_diary_query,
    weave,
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
    plan = parse_plan(GOOD, FIRE)
    assert plan.queries == ("the burning of London", "the fire in the city")
    assert (plan.date_from, plan.date_to) == (date(1666, 9, 2), date(1666, 9, 6))
    assert plan.slugs == {"pepys-complete"}
    assert plan.filtered


def test_reply_wrapped_in_prose_and_think_tags_still_parses():
    plan = parse_plan(f"<think>hmm</think>Here you go:\n{GOOD}\nDone.", FIRE)
    assert plan.date_from == date(1666, 9, 2)


def test_garbage_or_none_keeps_only_the_diarist():
    for reply in (None, "", "no json here", "{not json}", "[1, 2]"):
        assert parse_plan(reply, FIRE) == DiaryPlan(slugs=frozenset({"pepys-complete"}))


def test_bad_dates_are_dropped():
    plan = parse_plan('{"queries": [], "date_from": "September 1666", "date_to": null}', FIRE)
    assert plan.date_from is None and plan.date_to is None


def test_backwards_range_is_dropped_whole():
    plan = parse_plan('{"date_from": "1667-01-01", "date_to": "1666-01-01"}', "the plague")
    assert not plan.filtered


def test_queries_are_capped_and_cleaned():
    plan = parse_plan('{"queries": ["a", " ", 3, "b", "c", "d"]}', "x")
    assert plan.queries == ("a", "b", "c")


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
    _, kwargs = synth.calls[0]
    assert kwargs["model"] == "Qwen3-8B-MLX-4bit"
    assert kwargs["temperature"] == 0.0


def test_a_failing_model_never_raises():
    plan = plan_diary_query(_Synth(exc=RuntimeError("down")), FIRE)
    assert plan == DiaryPlan(slugs=frozenset({"pepys-complete"}))


def test_weave_takes_two_plain_then_one_dated_without_repeats():
    assert weave(["a", "b", "c", "d"], ["x", "b", "y"], 6) == ["a", "b", "x", "c", "d", "y"]
    assert weave(["a", "b"], [], 5) == ["a", "b"]
    assert weave(["a", "b", "c"], ["x"], 2) == ["a", "b"]


def test_lead_with_caps_the_picked_and_keeps_the_rest_in_order():
    first = [f"p{i}" for i in range(PICK_LEAD + 3)]
    out = lead_with(first, ["w0", "p1", "w1"], PICK_LEAD + 2)
    assert out == [*first[:PICK_LEAD], "w0", "w1"]


def test_parse_pick_keeps_only_ids_that_were_shown():
    assert parse_pick('<think>x</think>{"ids": [2, 9, 2, "3", 0, true, 1]}', 3) == [1, 0]
    for reply in (None, "", "none of them", '{"ids": "2"}', "{bad"):
        assert parse_pick(reply, 3) == []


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
    assert '"date": "1660-10-13"' in messages[1]["content"]
    assert '"diarist": "Samuel Pepys"' in messages[1]["content"]
    assert "I went out to Charing Cross" in messages[1]["content"]
    assert kwargs["model"] == "Qwen3-8B-MLX-4bit"
    assert kwargs["temperature"] == 0.0


def test_a_failing_pick_never_raises():
    assert pick_diary_entries(_Synth(exc=RuntimeError("down")), "x", HITS) == []
