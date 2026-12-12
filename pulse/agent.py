"""PULSE agent: plan -> gather -> analyze -> cross-check -> write.

Autonomous loop, no human in the middle:
  1. Plan — the run is fixed-scope (one daily Solana pulse), but the agent
     picks its own spotlight tokens from the live data: the two biggest
     gainers among the top-100 Solana coins.
  2. Gather — live CoinGecko market pulls (global, trending, Solana
     markets, categories), then detail + 7-day chart for each spotlight.
  3. Cross-check — each spotlight's Solana mint address (from CoinGecko
     `platforms`) is read from Solana RPC: mint/freeze authority and
     on-chain supply vs CoinGecko's supply.
  4. Write — a sourced Markdown data story + a JSON summary, stamped
     with the generation time. Anything it could not fetch is marked
     unavailable, never invented.
"""
import json
import os
from datetime import datetime, timezone

from .coingecko import CoinGeckoClient
from .report import build_json, build_report
from .solana import SolanaClient
from .story import analyze


class PulseAgent:
    def __init__(self, out_dir="reports", coingecko=None, solana=None):
        self.out_dir = out_dir
        self.cg = coingecko or CoinGeckoClient()
        self.sol = solana or SolanaClient()

    def _log(self, msg, verbose=True):
        if verbose:
            print(msg, flush=True)

    def run(self, verbose=True):
        now = datetime.now(timezone.utc)
        self._log("[plan] daily Solana pulse: global + trending + markets + categories", verbose)
        self._log("[gather] CoinGecko /global ...", verbose)
        global_data = self.cg.global_data()
        self._log("[gather] CoinGecko /search/trending ...", verbose)
        trending = self.cg.trending()
        self._log("[gather] CoinGecko /coins/markets (solana-ecosystem, 250) ...", verbose)
        markets = self.cg.solana_markets()
        self._log("[gather] CoinGecko /coins/categories ...", verbose)
        categories = self.cg.categories()
        # Analyst lens: Pro-only pulls, each optional. On lower tiers
        # these return None and the report simply omits the section.
        pro = {}
        if self.cg.tier == "pro":
            self._log("[gather] Analyst /coins/top_gainers_losers ...", verbose)
            pro["top_movers"] = self.cg.top_gainers_losers()
            self._log("[gather] Analyst /global/market_cap_chart (7d) ...", verbose)
            pro["mcap_chart"] = self.cg.global_mcap_chart(days=7)
            self._log("[gather] Analyst /derivatives ...", verbose)
            pro["derivatives"] = self.cg.derivatives()
        self._log(f"[analyze] {len(markets)} Solana coins, "
                  f"{len(trending.get('coins', []))} trending", verbose)
        story = analyze(global_data, trending, markets, categories, pro=pro)
        story["data_tier"] = self.cg.tier

        # Spotlight deep-dives: detail + chart + on-chain cross-check.
        by_id = {m["id"]: m for m in markets}
        for coin_id in story["spotlight_ids"]:
            base = dict(by_id.get(coin_id, {}))
            self._log(f"[spotlight] {coin_id}: CoinGecko detail + 7d chart ...", verbose)
            detail = self.cg.coin_by_id(coin_id) or {}
            md = detail.get("market_data", {}) or {}
            base["total_supply"] = md.get("total_supply")
            base["platforms"] = detail.get("platforms", {}) or {}
            # Analyst tier: pull 30 days once, derive the 7-day range
            # from its tail and add where price sits in the 30-day range.
            days = 30 if self.cg.tier == "pro" else 7
            chart = self.cg.market_chart(coin_id, days=days) or {}
            points = [(p[0], p[1]) for p in chart.get("prices", [])
                      if len(p) > 1]
            if points:
                cutoff = points[-1][0] - 7 * 24 * 3600 * 1000
                week = [v for ts, v in points if ts >= cutoff] or \
                    [v for _, v in points]
                base["chart_7d"] = {"low": min(week), "high": max(week)}
                if days == 30:
                    lo = min(v for _, v in points)
                    hi = max(v for _, v in points)
                    cur = base.get("current_price") or points[-1][1]
                    base["chart_30d"] = {
                        "low": lo, "high": hi,
                        "position_pct": (
                            (cur - lo) / (hi - lo) * 100 if hi > lo else None),
                    }
            mint = (detail.get("platforms", {}) or {}).get("solana")
            base["mint"] = mint
            base["onchain"] = None
            if mint:
                self._log(f"[spotlight] {coin_id}: Solana RPC mint {mint[:8]}... ...", verbose)
                try:
                    mint_info = self.sol.mint_info(mint)
                    supply = self.sol.token_supply(mint)
                    base["onchain"] = {
                        "mint_info": mint_info,
                        "supply_onchain": supply,
                    }
                except Exception as exc:  # RPC hiccup: mark unavailable, keep going
                    self._log(f"[warn] Solana RPC failed for {coin_id}: {exc}", verbose)
            story["spotlights"].append(base)

        # Takeaways were built before spotlights; rebuild with full story.
        from .story import build_takeaways
        story["takeaways"] = build_takeaways(story)

        os.makedirs(self.out_dir, exist_ok=True)
        stamp = now.strftime("%Y%m%d-%H%M")
        md_path = os.path.join(self.out_dir, f"pulse-{stamp}.md")
        json_path = os.path.join(self.out_dir, f"pulse-{stamp}.json")
        with open(md_path, "w") as f:
            f.write(build_report(story, generated_at=now))
        with open(json_path, "w") as f:
            json.dump(build_json(story, generated_at=now), f, indent=2)
        self._log(f"[done] report -> {md_path}", verbose)
        self._log(f"[done] summary -> {json_path}", verbose)
        if self.cg.rate_limited:
            self._log("[note] CoinGecko rate-limited us once (HTTP 429) — "
                      "backoff handled it, data is still live.", verbose)
        return story, md_path, json_path
