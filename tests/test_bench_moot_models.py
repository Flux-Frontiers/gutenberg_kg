# © 2026 Eric G. Suchanek, PhD — Flux-Frontiers · SPDX-License-Identifier: Elastic-2.0
"""scripts/bench_moot_models.py: how first drafts are scored, and a whole run over HTTP."""

from __future__ import annotations

import json
import sys
import threading
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

import pytest

pytest.importorskip("openai")
sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "scripts"))

import bench_moot_models as bench  # noqa: E402

from gutenberg_kg.serve.entmoot import Passage  # noqa: E402

S1 = "The sea was calm that morning, and the whales lay far off to the north."
S2 = "We dined upon salted beef and spoke at length of the weather."
PASSAGES = [Passage("s1", "chunk:1", "n1", S1), Passage("s2", "chunk:2", "n2", S2)]


def _score(text: str, **turns) -> dict:
    return bench.score_draft(
        text, PASSAGES, PASSAGES, turns.get("others", {}), turns.get("own", {})
    )


class TestScoreDraft:
    def test_exact_quote_under_the_right_tag(self):
        score = _score('I say "the sea was calm that morning" [s1].')
        assert (score["exact"], score["right_tag"], score["passed"]) == (1, 1, True)

    def test_exact_quote_under_the_wrong_tag(self):
        score = _score('I say "the sea was calm that morning" [s2].')
        assert (score["exact"], score["right_tag"]) == (1, 0)

    def test_near_and_invented_quotes(self):
        score = _score(
            '"the sea was calm that mornings" [s1] and "virtue alone will save an empire" [s2].'
        )
        assert (score["exact"], score["near"], score["invented"]) == (0, 1, 1)
        assert not score["passed"]
        assert score["examples"][0]["closest"] == "The sea was calm that morning"

    def test_a_quote_of_an_earlier_turn_is_counted_apart(self):
        score = _score(
            'You said "power needs no excuse" [o1]; "we dined upon salted beef" [s2].',
            others={1: "Power needs no excuse."},
        )
        assert (score["turn_quotes"], score["turn_quotes_exact"], score["exact"]) == (1, 1, 1)

    def test_an_untagged_quote_of_an_earlier_turn_is_not_called_invented(self):
        score = _score(
            '"power needs no excuse at all" [s1].', others={1: "Power needs no excuse at all."}
        )
        assert (score["unmarked"], score["invented"]) == (1, 0)

    def test_short_quotes_do_not_shift_the_tags(self):
        score = _score('"The sea" [s2] was "calm that morning, and the whales" [s1].')
        assert (score["exact"], score["right_tag"]) == (1, 1)


def test_wilson_stays_inside_zero_and_one():
    low, high = bench.wilson(10, 10)
    assert 0.7 < low < 0.75 and high == pytest.approx(1.0)


class _Server(BaseHTTPRequestHandler):
    """The worker and oMLX in one: ``liar`` misquotes its first draft, ``huge`` will not load."""

    log: list[str] = []

    def _send(self, body: dict, status: int = 200) -> None:
        data = json.dumps(body).encode()
        self.send_response(status)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(data)))
        self.end_headers()
        self.wfile.write(data)

    def log_message(self, *_args) -> None:
        pass

    def do_GET(self) -> None:
        ids = [{"id": m, "actual_size": 5_000_000_000} for m in ("honest", "liar", "huge")]
        self._send({"data": ids, "models": ids})

    def do_POST(self) -> None:
        body = json.loads(self.rfile.read(int(self.headers["Content-Length"])) or b"{}")
        if self.path == "/runsync":
            query = body["input"]
            hit = {"node_id": f"{query['corpus']}#1", "name": "chunk:1", "content": S1}
            self._send({"output": {"hits": [{**hit, "title": query["corpus"].split("/")[1]}]}})
        elif self.path.endswith("load"):
            self.log.append(self.path)
            if self.path == "/v1/models/huge/load":
                self._send({"detail": "huge needs 90 GB"}, 507)
            elif self.path.endswith("/unload"):
                self._send({"detail": "Model not loaded"}, 400)
            else:
                self._send({"status": "ok"})
        else:
            retry = "did not hold to your passages" in body["messages"][-1]["content"]
            lie = body["model"] == "liar" and not retry
            quote = "virtue alone will save an empire" if lie else "the sea was calm that morning"
            self._send(
                {
                    "id": "x",
                    "object": "chat.completion",
                    "created": 0,
                    "model": body["model"],
                    "choices": [
                        {
                            "index": 0,
                            "finish_reason": "stop",
                            "message": {"role": "assistant", "content": f'"{quote}" [s1].'},
                        }
                    ],
                    "usage": {
                        "prompt_tokens": 9,
                        "completion_tokens": 9,
                        "total_tokens": 18,
                        "generation_tokens_per_second": 42.0,
                    },
                }
            )


@pytest.fixture
def server(tmp_path, monkeypatch):
    httpd = ThreadingHTTPServer(("127.0.0.1", 0), _Server)
    threading.Thread(target=httpd.serve_forever, daemon=True).start()
    settings = tmp_path / "settings.json"
    settings.write_text(json.dumps({"server": {"port": httpd.server_port}}))
    monkeypatch.setattr(bench.setup_models, "OMLX_SETTINGS", settings)
    monkeypatch.setattr(bench.setup_models, "ENV_FILE", tmp_path / "no.env")
    _Server.log = []
    yield f"http://127.0.0.1:{httpd.server_port}"
    httpd.shutdown()
    httpd.server_close()


def test_a_run_scores_first_drafts_and_resumes(server, tmp_path, capsys):
    out = tmp_path / "out"
    args = ["--out", str(out), "--worker", server, "--turns", "6", "--moots", "1"]
    models = ["--model", "honest", "--model", "liar"]
    assert bench.main([*args, *models]) == 0

    honest = json.loads((out / "honest" / "moot-1.json").read_text())
    liar = json.loads((out / "liar" / "moot-1.json").read_text())
    assert [t["exact"] for t in honest["bench"]] == [1] * 6
    # The retry fixed every quote, so only the first drafts show the lie, also
    # on turn 5, where a summary call comes before them.
    assert [t["invented"] for t in liar["bench"]] == [1] * 6
    assert liar["stats"]["quote_found_rate"] == 1.0
    report = (out / "report.md").read_text()
    assert "6/6 (100%" in report and "42" in report and "5.0 GB" in report

    _Server.log = []
    assert bench.main([*args, *models]) == 0
    assert _Server.log == []  # everything was saved, so nothing was loaded again
    assert (out / "report.md").read_text() == report

    assert bench.main([*args[:4], "--turns", "4", "--model", "honest"]) == 1
    assert "other settings" in capsys.readouterr().err


def test_a_model_that_does_not_fit_is_reported_and_the_rest_still_run(server, tmp_path):
    out = tmp_path / "out"
    args = ["--out", str(out), "--worker", server, "--turns", "2", "--moots", "1"]
    assert bench.main([*args, "--model", "huge", "--model", "honest"]) == 1
    report = (out / "report.md").read_text()
    assert "`huge` stopped:** huge needs 90 GB" in report
    assert "| `honest` | 1 |" in report
