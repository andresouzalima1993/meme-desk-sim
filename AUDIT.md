# Meme desk audit (27/11/2026, ~22:30 BRT) — paper simulation only

v1 ran 22:02–22:30 BRT on 27/11: 30 leads, 3 paper entries (PUMPCHAN, MEMECARD, JEET), 0 closed, equity US$ 989.46.
**Decision: the banks were reset.** The fixes change how entries, exits, costs, sizing and accounting work, so v1 numbers are
not comparable. The v1 logs are archived in `data/archive_v1/` and v2 started with clean banks (2 strategies × 2 profiles).

| # | Issue in v1 | Impact | Fix in v2 | Before → after |
|---|---|---|---|---|
| 1 | **Stale/optimistic entry price.** Entry used the DEX Screener price from one fetch, about 39 s after the *cycle start* (the verdict itself came ~35 s later), with only 0.5% slippage. | Fills too good; the delay was measured from the wrong moment. | The signal time is the moment the JUDGE finishes. Entry waits ≥45 s, then uses the **worse (higher)** of the DEX Screener price and the latest GeckoTerminal 1-min close, plus 1% latency slippage and pool impact. | slippage 0.5% → 1% per side; price = adverse of 2 sources |
| 2 | **Exits filled at a level that was never observed.** Stops/targets checked once a minute against a single mid price; wicks between polls were missed. | Optimistic stops; missed stop-outs and missed targets. | Exits run on **1-minute OHLC bars** (GeckoTerminal). If stop and target are both inside one bar, **the stop wins**. Stops fill at the worse of the stop level and the bar close (at the open if the bar gapped through), then slippage + sell impact. Targets fill at min(level, close). Peak updates only after the checks. | mid-price check → conservative bar logic (unit-tested: same-bar stop+target → stop; gap → fills at the close) |
| 3 | **Sell-side impact and taxes.** v1 already modeled sell impact on the live reserve; Token-2022 transfer fees and transfer hooks were already hard fails. Honeypots that pass GoPlus were not caught. | A honeypot could be "sold" on paper. | Kept the impact model and the hard fails. Added a **"no sells in 1h with >20 buys" honeypot hard fail**; a pool that disappears or falls under US$ 1k liquidity is booked at **−100%**. | + honeypot flow check |
| 4 | **Mark-to-market.** Equity was at liquidation value, but the positions table showed mid-price returns only. | Unrealized P&L looked better than it is. | Unrealized P&L and the "liq. value" column = what a sale would fetch now (impact, DEX fee, network fee, slippage). | mid → liquidation |
| 5 | **Rug detection too slow.** A missing pair needed 3 consecutive misses, and one API error counted as a miss. | Late rug booking; false rugs on API hiccups. | An API *error* is ignored. "Gone" needs **both** DEX Screener and GeckoTerminal to miss, **2 ticks in a row** (~2 min). Liquidity < US$ 1k → rug immediately. | 3 misses → 2 confirmed by 2 sources |
| 6 | **Unfair 24h measurement of passes.** Passes were judged by "price 24h later vs lead price", while trades used stops/targets. | Passes and buys measured with different yardsticks. | Every lead is re-run through the **same exit rules** on 5-min bars from the first bar after the decision (shadow trade: US$ 50, same costs), for both CONS and runner exits. Raw 24h price is kept for reference. | price-only → shadow trade |
| 7 | **Look-ahead / selection.** Lead selection uses only data available at decision time (no look-ahead found). But "trending" lists are late by construction, and a token could become a lead again after its state was pruned (3 days). | Possible double counting; late entries. | Each token is a lead **once** (permanent seen list), one entry per token per book, never re-entered. The "late" question stays in the gate; lead source is logged so its edge can be measured. | dedupe by state → permanent |
| 8 | **Fees too thin for a small bank.** Flat US$ 0.15 per swap, PumpSwap 0.30% for every cap. | Underestimated costs, especially on US$ 30 entries. | Network + priority + Jito tip = **0.002 SOL per swap** at the live SOL price (≈ US$ 0.14). pump.fun curve 1.25%; **PumpSwap 1.0% under US$ 5M market cap** (0.30% above), Meteora 1%, Raydium 0.25%. Round-trip cost example (US$ 30 into a US$ 20k PumpSwap pool): **2.9% → 5.3%**; US$ 50 into a US$ 5k pump.fun curve: **6.1% → 7.1%**. | see numbers |
| 9 | **No liquidity cap on size.** | Large paper size in thin pools = fills that are not possible. | Size capped at **2% of pool liquidity**; minimum order US$ 5. | none → 2% cap |
| 10 | **Concurrency / lost state.** Data and site were pushed every 10 min together; a cancelled run lost up to 10 min (it did: the 22:05 run's 2 buy verdicts were lost). Pages rebuilt on every push. | Lost trades/verdicts; Pages build limits. | Data committed to `main` **every 5 min**; site pushed to a separate **gh-pages** branch every 10 min; **SIGTERM/SIGINT handler** saves and pushes before exit. The 1-min and 5-min work run sequentially in one process (no race). | 10 min loss → ≤5 min, 0 on clean cancel |
| 11 | **Time zone.** BRT is fixed UTC−3 (Brazil has no DST since 2019); the day closes at 00:00 BRT. Verified, no change needed. Daily loss limits reset at BRT midnight. | — | — | ok |
| 12 | **Sample size.** v1 showed win rate and P&L with no warning. | Overreading 2–3 trades. | Per book: n, mean vs median trade, top-3 share of profit, bootstrap 90% CI of mean P&L per trade, plain verdict ("noise: fewer than 30 trades" etc.). | added |
| 13 | **XSS / prompt injection.** Token names are attacker-controlled; v1 escaped HTML on its own pages. | A malicious name could inject script into a page that renders JSON (combo tab). | Names/symbols are **sanitized at the source** (safe charset, length cap) and HTML-escaped; the combo tab renders with `textContent` only; links are built from the pair address only. | escape → sanitize + escape + textContent |
| 14 | **No risk-based sizing or daily loss limit.** Fixed US$ 50. | Bank risk not controlled. | CONS: size = 1.5% of bank ÷ 30% stop distance (≈5% of bank), daily loss limit 5%. LADDER: see below. | added |
| 15 | **No whale-exit.** | Holder dumps not acted on. | WHALE EXIT: RugCheck top holders refreshed every ~3 min for tokens in position; if a non-pool holder drops >8% of supply within ~5 min, exit at the next observed price. (Public Solana RPC `getTokenLargestAccounts` answers 429 without a key, so RugCheck is the source.) | added |
| 16 | **Only one strategy.** | Nothing to compare against. | **DIP** variant in parallel on the same buy signals: waits up to 6h for a 15% pullback from the post-signal high (skips if the price is below 50% of the signal price or liquidity left). Separate banks per variant. | added |

## Small-bank objective (André: "lucro muito alto em um capital pequeno")
- **LADDER profile**, US$ 100 per strategy: 30% of the trading bank per entry while under 3x, tapering linearly 30% → 6% from 3x to 10x,
  and from 10x the conservative rules (1.5% risk sizing, 2% liquidity cap, 5% daily loss). Max 3 open (6 at R3). Runner exits (stop −35%,
  25% at 3x, trailing 40% once +60%, 15% moonbag until −50% or 72h). At every 2x of the total, 33% of the new gains move to a **locked**
  bucket that is never traded. Config: `engine/ladder.json`.
- **CONS profile**, US$ 1,000 per strategy, kept for comparison.
- Metrics: bank multiple, max multiple, P(ruin) and median vs mean multiple from a bootstrap of the book's own trades through its sizing
  for 100 trades, P(≥10x), top-3 share of profit. No Sharpe.

## Remaining limitations
- Prices come from aggregators (DEX Screener / GeckoTerminal, cached up to ~60 s), not from the chain; real bots see faster prices.
- Impact uses a constant-product formula on the reported reserve (and a virtual-reserve estimate for the pump.fun curve); concentrated-liquidity pools can differ.
- PumpSwap/pump.fun fee tiers and the 0.002 SOL priority/tip are fixed assumptions.
- WHALE EXIT depends on RugCheck's top-20 holders refresh; a dump faster than ~3–5 min is caught by the stop, not by the whale rule.
- Monte Carlo ruin is sequential (one trade at a time) and needs ≥5 closed trades per book; correlation between concurrent positions is ignored.
- SEARCH still sees only the newest ~40 pools, the trending list and DEX Screener profiles/boosts; bonding-curve coins under US$ 4k reserve are skipped.
- JUDGE probabilities are rule scores, not calibrated yet.
