"""Builds the static dashboard (docs/) from data/. English, navy style, PAPER SIMULATION banner."""
import json, os, time, html, datetime as dt
from collections import Counter, defaultdict
import desk

ROOT, DATA = desk.ROOT, desk.DATA
OUT = os.path.join(ROOT, "docs")
BRT = desk.BRT
E = html.escape


def rd(kind):
    p = os.path.join(DATA, "log", kind + ".jsonl")
    if not os.path.exists(p):
        return []
    out = []
    for l in open(p):
        try:
            out.append(json.loads(l))
        except Exception:
            pass
    return out


def t2(ts):
    return dt.datetime.fromtimestamp(ts, BRT).strftime("%d/%m %H:%M")


def money(x, sign=False):
    if x is None:
        return "–"
    s = f"{x:+,.2f}" if sign else f"{x:,.2f}"
    return ("US$ " + s) if not sign else s.replace("+", "+US$ ").replace("-", "−US$ ")


def pct(x, d=1):
    return "–" if x is None else f"{x:+.{d}f}%"


def cls(x):
    return "" if x is None or abs(x) < 1e-9 else ("pos" if x > 0 else "neg")


def px(x):
    if not x:
        return "–"
    return f"{x:.3g}" if x < 1 else f"{x:,.4f}"


CSS = """
:root{--bg:#f3f5f8;--card:#fff;--navy:#0f1f4b;--muted:#6b7289;--line:#e5e8ef;--green:#128a4b;--red:#c63b3b;--amber:#9a6700}
*{box-sizing:border-box}body{margin:0;background:var(--bg);color:var(--navy);font-family:"Outfit","Segoe UI",system-ui,sans-serif;font-size:14px;line-height:1.5}
.banner{background:var(--navy);color:#fff;text-align:center;padding:8px 12px;font-weight:700;letter-spacing:.08em;font-size:12px;text-transform:uppercase}
.top{background:#fff;border-bottom:1px solid var(--line);padding:12px 24px;display:flex;flex-wrap:wrap;gap:10px;align-items:center}
.brand{font-weight:700;letter-spacing:.06em;text-transform:uppercase;font-size:14px}
.tabs{display:flex;gap:4px;margin-left:16px}.tabs a{padding:6px 14px;border-radius:8px;color:var(--muted);text-decoration:none;font-weight:600;font-size:13px}
.tabs a.on{background:var(--navy);color:#fff}.clock{margin-left:auto;color:var(--muted);font-size:12px}
.shell{max-width:1240px;margin:0 auto;padding:24px 24px 60px}
h2{font-size:13px;letter-spacing:.09em;text-transform:uppercase;margin:0 0 4px;font-weight:700}
.expl{color:var(--muted);font-size:12.5px;margin:0 0 12px}
.card{background:var(--card);border:1px solid var(--line);border-radius:10px;padding:18px 20px;margin-bottom:18px}
.kpis{display:grid;grid-template-columns:repeat(auto-fit,minmax(150px,1fr));gap:12px}
.kpi{border:1px solid var(--line);border-radius:8px;padding:10px 12px}.kpi .k{font-size:11px;color:var(--muted);text-transform:uppercase;letter-spacing:.06em}
.kpi .v{font-size:20px;font-weight:650;font-variant-numeric:tabular-nums}
table{width:100%;border-collapse:collapse;font-size:12.5px;font-variant-numeric:tabular-nums}
th{text-align:right;font-weight:600;color:var(--muted);font-size:11px;text-transform:uppercase;letter-spacing:.05em;border-bottom:1px solid var(--line);padding:6px 8px}
td{text-align:right;border-bottom:1px solid var(--line);padding:6px 8px;vertical-align:top}th.l,td.l{text-align:left}
.pos{color:var(--green)}.neg{color:var(--red)}.muted{color:var(--muted)}
.b{display:inline-block;font-size:10px;font-weight:700;letter-spacing:.06em;text-transform:uppercase;padding:2px 7px;border-radius:999px}
.b-buy{background:#e8f7ee;color:var(--green)}.b-pass{background:#eef0f4;color:#4b5568}.b-watch{background:#fff4d6;color:var(--amber)}.b-killed,.b-dead{background:#fdecec;color:var(--red)}.b-clean{background:#e8eef9;color:#2c5aa0}.b-missing{background:#eef0f4;color:#4b5568}
pre.report{background:#0f1f4b;color:#e9edf7;border-radius:8px;padding:14px 16px;font-size:12.5px;white-space:pre-wrap;margin:0}
.grid2{display:grid;grid-template-columns:1fr 1fr;gap:18px}@media(max-width:900px){.grid2{grid-template-columns:1fr}}
.funnel{display:flex;flex-wrap:wrap;gap:8px}.step{flex:1;min-width:120px;border:1px solid var(--line);border-radius:8px;padding:10px}.step .v{font-size:20px;font-weight:650}
.small{font-size:11.5px}.scroll{max-height:620px;overflow:auto}
.foot{color:var(--muted);font-size:11.5px;margin-top:12px}
a{color:#2c5aa0}
"""


def page(name, title, body, gen):
    tabs = "".join(f'<a href="{f}" class="{"on" if f == name else ""}">{t}</a>' for f, t in
                   (("index.html", "Desk"), ("pipeline.html", "Pipeline"), ("calibration.html", "Calibration")))
    return f"""<!doctype html><html lang="en"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">
<meta name="robots" content="noindex"><meta http-equiv="refresh" content="300"><title>Meme Desk (paper) · {title}</title><style>{CSS}</style></head><body>
<div class="banner">Paper simulation · no wallet, no keys, no real orders · public read-only data</div>
<div class="top"><span class="brand">Meme Desk · Solana</span><nav class="tabs">{tabs}</nav><span class="clock">Updated {gen} BRT · refreshes every 5 min</span></div>
<div class="shell">{body}
<div class="foot">Seats: SEARCH (DEX Screener, GeckoTerminal) · FLOW · RISK (RugCheck, GoPlus) · WHALE (RugCheck holders/insiders; smart-money wallets: missing) · LIQUIDITY · PAPER-EXEC · JUDGE (fixed coded rules, 4 closed questions). Probabilities are rule scores, not yet calibrated; see the Calibration tab. Times in BRT (UTC−3).</div></div></body></html>"""


def table(heads, rows, empty="Nothing yet."):
    if not rows:
        return f'<p class="muted small">{empty}</p>'
    h = "".join(f'<th class="{"l" if i < 1 or hd.startswith("·") else ""}">{hd.lstrip("·")}</th>' for i, hd in enumerate(heads))
    return f"<table><thead><tr>{h}</tr></thead><tbody>{''.join(rows)}</tbody></table>"


def badge(x):
    return f'<span class="b b-{E(str(x))}">{E(str(x))}</span>'


def desk_report(day, leads, risks, verds, trades, outs, s, eq):
    L = [l for l in leads if desk.brt_day(l["ts"]) == day]
    R = [r for r in risks if desk.brt_day(r["ts"]) == day and not r.get("recheck")]
    V = [v for v in verds if desk.brt_day(v["ts"]) == day]
    final = {}
    for v in V:
        final[v["lead"]] = v
    acts = Counter(v["action"] for v in final.values())
    kills = [r for r in R if r["status"] == "dead"]
    reasons = Counter(f.split(" (")[0].split(":")[0] if f.startswith("LP") else f.split(" ")[0] + " " + " ".join(f.split(" ")[1:3])
                      for r in kills for f in r["hard_fails"][:1])
    opened = [t for t in trades if t["type"] == "ENTRY" and desk.brt_day(t["ts"]) == day]
    closed = [t for t in trades if t["type"] == "CLOSE" and desk.brt_day(t["ts"]) == day]
    wins = sum(1 for t in closed if t["pnl"] > 0)
    rp = sum(t["pnl"] for t in closed)
    O = [o for o in outs if desk.brt_day(o["ts"] - 86400) == day]
    pc = [o for o in O if o["status"] in ("pass", "watch") and o.get("risk") == "clean"]
    kd = [o for o in O if o["status"] == "killed"]
    best = max(closed, key=lambda t: t["ret_pct"], default=None)
    worst = min(closed, key=lambda t: t["ret_pct"], default=None)
    lines = [f"DESK REPORT · {day} (BRT) · PAPER",
             f"SEARCH   leads {len(L)} (each with an on-chain reason)",
             f"RISK     checked {len(R)} · killed {len(kills)} · clean {sum(1 for r in R if r['status']=='clean')} · data missing {sum(1 for r in R if r['status']=='missing')}",
             "         top kill reasons: " + (", ".join(f"{k} ×{n}" for k, n in reasons.most_common(3)) or "none"),
             f"JUDGE    buy {acts.get('buy',0)} · watch {acts.get('watch',0)} · pass {acts.get('pass',0)} (final verdict per lead)",
             f"EXEC     entries {len(opened)} · closed {len(closed)} · wins {wins}/{len(closed)} · realized P&L {rp:+.2f} USD",
             f"         best {best['symbol']+' '+format(best['ret_pct'],'+.1f')+'%' if best else '–'} · worst {worst['symbol']+' '+format(worst['ret_pct'],'+.1f')+'%' if worst else '–'}",
             f"BANK     equity {eq:,.2f} USD · cash {s['cash']:,.2f} · open {len(s['positions'])}",
             f"24H      passed RISK-clean leads dead within 24h: {sum(1 for o in pc if o['dead'])}/{len(pc)} resolved"
             + f" · RISK-killed dead within 24h: {sum(1 for o in kd if o['dead'])}/{len(kd)}"]
    return "\n".join(lines)


def bucket(p):
    if p is None: return None
    return "0.90+" if p >= 0.9 else "0.80–0.89" if p >= 0.8 else "0.70–0.79" if p >= 0.7 else None


def calib(verds, trades, outs):
    closes = {t["lead"]: t for t in trades if t["type"] == "CLOSE"}
    out_by = {o["lead"]: o for o in outs}
    buys = {}
    for v in verds:
        if v["action"] == "buy":
            buys[v["lead"]] = v
    rows = []
    for b in ("0.70–0.79", "0.80–0.89", "0.90+"):
        ids = [k for k, v in buys.items() if bucket(v["buy_p"]) == b]
        cl = [closes[k] for k in ids if k in closes]
        o = [out_by[k] for k in ids if k in out_by]
        rows.append({"bucket": b, "signals": len(ids), "closed": len(cl), "wins": sum(1 for c in cl if c["pnl"] > 0),
                     "pnl": sum(c["pnl"] for c in cl), "o24": len(o), "green24": sum(1 for x in o if x["green"])})
    groups = {}
    for name, f in (("Pass · RISK-clean", lambda o: o["status"] == "pass" and o.get("risk") == "clean"),
                    ("Watch (never re-asked to buy)", lambda o: o["status"] == "watch"),
                    ("Killed by RISK", lambda o: o["status"] == "killed"),
                    ("Pass · RISK data missing", lambda o: o.get("risk") == "missing"),
                    ("Buy", lambda o: o["status"] == "buy")):
        g = [o for o in outs if f(o)]
        groups[name] = {"n": len(g), "green": sum(1 for o in g if o["green"]), "dead": sum(1 for o in g if o["dead"]),
                        "med": sorted(o["ret_24h_pct"] for o in g)[len(g) // 2] if g else None}
    return rows, groups


def build():
    os.makedirs(OUT, exist_ok=True)
    s = desk.load_state()
    leads, risks, verds, trades, outs, cycles = (rd(k) for k in desk.LOGS)
    nowt = time.time()
    gen = dt.datetime.fromtimestamp(nowt, BRT).strftime("%d/%m/%Y %H:%M")
    eq = desk.equity(s)
    start = desk.CFG["start_bank"]
    closes = [t for t in trades if t["type"] == "CLOSE"]
    realized = sum(t["pnl"] for t in closes)
    unreal = sum(desk.liq_value(p) - p["cost"] * (p["qty"] / p["qty0"]) for p in s["positions"].values())
    wins = sum(1 for t in closes if t["pnl"] > 0)
    eqs = [c.get("equity") for c in cycles if c.get("equity")] + [eq]
    peak, mdd = start, 0.0
    for e in eqs:
        peak = max(peak, e); mdd = max(mdd, 1 - e / peak)
    slip = sum(t["slippage_usd"] for t in closes); fees = sum(t["fees"] for t in closes)
    last = cycles[-1] if cycles else {}
    health_ok = last and nowt - last["ts"] < 900
    day = desk.brt_day(nowt)
    kp = [("Bank equity", money(eq), cls(eq - start)), ("Return", pct(100 * (eq / start - 1), 2), cls(eq - start)),
          ("Cash", money(s["cash"]), ""), ("Realized P&L", money(realized, True), cls(realized)),
          ("Unrealized P&L", money(unreal, True), cls(unreal)), ("Win rate", f"{100*wins/len(closes):.0f}% ({wins}/{len(closes)})" if closes else "– (0 closed)", ""),
          ("Max drawdown", f"{-100*mdd:.1f}%" if mdd else "0.0%", "neg" if mdd else ""), ("Open / max", f"{len(s['positions'])}/{desk.CFG['max_open']}", "")]
    kpis = "".join(f'<div class="kpi"><div class="k">{k}</div><div class="v {c}">{v}</div></div>' for k, v, c in kp)
    prow = []
    for tok, p in sorted(s["positions"].items(), key=lambda x: x[1]["entry_ts"]):
        r = p["last_price"] / p["entry_mark"] - 1
        u = desk.liq_value(p) - p["cost"] * (p["qty"] / p["qty0"])
        stop = max(p["entry_mark"] * (1 + desk.CFG["hard_stop"]), p["peak"] * (1 - desk.CFG["trail_pct"]) if p["peak"] >= p["entry_mark"] * (1 + desk.CFG["trail_arm"]) else 0)
        prow.append(f'<tr><td class="l"><a href="https://dexscreener.com/solana/{E(p["pair"] or tok)}">{E(p["symbol"])}</a></td><td>{t2(p["entry_ts"])}</td><td>{px(p["entry_fill"])}</td>'
                    f'<td>{px(p["last_price"])}</td><td class="{cls(r)}">{pct(100*r)}</td><td class="{cls(u)}">{money(u, True)}</td><td>{pct(100*(p["peak"]/p["entry_mark"]-1))}</td>'
                    f'<td>{px(stop)}</td><td>{p["tp_done"]}/2</td><td>{(nowt-p["entry_ts"])/3600:.1f}h</td><td>{p["buy_p"]:.2f}</td></tr>')
    for tok, q in s["pending"].items():
        prow.append(f'<tr><td class="l">{E(q["symbol"])}</td><td colspan="10" class="l muted">pending entry at next observed price (signal {t2(q["signal_ts"])})</td></tr>')
    trow = []
    for t in reversed(closes[-40:]):
        trow.append(f'<tr><td class="l">{E(t["symbol"])}</td><td>{t2(t["entry_ts"])}</td><td>{t2(t["ts"])}</td><td>{t["hold_h"]:.1f}h</td><td class="l">{E(t["reason"])}</td>'
                    f'<td class="{cls(t["ret_pct"])}">{pct(t["ret_pct"])}</td><td class="{cls(t["pnl"])}">{money(t["pnl"], True)}</td><td>{t["fees"]:.2f}</td><td>{t["slippage_usd"]:.2f}</td><td>{pct(t["peak_ret_pct"])}</td><td>{t["buy_p"]:.2f}</td></tr>')
    rep = desk_report(day, leads, risks, verds, trades, outs, s, eq)
    prev = dt.datetime.fromtimestamp(nowt - 86400, BRT).strftime("%Y-%m-%d")
    rep_prev = desk_report(prev, leads, risks, verds, trades, outs, s, eq) if any(desk.brt_day(l["ts"]) == prev for l in leads) else ""
    api = last.get("api", {})
    apirows = "".join(f'<tr><td class="l">{E(h)}</td><td>{v["ok"]}</td><td>{v["fail"]}</td><td class="l">{E(v.get("last_error") or "")}</td></tr>' for h, v in api.items())
    body = f"""
<div class="card"><h2>Bank</h2><p class="expl">Paper bank started at US$ 1,000. Fixed US$ 50 per trade, at most {desk.CFG['max_open']} open positions; JUDGE confidence never changes size. Equity marks open positions at what a sale would fetch now (after price impact, DEX fee and network fee). Drawdown is measured on equity sampled every 5 minutes.</p><div class="kpis">{kpis}</div>
<p class="expl" style="margin-top:10px">Costs paid on closed trades: fees US$ {fees:.2f} · slippage US$ {slip:.2f}. Desk running since {t2(s.get('started', nowt))} BRT.</p></div>
<div class="card"><h2>Open positions</h2><p class="expl">Entry fill = first price observed after the signal plus modeled price impact and 0.5% latency slippage. Exits: hard stop −30%, take 1/3 at +50% and 1/3 at +100%, trailing stop 25% below the peak once +20% is reached, time stop 24h (12h if it never reached +10%). If liquidity vanishes the position is booked at −100% (rug).</p>
{table(["Token","Entry","Entry fill","Last","Return","Unrealized P&L","Peak","Stop","TPs","Age","Buy p"], prow, "No open positions.")}</div>
<div class="grid2"><div class="card"><h2>Today's desk report</h2><p class="expl">Same format every day; the BRT day closes at midnight.</p><pre class="report">{E(rep)}</pre>{('<p class="expl" style="margin-top:10px">Yesterday</p><pre class="report">'+E(rep_prev)+'</pre>') if rep_prev else ''}</div>
<div class="card"><h2>Runner health</h2><p class="expl">GitHub Actions loop: full SEARCH→RISK→JUDGE cycle every 5 minutes, position marks every minute, publish every 10 minutes.</p>
<p><b class="{'pos' if health_ok else 'neg'}">{'Healthy' if health_ok else 'Stale'}</b> · last full cycle {t2(last['ts']) if last else '–'} BRT ({last.get('secs','–')} s) · {len(cycles)} cycles logged</p>
{table(["Source","OK","Failed","·Last error"], [apirows] if apirows else [], "No API stats yet.")}</div></div>
<div class="card"><h2>Recent trades</h2><p class="expl">Closed paper trades. Realized P&L is after DEX fees, network/priority fees and slippage.</p>
{table(["Token","Entry","Exit","Hold","·Exit reason","Return","Realized P&L","Fees $","Slippage $","Peak","Buy p"], trow, "No closed trades yet.")}</div>"""
    open(os.path.join(OUT, "index.html"), "w").write(page("index.html", "Desk", body, gen))

    # ---------- Pipeline ----------
    def funnel(ts0):
        C = [c for c in cycles if c["ts"] >= ts0]
        V = [v for v in verds if v["ts"] >= ts0]
        fin = {}
        for v in V: fin[v["lead"]] = v
        a = Counter(v["action"] for v in fin.values())
        R = [r for r in risks if r["ts"] >= ts0 and not r.get("recheck")]
        return [("Pools/tokens seen", sum(c.get("raw", 0) for c in C)), ("Enriched", sum(c.get("enriched", 0) for c in C)),
                ("Leads", sum(1 for l in leads if l["ts"] >= ts0)), ("RISK clean", sum(1 for r in R if r["status"] == "clean")),
                ("RISK killed", sum(1 for r in R if r["status"] == "dead")), ("Watch", a.get("watch", 0)),
                ("Buy", a.get("buy", 0)), ("Pass", a.get("pass", 0)), ("Entries", sum(1 for t in trades if t["type"] == "ENTRY" and t["ts"] >= ts0))]
    d0 = dt.datetime.fromtimestamp(nowt, BRT).replace(hour=0, minute=0, second=0, microsecond=0).timestamp()
    fn = lambda st: "".join(f'<div class="step"><div class="k small muted">{k}</div><div class="v">{v:,}</div></div>' for k, v in st)
    kr = Counter(f for r in risks if r["status"] == "dead" for f in r["hard_fails"])
    krows = [f'<tr><td class="l">{E(k)}</td><td>{n}</td></tr>' for k, n in kr.most_common(15)]
    lead_by = {l["id"]: l for l in leads}
    vrows = []
    for v in reversed(verds[-150:]):
        l = lead_by.get(v["lead"], {})
        hf = "; ".join(v["dossier"]["risk"].get("hard_fails", []))
        vrows.append(f'<tr><td class="l">{t2(v["ts"])}</td><td class="l"><a href="{E(l.get("url") or "#")}">{E(v["symbol"])}</a>{" ↻" if v.get("recheck") else ""}</td>'
                     f'<td class="l small">{E(" · ".join(v["dossier"]["lead"]["reasons"]))}</td><td class="l">{badge("killed" if v["risk"]=="dead" else v["risk"])}<div class="small neg">{E(hf)}</div></td>'
                     f'<td>{v["organic"]} {v["organic_p"]:.2f}</td><td>{v["late"]} {v["late_p"]:.2f}</td><td>{v["exit_risk"]}</td>'
                     f'<td class="l">{badge(v["action"])} {v["action_p"]:.2f}</td><td class="l small muted">{E(v["why"])}{(" · " + E(v["exec"])) if v.get("exec") else ""}</td></tr>')
    orows = [f'<tr><td class="l">{t2(o["ts"])}</td><td class="l">{E(o["symbol"])}</td><td class="l">{badge(o["status"])}</td><td class="l">{E(str(o.get("risk")))}</td><td class="{cls(o["ret_24h_pct"])}">{pct(o["ret_24h_pct"])}</td><td>{"yes" if o["dead"] else "no"}</td></tr>' for o in reversed(outs[-60:])]
    body = f"""
<div class="card"><h2>Leads funnel · today (BRT)</h2><p class="expl">SEARCH scans new and trending Solana pools every 5 minutes. A pool becomes a lead only with an on-chain reason (buy/sell imbalance, volume jump, unique-buyer surge) and at least US$ 4k of pool reserve, age ≤ 72h, market cap ≤ US$ 20M. Each lead then goes to RISK (one hard fail = dead) and to the JUDGE.</p><div class="funnel">{fn(funnel(d0))}</div>
<p class="expl" style="margin:14px 0 6px">Since start</p><div class="funnel">{fn(funnel(0))}</div></div>
<div class="grid2"><div class="card"><h2>RISK kill reasons</h2><p class="expl">Hard fails: mint or freeze authority active, transfer fee/hook, LP &lt; 90% locked or burned, top-10 holders &gt; 35% (pool and locker accounts excluded), dev wallet &gt; 5%, RugCheck "danger" flags, GoPlus honeypot flags.</p>{table(["·Reason","Leads"], krows, "No kills yet.")}</div>
<div class="card"><h2>24h outcomes</h2><p class="expl">Every lead is re-priced 24h after it was found, whatever the verdict, to check what the desk missed or avoided. Dead = liquidity under US$ 1k or price −90%.</p><div class="scroll" style="max-height:340px">{table(["Checked","·Token","·Verdict","·RISK","24h return","Dead"], orows, "First outcomes arrive 24h after the first leads.")}</div></div></div>
<div class="card"><h2>Verdict log</h2><p class="expl">JUDGE answers four closed questions from a facts-only dossier (missing fields stay "missing"): organic (yes/no + probability), late (yes/no + probability), exit risk (1–5), action (buy/watch/pass + probability). Fixed gate: buy p ≥ 0.70, organic yes with p ≥ 0.65, late = no, exit risk ≤ 3. Watch is re-asked once after 30 minutes (↻). Latest 150.</p>
<div class="scroll">{table(["Time","·Token","·On-chain reason","·RISK","Organic","Late","Exit risk","·Action","·Why"], vrows)}</div></div>"""
    open(os.path.join(OUT, "pipeline.html"), "w").write(page("pipeline.html", "Pipeline", body, gen))

    # ---------- Calibration ----------
    rows, groups = calib(verds, trades, outs)
    crow = [f'<tr><td class="l">{r["bucket"]}</td><td>{r["signals"]}</td><td>{r["closed"]}</td><td>{(str(round(100*r["wins"]/r["closed"]))+"%") if r["closed"] else "–"}</td>'
            f'<td class="{cls(r["pnl"])}">{money(r["pnl"], True) if r["closed"] else "–"}</td><td>{r["o24"]}</td><td>{(str(round(100*r["green24"]/r["o24"]))+"%") if r["o24"] else "–"}</td></tr>' for r in rows]
    grow = [f'<tr><td class="l">{k}</td><td>{g["n"]}</td><td>{(str(round(100*g["green"]/g["n"]))+"%") if g["n"] else "–"}</td><td>{(str(round(100*g["dead"]/g["n"]))+"%") if g["n"] else "–"}</td><td>{pct(g["med"])}</td></tr>' for k, g in groups.items()]
    # all verdicts by buy-p decile vs 24h green
    by = defaultdict(lambda: [0, 0])
    vb = {}
    for v in verds: vb[v["lead"]] = v["buy_p"]
    for o in outs:
        p = vb.get(o["lead"])
        if p is None: continue
        k = f"{min(0.9, int(p * 10) / 10):.1f}–{min(1.0, int(p * 10) / 10 + 0.1):.1f}"
        by[k][0] += 1; by[k][1] += o["green"]
    brow = [f'<tr><td class="l">{k}</td><td>{n}</td><td>{100*g/n:.0f}%</td></tr>' for k, (n, g) in sorted(by.items())]
    wk = rd("calibration_weekly")
    wrow = [f'<tr><td class="l">{w["week"]}</td><td class="l small">{E(" · ".join(f"{r["bucket"]}: {r["wins"]}/{r["closed"]}" for r in w["rows"]))}</td><td class="l small">{E(" · ".join(f"{k}: {g["green"]}/{g["n"]} green" for k, g in w["groups"].items()))}</td></tr>' for w in reversed(wk)]
    body = f"""
<div class="card"><h2>Buy confidence vs results</h2><p class="expl">If the JUDGE is well calibrated, buys in the 0.80–0.89 bucket should win about 80–89% of the time. Win rate = closed paper trades with positive realized P&L. "Green 24h" = price above the lead price 24h later. Few samples = no conclusion yet.</p>
{table(["Buy p bucket","Buy signals","Closed trades","Win rate","Realized P&L","24h checked","Green 24h"], crow)}</div>
<div class="grid2"><div class="card"><h2>What the desk turned down</h2><p class="expl">The post's key check: leads that were passed while RISK-clean but died within 24h (good passes), and passes that went green (missed moves).</p>{table(["Group","Resolved","Green 24h","Dead 24h","Median 24h"], grow)}</div>
<div class="card"><h2>All verdicts by buy p</h2><p class="expl">Share of leads green 24h later, by the JUDGE's buy probability. A useful score rises from top to bottom.</p>{table(["Buy p","Leads","Green 24h"], brow, "Waiting for the first 24h outcomes.")}</div></div>
<div class="card"><h2>Sunday snapshots</h2><p class="expl">Frozen every Sunday at the last cycle before midnight BRT, so the weekly calibration can be compared week to week.</p>{table(["Week","·Buy buckets (wins/closed)","·Groups"], wrow, "First snapshot on Sunday.")}</div>"""
    open(os.path.join(OUT, "calibration.html"), "w").write(page("calibration.html", "Calibration", body, gen))
    # Sunday snapshot (BRT): once per Sunday, after 23:00
    d = dt.datetime.fromtimestamp(nowt, BRT)
    wkid = d.strftime("%Y-%m-%d")
    if d.weekday() == 6 and d.hour == 23 and not any(w["week"] == wkid for w in wk):
        desk.log("calibration_weekly", {"week": wkid, "ts": nowt, "rows": rows, "groups": groups})
    open(os.path.join(OUT, ".nojekyll"), "w").close()
    open(os.path.join(OUT, "robots.txt"), "w").write("User-agent: *\nDisallow: /\n")
    for fn_ in os.listdir(OUT):
        if fn_.endswith(".html"):
            assert "constellation" not in open(os.path.join(OUT, fn_)).read().lower()


if __name__ == "__main__":
    build()
