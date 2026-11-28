"""Offline tests for the GoPlus Solana token_security parser and the new-token fallback.
No network, no engine loop, no wallets.
"""
import unittest
import apis
import desk


MINT = "8sAxwsNzhRj6LF5npy1HtPir94TzSgP1QaczUmGcpump"
RECORD = {
    "balance_mutable_authority": {"authority": [], "status": "0"},
    "freezable": {"status": "0"},
    "mintable": {"status": "0"},
    "non_transferable": "0",
    "transfer_hook": [],
}


def old_parser(d, token):
    """v2 parser before the fix: code must be int 1, exact key only, empty/falsy → None."""
    if not d or d.get("code") != 1:
        return None
    return (d.get("result") or {}).get(token)


class ParseGoPlus(unittest.TestCase):
    def test_exact_key_code_int(self):
        d = {"code": 1, "message": "ok", "result": {MINT: RECORD}}
        r = apis.parse_goplus_response(d, MINT)
        self.assertEqual(r["status"], "ok")
        self.assertEqual(r["reason"], "exact")
        self.assertEqual(r["data"]["mintable"]["status"], "0")
        self.assertTrue(old_parser(d, MINT))

    def test_code_as_string(self):
        d = {"code": "1", "message": "ok", "result": {MINT: RECORD}}
        r = apis.parse_goplus_response(d, MINT)
        self.assertEqual(r["status"], "ok")
        self.assertIsNone(old_parser(d, MINT), "old parser rejected code='1'")

    def test_casefold_unique_key(self):
        d = {"code": 1, "message": "ok", "result": {MINT.lower(): RECORD}}
        r = apis.parse_goplus_response(d, MINT)
        self.assertEqual(r["status"], "ok")
        self.assertEqual(r["reason"], "casefold")
        self.assertIsNone(old_parser(d, MINT), "old parser required exact case")

    def test_single_key_payload(self):
        other = "Fo2HAwr7ZAUM2bSZ7MWSi16e3aWGpbw5MsUDYCttpump"
        d = {"code": 1, "message": "ok", "result": {other: RECORD}}
        r = apis.parse_goplus_response(d, MINT)
        self.assertEqual(r["status"], "ok")
        self.assertEqual(r["reason"], "single_key")
        self.assertIsNone(old_parser(d, MINT))

    def test_empty_result_is_missing(self):
        d = {"code": 1, "message": "ok", "result": {}}
        r = apis.parse_goplus_response(d, MINT)
        self.assertEqual(r["status"], "missing")
        self.assertEqual(r["reason"], "empty_result")
        self.assertIsNone(old_parser(d, MINT))

    def test_null_result_is_missing(self):
        d = {"code": 1, "message": "ok", "result": None}
        r = apis.parse_goplus_response(d, MINT)
        self.assertEqual(r["status"], "missing")
        self.assertEqual(r["reason"], "empty_result")

    def test_rate_limited_4029(self):
        d = {"code": 4029, "message": "The access frequency is too high", "result": None}
        r = apis.parse_goplus_response(d, MINT)
        self.assertEqual(r["status"], "error")
        self.assertEqual(r["reason"], "rate_limited")
        self.assertIsNone(old_parser(d, MINT))

    def test_rate_limited_by_message(self):
        d = {"code": 99, "message": "access frequency too high, try again", "result": None}
        r = apis.parse_goplus_response(d, MINT)
        self.assertEqual(r["status"], "error")
        self.assertEqual(r["reason"], "rate_limited")

    def test_bad_address(self):
        d = {"code": 7013, "message": "Address format error!", "result": None}
        r = apis.parse_goplus_response(d, MINT)
        self.assertEqual(r["status"], "error")
        self.assertEqual(r["reason"], "bad_address")

    def test_http_empty(self):
        r = apis.parse_goplus_response(None, MINT)
        self.assertEqual(r["status"], "error")
        self.assertEqual(r["reason"], "http_or_empty")

    def test_empty_record_not_ok(self):
        d = {"code": 1, "message": "ok", "result": {MINT: {}}}
        r = apis.parse_goplus_response(d, MINT)
        self.assertEqual(r["status"], "missing")
        self.assertFalse(old_parser(d, MINT), "empty dict is falsy in the old parser too")


def _dossier(age_h, goplus, gate=True):
    # Minimal dossier that passes the fixed buy gate when gate=True (organic, not late, exit ≤3).
    lead = {
        "reasons": ["buy/sell imbalance", "unique-buyer surge"],
        "mcap": 100_000,
        "age_h": age_h,
    }
    flow = {
        "buy_sell_ratio_h1": 1.5,
        "holders": 500,
        "unique_buyers_h1": 40,
        "buys_h1": 80,
        "avg_trade_usd_h1": 200,
        "chg_h1": 10,
        "chg_h6": 20,
        "chg_h24": 30,
        "chg_m5": 2,
    }
    risk = {
        "status": "clean",
        "holders": 500,
        "top10_pct": 12,
        "goplus": goplus,
        "goplus_reason": "empty_result" if goplus != "ok" else "exact",
    }
    whale = {"insiders_detected": 0, "insider_holders_top": 0}
    liq = {"round_trip_cost_pct": 4.0, "liq_to_mcap": 0.2}
    return {"lead": lead, "flow": flow, "risk": risk, "whale": whale, "liquidity": liq, "recheck": False}


class JudgeFallback(unittest.TestCase):
    def test_buy_when_goplus_ok_even_if_new(self):
        v = desk.judge(_dossier(0.01, "ok"))
        self.assertEqual(v["action"], "buy")

    def test_hold_buy_when_goplus_missing_and_new(self):
        v = desk.judge(_dossier(0.01, "missing"))
        self.assertEqual(v["action"], "watch")
        self.assertIn("goplus_missing on new token", v["why"])

    def test_hold_buy_when_goplus_error_and_new(self):
        v = desk.judge(_dossier(0.2, "error"))
        self.assertEqual(v["action"], "watch")

    def test_fail_open_when_goplus_missing_but_older(self):
        # MEMECARD was 8.28h missing; policy must not zero that buy.
        v = desk.judge(_dossier(8.28, "missing"))
        self.assertEqual(v["action"], "buy")
        self.assertEqual(v["why"], "gate passed")

    def test_fail_open_pumpchan_age(self):
        v = desk.judge(_dossier(48.12, "missing"))
        self.assertEqual(v["action"], "buy")

    def test_recheck_still_new_passes(self):
        d = _dossier(0.2, "missing")
        d["recheck"] = True
        v = desk.judge(d)
        self.assertEqual(v["action"], "pass")
        self.assertIn("after recheck", v["why"])


if __name__ == "__main__":
    unittest.main(verbosity=2)
