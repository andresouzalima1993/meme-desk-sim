"""Read-only public market-data clients. No wallets, no keys, no signing, no orders."""
import time, json, re, urllib.request, urllib.error


def clean(x, n=24):
    """Token names are attacker-controlled: keep a safe charset only."""
    return re.sub(r"[^A-Za-z0-9 ._\-$]", "", str(x or ""))[:n].strip() or "?"

UA = {"User-Agent": "meme-desk-sim/1.0 (paper simulation, read-only)", "Accept": "application/json"}
_last = {}
MIN_GAP = {"api.dexscreener.com": 0.35, "api.geckoterminal.com": 2.1, "api.rugcheck.xyz": 4.5, "api.gopluslabs.io": 2.0}
STATS = {}  # host -> {"ok": n, "fail": n, "last_error": str}


def get(url, timeout=20, tries=3):
    host = url.split("/")[2]
    st = STATS.setdefault(host, {"ok": 0, "fail": 0, "last_error": ""})
    for i in range(tries):
        gap = MIN_GAP.get(host, 0.5)
        wait = _last.get(host, 0) + gap - time.time()
        if wait > 0:
            time.sleep(wait)
        _last[host] = time.time()
        try:
            req = urllib.request.Request(url, headers=UA)
            with urllib.request.urlopen(req, timeout=timeout) as r:
                data = json.loads(r.read().decode())
            st["ok"] += 1
            return data
        except urllib.error.HTTPError as e:
            st["last_error"] = f"HTTP {e.code}"
            if e.code == 429:
                time.sleep(10 * (i + 1))
                continue
            if e.code in (400, 404):
                break
            time.sleep(2 * (i + 1))
        except Exception as e:  # network / json
            st["last_error"] = type(e).__name__
            time.sleep(2 * (i + 1))
    st["fail"] += 1
    return None


# ---- SEARCH sources ----
def gt_pools(kind, pages=(1,)):
    out = []
    for p in pages:
        url = {"new": f"https://api.geckoterminal.com/api/v2/networks/solana/new_pools?page={p}",
               "trend": f"https://api.geckoterminal.com/api/v2/networks/solana/trending_pools?page={p}&duration=1h"}[kind]
        d = get(url)
        if not d:
            continue
        for x in d.get("data", []):
            a = x["attributes"]
            try:
                base = x["relationships"]["base_token"]["data"]["id"].split("_", 1)[1]
            except Exception:
                continue
            tx = a.get("transactions", {}) or {}
            out.append({"token": base, "pool": a.get("address"), "src": f"gt_{kind}",
                        "buyers_h1": (tx.get("h1") or {}).get("buyers"), "sellers_h1": (tx.get("h1") or {}).get("sellers"),
                        "buyers_m15": (tx.get("m15") or {}).get("buyers")})
    return out


def ds_lists():
    out = []
    for url, src in (("https://api.dexscreener.com/token-profiles/latest/v1", "ds_profiles"),
                     ("https://api.dexscreener.com/token-boosts/latest/v1", "ds_boosts"),
                     ("https://api.dexscreener.com/token-boosts/top/v1", "ds_boosts_top")):
        d = get(url)
        if isinstance(d, list):
            for x in d:
                if x.get("chainId") == "solana" and x.get("tokenAddress"):
                    out.append({"token": x["tokenAddress"], "src": src})
    return out


def ds_tokens(addrs):
    """Best pair per token (highest liquidity, pump.fun curve counted by its virtual reserve)."""
    res = {}
    addrs = list(dict.fromkeys(addrs))
    for i in range(0, len(addrs), 30):
        chunk = addrs[i:i + 30]
        d = get("https://api.dexscreener.com/tokens/v1/solana/" + ",".join(chunk))
        if d is None:
            for a in chunk:
                res.setdefault(a, "error")
            continue
        for p in d if isinstance(d, list) else []:
            t = (p.get("baseToken") or {}).get("address")
            if t not in chunk:
                continue
            pr = norm_pair(p)
            if pr is None:
                continue
            cur = res.get(t)
            if not isinstance(cur, dict) or pr["reserve_usd"] > cur["reserve_usd"]:
                res[t] = pr
    return res


PUMP_K = 30.0 * 1.073e9  # pump.fun bonding curve virtual reserves product (SOL * tokens)


def norm_pair(p):
    try:
        price = float(p.get("priceUsd") or 0)
        pn = float(p.get("priceNative") or 0)
    except Exception:
        return None
    if price <= 0:
        return None
    dex = p.get("dexId", "")
    liq = float((p.get("liquidity") or {}).get("usd") or 0)
    quote = (p.get("quoteToken") or {}).get("symbol", "")
    if dex == "pumpfun" and pn > 0 and quote == "SOL":
        sol_usd = price / pn
        vsol = (pn * PUMP_K) ** 0.5
        reserve = vsol * sol_usd
        liq_basis = "pump.fun curve (virtual reserve estimate)"
        liq_est = 2 * reserve
    else:
        reserve = liq / 2.0
        liq_basis = "DEX Screener liquidity / 2"
        liq_est = liq
    tx = p.get("txns") or {}
    vol = p.get("volume") or {}
    ch = p.get("priceChange") or {}
    g = lambda d, k: (d.get(k) or {}) if isinstance(d.get(k), dict) else {}
    return {
        "pair": p.get("pairAddress"), "dex": dex, "symbol": clean((p.get("baseToken") or {}).get("symbol", "?"), 16),
        "name": clean((p.get("baseToken") or {}).get("name", ""), 32), "quote": quote,
        "price": price, "liq_usd": liq_est, "reserve_usd": reserve, "liq_basis": liq_basis,
        "mcap": float(p.get("marketCap") or p.get("fdv") or 0),
        "created_ms": p.get("pairCreatedAt"),
        "buys_m5": g(tx, "m5").get("buys", 0), "sells_m5": g(tx, "m5").get("sells", 0),
        "buys_h1": g(tx, "h1").get("buys", 0), "sells_h1": g(tx, "h1").get("sells", 0),
        "buys_h6": g(tx, "h6").get("buys", 0), "sells_h6": g(tx, "h6").get("sells", 0),
        "vol_m5": float(vol.get("m5") or 0), "vol_h1": float(vol.get("h1") or 0),
        "vol_h6": float(vol.get("h6") or 0), "vol_h24": float(vol.get("h24") or 0),
        "chg_m5": ch.get("m5"), "chg_h1": ch.get("h1"), "chg_h6": ch.get("h6"), "chg_h24": ch.get("h24"),
        "url": "https://dexscreener.com/solana/" + re.sub(r"[^A-Za-z0-9]", "", str(p.get("pairAddress") or "")),
        "sol_usd": (price / pn) if (quote == "SOL" and pn > 0) else None,
    }


# ---- RISK sources ----
def rugcheck(token):
    return get(f"https://api.rugcheck.xyz/v1/tokens/{token}/report", timeout=30, tries=2)


def goplus(token):
    d = get(f"https://api.gopluslabs.io/api/v1/solana/token_security?contract_addresses={token}", tries=2)
    if not d or d.get("code") != 1:
        return None
    return (d.get("result") or {}).get(token)


def gt_ohlcv(pool, timeframe="minute", aggregate=1, limit=10, before=None):
    """[(ts, o, h, l, c, vol)] oldest first, in USD of the base token. None on failure."""
    url = (f"https://api.geckoterminal.com/api/v2/networks/solana/pools/{pool}/ohlcv/{timeframe}"
           f"?aggregate={aggregate}&limit={limit}&currency=usd&token=base")
    if before:
        url += f"&before_timestamp={int(before)}"
    d = get(url, tries=2)
    if not d:
        return None
    try:
        rows = d["data"]["attributes"]["ohlcv_list"]
    except Exception:
        return None
    return sorted((int(r[0]), float(r[1]), float(r[2]), float(r[3]), float(r[4]), float(r[5])) for r in rows)
