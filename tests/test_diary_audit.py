"""Diary parse audits against their specs and the committed entry lists.

Runs on the real diary texts (committed under corpus/diaries), so a parser
change that merges, splits or redates any entry fails here. After a deliberate
change, run ``make audit-diaries`` and commit the new entries.audit.tsv files.
"""

from __future__ import annotations

import pytest

from gutenberg_kg.diary.audit import DIARIES, DiarySpec, audit_diary, audit_rows


def _present(spec: DiarySpec) -> bool:
    return spec.directory.is_dir() and any(spec.directory.glob("*.md"))


@pytest.fixture(scope="module", params=DIARIES, ids=lambda s: s.fmt + ":" + s.folder[-12:])
def result(request):
    if not _present(request.param):
        pytest.skip(f"{request.param.folder} not present")
    return audit_diary(request.param)


def test_dates_are_in_range_unique_and_in_order(result):
    assert result.out_of_range == []
    assert result.repeated == []
    assert result.backwards == []


def test_every_gap_and_exception_is_explained(result):
    assert result.unexplained_gaps == []
    assert result.stale_explanations == []


def test_no_day_marker_is_left_inside_another_entry(result):
    assert result.unopened_markers == []


def test_weekdays_match_dates(result):
    assert result.wrong_weekdays == []


def test_parse_matches_committed_entry_list(result):
    committed = result.spec.audit_file.read_text(encoding="utf-8").splitlines()
    assert audit_rows(result.entries) == committed, (
        f"{result.spec.folder} parse changed; if intended, run `make audit-diaries` "
        "and commit entries.audit.tsv"
    )
