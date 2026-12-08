#!/usr/bin/env python3
"""Sellability (anti-honeypot) pre-screen for ERC-20 tokens — NFS :: NEED FOR SWEEP :: GhostBird.

Read-only: uses eth_call only, never sends transactions.

WHAT THIS DOES (all via eth_call from a holder address):
  1. name()/decimals()/balanceOf(holder)/paused() reads.
  2. transfer(1) holder -> dead address          (plain movement)
  3. transfer(1) holder -> a fresh address       (catches dead-address special-casing)
  4. transfer(1) holder -> AMM pair (if given)   (catches pair-restricted / sell-blocked tokens)
  5. transferFrom without allowance, from a third party: a healthy token reverts with an
     allowance-style reason. Any OTHER revert reason (blacklist, trading disabled, ...) is flagged.
  6. blacklist probes: isBlacklisted(holder)/blacklisted(holder)/isBlackListed(holder) when present.

WHAT THIS CANNOT DO (be honest about it):
  - Detect fee-on-transfer / sell-tax tokens. That needs balance deltas from a REAL (or forked)
    transfer; eth_call returns no state. The old docstring claimed this; it was never implemented.
  - Prove a token is safe. A clean result means "no red flag found by static simulation".
    The only definitive test is a tiny real swap, or a fork run (anvil/hardhat) of a full sell.
  - A holder with zero balance cannot be tested: result is sellable=None (unknown), not True.

HOLDER DISCOVERY (v2.2): the sell-path test needs an address that holds the token. --discover-holder
scans recent Transfer logs for a recipient (EOA preferred) that still has a balance, then runs the
holder->pair transfer from it. Without a holder the result is sellable=None / sell_check="unverified",
never True. (Testing a transfer FROM the pair, as classify_tokens.py did, proves nothing: honeypots
allow buys and block sells.)

Usage:
  nfsw_polygon_token_safety.py <rpc_url> <token> [holder] [--pair PAIR] [--discover-holder]
  nfsw_polygon_token_safety.py <rpc_url> --batch SYM [SYM ...] [--holder H] [--discover-holder] [--update FILE]
     (batch reads token/pair from nfsw_polygon_shortlist.json + nfsw_polygon_v2_pools.json next to this
      script and, with --update, MERGES results into nfsw_polygon_sellability.json, keeping any
      existing keys such as sell_quote_wpol. A None (untestable) result never downgrades an existing
      sellable=True; it only records sell_check="unverified". A real failure sets sellable=False.)
"""
import argparse, json, os, sys, urllib.request

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path = [p for p in sys.path if p not in ("", ".")]   # never import from the CWD
from eth_utils import keccak, to_checksum_address as _cs
from eth_abi import encode as abi_encode

DEAD = _cs("0x000000000000000000000000000000000000dEaD")
FRESH = _cs("0x00000000000000000000000000000000c0ffee01")
THIRD = _cs("0x00000000000000000000000000000000c0ffee02")
DEFAULT_HOLDER = "0x2b6AD79Ee4B2c6158Eed275E0B7eb4FfD3884aF7"
VERSION = "nfsw_polygon_token_safety 2.2 (GhostBird lottery audit pass 2026-12-07)"


def rpc(url, method, params, timeout=20):
    body = json.dumps({"jsonrpc": "2.0", "id": 1, "method": method, "params": params}).encode()
    req = urllib.request.Request(url, body, {"Content-Type": "application/json", "User-Agent": "samb/2.1"})
    with urllib.request.urlopen(req, timeout=timeout) as r:
        j = json.load(r)
    if "error" in j:
        raise RuntimeError(json.dumps(j["error"])[:300])
    return j["result"]


def sel(s): return "0x" + keccak(text=s)[:4].hex()
def enc(t, v): return abi_encode(t, v).hex()


def call(url, to, data, frm=None):
    tx = {"to": to, "data": data}
    if frm: tx["from"] = frm
    return rpc(url, "eth_call", [tx, "latest"])


TRANSFER_TOPIC = "0x" + keccak(text="Transfer(address,address,uint256)").hex()


def find_holder(url, token, pair=None, windows=6, span=2000, max_candidates=40):
    """Find an address that currently holds `token` (EOA preferred). Returns (address|None, note).
    Uses eth_getLogs over recent blocks; shrinks the window if the RPC rejects the range."""
    try: head = int(rpc(url, "eth_blockNumber", []), 16)
    except Exception as e: return None, "blockNumber failed: " + str(e)[:80]
    skip = {x.lower() for x in (DEAD, "0x0000000000000000000000000000000000000000", token, pair or "") if x}
    seen, cands, note = set(), [], "no Transfer logs found"
    hi = head
    for _ in range(windows):
        lo = max(0, hi - span + 1)
        try:
            logs = rpc(url, "eth_getLogs", [{"address": token, "fromBlock": hex(lo), "toBlock": hex(hi), "topics": [TRANSFER_TOPIC]}])
        except Exception as e:
            note = "getLogs failed: " + str(e)[:80]
            if span > 250: span //= 4; continue
            break
        for lg in reversed(logs or []):
            if len(lg.get("topics", [])) < 3: continue
            a = _cs("0x" + lg["topics"][2][-40:])
            if a.lower() in skip or a in seen: continue
            seen.add(a); cands.append(a)
        if len(cands) >= max_candidates: break
        hi = lo - 1
        if hi <= 0: break
    best = None
    for a in cands[:max_candidates]:
        ok, bal = _try(lambda: int(call(url, token, sel("balanceOf(address)") + enc(["address"], [a])), 16))
        if not ok or bal <= 0: continue
        okc, code = _try(lambda: rpc(url, "eth_getCode", [a, "latest"]))
        if okc and code in ("0x", "0x0"): return a, "EOA holder from recent Transfer logs"
        best = best or a                                  # contract holder as fallback
    if best: return best, "contract holder from recent Transfer logs (no EOA found)"
    return None, note if not cands else "candidates found but none holds a balance now"


def _try(fn):
    try: return True, fn()
    except Exception as e: return False, str(e)


def _transfer_sim(url, token, holder, to):
    ok, r = _try(lambda: call(url, token, sel("transfer(address,uint256)") + enc(["address", "uint256"], [to, 1]), frm=holder))
    if not ok: return "REVERT: " + r[:160]
    # Empty return is legal for USDT-style tokens, so it is "ok" iff the call did not revert.
    return "ok" if r in ("0x", "0x0") or int(r, 16) == 1 else "returned-false"


def check(url, token, holder=DEFAULT_HOLDER, pair=None):
    out = {"token": token, "holder": holder}
    ok, r = _try(lambda: call(url, token, sel("decimals()")))
    try: out["decimals"] = int(r, 16) if ok else None
    except ValueError: out["decimals"] = None
    if out["decimals"] is None: out["decimals_err"] = str(r)[:120]
    ok, r = _try(lambda: int(call(url, token, sel("balanceOf(address)") + enc(["address"], [holder])), 16))
    out["holder_balance"] = r if ok else None
    if not ok: out["balance_err"] = str(r)[:120]
    ok, r = _try(lambda: int(call(url, token, sel("paused()")), 16) == 1)
    out["paused"] = r if ok else "n/a"

    out["transfer_sim"] = _transfer_sim(url, token, holder, DEAD)                 # kept key (compat)
    out["transfer_fresh_sim"] = _transfer_sim(url, token, holder, FRESH)
    out["transfer_pair_sim"] = _transfer_sim(url, token, holder, pair) if pair else "skipped"

    # transferFrom with NO allowance from a third party: expect an allowance-style revert.
    ok, r = _try(lambda: call(url, token, sel("transferFrom(address,address,uint256)")
                              + enc(["address", "address", "uint256"], [holder, DEAD, 1]), frm=THIRD))
    if ok:
        out["transferFrom_sim"] = "SUSPICIOUS: succeeded without allowance"
    elif any(k in r.lower() for k in ("allowance", "approved", "insufficient", "exceeds", "0xfb8f41b2", "0x13be252b")):
        out["transferFrom_sim"] = "ok (reverts on allowance as expected)"
    else:
        out["transferFrom_sim"] = "FLAG: unexpected revert: " + r[:140]

    out["blacklist_flag"] = False
    for fn in ("isBlacklisted(address)", "blacklisted(address)", "isBlackListed(address)"):
        ok, r = _try(lambda: int(call(url, token, sel(fn) + enc(["address"], [holder])), 16))
        if ok and r == 1: out["blacklist_flag"] = fn

    bal = out["holder_balance"]
    checks = [out["transfer_sim"] == "ok", out["transfer_fresh_sim"] == "ok",
              out["transfer_pair_sim"] in ("ok", "skipped"),
              not out["transferFrom_sim"].startswith(("SUSPICIOUS", "FLAG")),
              out["paused"] is not True, not out["blacklist_flag"]]
    if not bal:                      out["sellable_sim"] = None   # untestable without a balance
    else:                            out["sellable_sim"] = all(checks)
    out["sell_check"] = "verified" if out["sellable_sim"] is True and pair else ("failed" if out["sellable_sim"] is False else "unverified")
    out["fee_on_transfer"] = "NOT-TESTED (needs balance deltas on a fork or real tx)"
    out["checker"] = VERSION
    return out


def _resolve_holder(url, token, pair, holder, discover):
    if discover:
        h, note = find_holder(url, token, pair)
        if h: return h, note
        return holder, "discovery failed (" + note + "); using supplied holder"
    return holder, "supplied holder"


def _batch(url, syms, holder, update, discover=False):
    short = json.load(open(os.path.join(HERE, "nfsw_polygon_shortlist.json")))
    pools = json.load(open(os.path.join(HERE, "nfsw_polygon_v2_pools.json")))
    store_path = update or None
    store = json.load(open(store_path)) if store_path and os.path.exists(store_path) else {}
    for sym in syms:
        if sym not in short:
            print(sym, "not in shortlist, skipped", file=sys.stderr); continue
        token = short[sym]["address"]; pair = (pools.get(sym) or {}).get("pair")
        h, hnote = _resolve_holder(url, token, pair, holder, discover)
        res = check(url, token, h, pair); res["holder_note"] = hnote
        print(sym, "->", res["sell_check"], "| sellable_sim:", res["sellable_sim"], "| pair:", res["transfer_pair_sim"][:40], "| tf:", res["transferFrom_sim"][:50])
        if store_path:
            e = store.setdefault(sym, {})                 # merge: keep sell_quote_wpol, notes, overrides
            e.update({"transfer_sim": res["transfer_sim"], "paused": res["paused"], "checked_by": VERSION,
                      "transfer_pair_sim": res["transfer_pair_sim"], "transferFrom_sim": res["transferFrom_sim"],
                      "fee_on_transfer": res["fee_on_transfer"], "sell_check": res["sell_check"],
                      "holder_note": hnote})
            if res["sellable_sim"] is True: e["sellable"] = True
            elif res["sellable_sim"] is False: e["sellable"] = False          # real failure only
            else: e.setdefault("sellable", False)                              # unknown never upgrades; never downgrades existing True
            if e.get("user_override"): e["sell_check"] = "override" if res["sell_check"] != "verified" else "verified"
    if store_path:
        tmp = store_path + ".tmp"
        json.dump(store, open(tmp, "w"), indent=1)
        os.replace(tmp, store_path)
        print("merged ->", store_path)


if __name__ == "__main__":
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("rpc_url")
    ap.add_argument("token", nargs="?")
    ap.add_argument("holder_pos", nargs="?")
    ap.add_argument("--holder")
    ap.add_argument("--pair")
    ap.add_argument("--batch", nargs="+")
    ap.add_argument("--update")
    ap.add_argument("--discover-holder", action="store_true")
    a = ap.parse_args()
    holder = a.holder or a.holder_pos or DEFAULT_HOLDER
    if a.batch: _batch(a.rpc_url, a.batch, holder, a.update, a.discover_holder)
    elif a.token:
        if a.discover_holder and not (a.holder or a.holder_pos):
            holder, note = find_holder(a.rpc_url, a.token, a.pair); holder = holder or DEFAULT_HOLDER
            print("holder discovery:", note, "->", holder, file=sys.stderr)
        print(json.dumps(check(a.rpc_url, a.token, holder, a.pair), indent=1))
    else: ap.error("give a token or --batch")
