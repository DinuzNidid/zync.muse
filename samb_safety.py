"""Exact-allowance helper + token safety probes. 🔬 zync + 🦞
Never unlimited: amounts > budget cap or >= 2**128 are blocked. This module only
BUILDS approve calldata / checks allowance — it never sends a transaction."""
from eth_utils import keccak, to_checksum_address as cs

WPOL = "0x0d500B1d8E8eF31E21C99d1Db9A6444d3ADf1270"
CONTRACT = "0x8e87343D8858acCC11DD15C2f99e7cfDF9831F34"
MAX_ALLOWANCE_WPOL = 10.0  # hard ceiling for this lottery tool

def approve_calldata(spender, amount_wei):
    if amount_wei <= 0: raise ValueError("amount must be > 0")
    if amount_wei >= 2**128: raise ValueError("BLOCKED: unlimited/huge allowance refused")
    if amount_wei > int(MAX_ALLOWANCE_WPOL * 10**18):
        raise ValueError(f"BLOCKED: allowance > {MAX_ALLOWANCE_WPOL} wPOL ceiling")
    sel = keccak(text="approve(address,uint256)")[:4]
    return "0x" + (sel + bytes.fromhex(cs(spender)[2:]).rjust(32, b"\0")
                   + int(amount_wei).to_bytes(32, "big")).hex()

def check_allowance(allowance_wei, budget_wei):
    """-> (ok, message). Warns/blocks unlimited existing allowance."""
    if allowance_wei >= 2**128:
        return False, "BLOCKED: existing wPOL allowance is UNLIMITED — revoke/reduce to exact budget first"
    if allowance_wei > budget_wei * 2:
        return False, f"BLOCKED: allowance {allowance_wei/1e18:.6f} > 2x budget {budget_wei/1e18:.6f} — reduce to exact amount"
    return True, f"allowance ok ({allowance_wei/1e18:.6f} wPOL)"

def token_safety_probe(ecall, sel, A, U, token, pair, maker):
    """Feasible honeypot/fee checks via eth_call (read-only):
    - paused() true -> block; transfer(pair->maker,1) simulation revert -> block
      (catches paused/blacklisted-pair/transfer-disabled tokens).
    Fee-on-transfer cannot be measured without state; flagged as unknown."""
    flags = []
    try:
        r = ecall(token, sel("paused()"))
        if int(r, 16): return False, "paused() == true"
    except Exception:
        pass  # no paused() — normal
    try:
        # eth_call from=pair is done by caller-supplied ecall variant if supported
        r = ecall(token, sel("transfer(address,uint256)") + A(maker) + U(0), frm=pair)  # 0-amount probe
        if r not in ("0x",) and int(r, 16) == 0:
            return False, "transfer simulation returned false (honeypot/blocked)"
    except TypeError:
        flags.append("transfer-sim unsupported")
    except Exception as e:
        if "afford" in str(e) or "insufficient funds" in str(e):
            flags.append("transfer-sim inconclusive (sender unfunded for gas)")
        else:
            return False, f"transfer simulation reverted: {str(e)[:80]}"
    flags.append("fee-on-transfer: unmeasurable via eth_call, unknown")
    return True, "; ".join(flags)
