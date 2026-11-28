# Meme Desk (paper simulation)

Paper-only Solana memecoin desk. **No wallets, no private keys, no signing, no real orders.** Only public read-only APIs
(DEX Screener, GeckoTerminal, RugCheck, GoPlus).

Seats: SEARCH → FLOW → RISK → WHALE → LIQUIDITY → JUDGE (coded rules, 4 closed questions, fixed gate) → PAPER-EXEC.
v2: four books on the same signals — MOMO / DIP × CONS (US$1000) / LADDER (US$100, de-risking ladder in `engine/ladder.json`).
Data in `data/log/*.jsonl` (main, every 5 min); site + `desk.json` on the `gh-pages` branch. Audit: `AUDIT.md`.
