# © 2026 Eric G. Suchanek, PhD — Flux-Frontiers · SPDX-License-Identifier: Elastic-2.0
"""The CLI/MCP picture rewrite uses the answer synthesizer and its model."""

from __future__ import annotations

from unittest import mock

import pytest

from gutenberg_kg import image_gen


@pytest.fixture
def synth(monkeypatch: pytest.MonkeyPatch) -> mock.Mock:
    """A stand-in for kg_utils' env synthesizer that records the model it gets."""
    for var in ("SYNTH_MODEL", "VLLM_MODEL"):
        monkeypatch.delenv(var, raising=False)
    fake = mock.Mock()
    fake.rewrite_for_image.return_value = ("a scene", None)
    monkeypatch.setattr("kg_utils.synthesis.text_synthesizer_from_env", lambda: fake)
    return fake


def _model(synth: mock.Mock) -> str:
    return synth.rewrite_for_image.call_args.kwargs["model"]


def test_uses_vllm_model(synth: mock.Mock, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("VLLM_MODEL", "Qwen3.8-27B-4bit")
    assert image_gen.vlm_rewrite("prose") == ("a scene", None)
    assert _model(synth) == "Qwen3.8-27B-4bit"


def test_synth_model_wins_over_vllm_model(
    synth: mock.Mock, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setenv("VLLM_MODEL", "Qwen3-8B-MLX-4bit")
    monkeypatch.setenv("SYNTH_MODEL", "Qwen3.8-27B-4bit")
    image_gen.vlm_rewrite("prose")
    assert _model(synth) == "Qwen3.8-27B-4bit"


def test_repo_default_when_nothing_is_set(synth: mock.Mock) -> None:
    image_gen.vlm_rewrite("prose")
    assert _model(synth) == image_gen._DEFAULT_VLM_MODEL  # pylint: disable=protected-access


def test_explicit_model_wins(synth: mock.Mock, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("VLLM_MODEL", "Qwen3-8B-MLX-4bit")
    image_gen.vlm_rewrite("prose", model="other")
    assert _model(synth) == "other"


def test_failure_returns_the_passage(synth: mock.Mock) -> None:
    synth.rewrite_for_image.side_effect = RuntimeError("401 Invalid API key")
    assert image_gen.vlm_rewrite("prose") == ("prose", "401 Invalid API key")
