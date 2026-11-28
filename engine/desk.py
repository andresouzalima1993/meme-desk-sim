"""Paper-only memecoin desk, v2. Seats: SEARCH, FLOW, RISK, WHALE, LIQUIDITY, PAPER-EXEC + JUDGE (coded rules).
PAPER SIMULATION ONLY: never creates or uses wallets, keys, signatures or real orders. Public read-only data.
v2 (27/11 22:30 BRT): 4 books = 2 strategies (MOMO: buy after the verdict; DIP: wait for a 15% pullback) x 2 profiles
(CONS: US$1000, 1.5% risk sizing; AGGR: US$100, 30% of bank per entry, compounding, runners + moonbag)."""
import json, os, time, math, random, datetime as dt
import apis

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
DATA = os.path.join(ROOT, "data")
STATE = os.path.join(DATA, "state.json")
BRT = dt.timezone(dt.timedelta(hours=-3))  # Brazil has no DST since 2019

CFG = {
    "size_usd": 50.0,                       # reference size for the LIQUIDITY seat's cost estimate
    "gas_sol_per_swap": 0.002,              # 5000-lamport base + ~0.001 SOL priority + ~0.001 SOL Jito tip
    "sol_usd_default": 140.0,
    "entry_slip": 0.010, "exit_slip": 0.010,  # adverse latency slippage vs the freshest observed price
    "max_liq_frac": 0.02,                   # position size capped at 2% of pool liquidity
    "min_order_usd": 5.0,
    # SEARCH filters
    "min_reserve_usd": 4000, "max_age_h": 72, "max_mcap": 20e6, "max_new_leads": 6,
    # gate (fixed, like the post)
    "gate_buy": 0.70, "gate_organic": 0.65, "gate_exit_risk": 3, "watch_recheck_min": 30,
    # If GoPlus has no data, do not buy tokens younger than this (hours). Older misses stay fail-open
    # (blocking every GoPlus miss would have zeroed all v2 buys: 3/3 were "missing").
    "goplus_new_max_h": 0.5,
    "rug_liq_usd": 1000, "gone_ticks": 2,
    "whale_sell_pct_supply": 8.0, "whale_window_s": 330, "whale_refresh_s": 170,
    "dip_pullback": 0.15, "dip_expire_h": 6, "dip_floor": 0.5,
    "excluded_symbols": {"APP"},
}

STRATS = ("MOMO", "DIP")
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
        s = json.load(open(STATE))
        if s.get("version") == 2:
            for name in BOOKS:
                if name not in s["books"]:
                    s["books"][name] = new_book(name)
            return s
    return {"version": 2, "books": {b: new_book(b) for b in BOOKS}, "cands": {}, "leads": {}, "seen": [],
            "last_full": 0, "started": now(), "seq": 0, "api": {}, "holders": {}, "gone": {}, "sol_usd": CFG["sol_usd_default"]}


def save_state(s):
    s["seen"] = s["seen"][-20000:]
    tmp = STATE + ".tmp"
    json.dump(s, open(tmp, "w"), separators=(",", ":"))
    os.replace(tmp, STATE)


def fee_for(dex, mcap=0.0):
    """Swap fee per side. pump.fun curve ~1.25%; PumpSwap uses market-cap tiers (higher for small caps)."""
    if dex.startswith("pumpfun"):
        return 0.0125
    if dex.startswith("pumpswap"):
        return 0.0100 if mcap < 5e6 else 0.0030
    if dex.startswith("meteora"):
        return 0.0100
    if dex.startswith("raydium"):
        return 0.0025
    if dex.startswith("orca"):
        return 0.0030
    return 0.0050


def gas_usd(s):
    return CFG["gas_sol_per_swap"] * (s.get("sol_usd") or CFG["sol_usd_default"])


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
    todo = [k for k, v in s["cands"].items() if k not in s["seen"] and t - v["checked"] >= 280]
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
        s["seen"].append(k)
        s["leads"][k] = {"id": lid, "pair": p["pair"], "ts": t, "symbol": p["symbol"], "price0": p["price"], "status": "lead",
                         "outcome_due": t + 24 * 3600}
        out.append((rec, p, gtinfo.get(k)))
    stats["new_leads"] = len(out)
    return out, stats


# ---------------- RISK + WHALE seats ----------------
SOFT_DANGER = ("low liquidity", "low amount of lp providers")


def risk(token, p):
    rc = apis.rugcheck(token)
    gpinfo = apis.goplus(token) or {}
    gp = gpinfo.get("data") if gpinfo.get("status") == "ok" else None
    f = {"rugcheck": "ok" if rc else "missing",
         "goplus": gpinfo.get("status") or "missing",
         "goplus_reason": gpinfo.get("reason")}
    if f["goplus"] != "ok":
        print(f"goplus_missing {p.get('symbol', token[:8])} status={f['goplus']} reason={f.get('goplus_reason')} code={gpinfo.get('code')}", flush=True)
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
    if p.get("buys_h1", 0) > 20 and p.get("sells_h1", 0) == 0:
        fails.append("no sells in 1h with >20 buys (possible honeypot)")
    if rc:
        known = rc.get("knownAccounts") or {}
        f["_pool_accounts"] = sorted({a for a, v in known.items() if (v or {}).get("type") in ("AMM", "LOCKER")} |
                                     {x for m in rc.get("markets") or [] for x in (m.get("pubkey"), m.get("liquidityA"), m.get("liquidityB")) if x})
    f["status"] = "dead" if fails else f["status"]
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
    rt = impact(sz, p["reserve_usd"]) * 2 + 2 * fee_for(p["dex"], p["mcap"]) + CFG["entry_slip"] + CFG["exit_slip"] + 2 * CFG["gas_sol_per_swap"] * CFG["sol_usd_default"] / sz
    return {"liq_usd": round(p["liq_usd"]), "liq_basis": p["liq_basis"], "reserve_usd": round(p["reserve_usd"]),
            "impact_in_pct": round(100 * impact(sz, p["reserve_usd"]), 2), "dex": p["dex"],
            "dex_fee_pct": round(100 * fee_for(p["dex"], p["mcap"]), 2), "round_trip_cost_pct": round(100 * rt, 2),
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
    # Fallback: GoPlus had no usable record. Do not buy very new tokens (honeypot window /
    # not indexed yet). Re-ask once; after ~30 min the token is no longer "new". Older
    # tokens stay fail-open because production misses were often transient and not age-tied.
    age = num(lead.get("age_h"))
    if (action == "buy" and rk.get("goplus") in ("missing", "error")
            and age is not None and age < CFG["goplus_new_max_h"]):
        if not d.get("recheck"):
            action, why = "watch", "goplus_missing on new token; re-ask in 30 min"
            notes.append("held buy: GoPlus missing and token younger than 30 min")
        else:
            action, why = "pass", "goplus_missing on new token after recheck"
            notes.append("passed: GoPlus still missing on a new token after recheck")
    ap = pb if action in ("buy", "watch") else round(1 - pb, 2)
    return {"organic": "yes" if organic else "no", "organic_p": round(o, 2), "late": "yes" if late else "no",
            "late_p": round(L, 2), "exit_risk": er, "action": action, "action_p": ap, "buy_p": pb,
            "why": why, "notes": notes}




# ================= PAPER-EXEC (v2) =================
LADDER = json.load(open(os.path.join(os.path.dirname(os.path.abspath(__file__)), "ladder.json")))
EXITS = {
    "CONS": {"hard_stop": -0.30, "trail_arm": 0.20, "trail_pct": 0.25, "tp": [(0.50, 1/3), (1.00, 1/3)], "moonbag": 0.0,
             "moon_floor": -0.30, "time_stop_h": 24, "stale_stop_h": 12, "stale_min_gain": 0.10},
    "RUNNER": {"hard_stop": -0.35, "trail_arm": 0.60, "trail_pct": 0.40, "tp": [(2.00, 0.25)], "moonbag": 0.15,
               "moon_floor": -0.50, "time_stop_h": 72, "stale_stop_h": 8, "stale_min_gain": 0.25},
}
PROFILES = {"CONS": {"start": 1000.0}, "LADDER": {"start": LADDER["start_bank"]}}
# MAIN = the desk André follows: US$ 1,000, de-risking ladder, entries right after the verdict (MOMO).
# The other four are shadow comparison books on the same signals.
BOOK_META = {"MAIN": {"strategy": "MOMO", "profile": "LADDER", "start": LADDER["main_start_bank"]}}
for _st in STRATS:
    for _pf in PROFILES:
        BOOK_META[f"{_st}-{_pf}"] = {"strategy": _st, "profile": _pf, "start": PROFILES[_pf]["start"]}
BOOKS = list(BOOK_META)


def prof_of(name):
    return BOOK_META[name]["profile"]


def strat_of(name):
    return BOOK_META[name]["strategy"]


def new_book(name):
    st = BOOK_META[name]["start"]
    return {"name": name, "start": st, "cash": st, "locked": 0.0, "next_lock": st * LADDER["profit_lock"]["every_multiple"],
            "last_lock_eq": st, "positions": {}, "pending": {}, "dipwatch": {}, "traded": [], "day": brt_day(now()),
            "day_start_eq": st, "halted": False, "max_total": st, "ruined": False, "started": now()}


def liq_value(pos, s=None):
    if pos.get("qty", 0) <= 0:
        return 0.0
    g = pos["qty"] * pos.get("last_price", pos["entry_mark"])
    v = g * (1 - impact(g, pos.get("last_reserve", 1e9)) - CFG["exit_slip"]) * (1 - fee_for(pos["dex"], pos.get("mcap", 0)))
    return max(0.0, v - (gas_usd(s) if s else 0.3))


def book_eq(b, s=None):
    """Trading equity (cash + open positions at liquidation value). Locked profits are excluded."""
    return b["cash"] + sum(liq_value(p, s) for p in b["positions"].values())


def rules_for(b, s=None):
    """Sizing + exit rules for a book right now (the ladder rung for LADDER)."""
    prof = prof_of(b["name"])
    eq = book_eq(b, s)
    if prof == "CONS":
        return {"rung": "CONS", "sizing": "risk", "risk_pct": 0.015, "stop_dist": 0.30, "max_open": 6, "daily_loss": 0.05,
                "exits": "CONS", "eq": eq, "multiple": (eq + b["locked"]) / b["start"]}
    m = (eq + b["locked"]) / b["start"]
    for r in LADDER["rungs"]:
        if m >= r["from_x"] and (r["to_x"] is None or m < r["to_x"]):
            out = dict(r, rung=r["name"], eq=eq, multiple=m)
            if r.get("sizing") != "risk":
                w = 0 if r["to_x"] is None else (m - r["from_x"]) / (r["to_x"] - r["from_x"])
                out["sizing"], out["frac"] = "frac", r["frac_start"] + (r["frac_end"] - r["frac_start"]) * max(0, min(1, w))
            return out
    return None


def size_for(b, r, p, s):
    if r["sizing"] == "risk":
        sz = r["eq"] * r["risk_pct"] / r["stop_dist"]
    else:
        sz = r["eq"] * r["frac"]
    sz = min(sz, CFG["max_liq_frac"] * p["liq_usd"], b["cash"] - gas_usd(s))
    return sz


def can_open(b, tok, r):
    if b["ruined"]: return "book ruined"
    if b["halted"]: return "daily loss limit hit"
    if tok in b["traded"] or tok in b["positions"] or tok in b["pending"]: return "already traded this token"
    if len(b["positions"]) + len(b["pending"]) >= r["max_open"]: return "max open positions"
    return ""


def open_position(s, b, tok, lead, p, ref, t, signal_ts, how, buy_p):
    r = rules_for(b, s)
    why = can_open(b, tok, r)
    sz = size_for(b, r, p, s) if not why else 0
    if not why and sz < CFG["min_order_usd"]:
        why = f"size {sz:.2f} below min order"
    if why:
        log("trades", {"ts": t, "type": "ENTRY_SKIPPED", "book": b["name"], "token": tok, "lead": lead, "reason": why})
        return
    imp = impact(sz, p["reserve_usd"])
    fee = fee_for(p["dex"], p["mcap"])
    fill = ref * (1 + CFG["entry_slip"] + imp)
    qty = sz * (1 - fee) / fill
    g = gas_usd(s)
    b["cash"] -= sz + g
    b["traded"].append(tok)
    b["positions"][tok] = {"lead": lead, "symbol": p["symbol"], "dex": p["dex"], "pair": p["pair"], "mcap": p["mcap"],
                           "entry_ts": t, "signal_ts": signal_ts, "entry_mark": ref, "entry_fill": fill, "qty0": qty, "qty": qty,
                           "cost": sz + g, "size": sz, "peak": ref, "realized": 0.0, "fees": sz * fee + g,
                           "slippage_usd": sz * (1 - fee) * (CFG["entry_slip"] + imp) / (1 + CFG["entry_slip"] + imp),
                           "tp_done": 0, "moon_only": False, "buy_p": buy_p, "last_price": ref, "last_reserve": p["reserve_usd"],
                           "last_bar_ts": int(t // 60 * 60), "rules": EXITS[r["exits"]], "rung": r["rung"], "how": how}
    log("trades", {"ts": t, "type": "ENTRY", "book": b["name"], "token": tok, "lead": lead, "symbol": p["symbol"], "how": how,
                   "ref": ref, "fill": fill, "usd": round(sz, 4), "gas_usd": round(g, 4), "fee_usd": round(sz * fee, 4),
                   "impact_pct": round(100 * imp, 3), "delay_s": round(t - signal_ts), "buy_p": buy_p, "rung": r["rung"],
                   "pct_of_bank": round(100 * sz / max(1e-9, r["eq"]), 1)})


def sell(s, b, tok, q, ref, t, reason, reserve=None):
    pos = b["positions"][tok]
    q = min(q, pos["qty"])
    gross = q * ref
    if reason == "RUG" or ref <= 0:
        proceeds, imp = 0.0, 1.0
    else:
        imp = impact(gross, reserve if reserve is not None else pos["last_reserve"])
        fee = fee_for(pos["dex"], pos["mcap"])
        g = gas_usd(s)
        proceeds = max(0.0, gross * (1 - imp - CFG["exit_slip"]) * (1 - fee) - g)
        pos["fees"] += gross * fee + g
        pos["slippage_usd"] += gross * (imp + CFG["exit_slip"])
    pos["qty"] -= q
    pos["realized"] += proceeds
    b["cash"] += proceeds
    log("trades", {"ts": t, "type": "EXIT", "book": b["name"], "reason": reason, "token": tok, "lead": pos["lead"],
                   "symbol": pos["symbol"], "ref": ref, "qty": q, "proceeds": round(proceeds, 4), "impact_pct": round(100 * imp, 3)})
    if pos["qty"] <= pos["qty0"] * 1e-6:
        pnl = pos["realized"] - pos["cost"]
        log("trades", {"ts": t, "type": "CLOSE", "book": b["name"], "token": tok, "lead": pos["lead"], "symbol": pos["symbol"],
                       "entry_ts": pos["entry_ts"], "cost": round(pos["cost"], 4), "proceeds": round(pos["realized"], 4),
                       "pnl": round(pnl, 4), "ret_pct": round(100 * pnl / pos["cost"], 2), "reason": reason,
                       "fees": round(pos["fees"], 4), "slippage_usd": round(pos["slippage_usd"], 4), "rung": pos["rung"],
                       "peak_ret_pct": round(100 * (pos["peak"] / pos["entry_mark"] - 1), 1), "buy_p": pos["buy_p"],
                       "hold_h": round((t - pos["entry_ts"]) / 3600, 2), "how": pos["how"]})
        del b["positions"][tok]


def step_bar(pos, bar, R):
    """Apply exit rules to one OHLC bar, conservatively: stop is checked first (if stop and target are both inside the
    bar, the stop wins), stops fill at the worse of the stop level and the bar close (gap-through: at the open if it opened
    below), targets fill at the lower of the level and the close; peak updates only after the checks.
    Returns [(qty, ref_price, reason)] and mutates pos (qty, peak, tp_done, moon_only)."""
    ts, o, h, l, c = bar[:5]
    e = pos["entry_mark"]
    out = []
    moon_q = pos["qty0"] * R["moonbag"]
    if pos["moon_only"]:
        stop = e * (1 + R["moon_floor"])
    else:
        stop = e * (1 + R["hard_stop"])
        if pos["peak"] >= e * (1 + R["trail_arm"]):
            stop = max(stop, pos["peak"] * (1 - R["trail_pct"]))
    if l <= stop:
        ref = min(stop, c, o if o < stop else float("inf"))
        trailing = (not pos["moon_only"]) and stop > e * (1 + R["hard_stop"])
        if trailing and moon_q > 0 and pos["qty"] > moon_q:
            q = pos["qty"] - moon_q
            pos["moon_only"] = True
            reason = "TRAIL (moonbag kept)"
        else:
            q = pos["qty"]
            reason = "MOON FLOOR" if pos["moon_only"] else ("TRAIL" if trailing else "STOP")
        pos["qty"] -= q
        out.append((q, ref, reason))
        if pos["qty"] <= pos["qty0"] * 1e-6:
            return out
    else:
        while pos["tp_done"] < len(R["tp"]) and h >= e * (1 + R["tp"][pos["tp_done"]][0]):
            lvl, fr = R["tp"][pos["tp_done"]]
            pos["tp_done"] += 1
            q = min(pos["qty"], pos["qty0"] * fr)
            pos["qty"] -= q
            out.append((q, min(e * (1 + lvl), c), f"TP+{int(lvl * 100)}%"))
    pos["peak"] = max(pos["peak"], h)
    age = (ts + 60 - pos["entry_ts"]) / 3600
    if pos["qty"] > pos["qty0"] * 1e-6 and (age >= R["time_stop_h"] or
                                            (age >= R["stale_stop_h"] and not pos["moon_only"] and pos["peak"] < e * (1 + R["stale_min_gain"]))):
        out.append((pos["qty"], c, "TIME"))
        pos["qty"] = 0
    return out


def observe(s, t):
    """Freshest view of every token any book cares about: DEX Screener pair + GeckoTerminal 1-min bars."""
    toks = set()
    for b in s["books"].values():
        toks |= set(b["positions"]) | set(b["pending"]) | set(b["dipwatch"])
    if not toks:
        return {}
    ds = apis.ds_tokens(list(toks))
    pos_toks = {k for b in s["books"].values() for k in b["positions"]}
    obs, gt_calls = {}, 0
    tick = int(t // 60)
    for k in sorted(toks, key=lambda k: k not in pos_toks):
        p = ds.get(k)
        o = {"p": p if isinstance(p, dict) else None, "ds_state": "ok" if isinstance(p, dict) else ("error" if p == "error" else "gone"), "bars": None}
        if isinstance(p, dict):
            if p.get("sol_usd"):
                s["sol_usd"] = p["sol_usd"]
            if (k in pos_toks or tick % 3 == 0) and gt_calls < 14:
                o["bars"] = apis.gt_ohlcv(p["pair"], limit=15)
                gt_calls += 1
            closes = [o["bars"][-1][4]] if o["bars"] else []
            o["px_hi"] = max([p["price"]] + closes)   # adverse for buys
            o["px_lo"] = min([p["price"]] + closes)   # adverse for sells
        obs[k] = o
    return obs


def done_bars(o, after, t):
    """Completed bars after `after`; falls back to one synthetic bar from the DEX Screener price."""
    if o["bars"]:
        return [b for b in o["bars"] if b[0] > after and b[0] + 60 <= t]
    if o["p"]:
        px = o["p"]["price"]
        m = int(t // 60 * 60) - 60
        return [(m, px, px, px, px, 0)] if m > after else []
    return []


def whale_check(s, t):
    """WHALE EXIT: refresh RugCheck top holders for tokens in position; flag if a holder dropped > 8% of supply in ~5 min."""
    flagged = {}
    toks = {k for b in s["books"].values() for k in b["positions"]}
    for k in list(s["holders"]):
        if k not in toks:
            del s["holders"][k]
    for k in toks:
        snaps = s["holders"].setdefault(k, [])
        if snaps and t - snaps[-1][0] < CFG["whale_refresh_s"]:
            continue
        rc = apis.rugcheck(k)
        if not rc or rc.get("topHolders") is None:
            continue
        skip = set((s["leads"].get(k) or {}).get("pool_accts") or [])
        known = rc.get("knownAccounts") or {}
        skip |= {a for a, v in known.items() if (v or {}).get("type") in ("AMM", "LOCKER")}
        for m in rc.get("markets") or []:
            skip |= {m.get("pubkey"), m.get("liquidityA"), m.get("liquidityB")}
        hs = {h["owner"]: h.get("pct", 0) for h in rc["topHolders"] if h.get("owner") not in skip and h.get("address") not in skip}
        floor = min(hs.values()) if len(rc["topHolders"]) >= 20 and hs else 0.0
        snaps.append([t, hs, floor])
        del snaps[:-6]
        old = [x for x in snaps[:-1] if CFG["whale_window_s"] * 0.7 <= t - x[0] <= CFG["whale_window_s"] * 2.2]
        if not old:
            continue
        o_ts, o_hs, _ = old[-1]
        for own, pct in o_hs.items():
            drop = pct - hs.get(own, floor)
            if drop > CFG["whale_sell_pct_supply"]:
                flagged[k] = f"holder {own[:6]}… sold {drop:.1f}% of supply in {round((t - o_ts) / 60)} min"
                break
    return flagged


def manage(s, t):
    """Every minute: day roll, entries (MOMO pending, DIP pullbacks), exits on 1-min bars, rugs, whale exits, profit lock."""
    obs = observe(s, t)
    whales = whale_check(s, t) if any(b["positions"] for b in s["books"].values()) else {}
    day = brt_day(t)
    for b in s["books"].values():
        if b["day"] != day:
            b["day"], b["day_start_eq"], b["halted"] = day, book_eq(b, s), False
        # MOMO: enter at the first fresh observation after the verdict (adverse of DS / GT close), never the signal price
        for tok, q in list(b["pending"].items()):
            if t - q["signal_ts"] < 45:
                continue
            del b["pending"][tok]
            o = obs.get(tok)
            if not o or not o["p"]:
                log("trades", {"ts": t, "type": "ENTRY_SKIPPED", "book": b["name"], "token": tok, "lead": q["lead"], "reason": "no fresh price"})
                continue
            open_position(s, b, tok, q["lead"], o["p"], o["px_hi"], t, q["signal_ts"], "after verdict", q["buy_p"])
        # DIP: wait for a 15% pullback from the post-signal high
        for tok, w in list(b["dipwatch"].items()):
            o = obs.get(tok)
            if t > w["expire"]:
                del b["dipwatch"][tok]
                log("trades", {"ts": t, "type": "DIP_EXPIRED", "book": b["name"], "token": tok, "lead": w["lead"]})
                continue
            if not o or not o["p"]:
                continue
            for bar in done_bars(o, w["last_bar_ts"], t):
                w["last_bar_ts"] = bar[0]
                trig = w["high"] * (1 - CFG["dip_pullback"])
                if bar[3] <= trig:
                    del b["dipwatch"][tok]
                    if bar[4] < w["signal_price"] * CFG["dip_floor"] or o["p"]["reserve_usd"] < CFG["min_reserve_usd"]:
                        log("trades", {"ts": t, "type": "ENTRY_SKIPPED", "book": b["name"], "token": tok, "lead": w["lead"],
                                       "reason": "pullback too deep / liquidity gone (falling knife)"})
                    else:
                        open_position(s, b, tok, w["lead"], o["p"], bar[4], t,
                                      w["signal_ts"], f"dip -{int(CFG['dip_pullback']*100)}% from {w['high']:.3g}", w["buy_p"])
                    break
                w["high"] = max(w["high"], bar[2])
        # exits
        for tok, pos in list(b["positions"].items()):
            o = obs.get(tok)
            if not o or o["ds_state"] == "error":
                continue
            if o["ds_state"] == "gone" and not o["bars"]:
                s["gone"][tok] = s["gone"].get(tok, 0) + 1
                if s["gone"][tok] >= CFG["gone_ticks"]:
                    sell(s, b, tok, pos["qty"], 0.0, t, "RUG")
                continue
            s["gone"].pop(tok, None)
            p = o["p"]
            pos["last_reserve"], pos["mcap"] = p["reserve_usd"], p["mcap"] or pos["mcap"]
            if p["liq_usd"] < CFG["rug_liq_usd"]:
                sell(s, b, tok, pos["qty"], 0.0, t, "RUG"); continue
            for bar in done_bars(o, pos["last_bar_ts"], t):
                pos["last_bar_ts"] = bar[0]
                for q, ref, why in step_bar(pos, bar, pos["rules"]):
                    if tok not in b["positions"]:
                        break
                    pos["qty"] += q          # sell() removes it again, with costs
                    sell(s, b, tok, q, ref, t, why, p["reserve_usd"])
                if tok not in b["positions"]:
                    break
            if tok not in b["positions"]:
                continue
            pos["last_price"] = o["px_lo"]
            if tok in whales:
                sell(s, b, tok, pos["qty"], o["px_lo"], t, "WHALE EXIT: " + whales[tok], p["reserve_usd"])
        # daily loss limit, profit lock, ruin
        r = rules_for(b, s)
        eq = r["eq"]
        if eq < b["day_start_eq"] * (1 - r["daily_loss"]) and not b["halted"]:
            b["halted"] = True
            log("trades", {"ts": t, "type": "HALT", "book": b["name"], "reason": f"daily loss limit {int(r['daily_loss']*100)}%"})
        if prof_of(b["name"]) == "LADDER":
            total = eq + b["locked"]
            if total >= b["next_lock"]:
                amt = min(b["cash"], LADDER["profit_lock"]["lock_frac_of_new_gains"] * (total - b["last_lock_eq"]))
                if amt > 0:
                    b["cash"] -= amt; b["locked"] += amt
                    log("trades", {"ts": t, "type": "LOCK", "book": b["name"], "usd": round(amt, 2), "total": round(total, 2)})
                b["last_lock_eq"] = total
                while b["next_lock"] <= total:
                    b["next_lock"] *= LADDER["profit_lock"]["every_multiple"]
        b["max_total"] = max(b.get("max_total", b["start"]), eq + b["locked"])
        if eq < LADDER["ruin_below_usd"] and not b["positions"] and not b["ruined"]:
            b["ruined"] = True
            log("trades", {"ts": t, "type": "RUIN", "book": b["name"], "eq": round(eq, 2)})


# ---------------- 24h outcomes: every lead re-run through the SAME exit rules (shadow trade) ----------------
def shadow(bars, lead, R, t0):
    if not bars:
        return None
    first = [b for b in bars if b[0] >= t0 + 60]
    if not first:
        return None
    ref = max(first[0][1], lead["price0"])           # first observed price after the decision, never earlier
    sz = 50.0
    res = lead.get("reserve", 1e9)
    fee = fee_for(lead.get("dex", ""), lead.get("mcap", 0))
    fill = ref * (1 + CFG["entry_slip"] + impact(sz, res))
    pos = {"entry_mark": ref, "entry_ts": t0, "qty0": 1.0, "qty": 1.0, "peak": ref, "tp_done": 0, "moon_only": False}
    qty = sz * (1 - fee) / fill
    proceeds = 0.0
    for bar in first:
        for q, px, why in step_bar(pos, bar, R):
            g = q * qty * px
            proceeds += g * (1 - impact(g, res) - CFG["exit_slip"]) * (1 - fee)
        if pos["qty"] <= 1e-9:
            break
    if pos["qty"] > 1e-9:
        g = pos["qty"] * qty * first[-1][4]
        proceeds += g * (1 - impact(g, res) - CFG["exit_slip"]) * (1 - fee)
    return round(proceeds / sz - 1, 4)


def outcomes(s, t):
    due = [k for k, v in s["leads"].items() if not v.get("outcome") and t >= v["outcome_due"]]
    due = sorted(due, key=lambda k: s["leads"][k]["ts"])[:10]
    if not due:
        return 0
    pr = apis.ds_tokens(due)
    n = 0
    for k in due:
        v = s["leads"][k]
        p = pr.get(k)
        if p == "error":
            continue
        bars = apis.gt_ohlcv(v.get("pair") or (p or {}).get("pair", ""), "minute", 5, 300, before=v["ts"] + 86400 + 300) if (v.get("pair") or isinstance(p, dict)) else None
        if bars:
            bars = [b for b in bars if v["ts"] <= b[0] <= v["ts"] + 86400]
        if isinstance(p, dict):
            ret = p["price"] / v["price0"] - 1
            dead = p["liq_usd"] < CFG["rug_liq_usd"] or ret <= -0.9
        else:
            ret, dead = -1.0, True
        sc = shadow(bars, v, EXITS["CONS"], v["ts"]) if bars else None
        sr = shadow(bars, v, EXITS["RUNNER"], v["ts"]) if bars else None
        if dead:
            sc = -1.0 if sc is None else min(sc, sc)   # bars stop before the rug: remaining value is not recoverable
        v["outcome"] = {"ret_24h": round(ret, 4), "dead": dead}
        log("outcomes", {"ts": t, "lead": v["id"], "token": k, "symbol": v["symbol"], "status": v["status"], "buy_p": v.get("buy_p"),
                         "risk": v.get("risk"), "ret_24h_pct": round(100 * ret, 2), "dead": dead, "green": ret > 0 and not dead,
                         "shadow_cons_pct": None if sc is None else round(100 * sc, 2),
                         "shadow_runner_pct": None if sr is None else round(100 * sr, 2), "bars": len(bars or [])})
        n += 1
    for k in [k for k, v in s["leads"].items() if v.get("outcome") and t - v["ts"] > 3 * 86400]:
        del s["leads"][k]
    return n


# ---------------- full cycle ----------------
def evaluate(s, t, rec, p, gt, recheck=False):
    lead = s["leads"][rec["token"]]
    lead.update({"reserve": p["reserve_usd"], "dex": p["dex"], "mcap": p["mcap"]})
    rk, wh, rc = risk(rec["token"], p)
    lead["pool_accts"] = rk.pop("_pool_accounts", [])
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
    tv = time.time()                                  # decision time = after RISK + JUDGE finished
    lead["risk"], lead["buy_p"] = rk["status"], v["buy_p"]
    lead["status"] = "killed" if rk["status"] == "dead" else v["action"]
    if v["action"] == "buy":
        for b in s["books"].values():
            if strat_of(b["name"]) == "MOMO":
                b["pending"][rec["token"]] = {"lead": rec["id"], "signal_ts": tv, "buy_p": v["buy_p"]}
            else:
                b["dipwatch"][rec["token"]] = {"lead": rec["id"], "signal_ts": tv, "signal_price": p["price"], "high": p["price"],
                                               "expire": tv + CFG["dip_expire_h"] * 3600, "last_bar_ts": int(tv // 60 * 60), "buy_p": v["buy_p"]}
    if v["action"] == "watch":
        lead["recheck_due"] = t + CFG["watch_recheck_min"] * 60
    log("verdicts", {"ts": t, "decided_ts": round(tv), "lead": rec["id"], "token": rec["token"], "symbol": rec["symbol"],
                     "recheck": recheck, "risk": rk["status"], **v, "dossier": dossier})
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
                lv["status"] = "pass"
            rech += 1
    no = outcomes(s, t)
    s["api"] = apis.STATS
    books = {}
    for b in s["books"].values():
        r = rules_for(b, s)
        books[b["name"]] = {"eq": round(r["eq"], 4), "locked": round(b["locked"], 4), "open": len(b["positions"]), "rung": r["rung"]}
    cyc = {"ts": t, **st, **counts, "rechecks": rech, "outcomes_resolved": no, "books": books, "secs": round(time.time() - t0, 1),
           "api": {h: dict(v) for h, v in apis.STATS.items()}}
    log("cycles", cyc)
    s["last_full"] = t
    return cyc


def tick(full=False):
    s = load_state()
    t = now()
    if full or t - s.get("last_full", 0) >= 290:
        cyc = full_cycle(s, t)
        print(f"{iso(t)} BRT full cycle: {json.dumps({k: v for k, v in cyc.items() if k != 'api'})}", flush=True)
    manage(s, time.time())
    s["last_mark"] = time.time()
    save_state(s)
    return s
