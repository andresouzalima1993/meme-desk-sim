# meme-desk-sim progress notes (paper only; no wallets/keys/orders)
- 21:57 BRT 27/11: started. APIs probed OK: DexScreener (profiles/boosts/tokens), GeckoTerminal new_pools, RugCheck /report, GoPlus solana token_security. pump.fun frontend API 404 (skip).
- Seats: SEARCH, FLOW, RISK, WHALE, LIQUIDITY, PAPER-EXEC + JUDGE (rules only, no LLM).
- 22:03 BRT: engine/apis.py + engine/desk.py written; first local full cycle OK (8 leads, 2 kills, 1 watch).
- 22:10 BRT: sitebuild.py (docs/ Desk/Pipeline/Calibration), runner.py (1-min marks, 5-min full cycle, 10-min publish), workflows loop.yml (desk-loop, self-dispatch) + watchdog.yml (*/30 cron). Next: create repo meme-desk-sim, enable Pages from main /docs, dispatch.
- 22:12 BRT: LIVE. Run 46091601386 (started 22:08 BRT) full cycles OK on GitHub; 2 paper entries (PUMPCHAN, MEMECARD). Pages live. Screenshots in shots/. Handoff-on-exit verified via cancel (successor auto-dispatched). Natural 5.5h handoff due ~03:40 BRT 28/11.
- Box must NOT run the engine locally anymore (state lives in repo; runner pushes). Use git pull to inspect.
- 22:25 BRT 27/11: ROUND 2 (audit + combo tab + aggressive profile). Plan: desk.py v2 = 4 books (MOMO/DIP x CONS $1000 / AGGR $100), GT 1-min OHLC fills (stop first, gap-through), DS+GT adverse price, RugCheck whale exit (public RPC getTokenLargestAccounts = 429), risk sizing + daily loss limit, shadow 24h outcomes with same exits, sample stats + ruin bootstrap, XSS sanitize, gh-pages publish (desk.json) + data on main every 5 min + SIGTERM flush. Reset banks (archive v1 logs to data/archive_v1/).
- 22:35 BRT: AUDIT.md written; v2 engine/site/runner tested in /tmp/mdtest. Next: disable loop, archive v1, push v2, gh-pages, re-enable.
