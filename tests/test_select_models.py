"""The candidate test script for v2: capped, saved, and honest about failures. No network."""
import importlib.util
import json
import sys
from pathlib import Path

import pytest
from helpers import make_openrouter_body
from test_advocates import VALID, fixture

from tribunal.budget import BudgetGuard

PATH = Path(__file__).resolve().parents[1] / "eval" / "select_models.py"
spec = importlib.util.spec_from_file_location("select_models", PATH)
sm = importlib.util.module_from_spec(spec)
sys.modules["select_models"] = sm
spec.loader.exec_module(sm)

ENTRY = {"pricing": {"prompt": "0.000001", "completion": "0.000004"}}
TWO = {"google/gemini-3.8-flash": ENTRY, "openai/gpt-6.1-terra": ENTRY}


def test_ten_candidates_from_ten_families_with_the_v1_model_among_them():
    assert len(sm.CANDIDATES) == len(set(sm.CANDIDATES.values())) == 10
    assert "google/gemini-3.8-flash" in sm.CANDIDATES


def test_one_call_each_saved_with_its_cost_and_counted_by_the_guard(tmp_path):
    sent = []

    def create(**request):
        sent.append(request)
        bad = request["model"].startswith("openai")
        return make_openrouter_body(fixture("invalid_advocate_2_arguments.json") if bad else VALID, cost=0.01, reasoning_tokens=950)

    folder = sm.run(TWO, tmp_path, BudgetGuard(1, (tmp_path,)), create)
    assert sorted(r["model"] for r in sent) == sorted(TWO)  # one call each: an invalid answer is not asked again
    assert sent[0]["messages"] == sent[1]["messages"] and sent[0]["reasoning"] == {"effort": "medium"}
    assert BudgetGuard(1, (tmp_path,)).spent() == pytest.approx(0.02)
    text = sm.report(folder)
    assert "| google/gemini-3.8-flash | Google | 1.000 | 4.000 | yes |" in text
    assert "| openai/gpt-6.1-terra | OpenAI | 1.000 | 4.000 | NO (invalid) |" in text and "All tests together: $0.0200" in text


def test_nothing_is_sent_if_the_worst_case_is_over_the_limit(tmp_path):
    dear = {"pricing": {"prompt": "0.00001", "completion": "0.0001"}}
    with pytest.raises(SystemExit, match="nothing was sent"):
        sm.run({"openai/gpt-6.1-terra": dear}, tmp_path, create=lambda **k: pytest.fail("sent"))
    assert not list(tmp_path.iterdir())


def test_the_seat_costs_come_from_our_real_token_counts():
    tokens = sm.real_tokens()
    assert tokens["judge"][0] > tokens["advocate"][0] > 1000 and tokens["judge"][1] > tokens["advocate"][1] > 1000
    record = {"output_tokens": 1000, "thinking_tokens": 1000, "outcome": "ok", "latency_s": 1, "cost_usd": 0.1, "host": "h"}
    saved = {"model": "m", "family": "f", "valid_first_try": True, "error": None, "records": [record],
             "settings": {"price_in": 1.0, "price_out": 2.0}}
    r = sm.row(saved, {"advocate": (1000, 4000), "judge": (3000, 8000)})
    assert r["advocate_usd"] == pytest.approx(0.009) and r["judge_usd"] == pytest.approx(0.019)
    assert r["trial_usd"] == pytest.approx(4 * 0.009 + 3 * 0.019)
    assert r["advocate_own_usd"] == pytest.approx(0.005) and r["judge_own_usd"] == pytest.approx(0.011)
    assert json.dumps(r)
