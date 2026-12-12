# PULSE — Solana Market Data-Story Agent

> **Give it one command. It reads the whole Solana market and writes the
> story of the day — what moved, why it matters, and what to be careful about.**

PULSE is an autonomous research agent for the Solana market. It pulls **live
market data from the CoinGecko API** (global market, trending searches, the
full Solana-ecosystem snapshot, narrative categories), computes what the API
will not hand it directly (gainers/losers, breadth, rotation), picks the two
biggest gainers itself, cross-checks them **directly against Solana RPC**
(mint/freeze authority, on-chain supply), and writes a sourced data story in
Markdown — **insight, not just numbers**.

Built for the **Long Tail hackathon — Analytics, Data & Media with CoinGecko
Data** (CoinGecko × Superteam Earn), 1–15 Dec 2026. Built entirely during the
hackathon; this is a new project, not a re-skin of anything existing.

![PULSE terminal run](docs/screenshot-terminal.png)
![PULSE report](docs/screenshot-report.png)

## What it does

```
$ python3 agent.py
[plan] daily Solana pulse: global + trending + markets + categories
[gather] CoinGecko /global ...
[gather] CoinGecko /search/trending ...
[gather] CoinGecko /coins/markets (solana-ecosystem, 250) ...
[gather] CoinGecko /coins/categories ...
[analyze] 250 Solana coins, 15 trending
[spotlight] woo-network: CoinGecko detail + 7d chart ...
[spotlight] woo-network: Solana RPC mint Dz8VutER... ...
[spotlight] portal-2: CoinGecko detail + 7d chart ...
[spotlight] portal-2: Solana RPC mint FMQjDvT1... ...
[done] report -> reports/pulse-20261211-0527.md

PULSE — today's bottom line:
  - Market is risk-off: total crypto market cap $1,735.96B (-5.9% in 24h), Bitcoin dominance 54.0%.
  - Solana breadth is broad weakness: 13 of the top 50 Solana-ecosystem coins are up in 24h (median -0.2%).
  - SOL is moving with the market: -5.0% in 24h vs -5.9% for the whole market (+0.9 pts).
  - Top gainer WOO (WOO) is up +40.2% on volume-backed — the move has real trading behind it.
  - Narrative rotation: Gaming leads Solana narratives (-1.9% market-cap change in 24h) while AI trails (-4.0%).
  - Attention is on: Bitcoin (BTC), Bitway (BTW), Solana (SOL) — the most-searched coins today.
```

The report answers the questions a data story should answer:

- **What kind of day is it?** — market regime (risk-on/off) from total market
  cap and Bitcoin dominance.
- **Is the move broad or narrow?** — breadth: how many of the top-50 Solana
  coins are up, and the median move.
- **What actually moved?** — top gainers/losers in the Solana ecosystem,
  each graded by **move quality**: volume-backed (≥10% volume/market-cap)
  or thin (<2%) — a big % on almost no trading is flagged, not celebrated.
- **Where is attention?** — trending searches, live from CoinGecko.
- **Which narratives are winning?** — category market-cap rotation across
  Solana Meme, Meme, AI, DePIN, RWA, DeFi, Gaming, Layer 1.
- **Can today's winners be trusted?** — the two biggest gainers get a
  deep-dive: 7-day range (reversal vs continuation), plus an on-chain
  cross-check: mint authority live or renounced, freeze authority, and
  whether the on-chain supply matches CoinGecko (with an honest note when
  the mint is just a bridged representation).

Every figure links to its source (CoinGecko coin page, Solscan mint page).

## Quick start

```bash
git clone <repo-url>
cd long-tail-analytics
pip install -r requirements.txt   # Debian/Ubuntu: add --break-system-packages, or use a venv

# Generate today's Solana pulse report
python3 agent.py

# Write reports somewhere else
python3 agent.py --out my-reports
```

No API key required. Reports land in `reports/` as Markdown (+ a JSON
summary next to each report). One run takes ~35 seconds on the public
tier, ~10 seconds with an Analyst key (higher rate limits, less spacing).

## How CoinGecko API is used

CoinGecko data is the core of the product — the story cannot exist without it:

| Call | What it powers |
|---|---|
| `GET /global` | Market regime: total market cap, 24h change, BTC dominance |
| `GET /search/trending` | What the market is searching for (coins + categories) |
| `GET /coins/markets?category=solana-ecosystem` (250 coins) | Solana snapshot: prices, 24h/7d changes, volume, market cap — sorted client-side into gainers/losers and breadth |
| `GET /coins/categories` | Narrative rotation: category market caps + 24h change |
| `GET /coins/{id}` | Spotlight detail: supply, platforms (Solana mint address) |
| `GET /coins/{id}/market_chart?days=7` | Spotlight 7-day range: reversal vs continuation |

With an Analyst/Pro key (`COINGECKO_API_KEY=CG-...`) PULSE routes to
`pro-api.coingecko.com` and adds an **Analyst lens** section:

| Call | What it powers |
|---|---|
| `GET /coins/top_gainers_losers` | Whole-market extremes — Solana's movers benchmarked against the market's (median top-30 gainer, how many Solana coins made the global list) |
| `GET /global/market_cap_chart?days=7` | 7-day total-market-cap trend: does today extend or fight the week? |
| `GET /derivatives` | SOL perpetual open interest + funding (which side leverage is paying) |
| `GET /coins/{id}/market_chart?days=30` | Spotlight 30-day range position, not just 7-day |

Two things worth knowing:

- **`/coins/top_gainers_losers` is PRO-only.** On the public tier PULSE
  computes gainers/losers itself by sorting the markets snapshot — that
  client-side computation is part of the insight, not a workaround to
  hide. With an Analyst key it still computes Solana's movers itself,
  then benchmarks them against the whole-market list.
- **A Pro key on the public host is rejected** (HTTP 400, error 10010),
  so the client picks the base URL from the key type (`CG-...` →
  `pro-api.coingecko.com`). Every Analyst call degrades to "section
  omitted" on lower tiers — the report never crashes for lack of a key.
- **`/derivatives` mixes funding units across venues** (some report a
  fraction, some percent). PULSE excludes unit-suspect venues
  (|rate| > 0.2%/interval) from the funding read instead of blending
  them into a fake number.
- **The `solana-ecosystem` category carries no market-cap data** in
  `/coins/categories` (it returns `null`), so the Solana-flavoured narrative
  is tracked via `solana-meme-coins` instead, which does.

Calls are spaced ≥2s apart on the public tier (0.25s on Analyst) with
exponential backoff on HTTP 429. An optional `COINGECKO_API_KEY`
(Demo or Pro/Analyst key) raises the limits — see `.env.example`.
**Never commit a real key.**

Data attribution: every figure in a report links to its CoinGecko coin page,
per the [CoinGecko attribution guide](https://brand.coingecko.com).

## How Solana is used

Solana is not a label on this project — the on-chain cross-check is what
turns a market recap into research:

- `getAccountInfo` (parsed) on each spotlight token's mint: **mint
  authority, freeze authority, decimals** — a gainer whose supply can still
  be inflated, or whose balances can be frozen, says so in the report.
- `getTokenSupply`: on-chain supply, cross-checked against CoinGecko's total
  supply — with an explicit note when the mint is only a bridged/wrapped
  representation (Solana-side supply ≪ total supply across chains), instead
  of crying "mismatch" at a number that was never comparable.

Read-only throughout: PULSE never sends a transaction, never touches a
wallet, never asks for a private key.

## How the agent operates autonomously

PULSE runs a plan → gather → analyze → cross-check → write loop with no
human in the middle:

1. **Plan.** The run is one daily Solana pulse, but the agent picks its own
   spotlight tokens from the live data: the two biggest gainers among the
   top Solana coins.
2. **Gather.** It fetches the global market, trending searches, the 250-coin
   Solana snapshot and category data, then detail + 7-day charts for the
   spotlights it chose.
3. **Analyze.** It applies fixed, documented rules (`pulse/story.py`):
   regime ±2%, breadth ≥60%/≤40%, volume-backed ≥10% / thin <2%, rotation
   by category market-cap change. No LLM, no invented context — every
   takeaway names its numbers.
4. **Cross-check.** Each spotlight's Solana mint address (from CoinGecko
   `platforms`) is read from Solana RPC and compared against the market
   data. A failed RPC call marks the check unavailable, never faked.
5. **Write.** A sourced Markdown report + JSON summary, stamped with the
   generation time. Run it again tomorrow and the story is a different one —
   because the market is.

## Example report

Generated live on 11 Dec 2026 (in `reports/`): `pulse-20261211-0527.md`

A risk-off day (market −5.9%), Solana breadth weak (13/50 up), SOL moving
with the market — yet WOO +40.2% and Portal +21.2% on volume-backed moves,
both extending 7-day climbs, both with live mint authority on their Solana
bridged mints. That contrast — a red market with two real, volume-backed
outliers — is exactly the kind of story PULSE is built to tell.

## Demo video

`demo/pulse-demo.mp4` (≤3 min) — a real live run: `python3 agent.py` →
report, then the report itself.

## Project structure

```
agent.py                  CLI entry point
pulse/
  agent.py                orchestration: plan -> gather -> analyze -> cross-check -> write
  coingecko.py            CoinGecko client (tier-aware: public/Demo/Analyst)
  solana.py               Solana RPC client (read-only)
  story.py                insight engine: fixed, documented rules
  report.py               report builder (every figure sourced)
reports/                  example report generated live (Markdown + JSON)
tests/test_smoke.py       end-to-end smoke test (live APIs)
demo/                     demo video + frame generator
```

## Tests

```bash
python3 tests/test_smoke.py   # live end-to-end run, ~35s
python3 tests/test_tier.py    # offline: tier routing + Analyst math
```

## License

MIT — see `LICENSE`.
