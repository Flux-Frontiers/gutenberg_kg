"""The answer model's plan for a diary search: parsed strictly, never trusted."""

from __future__ import annotations

from datetime import date

from gutenberg_kg.serve.diary_plan import DiaryPlan, diarist_slugs, parse_plan, plan_diary_query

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
