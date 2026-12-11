"""CoinGecko public API client for PULSE.

Works without a key (public tier); an optional demo/pro key via env raises
limits. Every number PULSE reports from CoinGecko comes through this module,
so each figure in a report is traceable to a live API response.

Public-tier endpoints used (all verified live 11 Dec 2026):
  /ping, /global, /search/trending, /coins/markets, /coins/categories,
  /coins/{id}, /coins/{id}/market_chart

NOT used: /coins/top_gainers_losers — that endpoint is PRO-only, so PULSE
computes gainers/losers itself by sorting the Solana-ecosystem markets
snapshot by 24h change. That client-side computation is part of the insight.
"""
import os
import time

import requests

BASE_URL = "https://api.coingecko.com/api/v3"
USER_AGENT = "PULSE-Solana-Market-Data-Story-Agent/1.0 (+https://github.com/BangkitNovendy11)"


class CoinGeckoError(Exception):
    pass


class CoinGeckoClient:
    def __init__(self, api_key=None, min_interval=2.0, timeout=25):
        self.api_key = api_key or os.environ.get("COINGECKO_API_KEY", "")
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
                if self.api_key.startswith("CG-")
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
                    BASE_URL + path, params=params or {}, timeout=self.timeout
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
