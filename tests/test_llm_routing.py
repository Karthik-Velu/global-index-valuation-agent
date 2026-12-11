"""Model routing failure labels and the Model-Upgrade agent's JSON (2026-12-11).

Every AI call failed from 9 Nov to 11 Dec 2026 unnoticed: Ollama Cloud answered 402
(credits), Groq 404 (model shut down) and Ollama 410 (model retired), and all three were
logged as error_kind "other". The Model-Upgrade agent, which should have flagged it,
crashed on Decimal stats. No network, no Postgres. Run: python tests/test_llm_routing.py
"""
from __future__ import annotations

import json
import os
import sys
from decimal import Decimal
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
os.environ["DATABASE_URL"] = ""
for k in ("OLLAMA_API_KEY", "GROQ_API_KEY", "OPENROUTER_API_KEY", "ANTHROPIC_API_KEY"):
    os.environ.pop(k, None)

from engine import config, llm, modelupgrade, modelrouting  # noqa: E402


class _Resp:
    def __init__(self, status):
        self.status_code = status


class APIStatusError(Exception):
    """Shape of the openai SDK error: status on .status_code and on .response."""

    def __init__(self, status):
        super().__init__(f"Error code: {status}")
        self.status_code = status
        self.response = _Resp(status)


class NotFoundError(Exception):
    pass


def test_classify_labels_what_a_human_must_fix():
    assert llm._classify(APIStatusError(402)) == "billing"
    assert llm._classify(APIStatusError(404)) == "model_gone"
    assert llm._classify(APIStatusError(410)) == "model_gone"
    assert llm._classify(NotFoundError("gone")) == "model_gone"


def test_classify_keeps_the_old_labels():
    assert llm._classify(APIStatusError(429)) == "rate_limit"
    assert llm._classify(APIStatusError(401)) == "auth"
    assert llm._classify(APIStatusError(503)) == "server"
    assert llm._classify(TimeoutError()) == "timeout"
    assert llm._classify(APIStatusError(400)) == "other"
    assert llm._classify(RuntimeError("empty completion")) == "other"


def test_long_cooldowns_for_billing_and_retired_models():
    assert llm._COOLDOWN_SECS["billing"] >= 3600
    assert llm._COOLDOWN_SECS["model_gone"] >= 3600


def test_chains_drop_the_retired_models():
    retired = {"groq:llama-3.3-70b-versatile", "ollamacloud:deepseek-v3.2"}
    for chain in (config.MODEL_AGENT_CHAIN, config.MODEL_CHEAP_CHAIN, config.MODEL_SMART_CHAIN):
        assert not retired & set(chain), chain
    assert config.MODEL_AGENT_CHAIN[0] == "groq:openai/gpt-oss-120b"
    assert modelrouting._family("groq:openai/gpt-oss-120b") == "gpt-oss"


def test_nothing_tried_says_why_instead_of_none():
    saved = llm.available
    llm.available = lambda m=None: False
    try:
        llm.call_with_model("agent", "s", "u")
    except RuntimeError as e:
        assert "no tier available" in str(e) and ": None" not in str(e), e
    else:
        raise AssertionError("expected RuntimeError")
    finally:
        llm.available = saved


def test_model_upgrade_stats_are_json_safe():
    rows = [{"role": "analyst", "model_id": config.MODEL_AGENT_CHAIN[0], "n": 40,
             "success_rate": Decimal("0.000"), "rate_limit_hits": Decimal("0"),
             "p50_latency_ms": Decimal("312.5")},
            {"role": "analyst", "model_id": "groq:some-new-model", "n": Decimal("25"),
             "success_rate": Decimal("1.000"), "rate_limit_hits": 0, "p50_latency_ms": None}]
    saved = modelrouting.scorecard
    modelrouting.scorecard = lambda role=None: rows
    try:
        props = modelupgrade.compute_proposals()
    finally:
        modelrouting.scorecard = saved
    assert [p["kind"] for p in props] == ["demote", "promote"], props
    out = json.loads(json.dumps(props))  # the 2026-12-07 crash: Decimal not serializable
    assert out[0]["stats"] == {"n": 40, "success_rate": 0, "rate_limit_hits": 0,
                               "p50_latency_ms": 312.5}
    assert out[1]["stats"]["n"] == 25 and out[1]["stats"]["p50_latency_ms"] is None


if __name__ == "__main__":
    for name, fn in list(globals().items()):
        if name.startswith("test_") and callable(fn):
            fn()
            print(f"ok  {name}")
    print("llm routing tests passed")
