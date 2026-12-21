"""Pepys parse audit against the calendar and the committed entry list.

Runs on the real diary text (committed under corpus/diaries), so a parser
change that merges, splits or redates any entry fails here. After a deliberate
change, run ``make audit-diaries`` and commit the new entries.audit.tsv.
"""

from __future__ import annotations

import pytest

from gutenberg_kg.diary.audit import PEPYS_AUDIT, PEPYS_MD, audit_pepys, audit_rows

pytestmark = pytest.mark.skipif(not PEPYS_MD.exists(), reason="Pepys diary text not present")


@pytest.fixture(scope="module")
def result():
    return audit_pepys(PEPYS_MD)


def test_dates_are_in_range_unique_and_in_order(result):
    assert result.out_of_range == []
    assert result.repeated == []
    assert result.backwards == []


def test_every_day_has_an_entry_or_a_reason(result):
    assert result.unexplained_gaps == []
    assert result.stale_explanations == []


def test_no_day_marker_is_left_inside_another_entry(result):
    assert result.unopened_markers == []


def test_parse_matches_committed_entry_list(result):
    committed = PEPYS_AUDIT.read_text(encoding="utf-8").splitlines()
    assert audit_rows(result.entries) == committed, (
        "Pepys parse changed; if intended, run `make audit-diaries` and commit entries.audit.tsv"
    )
