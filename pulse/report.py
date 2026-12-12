"""PULSE report builder: the data story as a sourced Markdown document.

Every figure links to the data behind it (CoinGecko coin page, Solscan
mint page). Nothing is asserted without a number next to it.
"""
import json
from datetime import datetime, timezone

from .story import fmt_pct, fmt_usd, mover_quality


def cg_link(coin_id, label=None):
    return f"[{label or coin_id}](https://www.coingecko.com/en/coins/{coin_id})"


def solscan_link(mint):
    return f"[{mint[:4]}…{mint[-4:]}](https://solscan.io/token/{mint})"


def _movers_table(rows, title):
    lines = [f"### {title}", "",
             "| Coin | Price | 24h | 7d | 24h volume | Market cap | Move quality |",
             "|---|---|---|---|---|---|---|"]
    for m in rows:
        vol = fmt_usd(m.get("total_volume"))
        mcap = fmt_usd(m.get("market_cap"))
        lines.append(
            f"| {cg_link(m['id'], m['name'] + ' (' + m['symbol'].upper() + ')')} "
            f"| ${m.get('current_price', 0):,.4g} "
            f"| {fmt_pct(m.get('price_change_percentage_24h'))} "
            f"| {fmt_pct(m.get('price_change_percentage_7d_in_currency'))} "
            f"| {vol} | {mcap} | {mover_quality(m)} |"
        )
    return lines


def build_report(story, generated_at=None):
    generated_at = generated_at or datetime.now(timezone.utc)
    m = story["market"]
    b = story["breadth"]
    sol = story.get("sol") or {}
    lines = []
    date_str = generated_at.strftime("%d %B %Y, %H:%M UTC")

    lines.append(f"# PULSE — Solana Market Pulse, {date_str}")
    lines.append("")
    lines.append(
        "> An autonomous data story: live CoinGecko market data, cross-checked "
        "against Solana on-chain facts. Every figure links to its source. "
        "Not financial advice."
    )
    lines.append("")

    # ---- Bottom line first ------------------------------------------
    lines.append("## Bottom line")
    lines.append("")
    for i, t in enumerate(story["takeaways"], 1):
        lines.append(f"{i}. {t}")
    lines.append("")

    # ---- Market pulse -------------------------------------------------
    lines.append("## 1. Market pulse")
    lines.append("")
    lines.append(
        f"The whole crypto market is **{m['regime']}**: total market cap "
        f"{fmt_usd(m['total_mcap_usd'])} ({fmt_pct(m['mcap_change_24h'])} in 24h)."
    )
    if m["btc_dominance"] is not None:
        lines.append(
            f"Bitcoin dominance is {m['btc_dominance']:.1f}% — the higher it "
            f"climbs, the more the market is hiding in BTC instead of alts."
        )
    if sol:
        lines.append(
            f"SOL itself trades at ${sol.get('current_price', 0):,.2f} "
            f"({fmt_pct(sol.get('price_change_percentage_24h'))} in 24h, "
            f"{fmt_pct(sol.get('price_change_percentage_7d_in_currency'))} in 7d), "
            f"market cap {fmt_usd(sol.get('market_cap'))}, 24h volume "
            f"{fmt_usd(sol.get('total_volume'))}."
        )
    svm = story.get("sol_vs_market")
    if svm:
        lines.append(
            f"Against the whole market, SOL is **{svm['label']}** "
            f"({fmt_pct(svm['sol_24h'])} vs {fmt_pct(svm['market_24h'])}, "
            f"{svm['diff']:+.1f} pts)."
        )
    lines.append("")

    # ---- Breadth ------------------------------------------------------
    lines.append("## 2. Solana breadth — is the move broad or narrow?")
    lines.append("")
    lines.append(
        f"**{b['up']} of the top {b['n']} Solana-ecosystem coins are up in 24h "
        f"({b['pct_up']:.0f}%), median move {fmt_pct(b['median_24h'])}** — "
        f"breadth is {b['label']}."
    )
    lines.append(
        "A rally carried by 3 coins is a different story from one carried by "
        "30. Today it is the latter only if breadth says so — check the number "
        "above, not the headline."
    )
    lines.append("")

    # ---- Movers -------------------------------------------------------
    lines.append("## 3. Biggest movers in the Solana ecosystem")
    lines.append("")
    lines.append(
        "Computed from the live Solana-ecosystem snapshot (top 250 by market "
        "cap), sorted by 24h change. Move quality = 24h volume vs market cap: "
        "≥10% is volume-backed, <2% is thin — a big % on almost no trading."
    )
    lines.append("")
    lines += _movers_table(story["gainers"], "Top gainers (24h)")
    lines.append("")
    lines += _movers_table(story["losers"], "Top losers (24h)")
    lines.append("")
    if story["thin_gainers"]:
        names = ", ".join(g["symbol"].upper() for g in story["thin_gainers"])
        lines.append(
            f"⚠️ **Thin-volume warning:** {names} — today's biggest gainer(s) "
            f"moved on <2% volume-to-market-cap. Treat the % with suspicion "
            f"until real trading shows up."
        )
        lines.append("")

    # ---- Trending -----------------------------------------------------
    lines.append("## 4. What the market is searching for")
    lines.append("")
    if story["trending"]:
        for c in story["trending"]:
            rank = f" (market-cap rank #{c['rank']})" if c.get("rank") else ""
            lines.append(f"- {cg_link(c['id'], c['name'] + ' (' + c['symbol'] + ')')}{rank}")
    if story["trending_categories"]:
        lines.append("")
        lines.append(
            "Trending categories: "
            + ", ".join(story["trending_categories"]) + "."
        )
    lines.append("")

    # ---- Rotation -----------------------------------------------------
    lines.append("## 5. Narrative rotation — which Solana stories are winning?")
    lines.append("")
    lines.append("| Narrative | Market cap | 24h change | Biggest coins |")
    lines.append("|---|---|---|---|")
    for r in story["rotation"]:
        top3 = ", ".join(r["top_3"]) if r["top_3"] else "n/a"
        lines.append(
            f"| {r['label']} | {fmt_usd(r['market_cap'])} "
            f"| {fmt_pct(r['change_24h'])} | {top3} |"
        )
    lines.append("")
    rot = story["rotation"]
    if len(rot) >= 2 and rot[0]["change_24h"] is not None:
        lines.append(
            f"**{rot[0]['label']} is the leading narrative today "
            f"({fmt_pct(rot[0]['change_24h'])}), {rot[-1]['label']} the weakest "
            f"({fmt_pct(rot[-1]['change_24h'])}).** Rotation is measured on "
            f"category market-cap change, not on vibes."
        )
        lines.append("")

    # ---- Spotlights ---------------------------------------------------
    lines.append("## 6. Spotlight deep-dives — today's biggest gainers, checked on-chain")
    lines.append("")
    if not story["spotlights"]:
        lines.append("_No spotlight tokens could be cross-checked on-chain this run._")
        lines.append("")
    for s in story["spotlights"]:
        lines.append(f"### {s['name']} ({s['symbol'].upper()}) — {cg_link(s['id'], 'CoinGecko')}")
        lines.append("")
        lines.append(
            f"Price ${s.get('current_price', 0):,.4g} "
            f"({fmt_pct(s.get('price_change_percentage_24h'))} in 24h, "
            f"{fmt_pct(s.get('price_change_percentage_7d_in_currency'))} in 7d), "
            f"market cap {fmt_usd(s.get('market_cap'))}, 24h volume "
            f"{fmt_usd(s.get('total_volume'))} — {mover_quality(s)} move."
        )
        if s.get("chart_7d"):
            ch = s["chart_7d"]
            lines.append(
                f"7-day range: low ${ch['low']:,.4g}, high ${ch['high']:,.4g} "
                f"— {'today extends a 7-day climb' if (s.get('price_change_percentage_7d_in_currency') or 0) > 0 else 'today bounces off a 7-day slide'}."
            )
        if s.get("chart_30d"):
            c30 = s["chart_30d"]
            pos = c30.get("position_pct")
            lines.append(
                f"30-day range (Analyst): low ${c30['low']:,.4g}, high "
                f"${c30['high']:,.4g}"
                + (f" — price sits at {pos:.0f}% of that range"
                   f"{' (near the top: chasing strength)' if pos >= 80 else ' (near the bottom: bounce territory)' if pos <= 20 else ''}."
                   if pos is not None else ".")
            )
        oc = s.get("onchain")
        if oc and oc.get("mint_info"):
            mi = oc["mint_info"]
            lines.append(
                f"On-chain (Solana RPC, mint {solscan_link(s['mint'])}): "
                f"mint authority **{'LIVE — supply can still be inflated' if mi.get('mint_authority') else 'renounced'}**, "
                f"freeze authority **{'LIVE — balances can be frozen' if mi.get('freeze_authority') else 'none'}**."
            )
            if oc.get("supply_onchain") is not None and s.get("total_supply") is not None:
                onchain = oc["supply_onchain"]
                total = float(s["total_supply"])
                rel = abs(onchain - total) / total * 100 if total else 0
                if onchain < total * 0.05:
                    # The Solana mint holds only a fraction of total supply:
                    # this is a bridged/wrapped representation, not the
                    # primary issuance — the two numbers are not comparable.
                    lines.append(
                        f"On-chain supply {onchain:,.0f} is only the "
                        f"Solana-side supply (this mint is a bridged/wrapped "
                        f"representation); CoinGecko's total supply "
                        f"{total:,.0f} spans all chains — not directly comparable."
                    )
                else:
                    lines.append(
                        f"On-chain supply {onchain:,.0f} vs CoinGecko "
                        f"total supply {total:,.0f} "
                        f"({rel:.1f}% apart — "
                        f"{'match' if rel < 1 else 'mismatch, check before trusting either number'})."
                    )
        elif s.get("mint"):
            lines.append(
                f"On-chain check unavailable for mint {solscan_link(s['mint'])} "
                f"this run (RPC error) — the market numbers above still stand."
            )
        else:
            lines.append(
                "No Solana mint address found for this token on CoinGecko — "
                "no on-chain cross-check possible."
            )
        lines.append("")

    # ---- Analyst lens (Pro-only, only when the data came back) -------
    trend = story.get("market_trend_7d")
    gm = story.get("global_movers")
    sd = story.get("sol_derivatives")
    if trend or gm or sd:
        lines.append("## 7. Analyst lens — the wider market behind the story")
        lines.append("")
        if trend:
            lines.append(
                f"**7-day regime trend:** total market cap (daily points) "
                f"{fmt_usd(trend['start_usd'])} -> "
                f"{fmt_usd(trend['end_usd'])} "
                f"({fmt_pct(trend['change_7d'])} in 7d) — the market is "
                f"{trend['label']} this week, so today's "
                f"{fmt_pct(m['mcap_change_24h'])} "
                f"{'extends' if (trend['change_7d'] >= 0) == ((m['mcap_change_24h'] or 0) >= 0) else 'pushes against'} "
                f"the weekly trend, not just a one-day blip."
            )
            lines.append("")
        if gm:
            lines.append(
                "**Whole-market extremes vs Solana:** the global top "
                "gainers list is dominated by small caps — "
                + (f"today's #1 is {cg_link(gm['top_gainer']['id'], gm['top_gainer'].get('name', gm['top_gainer']['id']))} "
                   f"({str(gm['top_gainer'].get('symbol', '')).upper()}, "
                   f"rank #{gm['top_gainer'].get('market_cap_rank')}) at "
                   f"{fmt_pct(gm['top_gainer'].get('usd_24h_change'))}, "
                   if gm.get("top_gainer") else "")
                + f"median top-30 gainer "
                  f"{fmt_pct(gm.get('median_top30_gainer_change'))}. "
                  f"Solana's own top gainer moved "
                  f"{fmt_pct(gm.get('solana_top_gainer_change'))}, and "
                  f"{gm['solana_coins_in_global_top_gainers']} "
                  f"Solana-ecosystem coin(s) made the global list — "
                  f"{'Solana is where the action is today' if gm['solana_coins_in_global_top_gainers'] else 'the extreme action today is outside Solana'}."
            )
            lines.append("")
        if sd:
            lines.append(
                f"**SOL leverage:** perpetual open interest "
                f"{fmt_usd(sd['open_interest_usd'])} across {sd['venues']} "
                f"venues; open-interest-weighted funding "
                f"(from the {sd.get('funding_venues', sd['venues'])} venues "
                f"reporting funding in consistent units) "
                f"{sd['funding_rate'] * 100:+.4f}% per interval "
                f"({sd['funding_annualized_pct']:+.1f}% annualized) — "
                f"{sd['label']}. Funding shows which side leverage is "
                f"paying to stay in the trade; crowded positioning is "
                f"fuel for squeezes in the opposite direction."
            )
            lines.append("")

    # ---- Risks & methodology ------------------------------------------
    risks_no = 8 if (trend or gm or sd) else 7
    lines.append(f"## {risks_no}. Risks & caveats")
    lines.append("")
    lines.append(
        "- Thin-volume gainers can reverse fast; a % move is not a trend.\n"
        "- Trending = search attention, not endorsement — attention peaks "
        "at tops as often as at bottoms.\n"
        "- On-chain checks cover mint/freeze authority and supply only; they "
        "do not audit the contract, the team, or the liquidity.\n"
        "- Data is a snapshot at generation time; crypto moves in minutes."
    )
    lines.append("")
    lines.append("## Sources & methodology")
    lines.append("")
    tier = story.get("data_tier", "public")
    if tier == "pro":
        cg_note = (
            "Market data: CoinGecko Analyst API (pro-api.coingecko.com) — "
            "`/global`, `/search/trending`, "
            "`/coins/markets?category=solana-ecosystem`, "
            "`/coins/categories`, `/coins/{id}`, "
            "`/coins/{id}/market_chart?days=30`, plus Analyst-only "
            "`/coins/top_gainers_losers`, `/global/market_cap_chart` and "
            "`/derivatives`. Solana gainers/losers are still computed "
            "client-side from the ecosystem snapshot, then benchmarked "
            "against the whole-market list. "
        )
    else:
        cg_note = (
            "Market data: CoinGecko public API — "
            "`/global`, `/search/trending`, "
            "`/coins/markets?category=solana-ecosystem`, "
            "`/coins/categories`, `/coins/{id}`, `/coins/{id}/market_chart` "
            "(free public tier, no key; gainers/losers computed client-side "
            "because `/coins/top_gainers_losers` is PRO-only). "
        )
    lines.append(
        f"Generated {date_str} by PULSE (autonomous, no human edits). "
        + cg_note +
        "On-chain facts: Solana mainnet RPC (`getAccountInfo` parsed, "
        "`getTokenSupply`). Thresholds: risk-on/off ±2% total-market-cap change; "
        "breadth ≥60% / ≤40%; volume-backed ≥10% volume/market-cap, thin <2%. "
        "Attribution per the [CoinGecko attribution guide]"
        "(https://brand.coingecko.com). Data: CoinGecko. "
        "Not financial advice — do your own research."
    )
    lines.append("")
    return "\n".join(lines)


def build_json(story, generated_at=None):
    generated_at = generated_at or datetime.now(timezone.utc)
    return {
        "generated_at": generated_at.isoformat(),
        "project": "PULSE — Solana Market Data-Story Agent",
        "market": story["market"],
        "breadth": story["breadth"],
        "sol_vs_market": story.get("sol_vs_market"),
        "gainers": [
            {k: g.get(k) for k in (
                "id", "name", "symbol", "current_price",
                "price_change_percentage_24h",
                "price_change_percentage_7d_in_currency",
                "total_volume", "market_cap", "quality", "vol_ratio",
            )} for g in story["gainers"]
        ],
        "losers": [
            {k: l.get(k) for k in (
                "id", "name", "symbol", "current_price",
                "price_change_percentage_24h",
                "price_change_percentage_7d_in_currency",
                "total_volume", "market_cap", "quality", "vol_ratio",
            )} for l in story["losers"]
        ],
        "trending": story["trending"],
        "rotation": story["rotation"],
        "data_tier": story.get("data_tier", "public"),
        "market_trend_7d": story.get("market_trend_7d"),
        "global_movers": story.get("global_movers"),
        "sol_derivatives": story.get("sol_derivatives"),
        "spotlights": story["spotlights"],
        "takeaways": story["takeaways"],
    }
