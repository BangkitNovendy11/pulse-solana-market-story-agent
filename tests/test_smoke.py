"""Smoke test: run PULSE end-to-end and check the report.

Requires network (live CoinGecko API + Solana RPC). Run:
    python3 -m pytest tests/test_smoke.py -v
or:
    python3 tests/test_smoke.py
"""
import os
import sys

sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))

from pulse.agent import PulseAgent  # noqa: E402


def test_pulse_report(tmp_path):
    agent = PulseAgent(out_dir=str(tmp_path))
    story, md_path, json_path = agent.run(verbose=False)
    assert os.path.exists(md_path)
    assert os.path.exists(json_path)
    with open(md_path) as f:
        report = f.read()
    assert "Bottom line" in report
    assert "CoinGecko" in report
    assert "Solana" in report
    assert "gainers" in report.lower()
    assert len(story["gainers"]) == 5
    assert len(story["losers"]) == 5
    assert story["breadth"]["n"] >= 10
    assert story["takeaways"], "report must have takeaways"
    assert story["market"]["total_mcap_usd"] is not None
    print(f"OK: pulse report -> {md_path}")
    print(f"  regime={story['market']['regime']} "
          f"breadth={story['breadth']['label']} "
          f"takeaways={len(story['takeaways'])}")


if __name__ == "__main__":
    import tempfile

    with tempfile.TemporaryDirectory() as d:
        test_pulse_report(d)
