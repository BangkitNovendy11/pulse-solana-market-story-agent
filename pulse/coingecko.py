"""CoinGecko API client for PULSE (public, Demo and Analyst/Pro tiers).

Works without a key (public tier); an optional key via env raises limits
and unlocks the Analyst lens. Every number PULSE reports from CoinGecko
comes through this module, so each figure in a report is traceable to a
live API response.

Tier routing matters: a Pro/Analyst key (``CG-...``) is REJECTED by the
public host (HTTP 400, error_code 10010 -- "change your root URL ... to
pro-api.coingecko.com"), so the base URL is chosen from the key type:
  * no key / Demo key -> https://api.coingecko.com/api/v3
  * Pro/Analyst key   -> https://pro-api.coingecko.com/api/v3

Endpoints used on every tier (verified live 11 Dec 2026):
  /ping, /global, /search/trending, /coins/markets, /coins/categories,
  /coins/{id}, /coins/{id}/market_chart

Analyst/Pro-only endpoints (verified live 12 Dec 2026 with the hackathon
Analyst key; each degrades to None on lower tiers, never a crash):
  /coins/top_gainers_losers  whole-market movers -- PULSE still computes
                             Solana gainers/losers itself from the snapshot,
                             then benchmarks them against the whole market
  /global/market_cap_chart   7-day total-market-cap trend behind today's move
  /derivatives               SOL perpetual funding + open interest (leverage
                             sentiment the spot price alone cannot show)
"""
import os
import time

import requests

PUBLIC_BASE_URL = "https://api.coingecko.com/api/v3"
PRO_BASE_URL = "https://pro-api.coingecko.com/api/v3"
BASE_URL = PUBLIC_BASE_URL  # kept for backwards compatibility
USER_AGENT = "PULSE-Solana-Market-Data-Story-Agent/1.0 (+https://github.com/BangkitNovendy11)"


class CoinGeckoError(Exception):
    pass


def tier_for_key(api_key):
    """'pro' for CG- keys, 'demo' for other keys, 'public' for no key."""
    if not api_key:
        return "public"
    return "pro" if api_key.startswith("CG-") else "demo"


class CoinGeckoClient:
    def __init__(self, api_key=None, min_interval=None, timeout=25):
        self.api_key = api_key or os.environ.get("COINGECKO_API_KEY", "")
        self.tier = tier_for_key(self.api_key)
        self.base_url = PRO_BASE_URL if self.tier == "pro" else PUBLIC_BASE_URL
        # Analyst allows ~500 calls/min; the public tier needs real spacing.
        if min_interval is None:
            min_interval = 0.25 if self.tier == "pro" else 2.0
        self.min_interval = min_interval
        self.timeout = timeout
        self.rate_limited = False  # set True if any call hits HTTP 429
        self.session = requests.Session()
        self.session.headers.update(
            {"User-Agent": USER_AGENT, "Accept": "application/json"}
        )
        if self.api_key:
            header = (
                "x-cg-pro-api-key"
                if self.tier == "pro"
                else "x-cg-demo-api-key"
            )
            self.session.headers.update({header: self.api_key})
        self._last_call = 0.0

    def _get(self, path, params=None, retries=3):
        """GET with politeness delay + exponential backoff on 429/5xx."""
        for attempt in range(retries):
            wait = self.min_interval - (time.time() - self._last_call)
            if wait > 0:
                time.sleep(wait)
            try:
                resp = self.session.get(
                    self.base_url + path, params=params or {}, timeout=self.timeout
                )
            except requests.RequestException as exc:
                if attempt == retries - 1:
                    raise CoinGeckoError(f"network error on {path}: {exc}")
                time.sleep(2 ** attempt)
                continue
            self._last_call = time.time()
            if resp.status_code == 200:
                return resp.json()
            if resp.status_code == 429:
                self.rate_limited = True
            if resp.status_code in (429, 500, 502, 503) and attempt < retries - 1:
                # 429 windows are per-minute: wait it out instead of hammering.
                time.sleep(15 * (attempt + 1))
                continue
            if resp.status_code == 404:
                return None
            raise CoinGeckoError(f"{path} -> HTTP {resp.status_code}: {resp.text[:200]}")
        raise CoinGeckoError(f"{path} failed after {retries} retries")

    def ping(self):
        return self._get("/ping")

    def global_data(self):
        """Whole-market context: total market cap, 24h change, BTC dominance."""
        return self._get("/global")

    def trending(self):
        """What the market is searching for right now (coins + categories)."""
        return self._get("/search/trending") or {}

    def solana_markets(self, per_page=250):
        """Solana-ecosystem snapshot, market-cap order, with 24h/7d changes.

        PULSE sorts this client-side to find gainers/losers and breadth —
        /coins/top_gainers_losers is a PRO-only endpoint, so the public tier
        cannot ask for the ranking directly.
        """
        return self._get(
            "/coins/markets",
            {
                "vs_currency": "usd",
                "category": "solana-ecosystem",
                "order": "market_cap_desc",
                "per_page": per_page,
                "page": 1,
                "sparkline": "false",
                "price_change_percentage": "24h,7d",
            },
        ) or []

    def categories(self):
        """Category market caps (+24h change), market-cap order."""
        return self._get(
            "/coins/categories", {"order": "market_cap_desc"}
        ) or []

    def coin_by_id(self, coin_id):
        return self._get(
            f"/coins/{coin_id}",
            {
                "localization": "false",
                "tickers": "false",
                "market_data": "true",
                "community_data": "false",
                "developer_data": "false",
                "sparkline": "false",
            },
        )

    def market_chart(self, coin_id, days=7):
        return self._get(
            f"/coins/{coin_id}/market_chart",
            {"vs_currency": "usd", "days": days},
        )

    # ---- Analyst/Pro-only (degrade to None on lower tiers) ----------

    def _get_pro(self, path, params=None):
        """Pro-only GET: None instead of raising when the tier lacks it."""
        if self.tier != "pro":
            return None
        try:
            return self._get(path, params)
        except CoinGeckoError:
            return None

    def top_gainers_losers(self, duration="24h", top_coins=1000):
        """Whole-market top gainers/losers (PRO-only).

        PULSE benchmarks its own Solana movers against these: is Solana
        leading the market's extremes today, or is the action elsewhere?
        """
        return self._get_pro(
            "/coins/top_gainers_losers",
            {"vs_currency": "usd", "duration": duration,
             "top_coins": top_coins},
        )

    def global_mcap_chart(self, days=7):
        """Total-market-cap history (PRO-only): the trend behind today."""
        data = self._get_pro("/global/market_cap_chart", {"days": days})
        return (data or {}).get("market_cap_chart")

    def derivatives(self):
        """Derivatives tickers (PRO-only): funding + open interest."""
        return self._get_pro("/derivatives")
