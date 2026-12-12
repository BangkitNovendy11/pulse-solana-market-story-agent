#!/usr/bin/env python3
"""PULSE — Solana Market Data-Story Agent (CLI entry point).

Usage:
    python3 agent.py              # generate today's Solana pulse report
    python3 agent.py --out dir    # write reports to another directory

No API key required (CoinGecko public tier); set COINGECKO_API_KEY to a
Pro/Analyst key (CG-...) to unlock the Analyst lens (whole-market movers,
7-day regime trend, SOL derivatives). Read-only: no wallet, no
transactions. Reports land in reports/ as Markdown + JSON.
"""
import argparse
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

from pulse.agent import PulseAgent  # noqa: E402


def main():
    parser = argparse.ArgumentParser(description="PULSE — Solana market data-story agent")
    parser.add_argument("--out", default="reports", help="output directory (default: reports)")
    args = parser.parse_args()
    agent = PulseAgent(out_dir=args.out)
    story, md_path, _ = agent.run()
    print()
    print("PULSE — today's bottom line:")
    for t in story["takeaways"]:
        print(f"  - {t}")
    print(f"\nReport: {md_path}")


if __name__ == "__main__":
    main()
