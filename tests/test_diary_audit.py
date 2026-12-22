"""Diary parse audits against their specs and the committed entry lists.

Runs on the real diary texts (committed under corpus/diaries), so a parser
change that merges, splits or redates any entry fails here. After a deliberate
change, run ``make audit-diaries`` and commit the new entries.audit.tsv files.
"""

from __future__ import annotations

from datetime import date, datetime
from pathlib import Path

import pytest

from gutenberg_kg.diary.audit import DIARIES, DiarySpec, audit_diary, audit_rows, chunk_coverage
from gutenberg_kg.diary.parser import ParsedEntry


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


def test_chunks_keep_every_entry_text(result):
    """Each entry's chunks, in order, give back its text (only when chunked)."""
    if not result.spec.chunks_dir.is_dir():
        pytest.skip(f"{result.spec.folder} not chunked")
    assert chunk_coverage(result.entries, result.spec.chunks_dir) == []


# -- chunk_coverage on small made-up diaries ----------------------------------

FIRST = "Up early and to the office. Dined at home. Then by water to White Hall."
SECOND = "To bed."
THIRD = "A long day at the office, and home late by coach in the dark."


def _entries(*texts: str) -> list[ParsedEntry]:
    return [ParsedEntry(datetime(1660, 1, n + 1), t, n + 1) for n, t in enumerate(texts)]


def _write(tmp_path: Path, chunks: dict[int, list[str]]) -> Path:
    for entry, texts in chunks.items():
        for n, text in enumerate(texts):
            front = f"---\nentry_index: {entry}\nchunk_index: {n}\n---\n\n[Topics: work]\n\n"
            (tmp_path / f"entry_{entry:04d}_chunk_{n}.md").write_text(front + text + "\n")
    return tmp_path


def test_coverage_passes_when_chunks_give_back_the_text(tmp_path):
    chunks = {0: ["Up early and to the office. Dined at home.", "Then by water to White Hall."]}
    assert chunk_coverage(_entries(FIRST), _write(tmp_path, chunks)) == []


def test_coverage_allows_a_dropped_fragment_and_a_tiny_entry_without_chunks(tmp_path):
    entries = _entries(FIRST + " So home.", SECOND, THIRD)
    chunks = {0: [FIRST], 1: [THIRD]}
    assert chunk_coverage(entries, _write(tmp_path, chunks)) == []


def test_coverage_fails_when_a_chunk_is_dropped(tmp_path):
    """Regression: a cap of 0 dropped the shortest chunk after the first."""
    chunks = {0: ["Up early and to the office. Dined at home."]}
    problems = chunk_coverage(_entries(FIRST), _write(tmp_path, chunks))
    assert problems == [(date(1660, 1, 1), "23 of 57 characters missing")]


def test_coverage_fails_when_chunks_are_out_of_order(tmp_path):
    """Regression: a capped entry's chunks came out longest first."""
    chunks = {
        0: ["Then by water to White Hall.", "Up early and to the office. Dined at home."],
        1: [THIRD],
    }
    problems = chunk_coverage(_entries(FIRST, THIRD), _write(tmp_path, chunks))
    assert problems == [(date(1660, 1, 1), "chunks out of text order")]


def test_coverage_fails_when_an_entry_has_no_chunks(tmp_path):
    problems = chunk_coverage(_entries(FIRST, THIRD), _write(tmp_path, {0: [FIRST]}))
    assert problems == [(date(1660, 1, 2), "no chunks")]
