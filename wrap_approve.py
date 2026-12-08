#!/usr/bin/env python3
"""SAMB mainnet wrap+approve — approved by zync 2026-12-08. 🔬🦞
Wrap 1.333 POL->wPOL, exact approve to SambLimitOrderV2. No bid signing."""
import json, re, sys, time, urllib.request

MAKER = "0xE4C6F36E94c41d9DE389f9421B59fcD0FB2cF83B"
WPOL = "0x0d500B1d8E8eF31E21C99d1Db9A6444d3ADf1270"
CONTRACT = "0x8e87343D8858acCC11DD15C2f99e7cfDF9831F34"
AMOUNT = 1333000000000000000  # 1.333
RPCS = ["https://polygon-bor-rpc.publicnode.com", "https://polygon.drpc.org", "https://polygon.llamarpc.com", "https://1rpc.io/matic"]
_id = 0
def rpc(method, params):
    global _id; _id += 1
    last = None
    for url in RPCS:
        try:
            req = urllib.request.Request(url, data=json.dumps(
                {"jsonrpc":"2.0","id":_id,"method":method,"params":params}).encode(),
                headers={"content-type":"application/json","user-agent":"Mozilla/5.0 samb/2.7"})
            r = json.load(urllib.request.urlopen(req, timeout=20))
            if "error" in r: raise RuntimeError(f"{method}: {r['error']}")
            return r["result"]
        except Exception as e:
            last = e
    raise RuntimeError(f"all RPCs failed {method}: {last}")

def call(to, data):
    return int(rpc("eth_call", [{"to":to,"data":data}, "latest"]), 16)
def A(a): return a.lower().replace("0x","").rjust(64,"0")
def U(n): return format(n,"064x")

# key from backup mnemonic, in memory only
import os
txt = open(os.path.expanduser(os.environ["SAMB_MNEMONIC_FILE"])).read()
m = re.search(r"24 words\):\s*([a-z]+(?: [a-z]+){23})", txt)
assert m, "mnemonic not found"
from eth_account import Account
Account.enable_unaudited_hdwallet_features()
acct = Account.from_mnemonic(m.group(1).strip(), account_path="m/44'/60'/0'/0/0")
assert acct.address.lower() == MAKER.lower(), f"address mismatch {acct.address}"
print(f"maker {acct.address} key loaded (not printed)")

chain = int(rpc("eth_chainId", []), 16)
assert chain == 137, chain
pol = int(rpc("eth_getBalance", [MAKER, "latest"]), 16)
wpol = call(WPOL, "0x70a08231" + A(MAKER))
alw = call(WPOL, "0xdd62ed3e" + A(MAKER) + A(CONTRACT))
print(f"chain {chain} POL {pol/1e18:.6f} wPOL {wpol/1e18:.6f} allowance {alw/1e18:.6f}")
assert pol > AMOUNT + 10**17, "insufficient POL for wrap+gas"

gas_price = int(rpc("eth_gasPrice", []), 16)
print(f"gasPrice {gas_price/1e9:.1f} gwei")
assert gas_price < 500*10**9, "gas price insane, abort"

def send(to, data, value, label):
    # simulate
    rpc("eth_call", [{"from":MAKER,"to":to,"data":data,"value":hex(value)}, "latest"])
    est = int(rpc("eth_estimateGas", [{"from":MAKER,"to":to,"data":data,"value":hex(value)}]), 16)
    gas = int(est * 1.3)
    assert gas < 200000, gas
    nonce = int(rpc("eth_getTransactionCount", [MAKER, "pending"]), 16)
    tx = {"to":to,"data":data,"value":value,"gas":gas,"gasPrice":gas_price,"nonce":nonce,"chainId":137}
    signed = acct.sign_transaction(tx)
    h = rpc("eth_sendRawTransaction", ["0x"+signed.raw_transaction.hex()])
    print(f"{label} sent {h} gas {gas}")
    for _ in range(60):
        r = rpc("eth_getTransactionReceipt", [h])
        if r:
            assert int(r["status"],16) == 1, f"{label} reverted {h}"
            print(f"{label} confirmed block {int(r['blockNumber'],16)} gasUsed {int(r['gasUsed'],16)}")
            return h
        time.sleep(3)
    raise RuntimeError(f"{label} no receipt {h}")

result = {}
if wpol < AMOUNT:
    need = AMOUNT - wpol
    print(f"wrapping {need/1e18} POL")
    result["wrap_tx"] = send(WPOL, "0xd0e30db0", need, "wrap")  # deposit()
else:
    print("wPOL sufficient, skip wrap")
if alw != AMOUNT:
    assert alw < 10**24, "existing huge allowance, abort"
    result["approve_tx"] = send(WPOL, "0x095ea7b3" + A(CONTRACT) + U(AMOUNT), 0, "approve")
else:
    print("allowance already exact, skip approve")

pol = int(rpc("eth_getBalance", [MAKER, "latest"]), 16)
wpol = call(WPOL, "0x70a08231" + A(MAKER))
alw = call(WPOL, "0xdd62ed3e" + A(MAKER) + A(CONTRACT))
print(f"AFTER POL {pol/1e18:.6f} wPOL {wpol/1e18:.6f} allowance {alw/1e18:.6f}")
assert wpol >= AMOUNT and alw == AMOUNT
print("RESULT", json.dumps(result))
