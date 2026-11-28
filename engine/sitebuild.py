"""Builds the static dashboard (docs/) from data/. English, navy style, PAPER SIMULATION banner."""
import json, os, time, html, datetime as dt
from collections import Counter, defaultdict
import desk, stats, ledger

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
<div class="foot">Four paper books on the same leads: MOMO (enter after the verdict) and DIP (enter after a 15% pullback), each with CONS (US$ 1,000, 1.5% risk sizing) and LADDER (US$ 100, aggressive then de-risking). Seats: SEARCH (DEX Screener, GeckoTerminal) · FLOW · RISK (RugCheck, GoPlus) · WHALE (RugCheck holders/insiders; smart-money wallets: missing) · LIQUIDITY · PAPER-EXEC · JUDGE (fixed coded rules, 4 closed questions). Probabilities are rule scores, not yet calibrated; see the Calibration tab. Times in BRT (UTC−3).</div></div></body></html>"""


def table(heads, rows, empty="Nothing yet."):
    if not rows:
        return f'<p class="muted small">{empty}</p>'
    h = "".join(f'<th class="{"l" if i < 1 or hd.startswith("·") else ""}">{hd.lstrip("·")}</th>' for i, hd in enumerate(heads))
    return f"<table><thead><tr>{h}</tr></thead><tbody>{''.join(rows)}</tbody></table>"


def badge(x):
    return f'<span class="b b-{E(str(x))}">{E(str(x))}</span>'


def bucket(p):
    if p is None: return None
    return "0.90+" if p >= 0.9 else "0.80–0.89" if p >= 0.8 else "0.70–0.79" if p >= 0.7 else None


def calib(verds, trades, outs):
    closes = {t["lead"]: t for t in trades if t["type"] == "CLOSE" and t.get("book") == "MOMO-CONS"}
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
                     "pnl": sum(c["pnl"] for c in cl), "o24": len(o), "green24": sum(1 for x in o if (x.get("shadow_cons_pct") or -1) > 0)})
    groups = {}
    for name, f in (("Pass · RISK-clean", lambda o: o["status"] == "pass" and o.get("risk") == "clean"),
                    ("Watch (never re-asked to buy)", lambda o: o["status"] == "watch"),
                    ("Killed by RISK", lambda o: o["status"] == "killed"),
                    ("Pass · RISK data missing", lambda o: o.get("risk") == "missing"),
                    ("Buy", lambda o: o["status"] == "buy")):
        g = [o for o in outs if f(o)]
        sh = sorted(o["shadow_cons_pct"] for o in g if o.get("shadow_cons_pct") is not None)
        groups[name] = {"n": len(g), "green": sum(1 for o in g if (o.get("shadow_cons_pct") or -1) > 0), "dead": sum(1 for o in g if o["dead"]),
                        "med": sh[len(sh) // 2] if sh else None}
    return rows, groups


def book_closes(trades, name):
    return [t for t in trades if t["type"] == "CLOSE" and t.get("book") == name]


def desk_report(day, leads, risks, verds, trades, outs, s):
    L = [l for l in leads if desk.brt_day(l["ts"]) == day]
    R = [r for r in risks if desk.brt_day(r["ts"]) == day and not r.get("recheck")]
    final = {}
    for v in verds:
        if desk.brt_day(v["ts"]) == day:
            final[v["lead"]] = v
    acts = Counter(v["action"] for v in final.values())
    kills = [x for x in R if x["status"] == "dead"]
    n_clean = len([x for x in R if x["status"] == "clean"])
    n_missing = len([x for x in R if x["status"] == "missing"])
    reasons = Counter((f.split(" (")[0] if f.startswith("LP") else f.split(":")[0] if ":" in f else " ".join(f.split(" ")[:3])) for r in kills for f in r["hard_fails"][:1])
    O = [o for o in outs if desk.brt_day(o["ts"] - 86400) == day]
    pc = [o for o in O if o["status"] in ("pass", "watch") and o.get("risk") == "clean"]
    kd = [o for o in O if o["status"] == "killed"]
    lines = [f"DESK REPORT · {day} (BRT) · PAPER",
             f"SEARCH   leads {len(L)} (each with an on-chain reason)",
             f"RISK     checked {len(R)} · killed {len(kills)} · clean {n_clean} · data missing {n_missing}",
             "         top kill reasons: " + (", ".join(f"{k} ×{n}" for k, n in reasons.most_common(3)) or "none"),
             f"JUDGE    buy {acts.get('buy',0)} · watch {acts.get('watch',0)} · pass {acts.get('pass',0)} (final verdict per lead)"]
    for b in sorted(s["books"].values(), key=lambda b: b["name"] != "MAIN"):
        ent = sum(1 for t in trades if t["type"] == "ENTRY" and t.get("book") == b["name"] and desk.brt_day(t["ts"]) == day)
        cl = [t for t in book_closes(trades, b["name"]) if desk.brt_day(t["ts"]) == day]
        r = desk.rules_for(b, s)
        lines.append(f"{(b['name'] if b['name'] != 'MAIN' else 'MAIN DESK'):<12} entries {ent} · closed {len(cl)} · wins {sum(1 for t in cl if t['pnl']>0)} · realized {sum(t['pnl'] for t in cl):+.2f} · total {r['eq']+b['locked']:,.2f} ({r['multiple']:.2f}x){' · HALTED' if b['halted'] else ''}")
    lines.append(f"24H      passed RISK-clean leads dead within 24h: {sum(1 for o in pc if o['dead'])}/{len(pc)} · RISK-killed dead: {sum(1 for o in kd if o['dead'])}/{len(kd)}")
    return "\n".join(lines)


def book_series(cycles, name, start):
    """[(ts, total)] from cycle snapshots (total = trading bank at liquidation value + locked)."""
    out = [(c["ts"], c["books"][name]["eq"] + c["books"][name]["locked"]) for c in cycles if c.get("books", {}).get(name)]
    return out


def daily_table(series, closes, start, started_ts, now_total, nowt):
    days = []
    cur = desk.brt_day(started_ts)
    end_day = desk.brt_day(nowt)
    prev_end = start
    d = dt.datetime.strptime(cur, "%Y-%m-%d")
    while True:
        ds = d.strftime("%Y-%m-%d")
        pts = [v for t, v in series if desk.brt_day(t) == ds]
        end = now_total if ds == end_day else (pts[-1] if pts else prev_end)
        cl = [c for c in closes if desk.brt_day(c["ts"]) == ds]
        w = sum(1 for c in cl if c["pnl"] > 0)
        days.append({"date": ds, "start_eq": prev_end, "end_eq": end, "pnl": end - prev_end, "pnl_pct": 100 * (end / prev_end - 1) if prev_end else 0,
                     "nav": end / start, "trades": len(cl), "win_rate": (w / len(cl)) if cl else None, "open_day": ds == end_day})
        prev_end = end
        if ds >= end_day:
            break
        d += dt.timedelta(days=1)
    return days


def svg_curve(lines, w=1100, h=220):
    """lines: [(label, color, [(ts, nav)])] -> inline SVG, NAV axis."""
    pts = [p for _, _, ps in lines for p in ps]
    if len(pts) < 2:
        return '<p class="muted small">The equity curve appears after a few cycles.</p>'
    t0, t1 = min(p[0] for p in pts), max(p[0] for p in pts)
    lo, hi = min(min(p[1] for p in pts), 1.0), max(max(p[1] for p in pts), 1.0)
    pad = (hi - lo) * 0.1 or 0.01; lo -= pad; hi += pad
    X = lambda t: 50 + (w - 60) * ((t - t0) / ((t1 - t0) or 1))
    Y = lambda v: 10 + (h - 40) * (1 - (v - lo) / (hi - lo))
    o = [f'<svg viewBox="0 0 {w} {h}" width="100%" height="{h}" preserveAspectRatio="none" style="display:block">']
    for v in (lo + pad, 1.0, hi - pad):
        o.append(f'<line x1="50" x2="{w-10}" y1="{Y(v):.1f}" y2="{Y(v):.1f}" stroke="#e5e8ef"/><text x="44" y="{Y(v)+4:.1f}" text-anchor="end" font-size="11" fill="#6b7289">{v:.3f}</text>')
    for lab, col, ps in lines:
        if len(ps) > 1:
            step = max(1, len(ps) // 400)
            sel = ps[::step] + [ps[-1]]
            o.append(f'<polyline fill="none" stroke="{col}" stroke-width="2" points="{" ".join(f"{X(t):.1f},{Y(v):.1f}" for t, v in sel)}"/>')
    o.append(f'<text x="50" y="{h-8}" font-size="11" fill="#6b7289">{t2(t0)}</text><text x="{w-10}" y="{h-8}" text-anchor="end" font-size="11" fill="#6b7289">{t2(t1)} BRT</text></svg>')
    leg = "".join(f'<span style="margin-right:14px"><i style="display:inline-block;width:10px;height:10px;border-radius:2px;background:{c};margin-right:5px"></i>{E(l)}</span>' for l, c, _ in lines)
    return "".join(o) + f'<div class="small muted" style="margin-top:6px">{leg}</div>'


COLORS = {"MAIN": "#0f1f4b", "MOMO-CONS": "#9aa3b5", "MOMO-LADDER": "#0f1f4b", "MOMO-LADDER": "#1b7a78", "DIP-CONS": "#5a4fbf", "DIP-LADDER": "#c27c0e"}


def book_summary(s, b, trades, cycles):
    r = desk.rules_for(b, s)
    cl = book_closes(trades, b["name"])
    st = stats.trade_stats(cl)
    total = r["eq"] + b["locked"]
    unreal = sum(desk.liq_value(p, s) - p["cost"] * (p["qty"] / p["qty0"]) for p in b["positions"].values())
    series = [c["books"][b["name"]]["eq"] + c["books"][b["name"]]["locked"] for c in cycles if c.get("books", {}).get(b["name"])] + [total]
    pk, mdd = b["start"], 0.0
    for e in series:
        pk = max(pk, e); mdd = max(mdd, 1 - e / pk)
    nxt = None
    if desk.prof_of(b["name"]) == "LADDER":
        nxt = b["next_lock"]
    size_now = (r["eq"] * r["frac"]) if r.get("sizing") == "frac" else r["eq"] * r["risk_pct"] / r["stop_dist"]
    ser = book_series(cycles, b["name"], b["start"])
    started = b.get("started", s.get("started", time.time()))
    nowt = time.time()
    daily = daily_table(ser, cl, b["start"], started, total, nowt)
    today = daily[-1]
    tday = desk.brt_day(nowt)
    trades_today = sum(1 for t in trades if t["type"] == "ENTRY" and t.get("book") == b["name"] and desk.brt_day(t["ts"]) == tday)
    curve = [(started, 1.0)] + [(t, v / b["start"]) for t, v in ser] + [(nowt, total / b["start"])]
    return {"daily": daily, "curve": curve[::max(1, len(curve) // 400)] + [curve[-1]], "today_pnl": today["pnl"], "today_pct": today["pnl_pct"],
            "live_pnl": total - b["start"], "nav": total / b["start"], "trades_today": trades_today, "closes_today": today["trades"],
            "name": b["name"], "strategy": desk.strat_of(b["name"]), "profile": desk.prof_of(b["name"]), "main": b["name"] == "MAIN", "start": b["start"],
            "trading": r["eq"], "cash": b["cash"], "locked": b["locked"], "total": total, "multiple": total / b["start"],
            "max_multiple": max(b.get("max_total", b["start"]), total) / b["start"], "return_pct": 100 * (total / b["start"] - 1),
            "realized": sum(t["pnl"] for t in cl), "unrealized": unreal, "max_dd_pct": 100 * mdd, "open": len(b["positions"]),
            "pending": len(b["pending"]) + len(b["dipwatch"]), "rung": r["rung"], "size_now_usd": size_now,
            "size_now_pct": 100 * size_now / r["eq"] if r["eq"] > 0 else 0, "max_open": r["max_open"], "daily_loss_pct": 100 * r["daily_loss"],
            "halted": b["halted"], "ruined": b["ruined"], "next_lock": nxt, "stats": st, "ruin": stats.ruin_mc(b["name"], cl),
            "gas_usd_per_swap": desk.gas_usd(s)}


def f2(x, d=2):
    return "–" if x is None else f"{x:,.{d}f}"


def build():
    os.makedirs(OUT, exist_ok=True)
    s = desk.load_state()
    leads, risks, verds, trades, outs, cycles = (rd(k) for k in desk.LOGS)
    nowt = time.time()
    gen = dt.datetime.fromtimestamp(nowt, BRT).strftime("%d/%m/%Y %H:%M")
    day = desk.brt_day(nowt)
    B = [book_summary(s, b, trades, cycles) for b in sorted(s["books"].values(), key=lambda b: b["name"] != "MAIN")]
    last = cycles[-1] if cycles else {}
    health_ok = bool(last) and nowt - last["ts"] < 900
    rows = []
    for x in B:
        st = x["stats"]
        rows.append(f'<tr><td class="l"><b>{x["name"]}</b></td><td>{money(x["start"])}</td><td>{money(x["trading"])}</td><td>{money(x["locked"])}</td>'
                    f'<td class="{cls(x["multiple"]-1)}"><b>{x["multiple"]:.2f}x</b></td><td>{x["max_multiple"]:.2f}x</td><td class="{cls(x["realized"])}">{money(x["realized"], True)}</td>'
                    f'<td class="{cls(x["unrealized"])}">{money(x["unrealized"], True)}</td><td class="{"neg" if x["max_dd_pct"] else ""}">{-x["max_dd_pct"]:.1f}%</td>'
                    f'<td>{st["n"]}</td><td>{(str(round(100*st["win_rate"]))+"%") if st["n"] else "–"}</td><td>{pct(st.get("median_ret_pct"))}</td>'
                    f'<td>{x["open"]}/{x["max_open"]}{(" +"+str(x["pending"])+" waiting") if x["pending"] else ""}</td>'
                    f'<td class="l small">{E(x["rung"])} · {x["size_now_pct"]:.1f}% ({money(x["size_now_usd"])}){" · <b class=neg>HALTED</b>" if x["halted"] else ""}{" · <b class=neg>RUINED</b>" if x["ruined"] else ""}</td></tr>')
    grow = []
    for x in B:
        st, ru = x["stats"], x["ruin"]
        grow.append(f'<tr><td class="l"><b>{x["name"]}</b></td><td>{st["n"]}</td><td>{pct(st.get("mean_ret_pct"))}</td><td>{pct(st.get("median_ret_pct"))}</td>'
                    f'<td>{(str(round(100*st["top3_share"]))+"%") if st.get("top3_share") is not None else "–"}</td>'
                    f'<td>{(money(st["ci90_mean_pnl"][0], True)+" … "+money(st["ci90_mean_pnl"][1], True)) if st["n"] else "–"}</td>'
                    f'<td>{(str(round(100*ru["p_ruin"]))+"%") if ru["ok"] else "–"}</td><td>{(f2(ru["median_x"])+"x / "+f2(ru["mean_x"])+"x") if ru["ok"] else "–"}</td>'
                    f'<td>{(str(round(100*ru["p_10x"]))+"%") if ru["ok"] else "–"}</td><td class="l small">{E(st["verdict"] if st["n"] else ru.get("why","no closed trades yet"))}</td></tr>')
    lad = "".join(f'<tr><td class="l">{E(r["name"])}</td><td>{r["from_x"]}x–{(str(r["to_x"])+"x") if r["to_x"] else "∞"}</td>'
                  f'<td class="l">{(str(int(100*r["frac_start"]))+"% → "+str(int(100*r["frac_end"]))+"% of trading bank") if r.get("frac_start") is not None else "risk 1.5% of bank ÷ 30% stop distance (≈5%)"}</td>'
                  f'<td>{r["max_open"]}</td><td>{int(100*r["daily_loss"])}%</td><td class="l">{"runner exits" if r["exits"]=="RUNNER" else "conservative exits"}</td></tr>' for r in desk.LADDER["rungs"])
    prow = []
    for b in s["books"].values():
        for tok, p in sorted(b["positions"].items(), key=lambda x: x[1]["entry_ts"]):
            lv = desk.liq_value(p, s); u = lv - p["cost"] * (p["qty"] / p["qty0"])
            rr = p["last_price"] / p["entry_mark"] - 1
            prow.append(f'<tr><td class="l">{b["name"]}</td><td class="l"><a href="https://dexscreener.com/solana/{E(p["pair"] or tok)}">{E(p["symbol"])}</a></td><td>{t2(p["entry_ts"])}</td><td>{money(p["size"])}</td>'
                        f'<td>{px(p["entry_fill"])}</td><td>{px(p["last_price"])}</td><td class="{cls(rr)}">{pct(100*rr)}</td><td>{money(lv)}</td><td class="{cls(u)}">{money(u, True)}</td>'
                        f'<td>{pct(100*(p["peak"]/p["entry_mark"]-1))}</td><td>{"moonbag" if p["moon_only"] else str(p["tp_done"])+" TP"}</td><td>{(nowt-p["entry_ts"])/3600:.1f}h</td></tr>')
        for tok, w in b["dipwatch"].items():
            prow.append(f'<tr><td class="l">{b["name"]}</td><td class="l muted">{E(tok[:6])}…</td><td colspan="10" class="l muted small">waiting for −15% from high {px(w["high"])} (expires {t2(w["expire"])})</td></tr>')
    prow_main = [r for r in prow if r.startswith('<tr><td class="l">MAIN</td>')]
    trow = []
    for t in reversed([t for t in trades if t["type"] == "CLOSE"][-50:]):
        trow.append(f'<tr><td class="l">{E(t.get("book",""))}</td><td class="l">{E(t["symbol"])}</td><td>{t2(t["entry_ts"])}</td><td>{t2(t["ts"])}</td><td>{t["hold_h"]:.1f}h</td><td class="l small">{E(t["reason"])}</td>'
                    f'<td>{money(t["cost"])}</td><td class="{cls(t["ret_pct"])}">{pct(t["ret_pct"])}</td><td class="{cls(t["pnl"])}">{money(t["pnl"], True)}</td><td>{t["fees"]:.2f}</td><td>{t["slippage_usd"]:.2f}</td><td>{pct(t["peak_ret_pct"])}</td></tr>')
    trow_main = [r for r in trow if r.startswith('<tr><td class="l">MAIN</td>')]
    rep = desk_report(day, leads, risks, verds, trades, outs, s)
    api = last.get("api", {})
    apirows = [f'<tr><td class="l">{E(h)}</td><td>{v["ok"]}</td><td>{v["fail"]}</td><td class="l">{E(v.get("last_error") or "")}</td></tr>' for h, v in api.items()]
    g = desk.gas_usd(s)
    def cards(x):
        k = [("Starting capital", money(x["start"]), ""), ("Current equity", money(x["total"]), cls(x["live_pnl"])),
             ("Live P&L", f'{money(x["live_pnl"], True)} ({pct(x["return_pct"], 2)})', cls(x["live_pnl"])),
             ("Today's P&L", f'{money(x["today_pnl"], True)} ({pct(x["today_pct"], 2)})', cls(x["today_pnl"])),
             ("Realized P&L", money(x["realized"], True), cls(x["realized"])), ("Unrealized P&L", money(x["unrealized"], True), cls(x["unrealized"])),
             ("NAV per unit", f'{x["nav"]:.4f}', cls(x["nav"] - 1)), ("Locked profits", money(x["locked"]) if x["profile"] == "LADDER" else "n/a", ""),
             ("Max drawdown", f'{-x["max_dd_pct"]:.1f}%', "neg" if x["max_dd_pct"] else ""), ("Open positions", f'{x["open"]}/{x["max_open"]}', ""),
             ("Trades today", f'{x["trades_today"]} entries · {x["closes_today"]} closed', "")]
        lab = "de-risking ladder" if x["profile"] == "LADDER" else "Conservative, 1.5% risk per trade"
        strat = "enter after the verdict" if x["strategy"] == "MOMO" else "enter on a 15% pullback"
        title = "Main desk · US$ 1,000 · de-risking ladder · enters after the verdict" if x["main"] else f'{x["name"]} · {lab} · {strat}'
        return (f'<div class="card"><h2>{title}</h2><p class="expl">Own paper bank of {money(x["start"])}. NAV per unit started at 1.0000; the BRT day closes at midnight. '
                + ("Locked profits are part of equity but are never traded. " if x["profile"] == "LADDER" else "") + f'Sizing now: {E(x["rung"])}, {x["size_now_pct"]:.1f}% of the trading bank.</p>'
                + '<div class="kpis">' + "".join(f'<div class="kpi"><div class="k">{a}</div><div class="v {c}" style="font-size:17px">{v}</div></div>' for a, v, c in k) + '</div></div>')
    M = [x for x in B if x["main"]]
    SH = [x for x in B if not x["main"]]
    drows = []
    for x in M:
        for d_ in reversed(x["daily"]):
            drows.append(f'<tr><td class="l">{x["name"]}</td><td class="l">{d_["date"]}{" (open)" if d_["open_day"] else ""}</td><td>{money(d_["start_eq"])}</td><td>{money(d_["end_eq"])}</td>'
                         f'<td class="{cls(d_["pnl"])}">{money(d_["pnl"], True)}</td><td class="{cls(d_["pnl"])}">{pct(d_["pnl_pct"], 2)}</td><td>{d_["nav"]:.4f}</td><td>{d_["trades"]}</td>'
                         f'<td>{(str(round(100*d_["win_rate"]))+"%") if d_["win_rate"] is not None else "–"}</td></tr>')
    curve_svg = svg_curve([("Main desk", "#0f1f4b", x["curve"]) for x in M])
    shadow_svg = svg_curve([(x["name"], COLORS.get(x["name"], "#0f1f4b"), x["curve"]) for x in B], h=160)
    body = "".join(cards(x) for x in M) + f"""
<div class="card"><h2>Equity curve · NAV per unit</h2><p class="expl">Main desk NAV = total equity ÷ US$ 1,000 (starts at 1.0000). Sampled every 5 minutes.</p>{curve_svg}</div>
<div class="card"><h2>Daily P&amp;L</h2><p class="expl">One row per BRT day (closes at midnight). Start/end equity include open positions at liquidation value and locked profits. Trades and win rate count positions closed that day.</p>
<div class="scroll" style="max-height:420px">{table(["Desk","·Date (BRT)","Start equity","End equity","P&L US$","P&L %","NAV","Trades closed","Win rate"], drows)}</div></div>
<div class="card"><h2>Open positions</h2><p class="expl">Main desk only. Exits run on 1-minute OHLC bars: if a bar touches both stop and target the stop wins, stops fill at the worse of the stop and the bar close (gap-through), then 1% slippage and pool impact. Liquidity under US$ 1k or the pool vanishing = rug (−100%). WHALE EXIT sells if a top holder drops more than 8% of supply in ~5 min.</p>
{table(["Desk","Token","Entry","Size","Entry fill","Last","Return","Liq. value","Unrealized P&L","Peak","Stage","Age"], prow_main, "No open positions.")}</div>
<div class="card"><h2>Recent trades</h2><p class="expl">Main desk closed paper trades. Realized P&amp;L is after DEX fees, network/priority fees, slippage and price impact.</p>
{table(["Desk","Token","Entry","Exit","Hold","·Exit reason","Cost","Return","Realized P&L","Fees $","Slippage $","Peak"], trow_main, "No closed trades yet.")}</div>
<div class="card"><h2>De-risking ladder</h2><p class="expl">Aggressive while the bank is small, then smaller bets as it grows, back to the conservative rules from 10x. At every doubling 33% of the new gains move to a locked bucket that is never traded, so one rug cannot give everything back. Config: engine/ladder.json.</p>
{table(["Rung","Multiple","·Size per entry","Max open","Daily loss limit","·Exits"], [lad])}
<p class="expl" style="margin-top:8px">{" · ".join(f"<b>{x['name']}</b>: {E(x['rung'])}, {x['multiple']:.2f}x, next lock at {money(x['next_lock'])}" for x in M)}. Runner exits: stop −35%, sell 25% at 3x, trailing stop 40% below the peak once +60%, 15% moonbag kept until −50% from entry or 72h. Conservative exits: stop −30%, 1/3 at +50%, 1/3 at +100%, trailing 25% once +20%, 24h time stop.</p></div>
<div class="grid2"><div class="card"><h2>Today's desk report</h2><p class="expl">The BRT day closes at midnight.</p><pre class="report">{E(rep)}</pre></div>
<div class="card"><h2>Runner health</h2><p class="expl">GitHub Actions loop: full SEARCH→RISK→JUDGE cycle every 5 minutes, positions every minute, data saved every 5 minutes, site every 10 minutes.</p>
<p><b class="{'pos' if health_ok else 'neg'}">{'Healthy' if health_ok else 'Stale'}</b> · last full cycle {t2(last['ts']) if last else '–'} BRT ({last.get('secs','–')} s) · {len(cycles)} cycles since the v2 reset</p>
{table(["Source","OK","Failed","·Last error"], apirows, "No API stats yet.")}</div></div>
<div class="card" style="border-style:dashed"><h2>Shadow comparisons</h2><p class="expl">Not the main desk. Four shadow books trade the same signals with other rules so we can tell later which rules work: MOMO = enter after the verdict, DIP = wait for a 15% pullback; CONS = US$ 1,000 risking 1.5% per trade, LADDER = the same ladder on a US$ 100 bank (fixed network fees weigh more on small entries). Multiple = (trading bank + locked) ÷ own start.</p>
{table(["Book","Start","Trading bank","Locked","Multiple","Max multiple","Realized P&L","Unrealized P&L","Max drawdown","Trades","Win rate","Median trade","Open","·Sizing now"], rows)}
{shadow_svg}
<p class="expl" style="margin-top:8px">Small-bank cost reality: each swap pays ≈ US$ {g:.2f} of network + priority fee + Jito tip (0.002 SOL), i.e. {100*2*g/30:.1f}% round trip on a US$ 30 entry, before DEX fees (pump.fun 1.25%, PumpSwap ~1% for small caps) and 1% latency slippage each way.</p></div>
<div class="card" style="border-style:dashed"><h2>Growth, ruin and sample size · all books</h2><p class="expl">Built for the small-bank goal: how likely the bank is to multiply or to go to zero, not Sharpe. Ruin/multiple columns bootstrap the book's own closed trades (after costs) through its sizing rules for 100 trades. Median vs mean shows how much a few big winners carry the average. With fewer than 30 trades everything here is noise.</p>
{table(["Book","Closed","Mean trade","Median trade","Top-3 share of profit","90% CI mean P&L/trade","P(ruin) 100 trades","Median / mean multiple","P(≥10x)","·Read"], grow)}</div>
<div class="card" style="border-style:dashed"><h2>Shadow comparisons · open positions</h2><p class="expl">All books. Exits are evaluated on 1-minute OHLC bars: if a bar touches both stop and target the stop wins, stops fill at the worse of the stop and the bar close (gap-through), then 1% slippage and pool impact. Liquidity under US$ 1k or the pool vanishing = rug (−100%). WHALE EXIT sells if a top holder drops more than 8% of supply in ~5 min.</p>
{table(["Book","Token","Entry","Size","Entry fill","Last","Return","Liq. value","Unrealized P&L","Peak","Stage","Age"], prow, "No open positions.")}</div>
<div class="card" style="border-style:dashed"><h2>Shadow comparisons · recent trades</h2><p class="expl">Closed paper trades, all books. Realized P&amp;L is after DEX fees, network/priority fees, slippage and price impact.</p>
{table(["Book","Token","Entry","Exit","Hold","·Exit reason","Cost","Return","Realized P&L","Fees $","Slippage $","Peak"], trow, "No closed trades yet.")}</div>"""
    open(os.path.join(OUT, "index.html"), "w").write(page("index.html", "Desk", body, gen))

    # ---------- Pipeline ----------
    def funnel(ts0):
        C = [c for c in cycles if c["ts"] >= ts0]
        fin = {}
        for v in verds:
            if v["ts"] >= ts0: fin[v["lead"]] = v
        a = Counter(v["action"] for v in fin.values())
        R = [r for r in risks if r["ts"] >= ts0 and not r.get("recheck")]
        return [("Pools/tokens seen", sum(c.get("raw", 0) for c in C)), ("Enriched", sum(c.get("enriched", 0) for c in C)),
                ("Leads", sum(1 for l in leads if l["ts"] >= ts0)), ("RISK clean", sum(1 for r in R if r["status"] == "clean")),
                ("RISK killed", sum(1 for r in R if r["status"] == "dead")), ("Watch", a.get("watch", 0)),
                ("Buy", a.get("buy", 0)), ("Pass", a.get("pass", 0)), ("Entries (all books)", sum(1 for t in trades if t["type"] == "ENTRY" and t["ts"] >= ts0))]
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
                     f'<td class="l">{badge(v["action"])} {v["action_p"]:.2f}</td><td class="l small muted">{E(v["why"])}</td></tr>')
    orows = [f'<tr><td class="l">{t2(o["ts"])}</td><td class="l">{E(o["symbol"])}</td><td class="l">{badge(o["status"])}</td><td class="{cls(o["ret_24h_pct"])}">{pct(o["ret_24h_pct"])}</td><td class="{cls(o.get("shadow_cons_pct"))}">{pct(o.get("shadow_cons_pct"))}</td><td class="{cls(o.get("shadow_runner_pct"))}">{pct(o.get("shadow_runner_pct"))}</td><td>{"yes" if o["dead"] else "no"}</td></tr>' for o in reversed(outs[-60:])]
    body = f"""
<div class="card"><h2>Leads funnel · today (BRT)</h2><p class="expl">SEARCH scans new and trending Solana pools every 5 minutes. A pool becomes a lead only with an on-chain reason (buy/sell imbalance, volume jump, unique-buyer surge), at least US$ 4k of pool reserve, age ≤ 72h and market cap ≤ US$ 20M. Each token is a lead once. Trending lists are partly late by construction; the "late" question and the 24h shadow results show the cost of that.</p><div class="funnel">{fn(funnel(d0))}</div>
<p class="expl" style="margin:14px 0 6px">Since the v2 reset</p><div class="funnel">{fn(funnel(0))}</div></div>
<div class="grid2"><div class="card"><h2>RISK kill reasons</h2><p class="expl">Hard fails: mint or freeze authority active, transfer fee/hook, LP &lt; 90% locked or burned, top-10 holders &gt; 35% (pool and locker accounts excluded), dev wallet &gt; 5%, RugCheck "danger" flags, GoPlus honeypot flags, no sells in 1h with &gt;20 buys.</p>{table(["·Reason","Leads"], krows, "No kills yet.")}</div>
<div class="card"><h2>24h outcomes</h2><p class="expl">Every lead, whatever the verdict, is re-run 24h later through the same exit rules on 5-minute bars (shadow trade, US$ 50, same costs), so passes and buys are compared fairly. Dead = liquidity under US$ 1k or −90%.</p><div class="scroll" style="max-height:340px">{table(["Checked","·Token","·Verdict","Price 24h","Shadow CONS","Shadow runner","Dead"], orows, "First outcomes arrive 24h after the first leads.")}</div></div></div>
<div class="card"><h2>Verdict log</h2><p class="expl">JUDGE answers four closed questions from a facts-only dossier (missing fields stay "missing"): organic (yes/no + probability), late (yes/no + probability), exit risk (1–5), action (buy/watch/pass + probability). Fixed gate: buy p ≥ 0.70, organic yes with p ≥ 0.65, late = no, exit risk ≤ 3. Watch is re-asked once after 30 minutes (↻). Latest 150.</p>
<div class="scroll">{table(["Time","·Token","·On-chain reason","·RISK","Organic","Late","Exit risk","·Action","·Why"], vrows)}</div></div>"""
    open(os.path.join(OUT, "pipeline.html"), "w").write(page("pipeline.html", "Pipeline", body, gen))

    # ---------- Calibration ----------
    crow_, groups = calib(verds, trades, outs)
    crow = [f'<tr><td class="l">{r["bucket"]}</td><td>{r["signals"]}</td><td>{r["closed"]}</td><td>{(str(round(100*r["wins"]/r["closed"]))+"%") if r["closed"] else "–"}</td>'
            f'<td>{r["o24"]}</td><td>{(str(round(100*r["green24"]/r["o24"]))+"%") if r["o24"] else "–"}</td></tr>' for r in crow_]
    grow2 = [f'<tr><td class="l">{k}</td><td>{g["n"]}</td><td>{(str(round(100*g["green"]/g["n"]))+"%") if g["n"] else "–"}</td><td>{(str(round(100*g["dead"]/g["n"]))+"%") if g["n"] else "–"}</td><td>{pct(g["med"])}</td></tr>' for k, g in groups.items()]
    wk = rd("calibration_weekly")
    wrow = [f'<tr><td class="l">{w["week"]}</td><td class="l small">{E(" · ".join(str(r["bucket"]) + ": " + str(r["wins"]) + "/" + str(r["closed"]) for r in w["rows"]))}</td><td class="l small">{E(" · ".join(k + ": " + str(g["green"]) + "/" + str(g["n"]) + " green" for k, g in w["groups"].items()))}</td></tr>' for w in reversed(wk)]
    body = f"""
<div class="card"><h2>Buy confidence vs results</h2><p class="expl">If the JUDGE is calibrated, buys in the 0.80–0.89 bucket should win about 80–89% of the time. "Closed / Win rate" uses the MOMO-CONS book's real paper trades; "Shadow green" uses the 24h shadow trade with the same exit rules. Few samples = no conclusion.</p>
{table(["Buy p bucket","Buy signals","Closed trades","Win rate","24h checked","Shadow green"], crow)}</div>
<div class="card"><h2>What the desk turned down</h2><p class="expl">Leads passed while RISK-clean that died within 24h are good passes; passes whose shadow trade made money are missed moves. Median = median shadow CONS result.</p>{table(["Group","Resolved","Shadow green","Dead 24h","Median shadow"], grow2)}</div>
<div class="card"><h2>Sunday snapshots</h2><p class="expl">Frozen every Sunday after 23:00 BRT.</p>{table(["Week","·Buy buckets (wins/closed)","·Groups"], wrow, "First snapshot on Sunday.")}</div>"""
    open(os.path.join(OUT, "calibration.html"), "w").write(page("calibration.html", "Calibration", body, gen))
    d = dt.datetime.fromtimestamp(nowt, BRT)
    if d.weekday() == 6 and d.hour == 23 and not any(w["week"] == d.strftime("%Y-%m-%d") for w in wk):
        desk.log("calibration_weekly", {"week": d.strftime("%Y-%m-%d"), "ts": nowt, "rows": crow_, "groups": groups})
    # ---------- JSON for the combo dashboard tab (rendered there with textContent only) ----------
    fz = funnel(d0); fa = funnel(0)
    J = {"generated_ts": nowt, "generated_brt": gen, "paper": True, "healthy": health_ok, "last_cycle_brt": t2(last["ts"]) if last else None,
         "started_brt": t2(s.get("started", nowt)), "books": B, "report": rep, "funnel_today": fz, "funnel_all": fa,
         "calibration": {"buckets": crow_, "groups": groups}, "ladder": desk.LADDER,
         "open_positions": [{"book": b["name"], "symbol": p["symbol"], "entry_brt": t2(p["entry_ts"]), "size": p["size"],
                             "ret_pct": 100 * (p["last_price"] / p["entry_mark"] - 1), "liq_value": desk.liq_value(p, s),
                             "unrealized": desk.liq_value(p, s) - p["cost"] * (p["qty"] / p["qty0"]), "stage": "moonbag" if p["moon_only"] else f'{p["tp_done"]} TP'}
                            for b in s["books"].values() for p in b["positions"].values()],
         # recent_trades used to be filtered to book == MAIN, which has no closes yet, so it was always []. Now: last 50 closes of ALL books.
         "recent_trades": [{"book": t.get("book"), "symbol": t["symbol"], "exit_brt": t2(t["ts"]), "reason": t["reason"], "cost": t["cost"],
                            "ret_pct": t["ret_pct"], "pnl": t["pnl"]} for t in reversed([t for t in trades if t["type"] == "CLOSE"][-50:])],
         "ledger": ledger.build(trades, s, B, {(b["name"], round(p["entry_ts"], 3)): {"liq_value": desk.liq_value(p, s), "last_price": p["last_price"],
                                "unrealized": desk.liq_value(p, s) - p["cost"] * (p["qty"] / p["qty0"]), "ret_pct": 100 * (p["last_price"] / p["entry_mark"] - 1)}
                                for b in s["books"].values() for p in b["positions"].values()})}
    json.dump(J, open(os.path.join(OUT, "desk.json"), "w"), default=float)
    open(os.path.join(OUT, ".nojekyll"), "w").close()
    open(os.path.join(OUT, "robots.txt"), "w").write("User-agent: *\nDisallow: /\n")
    for fn_ in os.listdir(OUT):
        if fn_.endswith((".html", ".json")):
            assert "constellation" not in open(os.path.join(OUT, fn_)).read().lower()


if __name__ == "__main__":
    build()
