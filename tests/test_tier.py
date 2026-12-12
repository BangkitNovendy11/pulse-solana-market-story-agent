"""Offline tests: tier routing + Analyst-lens math (no network, no key).

Run: python3 tests/test_tier.py   (or pytest)
"""
import os
import sys

sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))

from pulse.coingecko import CoinGeckoClient, tier_for_key  # noqa: E402
from pulse.story import _global_movers, _market_trend, _sol_derivatives  # noqa: E402


def test_tier_routing():
    # A Pro/Analyst key on the public host is rejected (error 10010);
    # the client must route CG- keys to pro-api.
    assert tier_for_key("") == "public"
    assert tier_for_key("some-demo-key") == "demo"
    assert tier_for_key("CG-not-a-real-key") == "pro"
    assert CoinGeckoClient(api_key="").base_url.startswith(
        "https://api.coingecko.com")
    assert CoinGeckoClient(api_key="CG-not-a-real-key").base_url.startswith(
        "https://pro-api.coingecko.com")
    # Pro-only calls degrade to None off-tier instead of raising.
    assert CoinGeckoClient(api_key="").top_gainers_losers() is None
    assert CoinGeckoClient(api_key="").derivatives() is None


def test_analyst_math():
    trend = _market_trend({"market_cap": [[0, 100.0], [1, 110.0]]})
    assert abs(trend["change_7d"] - 10.0) < 1e-9
    assert trend["label"] == "climbing"
    assert _market_trend(None) is None

    gm = _global_movers(
        {"top_gainers": [
            {"id": "solana", "usd_24h_change": 50.0},
            {"id": "other", "usd_24h_change": 10.0}],
         "top_losers": [{"id": "x", "usd_24h_change": -20.0}]},
        markets=[{"id": "solana"}],
        solana_gainers=[{"price_change_percentage_24h": 50.0}],
    )
    assert gm["solana_coins_in_global_top_gainers"] == 1
    assert gm["median_top30_gainer_change"] == 30.0
    assert _global_movers(None, [], []) is None

    sd = _sol_derivatives([
        {"coin_id": "solana", "contract_type": "perpetual",
         "funding_rate": 0.001, "open_interest": 300.0},
        {"coin_id": "solana", "contract_type": "perpetual",
         "funding_rate": -0.001, "open_interest": 100.0},
        {"coin_id": "bitcoin", "contract_type": "perpetual",
         "funding_rate": 0.01, "open_interest": 999.0},
    ])
    # OI-weighted: (0.001*300 - 0.001*100) / 400 = 0.0005
    assert abs(sd["funding_rate"] - 0.0005) < 1e-12
    assert sd["venues"] == 2 and "crowded long" in sd["label"]
    assert _sol_derivatives([]) is None


if __name__ == "__main__":
    test_tier_routing()
    test_analyst_math()
    print("OK: tier routing + analyst math")
