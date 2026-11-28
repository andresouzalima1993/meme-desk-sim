# Meme Desk (paper simulation)

Paper-only Solana memecoin desk. **No wallets, no private keys, no signing, no real orders.** Only public read-only APIs
(DEX Screener, GeckoTerminal, RugCheck, GoPlus).

Seats: SEARCH → FLOW → RISK → WHALE → LIQUIDITY → JUDGE (coded rules, 4 closed questions, fixed gate) → PAPER-EXEC.
Logs in `data/log/*.jsonl`, dashboard in `docs/` (GitHub Pages). Runner: `.github/workflows/loop.yml` + watchdog.
