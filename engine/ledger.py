"""Full trade ledger + per-book daily P&L for the dashboards (PAPER SIMULATION ONLY).
Pure functions over data/log/trades.jsonl, data/state.json and the per-book daily equity rows; no network, no engine run.
Era: MAIN started at 22:53 BRT on 27/11 (the 'reset' that introduced the main desk). Trades are tagged by ENTRY time:
'pre-22:53' (shadow books only, v2 start 22:32) or 'post-22:53'. The archived v1 logs (data/archive_v1) are never read."""
import datetime as dt

BRT = dt.timezone(dt.timedelta(hours=-3))
ERA_PRE, ERA_POST = "pre-22:53", "post-22:53"


def _t(ts):
    return dt.datetime.fromtimestamp(ts, BRT).strftime("%d/%m %H:%M") if ts else None


def _day(ts):
    return dt.datetime.fromtimestamp(ts, BRT).strftime("%Y-%m-%d")


def strat_of(book):
    return book.split("-")[0] if "-" in book else "MOMO"


def era_cutoff(s):
    return (s.get("books", {}).get("MAIN") or {}).get("started") or 0


def build_trades(trades, open_marks, cutoff):
    """open_marks: {(book, entry_ts_rounded): {"liq_value": x, "unrealized": y, "last_price": z, "ret_pct": r}} for open positions."""
    entries, exits, closes = [], {}, {}
    for t in trades:
        k = (t.get("book"), t.get("token"))
        if t["type"] == "ENTRY":
            entries.append(t)
        elif t["type"] == "EXIT":
            exits.setdefault(k, []).append(t)
        elif t["type"] == "CLOSE":
            closes[(t.get("book"), t.get("token"), round(t["entry_ts"], 3))] = t
    rows = []
    for e in entries:
        book, tok = e["book"], e["token"]
        cl = closes.get((book, tok, round(e["ts"], 3)))
        ex = [x for x in exits.get((book, tok), []) if x["ts"] >= e["ts"] and (cl is None or x["ts"] <= cl["ts"])]
        cost = e["usd"] + e.get("gas_usd", 0)
        proceeds = sum(x["proceeds"] for x in ex)
        qty_x = sum(x["qty"] for x in ex)
        avg_exit = (sum(x["ref"] * x["qty"] for x in ex) / qty_x) if qty_x else None
        r = {"book": book, "strategy": strat_of(book), "symbol": e["symbol"], "token": tok, "lead": e.get("lead"), "rung": e.get("rung"), "how": e.get("how"),
             "era": ERA_POST if e["ts"] >= cutoff else ERA_PRE,
             "entry_ts": e["ts"], "entry_brt": _t(e["ts"]), "entry_price": e["fill"], "size_usd": e["usd"], "cost_usd": cost,
             "partial_exits": [{"brt": _t(x["ts"]), "reason": x["reason"], "price": x["ref"], "qty": x["qty"], "proceeds": x["proceeds"]} for x in ex]}
        if cl:
            r.update({"status": "closed", "exit_ts": cl["ts"], "exit_brt": _t(cl["ts"]), "exit_price": avg_exit, "exit_reason": cl["reason"],
                      "pnl_usd": cl["pnl"], "pnl_pct": cl["ret_pct"], "realized_usd": cl["pnl"], "unrealized_usd": 0.0, "fees_usd": cl.get("fees"),
                      "hold_h": cl.get("hold_h"), "peak_ret_pct": cl.get("peak_ret_pct"), "last_ts": cl["ts"]})
        else:
            m = open_marks.get((book, round(e["ts"], 3)))
            r.update({"status": "open", "exit_ts": None, "exit_brt": None, "exit_price": avg_exit, "exit_reason": None, "last_ts": e["ts"],
                      "fees_usd": None, "hold_h": None, "peak_ret_pct": None})
            if m:
                pnl = proceeds + m["liq_value"] - cost
                r.update({"pnl_usd": pnl, "pnl_pct": 100 * pnl / cost if cost else None, "unrealized_usd": m["unrealized"], "realized_usd": pnl - m["unrealized"],
                          "liq_value": m["liq_value"], "last_price": m.get("last_price"), "ret_pct_vs_entry": m.get("ret_pct")})
            else:
                r.update({"pnl_usd": None, "pnl_pct": None, "unrealized_usd": None, "realized_usd": None})
        rows.append(r)
    rows.sort(key=lambda r: r["last_ts"], reverse=True)
    return rows


def build_daily(books, trades_rows, trades_raw, cutoff):
    """books: [{name,start,daily:[{date,start_eq,end_eq,pnl,pnl_pct,open_day}]}] -> flat rows (book, day, realized, open P&L at close, equity)."""
    out = []
    for b in books:
        cum = 0.0
        for d in b["daily"]:
            cl = [t for t in trades_raw if t["type"] == "CLOSE" and t.get("book") == b["name"] and _day(t["ts"]) == d["date"]]
            ops = [t for t in trades_raw if t["type"] == "ENTRY" and t.get("book") == b["name"] and _day(t["ts"]) == d["date"]]
            real = sum(t["pnl"] for t in cl)
            cum += real
            pre = sum(t["pnl"] for t in cl if t["entry_ts"] < cutoff)
            out.append({"book": b["name"], "date": d["date"], "open_day": d.get("open_day", False), "start_eq": d["start_eq"], "end_eq": d["end_eq"],
                        "pnl": d["pnl"], "pnl_pct": d["pnl_pct"], "realized": real, "realized_pre_2253": pre, "realized_post_2253": real - pre,
                        "unrealized_eod": d["end_eq"] - b["start"] - cum, "unrealized_change": d["pnl"] - real,
                        "closed": len(cl), "wins": sum(1 for t in cl if t["pnl"] > 0), "opened": len(ops)})
    return out


def build(trades_raw, s, books, open_marks):
    cutoff = era_cutoff(s)
    rows = build_trades(trades_raw, open_marks, cutoff)
    return {"era_cutoff_brt": _t(cutoff), "eras": {ERA_PRE: "entered before MAIN started (shadow books only, v2 start 27/11 22:32 BRT)", ERA_POST: "entered after MAIN started (27/11 22:53 BRT)"},
            "note": "v1 (archived) is not included. P&L of open trades = partial-exit proceeds + liquidation value - cost.",
            "trades": rows, "daily": build_daily(books, rows, trades_raw, cutoff)}
