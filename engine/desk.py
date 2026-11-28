"""Paper-only memecoin desk. Seats: SEARCH, FLOW, RISK, WHALE, LIQUIDITY, PAPER-EXEC + JUDGE (coded rules).
PAPER SIMULATION ONLY: never creates or uses wallets, keys, signatures or real orders. Public read-only data."""
import json, os, time, math, datetime as dt
import apis

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
DATA = os.path.join(ROOT, "data")
STATE = os.path.join(DATA, "state.json")
BRT = dt.timezone(dt.timedelta(hours=-3))

CFG = {
    "start_bank": 1000.0, "size_usd": 50.0, "max_open": 6,
    "gas_usd_per_tx": 0.15,          # base + priority fee + tip, per swap
    "latency_slip": 0.005,           # extra slippage for being a few seconds late
    "dex_fee": {"pumpfun": 0.0125, "pumpswap": 0.0030, "raydium": 0.0025, "meteora": 0.010, "orca": 0.0030},
    "dex_fee_default": 0.005,
    # SEARCH filters
    "min_reserve_usd": 4000, "max_age_h": 72, "max_mcap": 20e6, "max_new_leads": 8,
    # gate (fixed, like the post)
    "gate_buy": 0.70, "gate_organic": 0.65, "gate_exit_risk": 3, "watch_recheck_min": 30,
    # exits
    "hard_stop": -0.30, "trail_arm": 0.20, "trail_pct": 0.25, "tp": [(0.50, 1/3), (1.00, 1/3)],
    "time_stop_h": 24, "stale_stop_h": 12, "stale_min_gain": 0.10, "rug_liq_usd": 1000,
    "excluded_symbols": {"APP"},
}

LOGS = ["leads", "risk", "verdicts", "trades", "outcomes", "cycles"]


def now():
    return time.time()


def iso(ts):
    return dt.datetime.fromtimestamp(ts, BRT).strftime("%Y-%m-%d %H:%M")


def brt_day(ts):
    return dt.datetime.fromtimestamp(ts, BRT).strftime("%Y-%m-%d")


def log(kind, rec):
    os.makedirs(os.path.join(DATA, "log"), exist_ok=True)
    with open(os.path.join(DATA, "log", kind + ".jsonl"), "a") as f:
        f.write(json.dumps(rec, separators=(",", ":")) + "\n")


def load_state():
    if os.path.exists(STATE):
        return json.load(open(STATE))
    return {"cash": CFG["start_bank"], "positions": {}, "pending": {}, "cands": {}, "leads": {},
            "last_full": 0, "started": now(), "seq": 0, "api": {}}


def save_state(s):
    tmp = STATE + ".tmp"
    json.dump(s, open(tmp, "w"), separators=(",", ":"))
    os.replace(tmp, STATE)


def fee_for(dex):
    for k, v in CFG["dex_fee"].items():
        if dex.startswith(k):
            return v
    return CFG["dex_fee_default"]


# ---------------- SEARCH seat ----------------
def search_reasons(p, gt):
    r = []
    b1, s1 = p["buys_h1"], p["sells_h1"]
    if b1 + s1 >= 60 and s1 > 0 and b1 / s1 >= 1.4:
        r.append(f"buy/sell imbalance 1h {b1}/{s1} = {b1/s1:.2f}")
    b5, s5 = p["buys_m5"], p["sells_m5"]
    if b5 + s5 >= 25 and s5 > 0 and b5 / s5 >= 1.6:
        r.append(f"buy/sell imbalance 5m {b5}/{s5} = {b5/s5:.2f}")
    h6avg = p["vol_h6"] / 6 if p["vol_h6"] else 0
    if p["vol_m5"] >= 2000 and h6avg > 0 and p["vol_m5"] * 12 >= 2.5 * h6avg:
        r.append(f"volume jump: 5m run-rate {p['vol_m5']*12:,.0f}/h vs 6h avg {h6avg:,.0f}/h")
    elif p["vol_h1"] >= 10000 and h6avg > 0 and p["vol_h1"] >= 3 * h6avg:
        r.append(f"volume jump: 1h {p['vol_h1']:,.0f} vs 6h avg {h6avg:,.0f}/h")
    bu = (gt or {}).get("buyers_h1")
    if bu and bu >= 80:
        r.append(f"{bu} unique buyers in 1h")
    return r


def search(s, t):
    raw = apis.gt_pools("new", (1, 2)) + apis.gt_pools("trend", (1,)) + apis.ds_lists()
    gtinfo = {}
    for x in raw:
        if x["src"].startswith("gt_"):
            gtinfo[x["token"]] = x
        c = s["cands"].setdefault(x["token"], {"first": t, "src": x["src"], "checked": 0})
    # expire candidates older than 6h
    for k in [k for k, v in s["cands"].items() if t - v["first"] > 6 * 3600]:
        del s["cands"][k]
    todo = [k for k, v in s["cands"].items() if k not in s["leads"] and t - v["checked"] >= 280]
    todo = todo[:300]
    pairs = apis.ds_tokens(todo)
    leads = []
    stats = {"raw": len(raw), "candidates": len(s["cands"]), "enriched": len(todo), "filtered_out": 0}
    for k in todo:
        s["cands"][k]["checked"] = t
        p = pairs.get(k)
        if not isinstance(p, dict):
            continue
        age_h = (t * 1000 - (p["created_ms"] or t * 1000)) / 3.6e6
        if (p["symbol"].upper() in CFG["excluded_symbols"] or "constellation" in (p["symbol"] + p["name"]).lower()
                or p["reserve_usd"] < CFG["min_reserve_usd"] or age_h > CFG["max_age_h"] or p["mcap"] > CFG["max_mcap"]):
            stats["filtered_out"] += 1
            continue
        rs = search_reasons(p, gtinfo.get(k))
        if not rs:
            continue
        leads.append((p["vol_h1"], k, p, rs, age_h))
    leads.sort(reverse=True)
    out = []
    for _, k, p, rs, age_h in leads[:CFG["max_new_leads"]]:
        s["seq"] += 1
        lid = f"L{s['seq']:05d}"
        rec = {"id": lid, "ts": t, "token": k, "symbol": p["symbol"], "dex": p["dex"], "pair": p["pair"],
               "src": s["cands"][k]["src"], "price": p["price"], "liq_usd": round(p["liq_usd"]),
               "reserve_usd": round(p["reserve_usd"]), "mcap": round(p["mcap"]), "age_h": round(age_h, 2),
               "reasons": rs, "url": p["url"]}
        log("leads", rec)
        s["leads"][k] = {"id": lid, "ts": t, "symbol": p["symbol"], "price0": p["price"], "status": "lead",
                         "outcome_due": t + 24 * 3600}
        out.append((rec, p, gtinfo.get(k)))
    stats["new_leads"] = len(out)
    return out, stats


# ---------------- RISK + WHALE seats ----------------
SOFT_DANGER = ("low liquidity", "low amount of lp providers")


def risk(token, p):
    rc = apis.rugcheck(token)
    gp = apis.goplus(token)
    f = {"rugcheck": "ok" if rc else "missing", "goplus": "ok" if gp else "missing"}
    fails = []
    whale = {"smart_money": "missing", "insiders_detected": "missing", "largest_holder_pct": "missing"}
    if rc:
        tok = rc.get("token") or {}
        f["mint_authority"] = "set" if tok.get("mintAuthority") or rc.get("mintAuthority") else "none"
        f["freeze_authority"] = "set" if tok.get("freezeAuthority") or rc.get("freezeAuthority") else "none"
        fee = (rc.get("transferFee") or {}).get("pct") or 0
        f["transfer_fee_pct"] = fee
        f["rugged"] = bool(rc.get("rugged"))
        f["holders"] = rc.get("totalHolders")
        f["rc_score_norm"] = rc.get("score_normalised")
        supply = (tok.get("supply") or 0) / (10 ** (tok.get("decimals") or 0)) if tok.get("supply") else None
        cb = rc.get("creatorBalance") or 0
        dec = tok.get("decimals") or 0
        f["dev_wallet_pct"] = round(100 * (cb / 10 ** dec) / supply, 3) if supply else "missing"
        # pool / locker accounts are not holders
        known = rc.get("knownAccounts") or {}
        skip = {a for a, v in known.items() if (v or {}).get("type") in ("AMM", "LOCKER")}
        for m in rc.get("markets") or []:
            skip |= {m.get("pubkey"), m.get("liquidityA"), m.get("liquidityB")}
        hs = [h for h in (rc.get("topHolders") or []) if h.get("owner") not in skip and h.get("address") not in skip]
        f["top10_pct"] = round(sum(h.get("pct", 0) for h in hs[:10]), 2) if rc.get("topHolders") is not None else "missing"
        whale["largest_holder_pct"] = round(hs[0]["pct"], 2) if hs else "missing"
        whale["insider_holders_top"] = sum(1 for h in hs[:20] if h.get("insider"))
        whale["insiders_detected"] = rc.get("graphInsidersDetected") or 0
        # LP
        mk = sorted(rc.get("markets") or [], key=lambda m: -((m.get("lp") or {}).get("quoteUSD") or 0))
        mk = [m for m in mk if m.get("pubkey") == p.get("pair")] + [m for m in mk if m.get("pubkey") != p.get("pair")]
        if mk:
            m0 = mk[0]
            mt = m0.get("marketType", "")
            lpp = (m0.get("lp") or {}).get("lpLockedPct")
            f["main_market"] = mt
            f["lp_locked_pct"] = round(lpp, 1) if lpp is not None else "missing"
            if mt == "pump_fun":
                f["lp_note"] = "bonding curve (no LP; cannot be pulled)"
            elif lpp is not None and lpp < 90:
                fails.append(f"LP only {lpp:.0f}% locked/burned ({mt})")
        else:
            f["lp_locked_pct"] = "missing"
        dangers = [r.get("name", "") for r in rc.get("risks") or [] if r.get("level") == "danger"]
        f["rc_danger"] = dangers
        if f["mint_authority"] == "set": fails.append("mint authority active")
        if f["freeze_authority"] == "set": fails.append("freeze authority active")
        if fee and fee > 0: fails.append(f"transfer fee {fee}%")
        if f["rugged"]: fails.append("RugCheck: rugged")
        if isinstance(f["top10_pct"], (int, float)) and f["top10_pct"] > 35: fails.append(f"top-10 holders {f['top10_pct']}%")
        if isinstance(f["dev_wallet_pct"], (int, float)) and f["dev_wallet_pct"] > 5: fails.append(f"dev wallet {f['dev_wallet_pct']}%")
        for d in dangers:
            if not any(x in d.lower() for x in SOFT_DANGER) and not any(d.lower() in x.lower() for x in fails):
                fails.append("RugCheck danger: " + d)
    if gp:
        def st(k):
            v = gp.get(k)
            return (v or {}).get("status") if isinstance(v, dict) else v
        f["gp_mintable"] = st("mintable"); f["gp_freezable"] = st("freezable")
        f["gp_balance_mutable"] = st("balance_mutable_authority")
        f["gp_transfer_hook"] = bool(gp.get("transfer_hook"))
        f["gp_non_transferable"] = gp.get("non_transferable")
        if st("balance_mutable_authority") == "1": fails.append("GoPlus: balances mutable by authority (honeypot)")
        if gp.get("transfer_hook"): fails.append("GoPlus: transfer hook (possible honeypot/tax)")
        if gp.get("non_transferable") == "1": fails.append("GoPlus: non-transferable")
        if st("mintable") == "1" and "mint authority active" not in fails: fails.append("GoPlus: mintable")
        if st("freezable") == "1" and "freeze authority active" not in fails: fails.append("GoPlus: freezable")
    if not rc and not gp:
        f["status"] = "missing"
    else:
        f["status"] = "dead" if fails else "clean"
    f["hard_fails"] = fails
    return f, whale, rc


# ---------------- FLOW + LIQUIDITY seats ----------------
def flow(p, gt):
    b1, s1 = p["buys_h1"], p["sells_h1"]
    tx = b1 + s1
    out = {"buys_h1": b1, "sells_h1": s1, "buy_sell_ratio_h1": round(b1 / s1, 2) if s1 else "missing",
           "buys_m5": p["buys_m5"], "sells_m5": p["sells_m5"],
           "vol_m5": round(p["vol_m5"]), "vol_h1": round(p["vol_h1"]), "vol_h6": round(p["vol_h6"]),
           "avg_trade_usd_h1": round(p["vol_h1"] / tx, 1) if tx else "missing",
           "unique_buyers_h1": (gt or {}).get("buyers_h1") or "missing",
           "chg_m5": p["chg_m5"], "chg_h1": p["chg_h1"], "chg_h6": p["chg_h6"], "chg_h24": p["chg_h24"]}
    return out


def impact(usd, reserve):
    return usd / (reserve + usd) if reserve > 0 else 1.0


def liquidity(p):
    sz = CFG["size_usd"]
    rt = impact(sz, p["reserve_usd"]) * 2 + 2 * fee_for(p["dex"]) + 2 * CFG["latency_slip"]
    return {"liq_usd": round(p["liq_usd"]), "liq_basis": p["liq_basis"], "reserve_usd": round(p["reserve_usd"]),
            "impact_in_pct": round(100 * impact(sz, p["reserve_usd"]), 2), "dex": p["dex"],
            "dex_fee_pct": round(100 * fee_for(p["dex"]), 2), "round_trip_cost_pct": round(100 * rt, 2),
            "liq_to_mcap": round(p["liq_usd"] / p["mcap"], 3) if p["mcap"] else "missing"}


# ---------------- JUDGE (deterministic, closed questions) ----------------
def num(x):
    return x if isinstance(x, (int, float)) else None


def judge(d):
    fl, rk, wh, lq, lead = d["flow"], d["risk"], d["whale"], d["liquidity"], d["lead"]
    notes = []
    # Q1 organic
    o = 0.50
    r = num(fl["buy_sell_ratio_h1"])
    if r is not None:
        if 1.1 <= r <= 3.0: o += 0.10; notes.append("healthy buy/sell ratio")
        elif r > 4.0: o -= 0.15; notes.append("one-sided flow (bot-like)")
        elif r < 0.8: o -= 0.15; notes.append("sellers dominate")
    h = num(rk.get("holders"))
    if h is not None:
        if h >= 300: o += 0.10
        elif h < 100: o -= 0.10
    t10 = num(rk.get("top10_pct"))
    if t10 is not None:
        if t10 <= 20: o += 0.10
        elif t10 > 30: o -= 0.10
    ins = num(wh.get("insiders_detected"))
    if ins: o -= 0.20; notes.append("insider network detected")
    if num(wh.get("insider_holders_top")): o -= 0.05 * min(3, wh["insider_holders_top"])
    ub = num(fl["unique_buyers_h1"])
    if ub is not None and fl["buys_h1"]:
        u = ub / fl["buys_h1"]
        if u >= 0.35: o += 0.05
        elif u < 0.12: o -= 0.10; notes.append("few unique buyers (wash risk)")
    a = num(fl["avg_trade_usd_h1"])
    if a is not None:
        o += 0.05 if 50 <= a <= 1500 else -0.05
    if len(lead["reasons"]) >= 2: o += 0.05
    o = min(0.95, max(0.05, o))
    # Q2 late
    L = 0.30
    c1, c6, c24, c5 = (num(fl[k]) for k in ("chg_h1", "chg_h6", "chg_h24", "chg_m5"))
    if c1 is not None and c1 > 100: L += 0.25; notes.append("+100% in 1h already")
    if c6 is not None and c6 > 300: L += 0.20
    if c24 is not None and c24 > 1000: L += 0.20
    if lead["mcap"] > 5e6: L += 0.15
    if lead["age_h"] < 2: L -= 0.10
    if c5 is not None and c5 < -10: L += 0.10; notes.append("turning down in 5m")
    L = min(0.95, max(0.05, L))
    # Q3 exit risk 1-5
    rt = lq["round_trip_cost_pct"]
    er = 1 if rt < 3 else 2 if rt < 5 else 3 if rt < 8 else 4 if rt < 12 else 5
    if num(lq["liq_to_mcap"]) is not None and lq["liq_to_mcap"] < 0.05: er = min(5, er + 1)
    # Q4 action
    pb = 0.25 + 0.5 * o + 0.25 * (1 - L) - 0.05 * (er - 1) + 0.05 * min(2, len(lead["reasons"]) - 1)
    if c5 is not None and c1 is not None and c5 > 0 and c1 > 0: pb += 0.05
    if rk.get("status") != "clean": pb = 0.0
    pb = round(min(0.95, max(0.0, pb)), 2)
    organic = o >= 0.5
    late = L >= 0.5
    gate = (pb >= CFG["gate_buy"] and organic and o >= CFG["gate_organic"] and not late and er <= CFG["gate_exit_risk"])
    if rk.get("status") == "dead":
        action, why = "pass", "RISK hard fail"
    elif rk.get("status") == "missing":
        action, why = "pass", "RISK data missing"
    elif gate:
        action, why = "buy", "gate passed"
    elif pb >= 0.55 and L < 0.6 and er <= 4 and not d.get("recheck"):
        action, why = "watch", "near gate; re-ask in 30 min"
    else:
        action, why = "pass", "below gate"
    ap = pb if action in ("buy", "watch") else round(1 - pb, 2)
    return {"organic": "yes" if organic else "no", "organic_p": round(o, 2), "late": "yes" if late else "no",
            "late_p": round(L, 2), "exit_risk": er, "action": action, "action_p": ap, "buy_p": pb,
            "why": why, "notes": notes}


# ---------------- PAPER-EXEC seat ----------------
def open_pending(s, t, lead, p, verdict):
    if len(s["positions"]) + len(s["pending"]) >= CFG["max_open"]:
        return "skipped: max open positions"
    if s["cash"] < CFG["size_usd"] + CFG["gas_usd_per_tx"]:
        return "skipped: no cash"
    s["pending"][lead["token"]] = {"lead": lead["id"], "symbol": lead["symbol"], "signal_ts": time.time(), "signal_price": p["price"],
                                   "buy_p": verdict["buy_p"]}
    return "queued: entry at next observed price"


def fill_buy(s, token, q, p, t):
    sz = CFG["size_usd"]
    imp = impact(sz, p["reserve_usd"])
    fee = fee_for(p["dex"])
    px = p["price"] * (1 + imp + CFG["latency_slip"])
    qty = sz * (1 - fee) / px
    cost = sz + CFG["gas_usd_per_tx"]
    s["cash"] -= cost
    pos = {"lead": q["lead"], "symbol": q["symbol"], "dex": p["dex"], "pair": p["pair"], "entry_ts": t,
           "signal_ts": q["signal_ts"], "signal_price": q["signal_price"], "entry_mark": p["price"], "entry_fill": px,
           "qty0": qty, "qty": qty, "cost": cost, "peak": p["price"], "realized": 0.0, "fees": sz * fee + CFG["gas_usd_per_tx"],
           "slippage_usd": sz * (1 - fee) * (imp + CFG["latency_slip"]) / (1 + imp + CFG["latency_slip"]),
           "tp_done": 0, "buy_p": q["buy_p"], "last_price": p["price"], "last_reserve": p["reserve_usd"]}
    s["positions"][token] = pos
    log("trades", {"ts": t, "type": "ENTRY", "token": token, "lead": q["lead"], "symbol": q["symbol"],
                   "mark": p["price"], "fill": px, "qty": qty, "usd": sz, "impact_pct": round(100 * imp, 3),
                   "fee_usd": round(sz * fee, 4), "gas_usd": CFG["gas_usd_per_tx"],
                   "delay_s": round(t - q["signal_ts"]), "buy_p": q["buy_p"]})


def sell(s, token, frac, p_price, reserve, dex, t, reason):
    pos = s["positions"][token]
    q = pos["qty"] if frac >= 0.999 else pos["qty0"] * frac
    q = min(q, pos["qty"])
    gross = q * p_price
    if reason == "RUG":
        proceeds, imp, fee = 0.0, 1.0, 0.0
    else:
        imp = impact(gross, reserve)
        fee = fee_for(dex)
        proceeds = max(0.0, gross * (1 - imp - CFG["latency_slip"]) * (1 - fee) - CFG["gas_usd_per_tx"])
        pos["fees"] += gross * fee + CFG["gas_usd_per_tx"]
        pos["slippage_usd"] += gross * (imp + CFG["latency_slip"])
    pos["qty"] -= q
    pos["realized"] += proceeds
    s["cash"] += proceeds
    log("trades", {"ts": t, "type": "EXIT", "reason": reason, "token": token, "lead": pos["lead"], "symbol": pos["symbol"],
                   "mark": p_price, "qty": q, "proceeds": round(proceeds, 4), "impact_pct": round(100 * imp, 3)})
    if pos["qty"] <= pos["qty0"] * 1e-6:
        pnl = pos["realized"] - pos["cost"]
        log("trades", {"ts": t, "type": "CLOSE", "token": token, "lead": pos["lead"], "symbol": pos["symbol"],
                       "entry_ts": pos["entry_ts"], "cost": round(pos["cost"], 4), "proceeds": round(pos["realized"], 4),
                       "pnl": round(pnl, 4), "ret_pct": round(100 * pnl / pos["cost"], 2), "reason": reason,
                       "fees": round(pos["fees"], 4), "slippage_usd": round(pos["slippage_usd"], 4),
                       "peak_ret_pct": round(100 * (pos["peak"] / pos["entry_mark"] - 1), 1), "buy_p": pos["buy_p"],
                       "hold_h": round((t - pos["entry_ts"]) / 3600, 2)})
        del s["positions"][token]


def mark(s, t):
    """Every minute: fill pending entries at the next observed price, then manage exits."""
    toks = list(s["pending"]) + list(s["positions"])
    if not toks:
        return 0
    pr = apis.ds_tokens(toks)
    for tok, q in list(s["pending"].items()):
        p = pr.get(tok)
        if t - q["signal_ts"] < 30:
            continue
        del s["pending"][tok]
        if not isinstance(p, dict):
            log("trades", {"ts": t, "type": "ENTRY_SKIPPED", "token": tok, "lead": q["lead"], "symbol": q["symbol"],
                           "reason": "no price on next observation"})
            continue
        fill_buy(s, tok, q, p, t)
    for tok, pos in list(s["positions"].items()):
        p = pr.get(tok)
        if p == "error":
            continue  # API hiccup, do not act
        gone = not isinstance(p, dict)
        if not gone:
            pos["last_price"], pos["last_reserve"], pos["last_ts"] = p["price"], p["reserve_usd"], t
            pos["peak"] = max(pos["peak"], p["price"])
        if gone or p["liq_usd"] < CFG["rug_liq_usd"] or p["price"] <= pos["entry_mark"] * 0.10:
            pos["missing_count"] = pos.get("missing_count", 0) + 1 if gone else 99
            if pos["missing_count"] >= 3:
                sell(s, tok, 1.0, 0.0, 0.0, pos["dex"], t, "RUG")
            continue
        pos["missing_count"] = 0
        px, ret = p["price"], p["price"] / pos["entry_mark"] - 1
        peak_ret = pos["peak"] / pos["entry_mark"] - 1
        if ret <= CFG["hard_stop"]:
            sell(s, tok, 1.0, px, p["reserve_usd"], p["dex"], t, "STOP"); continue
        while pos["tp_done"] < len(CFG["tp"]) and ret >= CFG["tp"][pos["tp_done"]][0]:
            lvl, fr = CFG["tp"][pos["tp_done"]]
            pos["tp_done"] += 1
            sell(s, tok, fr, px, p["reserve_usd"], p["dex"], t, f"TP+{int(lvl*100)}%")
        if tok not in s["positions"]:
            continue
        if peak_ret >= CFG["trail_arm"] and px <= pos["peak"] * (1 - CFG["trail_pct"]):
            sell(s, tok, 1.0, px, p["reserve_usd"], p["dex"], t, "TRAIL"); continue
        age = (t - pos["entry_ts"]) / 3600
        if age >= CFG["time_stop_h"] or (age >= CFG["stale_stop_h"] and peak_ret < CFG["stale_min_gain"]):
            sell(s, tok, 1.0, px, p["reserve_usd"], p["dex"], t, "TIME")
    return len(toks)


# ---------------- 24h outcomes for every lead ----------------
def outcomes(s, t):
    due = [k for k, v in s["leads"].items() if not v.get("outcome") and t >= v["outcome_due"]][:120]
    if not due:
        return 0
    pr = apis.ds_tokens(due)
    for k in due:
        v = s["leads"][k]
        p = pr.get(k)
        if p == "error":
            continue
        if isinstance(p, dict):
            ret = p["price"] / v["price0"] - 1
            dead = p["liq_usd"] < CFG["rug_liq_usd"] or ret <= -0.9
        else:
            ret, dead = -1.0, True
        v["outcome"] = {"ret_24h": round(ret, 4), "dead": dead, "green": (ret > 0 and not dead)}
        log("outcomes", {"ts": t, "lead": v["id"], "token": k, "symbol": v["symbol"], "status": v["status"],
                         "buy_p": v.get("buy_p"), "risk": v.get("risk"), "ret_24h_pct": round(100 * ret, 2),
                         "dead": dead, "green": ret > 0 and not dead})
    # prune resolved leads older than 3 days from state (they stay in the logs)
    for k in [k for k, v in s["leads"].items() if v.get("outcome") and t - v["ts"] > 3 * 86400]:
        del s["leads"][k]
    return len(due)


def liq_value(pos):
    if not pos.get("qty"):
        return 0.0
    g = pos["qty"] * pos.get("last_price", pos["entry_mark"])
    return max(0.0, g * (1 - impact(g, pos.get("last_reserve", 1e9)) - CFG["latency_slip"]) * (1 - fee_for(pos["dex"])) - CFG["gas_usd_per_tx"])


def equity(s):
    pend = sum(CFG["size_usd"] for _ in s["pending"]) * 0  # pending entries hold no cash yet
    return s["cash"] + sum(liq_value(p) for p in s["positions"].values()) + pend


# ---------------- full cycle ----------------
def evaluate(s, t, rec, p, gt, recheck=False):
    lead = s["leads"][rec["token"]]
    rk, wh, rc = risk(rec["token"], p)
    if recheck and isinstance(rk.get("holders"), int) and isinstance(lead.get("holders0"), int):
        rk["holder_growth_30m"] = rk["holders"] - lead["holders0"]
        if rk["holder_growth_30m"] > 0:
            rec["reasons"] = rec["reasons"] + [f"holders +{rk['holder_growth_30m']} in ~30 min"]
    if not recheck:
        lead["holders0"] = rk.get("holders")
    log("risk", {"ts": t, "lead": rec["id"], "token": rec["token"], "symbol": rec["symbol"], "recheck": recheck,
                 "status": rk["status"], "hard_fails": rk["hard_fails"], "facts": rk, "whale": wh})
    dossier = {"lead": rec, "flow": flow(p, gt), "risk": rk, "whale": wh, "liquidity": liquidity(p), "recheck": recheck}
    v = judge(dossier)
    lead["risk"] = rk["status"]
    lead["buy_p"] = v["buy_p"]
    lead["status"] = "killed" if rk["status"] == "dead" else v["action"]
    exec_note = ""
    if v["action"] == "buy":
        exec_note = open_pending(s, t, rec, p, v)
    if v["action"] == "watch":
        lead["recheck_due"] = t + CFG["watch_recheck_min"] * 60
    log("verdicts", {"ts": t, "lead": rec["id"], "token": rec["token"], "symbol": rec["symbol"], "recheck": recheck,
                     "risk": rk["status"], **v, "exec": exec_note, "dossier": dossier})
    return v


def full_cycle(s, t):
    t0 = time.time()
    leads, st = search(s, t)
    counts = {"buy": 0, "watch": 0, "pass": 0, "killed": 0, "risk_missing": 0}
    for rec, p, gt in leads:
        v = evaluate(s, t, rec, p, gt)
        if s["leads"][rec["token"]]["status"] == "killed": counts["killed"] += 1
        if s["leads"][rec["token"]].get("risk") == "missing": counts["risk_missing"] += 1
        counts[v["action"]] += 1
    # re-ask watched leads once
    due = [k for k, v in s["leads"].items() if v["status"] == "watch" and t >= v.get("recheck_due", 1e18)]
    rech = 0
    if due:
        pr = apis.ds_tokens(due)
        for k in due:
            lv = s["leads"][k]
            lv["recheck_due"] = 1e18
            p = pr.get(k)
            if not isinstance(p, dict):
                lv["status"] = "pass"; continue
            age_h = (t * 1000 - (p["created_ms"] or t * 1000)) / 3.6e6
            rec = {"id": lv["id"], "ts": t, "token": k, "symbol": p["symbol"], "dex": p["dex"], "pair": p["pair"],
                   "price": p["price"], "liq_usd": round(p["liq_usd"]), "reserve_usd": round(p["reserve_usd"]),
                   "mcap": round(p["mcap"]), "age_h": round(age_h, 2), "reasons": search_reasons(p, None) or ["re-ask of watch"],
                   "url": p["url"]}
            v = evaluate(s, t, rec, p, None, recheck=True)
            if v["action"] == "watch":
                v["action"] = "pass"; lv["status"] = "pass"
            rech += 1
    no = outcomes(s, t)
    s["api"] = apis.STATS
    st["equity"] = round(equity(s), 2)
    cyc = {"ts": t, **st, **counts, "rechecks": rech, "outcomes_resolved": no, "open": len(s["positions"]),
           "cash": round(s["cash"], 2), "secs": round(time.time() - t0, 1),
           "api": {h: dict(v) for h, v in apis.STATS.items()}}
    log("cycles", cyc)
    s["last_full"] = t
    return cyc


def tick(full=False):
    s = load_state()
    t = now()
    if full or t - s.get("last_full", 0) >= 290:
        cyc = full_cycle(s, t)
        print(f"{iso(t)} BRT full cycle: {json.dumps({k: v for k, v in cyc.items() if k != 'api'})}")
    n = mark(s, time.time())
    s["last_mark"] = time.time()
    save_state(s)
    return n


if __name__ == "__main__":
    import sys
    tick(full="--full" in sys.argv)
