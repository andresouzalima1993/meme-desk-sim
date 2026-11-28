"""Sample-size and small-bank growth statistics (no Sharpe: the goal is the growth multiple of a small bank)."""
import random, statistics as stt
import desk


def trade_stats(closes):
    n = len(closes)
    if not n:
        return {"n": 0, "verdict": "no closed trades yet"}
    pnl = [c["pnl"] for c in closes]
    ret = [c["ret_pct"] for c in closes]
    pos = sorted([x for x in pnl if x > 0], reverse=True)
    neg = [x for x in pnl if x < 0]
    rnd = random.Random(7)
    boots = sorted(stt.mean(rnd.choices(pnl, k=n)) for _ in range(2000)) if n >= 2 else [pnl[0]]
    out = {"n": n, "wins": len(pos), "win_rate": len(pos) / n, "mean_ret_pct": stt.mean(ret), "median_ret_pct": stt.median(ret),
           "total_pnl": sum(pnl), "best_pct": max(ret), "worst_pct": min(ret),
           "top3_share": (sum(pos[:3]) / sum(pos)) if pos else None,
           "profit_factor": (sum(pos) / -sum(neg)) if neg else None,
           "ci90_mean_pnl": [boots[int(0.05 * len(boots))], boots[int(0.95 * len(boots)) - 1]],
           "rugs": sum(1 for c in closes if c["reason"] == "RUG")}
    lo, hi = out["ci90_mean_pnl"]
    out["verdict"] = ("noise: fewer than 30 trades" if n < 30 else
                      "edge not proven (90% CI crosses zero)" if lo <= 0 <= hi else
                      "positive edge (90% CI above zero)" if lo > 0 else "negative edge (90% CI below zero)")
    return out


def frac_for_multiple(book, m):
    if desk.prof_of(book) == "CONS":
        return 0.015 / 0.30
    for r in desk.LADDER["rungs"]:
        if m >= r["from_x"] and (r["to_x"] is None or m < r["to_x"]):
            if r.get("sizing") == "risk":
                return r["risk_pct"] / r["stop_dist"]
            w = 0 if r["to_x"] is None else (m - r["from_x"]) / (r["to_x"] - r["from_x"])
            return r["frac_start"] + (r["frac_end"] - r["frac_start"]) * max(0, min(1, w))
    return 0.05


def ruin_mc(book, closes, n_trades=100, paths=3000):
    """Bootstrap the book's own per-trade returns (after all costs) through its sizing rules for n_trades trades."""
    rets = [c["ret_pct"] / 100 for c in closes]
    if len(rets) < 5:
        return {"ok": False, "why": "needs at least 5 closed trades"}
    start = desk.BOOK_META[book]["start"]
    ruin_lvl = max(desk.LADDER["ruin_below_usd"], 0.0) if desk.prof_of(book) == "LADDER" else 0.10 * start
    lock = desk.LADDER["profit_lock"]
    rnd = random.Random(11)
    finals, ruined, maxm = [], 0, []
    for _ in range(paths):
        bank, locked, nxt, last, peak = start, 0.0, start * lock["every_multiple"], start, start
        for _ in range(n_trades):
            m = (bank + locked) / start
            f = frac_for_multiple(book, m)
            bank += bank * f * rnd.choice(rets)
            if desk.prof_of(book) == "LADDER" and bank + locked >= nxt:
                a = lock["lock_frac_of_new_gains"] * (bank + locked - last)
                bank -= a; locked += a; last = bank + locked
                while nxt <= bank + locked: nxt *= lock["every_multiple"]
            peak = max(peak, bank + locked)
            if bank < ruin_lvl:
                ruined += 1
                break
        finals.append((bank + locked) / start)
        maxm.append(peak / start)
    finals.sort()
    return {"ok": True, "n_trades": n_trades, "p_ruin": ruined / paths, "median_x": finals[len(finals) // 2],
            "mean_x": sum(finals) / len(finals), "p10_x": finals[int(0.1 * len(finals))], "p90_x": finals[int(0.9 * len(finals))],
            "p_2x": sum(1 for x in finals if x >= 2) / paths, "p_10x": sum(1 for x in finals if x >= 10) / paths,
            "median_max_x": sorted(maxm)[len(maxm) // 2]}
