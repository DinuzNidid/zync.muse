#!/usr/bin/env python3
"""NFSW Polygon token classifier: USD price + totalSupply + sell-path check.   v2.2 (GhostBird, 2026-12-07)

Reads nfsw_polygon_pool_scan.json, writes nfsw_polygon_classified.json.

Fixes vs classify_tokens.py:
  * price_usd was wrong by ~1.6e25x: the USDC.e/wPOL reserves were swapped. Now wPOL/USD is computed
    from the correct side and sanity-checked (must be 0.001..100 USD, else abort).
  * totalSupply is read ON-CHAIN (totalSupply()); the hardcoded /home/hatch/... Etherscan helper is only
    an optional fallback via env NFSW_ETHERSCAN_CMD. A missing supply is reported as None and the token
    is marked treatment="unknown" instead of silently becoming 1:1.
  * Sellability: the old test transferred FROM THE PAIR (the buy path - honeypots allow it), so it proved
    nothing. Now it discovers a real holder and simulates holder -> pair via nfsw_polygon_token_safety.
    sellable_sim: True (verified) | False (failed) | None (no holder found: UNVERIFIED).
    sell_check: verified | failed | unverified.
  * RPC failures raise instead of becoming None/False. Symbol collisions disambiguated.
Env: NFSW_ETHERSCAN_CMD="python3 /path/etherscan_api.py"  (optional)
Build credit: 🦞 claude.ai research · 🔬 zync · 🐉 dra69on · 👾 aoxy · 🦋 agnarez · ❤️‍🔥 0xindy · 🐇 0xfinu
"""
import argparse, json, os, shlex, subprocess, sys, time

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import nfsw_polygon_scan_pools as sp            # shared robust rpc()
import nfsw_polygon_token_safety as ts

USDC_E = "0x2791bca1f2de4661ed88a30c99a7a9449aa84174"
USDC_E_PAIR = "0x6e7a5fafcec6bb1e78bae2a1f0b612012bf14827"      # QuickSwap USDC.e/wPOL
TRILLION_SUPPLY = 1e12


def wpol_usd():
    r = sp.call(USDC_E_PAIR, "0x0902f1ac"); t0 = sp.call(USDC_E_PAIR, "0x0dfe1681")
    b = bytes.fromhex(r[2:]); r0 = int.from_bytes(b[0:32], "big"); r1 = int.from_bytes(b[32:64], "big")
    usdc_is_0 = ("0x" + t0[-40:]).lower() == USDC_E
    usdc_res, wpol_res = (r0, r1) if usdc_is_0 else (r1, r0)              # v2.1 had this inverted
    px = (usdc_res / 1e6) / (wpol_res / 1e18)
    if not (0.001 <= px <= 100): raise SystemExit(f"wPOL/USD {px} outside sanity range - wrong pair or reserves?")
    return px


def total_supply(addr, dec):
    try:
        return int(sp.call(addr, "0x18160ddd"), 16) / 10**dec                # totalSupply()
    except (sp.RpcFail, RuntimeError, ValueError):
        pass
    cmd = os.environ.get("NFSW_ETHERSCAN_CMD")
    if cmd:
        try:
            res = subprocess.run(shlex.split(cmd) + ["137", "stats", "tokensupply", f"contractaddress={addr}"], capture_output=True, text=True, timeout=40)
            j = json.loads(res.stdout)
            if j.get("status") == "1": return int(j["result"]) / 10**dec
        except Exception:
            pass
    return None


def classify(f, px_wpol_usd, discover=True):
    dec = f["decimals"]
    price_wpol = f["wpol_reserve"] / (f["token_reserve"] / 10**dec) if f["token_reserve"] else 0
    supply = total_supply(f["address"], dec)
    treatment = "unknown" if supply is None else ("trillion" if supply >= TRILLION_SUPPLY else "1:1")
    # sell path: real holder -> pair
    sellable, sell_check, hnote = None, "unverified", "discovery off"
    if discover:
        holder, hnote = ts.find_holder(sp.RPCS[0], f["address"], f["pair"])
        if holder:
            res = ts.check(sp.RPCS[0], f["address"], holder, f["pair"])
            sellable, sell_check = res["sellable_sim"], res["sell_check"]
    return {**f, "price_wpol": price_wpol, "price_usd": price_wpol * px_wpol_usd, "supply": supply, "treatment": treatment,
            "sellable_sim": sellable, "sell_check": sell_check, "holder_note": hnote}


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--data-dir", default=HERE); ap.add_argument("--no-discover", action="store_true")
    a = ap.parse_args(argv)
    found = json.load(open(os.path.join(a.data_dir, "nfsw_polygon_pool_scan.json")))
    px = wpol_usd(); print(f"wPOL price: ${px:.4f}", flush=True)
    out = []
    for f in found:
        out.append(classify(f, px, discover=not a.no_discover))
        c = out[-1]; print(f"{c['symbol']}: ${c['price_usd']:.6g} supply={c['supply']} -> {c['treatment']} sell_check={c['sell_check']}", flush=True)
        time.sleep(0.3)
    json.dump(out, open(os.path.join(a.data_dir, "nfsw_polygon_classified.json"), "w"), indent=1)
    unk = sum(1 for c in out if c["treatment"] == "unknown"); unv = sum(1 for c in out if c["sell_check"] == "unverified")
    print(f"DONE {len(out)} | treatment unknown: {unk} | sell_check unverified: {unv}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
