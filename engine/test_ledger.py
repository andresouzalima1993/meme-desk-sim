"""Consistency checks for ledger.py on the real data/ files (paper only, no network). Run: python3 test_ledger.py"""
import json, sitebuild, desk, ledger

def main():
    s = desk.load_state()
    trades = sitebuild.rd("trades"); cycles = sitebuild.rd("cycles")
    B = [sitebuild.book_summary(s, b, trades, cycles) for b in s["books"].values()]
    marks = {(b["name"], round(p["entry_ts"], 3)): {"liq_value": desk.liq_value(p, s), "last_price": p["last_price"],
             "unrealized": desk.liq_value(p, s) - p["cost"] * (p["qty"] / p["qty0"]), "ret_pct": 0}
             for b in s["books"].values() for p in b["positions"].values()}
    L = ledger.build(trades, s, B, marks)
    n_entry = sum(1 for t in trades if t["type"] == "ENTRY"); assert len(L["trades"]) == n_entry
    for r in L["trades"]:
        if r["status"] == "closed":
            got = sum(x["proceeds"] for x in r["partial_exits"]) - r["cost_usd"]
            assert abs(got - r["pnl_usd"]) < 0.02, (r["book"], r["symbol"], got, r["pnl_usd"])
    nopen = sum(1 for r in L["trades"] if r["status"] == "open")
    assert nopen == sum(len(b["positions"]) for b in s["books"].values()), "open count mismatch"
    for b in B:
        rows = [d for d in L["daily"] if d["book"] == b["name"]]
        tr = [r for r in L["trades"] if r["book"] == b["name"]]
        assert abs(sum(d["realized"] for d in rows) - sum(r["pnl_usd"] for r in tr if r["status"] == "closed")) < 1e-6
        # equity = start + closed P&L + open-position P&L (incl. partial-exit proceeds), at the same instant (tolerance: marks drift between samples)
        eq_calc = b["start"] + sum(r["pnl_usd"] for r in tr if r["pnl_usd"] is not None)
        assert abs(eq_calc - rows[-1]["end_eq"] - b["locked"] * 0) < 0.5, (b["name"], eq_calc, rows[-1]["end_eq"])
    print("ledger ok:", len(L["trades"]), "trades,", nopen, "open,", len(L["daily"]), "daily rows")

if __name__ == "__main__":
    main()
