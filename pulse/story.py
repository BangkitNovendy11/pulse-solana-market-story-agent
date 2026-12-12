"""PULSE insight engine: turn raw market data into a data story.

Every conclusion here is a deterministic rule applied to live numbers —
no LLM, no invented context, no hand-waving. Each takeaway cites the
figures behind it, so a reader can check the story against the data.

Rules (all thresholds are documented in the report's methodology):
  * Market regime: total-market-cap 24h change >= +2% -> "risk-on",
    <= -2% -> "risk-off", otherwise "mixed / range-bound".
  * Breadth: share of the top-50 Solana coins up in 24h; >= 60% is broad
    strength, <= 40% broad weakness, in between is split.
  * Mover quality: a gainer is "volume-backed" when 24h volume is >= 10%
    of market cap; "thin" when < 2% — a big % move on almost no trading
    is a warning, not a celebration.
  * Rotation: Solana-relevant CoinGecko categories ranked by 24h market-cap
    change; the leader and the laggard frame the narrative-rotation section.
  * Spotlight: the two biggest gainers (by 24h %) among the top-100
    Solana coins that have a Solana mint address get an on-chain
    cross-check (mint/freeze authority, on-chain vs CoinGecko supply).
  * 7-day context: a spotlight token's 7d change vs its 24h change tells
    whether today is a reversal, a continuation, or a dead-cat bounce
    off a longer slide.
  * Analyst lens (Pro key only, all optional): whole-market top movers
    benchmark Solana's extremes against the market's; the 7-day total
    market-cap trend says whether today's regime extends or reverses the
    week; SOL perpetual funding (open-interest-weighted) shows which side
    leverage is paying -- spot price alone cannot show that.
"""
import statistics

# Solana-relevant narratives, in CoinGecko category ids.
# NOTE: "solana-ecosystem" itself carries no market-cap data in
# /coins/categories (mcap None), so the Solana-flavoured narrative is
# tracked via "solana-meme-coins" instead.
NARRATIVE_CATEGORIES = [
    ("solana-meme-coins", "Solana Meme"),
    ("meme-token", "Meme"),
    ("artificial-intelligence", "AI"),
    ("depin", "DePIN"),
    ("real-world-assets-rwa", "RWA"),
    ("decentralized-finance-defi", "DeFi"),
    ("gaming", "Gaming"),
    ("layer-1", "Layer 1"),
]

VOLUME_BACKED_RATIO = 0.10   # 24h volume / market cap >= 10%
THIN_VOLUME_RATIO = 0.02     # 24h volume / market cap < 2%


def fmt_usd(n):
    if n is None:
        return "n/a"
    n = float(n)
    if abs(n) >= 1e9:
        return f"${n / 1e9:,.2f}B"
    if abs(n) >= 1e6:
        return f"${n / 1e6:,.1f}M"
    if abs(n) >= 1e3:
        return f"${n / 1e3:,.1f}K"
    return f"${n:,.2f}"


def fmt_pct(n):
    if n is None:
        return "n/a"
    return f"{float(n):+.1f}%"


def _change(row, key="price_change_percentage_24h"):
    v = row.get(key)
    return None if v is None else float(v)


def _vol_ratio(row):
    vol = row.get("total_volume")
    mcap = row.get("market_cap")
    if not vol or not mcap:
        return None
    return float(vol) / float(mcap)


def mover_quality(row):
    """Volume-backed rally or thin-volume move?"""
    r = _vol_ratio(row)
    if r is None:
        return "unknown volume"
    if r >= VOLUME_BACKED_RATIO:
        return "volume-backed"
    if r < THIN_VOLUME_RATIO:
        return "thin volume"
    return "moderate volume"


def analyze(global_data, trending, markets, categories, pro=None):
    """Build the full story dict from the live data pulls.

    ``pro`` is an optional dict of Analyst-tier pulls (top_movers,
    mcap_chart, derivatives); missing pieces simply omit their section.
    """
    story = {}

    # ---- 1. Whole-market regime -------------------------------------
    g = (global_data or {}).get("data", {}) or {}
    total_mcap = g.get("total_market_cap", {}).get("usd")
    mcap_chg = g.get("market_cap_change_percentage_24h_usd")
    btc_dom = g.get("market_cap_percentage", {}).get("btc")
    story["market"] = {
        "total_mcap_usd": total_mcap,
        "mcap_change_24h": mcap_chg,
        "btc_dominance": btc_dom,
        "regime": (
            "risk-on" if (mcap_chg or 0) >= 2
            else "risk-off" if (mcap_chg or 0) <= -2
            else "mixed / range-bound"
        ),
    }

    # ---- 2. Solana snapshot: SOL itself + breadth --------------------
    sol = next((m for m in markets if m.get("id") == "solana"), None)
    story["sol"] = sol
    ranked = [m for m in markets if m.get("market_cap")]
    top50 = ranked[:50]
    ups = sum(1 for m in top50 if (_change(m) or 0) > 0)
    downs = sum(1 for m in top50 if (_change(m) or 0) < 0)
    changes = [_change(m) for m in top50 if _change(m) is not None]
    median_chg = statistics.median(changes) if changes else None
    breadth = ups / len(top50) * 100 if top50 else None
    story["breadth"] = {
        "n": len(top50),
        "up": ups,
        "down": downs,
        "pct_up": breadth,
        "median_24h": median_chg,
        "label": (
            "broad strength" if (breadth or 0) >= 60
            else "broad weakness" if (breadth or 0) <= 40
            else "split market"
        ),
    }
    sol_chg = _change(sol) if sol else None
    story["sol_vs_market"] = None
    if sol_chg is not None and mcap_chg is not None:
        diff = sol_chg - mcap_chg
        story["sol_vs_market"] = {
            "sol_24h": sol_chg,
            "market_24h": mcap_chg,
            "diff": diff,
            "label": (
                "outperforming the market" if diff >= 1
                else "lagging the market" if diff <= -1
                else "moving with the market"
            ),
        }

    # ---- 3. Movers: gainers / losers computed client-side ------------
    with_chg = [m for m in markets if _change(m) is not None]
    gainers = sorted(with_chg, key=lambda m: _change(m), reverse=True)[:5]
    losers = sorted(with_chg, key=lambda m: _change(m))[:5]
    story["gainers"] = [
        {**m, "quality": mover_quality(m), "vol_ratio": _vol_ratio(m)}
        for m in gainers
    ]
    story["losers"] = [
        {**m, "quality": mover_quality(m), "vol_ratio": _vol_ratio(m)}
        for m in losers
    ]
    # A gainer on thin volume is the report's first risk flag.
    story["thin_gainers"] = [m for m in story["gainers"]
                             if m["quality"] == "thin volume"]

    # ---- 4. Trending: what the market is searching for ---------------
    coins = (trending.get("coins") or [])[:7]
    story["trending"] = [
        {
            "id": c["item"]["id"],
            "name": c["item"]["name"],
            "symbol": c["item"]["symbol"],
            "rank": c["item"].get("market_cap_rank"),
            "price_btc": c["item"].get("price_btc"),
        }
        for c in coins
    ]
    story["trending_categories"] = [
        c.get("name") for c in (trending.get("categories") or [])[:5]
    ]

    # ---- 5. Narrative rotation ---------------------------------------
    by_id = {c.get("id"): c for c in categories}
    rotation = []
    for cat_id, label in NARRATIVE_CATEGORIES:
        c = by_id.get(cat_id)
        if not c:
            continue
        rotation.append({
            "id": cat_id,
            "label": label,
            "market_cap": c.get("market_cap"),
            "change_24h": c.get("market_cap_change_24h"),
            # top_3_coins is a list of thumbnail URLs; top_3_coins_id
            # holds the actual coin ids.
            "top_3": [t for t in (c.get("top_3_coins_id") or [])],
        })
    # None change sorts last (a category with no data is not a leader).
    rotation.sort(
        key=lambda r: (
            r["change_24h"] if r["change_24h"] is not None else float("-inf")
        ),
        reverse=True,
    )
    story["rotation"] = rotation

    # ---- 6. Spotlight picks (filled in by agent with on-chain data) --
    # Biggest gainers among the top-100 Solana coins; the agent then
    # resolves their mint addresses and cross-checks them on-chain.
    story["spotlight_ids"] = [m["id"] for m in gainers[:2]]
    story["spotlights"] = []

    # ---- 7. Analyst lens (Pro-only data, each piece optional) -------
    pro = pro or {}
    story["market_trend_7d"] = _market_trend(pro.get("mcap_chart"))
    story["global_movers"] = _global_movers(
        pro.get("top_movers"), markets, story["gainers"])
    story["sol_derivatives"] = _sol_derivatives(pro.get("derivatives"))

    # ---- 8. Bottom line ----------------------------------------------
    story["takeaways"] = build_takeaways(story)
    return story


def _market_trend(mcap_chart):
    """7-day total-market-cap change from /global/market_cap_chart."""
    points = [pt[1] for pt in (mcap_chart or {}).get("market_cap", [])
              if len(pt) > 1 and pt[1]]
    if len(points) < 2:
        return None
    chg = (points[-1] / points[0] - 1) * 100
    return {
        "start_usd": points[0],
        "end_usd": points[-1],
        "change_7d": chg,
        "label": ("climbing" if chg >= 2 else
                  "sliding" if chg <= -2 else "range-bound"),
    }


def _global_movers(top_movers, markets, solana_gainers):
    """Benchmark Solana's extremes against the whole market's (PRO-only).

    Whole-market top gainers are usually tiny caps moving triple digits;
    the honest comparison is the median top-30 move and whether any
    Solana-ecosystem coin made the global list at all.
    """
    if not top_movers:
        return None
    gainers = top_movers.get("top_gainers") or []
    losers = top_movers.get("top_losers") or []
    if not gainers and not losers:
        return None
    sol_ids = {m.get("id") for m in markets}
    g_changes = [g["usd_24h_change"] for g in gainers
                 if g.get("usd_24h_change") is not None]
    sol_in_global = [g for g in gainers if g.get("id") in sol_ids]
    top_sol = solana_gainers[0] if solana_gainers else None
    return {
        "top_gainer": gainers[0] if gainers else None,
        "top_loser": losers[0] if losers else None,
        "median_top30_gainer_change": (
            statistics.median(g_changes) if g_changes else None),
        "solana_coins_in_global_top_gainers": len(sol_in_global),
        "solana_top_gainer_change": (
            _change(top_sol) if top_sol else None),
    }


def _sol_derivatives(derivatives):
    """SOL perpetual funding + open interest across venues (PRO-only).

    Funding is open-interest-weighted so a tiny venue quoting an extreme
    rate cannot dominate the read. Positive = longs pay shorts (crowded
    long); negative = shorts pay longs (crowded short / hedging demand).

    Data-quality trap (verified live 12 Dec 2026): CoinGecko's
    /derivatives mixes funding units across venues -- Binance/OKX report
    a fraction (-0.00025 = -0.025%), Gate/Bybit report percent (0.0053 =
    0.0053%). Blending them raw invents a fake +0.2%/interval. Venues
    whose |rate| exceeds 0.2%/interval are unit-suspect and excluded
    from the funding read (their open interest still counts).
    """
    if not derivatives:
        return None
    perps = [d for d in derivatives
             if d.get("coin_id") == "solana"
             and d.get("contract_type") == "perpetual"
             and d.get("funding_rate") is not None
             and d.get("open_interest")]
    if not perps:
        return None
    total_oi = sum(float(d["open_interest"]) for d in perps)
    if not total_oi:
        return None
    plausible = [d for d in perps if abs(float(d["funding_rate"])) <= 0.002]
    if not plausible:
        return None
    plausible_oi = sum(float(d["open_interest"]) for d in plausible)
    weighted = sum(float(d["funding_rate"]) * float(d["open_interest"])
                   for d in plausible) / plausible_oi
    return {
        "venues": len(perps),
        "funding_venues": len(plausible),
        "open_interest_usd": total_oi,
        "funding_rate": weighted,          # per funding interval (8h)
        "funding_annualized_pct": weighted * 3 * 365 * 100,
        "label": ("longs paying shorts (crowded long)" if weighted > 0.0001
                  else "shorts paying longs (crowded short)"
                  if weighted < -0.0001 else "funding near neutral"),
    }


def build_takeaways(story):
    """Short, checkable conclusions — each one names its numbers."""
    t = []
    m = story["market"]
    t.append(
        f"Market is {m['regime']}: total crypto market cap "
        f"{fmt_usd(m['total_mcap_usd'])} ({fmt_pct(m['mcap_change_24h'])} in 24h), "
        f"Bitcoin dominance {m['btc_dominance']:.1f}%."
        if m["btc_dominance"] is not None else
        f"Market is {m['regime']}: total crypto market cap "
        f"{fmt_usd(m['total_mcap_usd'])} ({fmt_pct(m['mcap_change_24h'])} in 24h)."
    )
    b = story["breadth"]
    t.append(
        f"Solana breadth is {b['label']}: {b['up']} of the top {b['n']} "
        f"Solana-ecosystem coins are up in 24h (median {fmt_pct(b['median_24h'])})."
    )
    svm = story.get("sol_vs_market")
    if svm:
        t.append(
            f"SOL is {svm['label']}: {fmt_pct(svm['sol_24h'])} in 24h vs "
            f"{fmt_pct(svm['market_24h'])} for the whole market "
            f"({svm['diff']:+.1f} pts)."
        )
    if story["thin_gainers"]:
        names = ", ".join(
            f"{g['symbol'].upper()} ({fmt_pct(_change(g))})"
            for g in story["thin_gainers"]
        )
        t.append(
            f"Caution: today's biggest gainer(s) {names} moved on thin "
            f"volume (24h volume < 2% of market cap) — big % moves with "
            f"almost no trading behind them."
        )
    elif story["gainers"]:
        g0 = story["gainers"][0]
        t.append(
            f"Top gainer {g0['name']} ({g0['symbol'].upper()}) is up "
            f"{fmt_pct(_change(g0))} on {g0['quality']} — the move has "
            f"real trading behind it."
        )
    rot = [r for r in (story.get("rotation") or [])
           if r["change_24h"] is not None]
    if len(rot) >= 2:
        t.append(
            f"Narrative rotation: {rot[0]['label']} leads Solana narratives "
            f"({fmt_pct(rot[0]['change_24h'])} market-cap change in 24h) while "
            f"{rot[-1]['label']} trails ({fmt_pct(rot[-1]['change_24h'])})."
        )
    trend = story.get("market_trend_7d")
    if trend:
        t.append(
            f"7-day context (Analyst): total market cap is {trend['label']} "
            f"over the week ({fmt_pct(trend['change_7d'])} in 7d) — today "
            f"{'extends' if (trend['change_7d'] >= 0) == ((m['mcap_change_24h'] or 0) >= 0) else 'pushes against'} "
            f"that trend."
        )
    gm = story.get("global_movers")
    if gm and gm.get("top_gainer"):
        g = gm["top_gainer"]
        t.append(
            f"Whole-market extremes (Analyst): top gainer {g.get('name')} "
            f"({str(g.get('symbol', '')).upper()}, rank "
            f"#{g.get('market_cap_rank')}) {fmt_pct(g.get('usd_24h_change'))} "
            f"in 24h; median top-30 gainer "
            f"{fmt_pct(gm.get('median_top30_gainer_change'))}. "
            f"{gm['solana_coins_in_global_top_gainers']} Solana-ecosystem "
            f"coin(s) made the global top-gainers list."
        )
    sd = story.get("sol_derivatives")
    if sd:
        t.append(
            f"SOL leverage (Analyst): open interest "
            f"{fmt_usd(sd['open_interest_usd'])} across {sd['venues']} perp "
            f"venues, funding {sd['funding_rate'] * 100:+.4f}% per interval "
            f"({sd['funding_annualized_pct']:+.1f}% annualized) — "
            f"{sd['label']}."
        )
    if story["trending"]:
        names = ", ".join(
            f"{c['name']} ({c['symbol']})" for c in story["trending"][:3]
        )
        t.append(f"Attention is on: {names} — the most-searched coins today.")
    return t
