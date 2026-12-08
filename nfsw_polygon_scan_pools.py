#!/usr/bin/env python3
"""NFSW Polygon pool scanner — sequential, checkpointed, resume-safe.   v2.2 (GhostBird, 2026-12-07)

For each token in nfsw_polygon_verified_tokens.json, ask the QuickSwap V2 factory for the token/wPOL
pair and record it when the wPOL side holds >= --min-wpol.

Fixes vs scan_polygon_pools3.py:
  * RPC failure != "no pool". Failures are retried across RPCs and, if they persist, the token is left
    NOT done (retried on the next run) and counted in the final report.
  * Progress is keyed by token ADDRESS, not symbol (duplicate/impersonator symbols were silently skipped).
  * Symbol collisions in the output are disambiguated as SYMBOL-<last4 of address> and logged.
  * Missing input file -> clear message. Decimals read on-chain when absent.
Output: nfsw_polygon_pool_scan.json (+ nfsw_polygon_pool_scan_state.json checkpoint).
Build credit: 🦞 claude.ai research · 🔬 zync · 🐉 dra69on · 👾 aoxy · 🦋 agnarez · ❤️‍🔥 0xindy · 🐇 0xfinu
"""
import argparse, json, os, sys, time, urllib.request

HERE = os.path.dirname(os.path.abspath(__file__))
RPCS = ["https://polygon.drpc.org", "https://polygon-bor-rpc.publicnode.com", "https://1rpc.io/matic"]
FACTORY = "0x5757371414417b8C6CAad45bAeF941aBc7d3Ab32"          # QuickSwap V2 factory
WPOL = "0x0d500b1d8e8ef31e21c99d1db9a6444d3adf1270"
CURRENT = {"WBTC", "WETH", "USDC", "USDC.E", "DAI", "SAND", "MANA", "WAVAX", "LDO", "UNI", "AAVE", "LINK", "CRV", "POLYDOGE", "WPOL", "WMATIC"}
_ri = 0


class RpcFail(Exception): pass


def rpc(method, params, tries=6):
    """Returns the JSON-RPC result. Raises RpcFail on transport failure, RuntimeError on a JSON-RPC error
    (e.g. a reverted eth_call) so callers can tell 'failed to ask' from 'asked, answer is no'."""
    global _ri
    for _ in range(tries):
        try:
            req = urllib.request.Request(RPCS[_ri % len(RPCS)], data=json.dumps({"jsonrpc": "2.0", "id": 1, "method": method, "params": params}).encode(),
                                         headers={"Content-Type": "application/json", "User-Agent": "Mozilla/5.0"})
            with urllib.request.urlopen(req, timeout=25) as r:
                j = json.load(r)
            if "error" in j: raise RuntimeError(json.dumps(j["error"])[:200])
            return j["result"]
        except RuntimeError: raise
        except Exception:
            _ri += 1; time.sleep(1.5)
    raise RpcFail(method)


def enc(a): return a.lower().replace("0x", "").rjust(64, "0")
def call(to, data): return rpc("eth_call", [{"to": to, "data": data}, "latest"])


def scan_one(t, min_wpol):
    """-> ('hit', record) | ('nopool', None) | ('thin', None). Raises RpcFail if it could not find out."""
    res = call(FACTORY, "0xe6a43905" + enc(t["address"]) + enc(WPOL))          # getPair(token,wPOL)
    if int(res, 16) == 0: return "nopool", None
    pair = "0x" + res[-40:]
    r = call(pair, "0x0902f1ac"); t0 = call(pair, "0x0dfe1681")                  # getReserves, token0
    b = bytes.fromhex(r[2:]); r0 = int.from_bytes(b[0:32], "big"); r1 = int.from_bytes(b[32:64], "big")
    wpol_is_0 = ("0x" + t0[-40:]).lower() == WPOL
    wpol_res, tok_res = (r0, r1) if wpol_is_0 else (r1, r0)
    if wpol_res < min_wpol * 10**18: return "thin", None
    dec = t.get("decimals")
    if dec is None: dec = int(call(t["address"], "0x313ce567"), 16)
    return "hit", {"symbol": t["symbol"], "address": t["address"], "decimals": dec, "pair": pair,
                   "wpol_reserve": wpol_res / 1e18, "token_reserve": tok_res}


def dedupe_symbols(found):
    seen, out = {}, []
    for f in found:
        s = f["symbol"]
        if s in seen and seen[s] != f["address"].lower():
            f = {**f, "symbol": f"{s}-{f['address'][-4:].upper()}", "orig_symbol": s}
            print(f"symbol collision: {s} -> {f['symbol']}", file=sys.stderr)
        seen.setdefault(s, f["address"].lower()); out.append(f)
    return out


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--data-dir", default=HERE); ap.add_argument("--min-wpol", type=float, default=100.0)
    a = ap.parse_args(argv)
    src = os.path.join(a.data_dir, "nfsw_polygon_verified_tokens.json")
    if not os.path.exists(src): raise SystemExit(f"missing input {src} (list of {{symbol,address,decimals}})")
    known = set()
    sp = os.path.join(a.data_dir, "nfsw_polygon_shortlist.json")
    if os.path.exists(sp): known = {v["address"].lower() for v in json.load(open(sp)).values()}
    toks = [t for t in json.load(open(src)) if t["symbol"].upper() not in CURRENT and t["address"].lower() not in known]
    stp = os.path.join(a.data_dir, "nfsw_polygon_pool_scan_state.json")
    state = json.load(open(stp)) if os.path.exists(stp) else {"done": [], "found": []}
    done = set(state["done"]); found = state["found"]; failed = []
    print(f"resume: {len(done)}/{len(toks)} done, {len(found)} found", flush=True)
    for i, t in enumerate(toks):
        key = t["address"].lower()
        if key in done: continue
        try:
            kind, rec = scan_one(t, a.min_wpol)
        except (RpcFail, RuntimeError, ValueError) as e:
            failed.append(t["symbol"]); print("UNRESOLVED", t["symbol"], str(e)[:60], flush=True); continue   # NOT marked done
        done.add(key)
        if kind == "hit": found.append(rec); print("HIT", t["symbol"], round(rec["wpol_reserve"], 1), flush=True)
        if i % 25 == 0:
            json.dump({"done": sorted(done), "found": found}, open(stp, "w"), indent=1); print("progress", len(done), "found", len(found), flush=True)
    json.dump({"done": sorted(done), "found": found}, open(stp, "w"), indent=1)
    out = dedupe_symbols(found)
    json.dump(out, open(os.path.join(a.data_dir, "nfsw_polygon_pool_scan.json"), "w"), indent=1)
    print(f"DONE found={len(out)} unresolved={len(failed)}" + (f" (re-run to retry: {','.join(failed[:10])}{'…' if len(failed) > 10 else ''})" if failed else ""))
    return 0 if not failed else 2


if __name__ == "__main__":
    sys.exit(main())
