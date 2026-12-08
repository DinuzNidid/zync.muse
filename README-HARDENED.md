# SAMB / NFSW Polygon Limit Order — hardened v2.7.2-expanded

🔬 zync + 🦞 · 2026-12-08 · Polygon mainnet lottery limit-order bids, hardened.

## Golden rules (zync, 2026-12-08)
Sellable verified (holder->pair + holder->fresh sims OK, not paused/blacklisted) ·
bid price ≤0.5× market (≥50% below, never above) · expanded bids demand 10% of
total supply at 0.0001 wPOL/bid within exact 1.333 allowance (never unlimited,
no new approve without zync) · never skip silently (every token reported
added/skipped with reason; watchdog + daily report on every ongoing process).

## Safety defaults (changed from v2.7)
- **Dry-run by default.** Signing requires `--mainnet-approved` (zync's explicit mainnet approval) AND typing `APPROVE` at the batch-sign prompt showing order count, budget, committing amount, maker, contract, chain, and RISK line.
- **Key handling:** missing external `farm_lib` replaced by encrypted vault (`samb_vault.py`): AES-256-GCM + PBKDF2-HMAC-SHA256 600k iterations. Dedicated maker wallet; backup + vault + password file in `~/workspace/secrets/samb-maker/` (700/600). Key/mnemonic never printed. Move backup offline.
- **Exact allowance only:** `samb_safety.approve_calldata()` builds approve calldata (never sends), blocks unlimited/huge and >10 wPOL. Existing unlimited or >2× budget allowance blocks signing.
- **Guards ON by default:** `--strict-sell`, min pool 1 wPOL (lottery) / 1000 (spot), max deviation 5000 bps (lottery) / 500 (spot), honeypot probe (paused() + 0-amount transfer simulation; fee-on-transfer unmeasurable via eth_call = unknown).
- Orders built unsigned first; sign + local recovery + on-chain digest cross-check only after approval.

## Maker
Public address in `~/workspace/secrets/samb-maker/maker-vault.json`. Fund ~2 POL (1.333 wPOL budget + wrap/approve gas + buffer) only on zync's instruction. Max loss = exact allowance.

## Run
```
.venv/bin/python nfsw_polygon_bid_maker.py                 # dry-run (default)
.venv/bin/python nfsw_polygon_bid_maker.py --tokens WETH,USDC
# signing (mainnet, approval required):
.venv/bin/python nfsw_polygon_bid_maker.py --mainnet-approved
```

## Verified 2026-12-08
- Deployed `SambLimitOrderV2` 0x8e87343D8858acCC11DD15C2f99e7cfDF9831F34 bytecode = package runtime bytecode except immutable slots (cached chainId 137 + domain separator). ✅
- Tests: 98 script + 26 contract = **124 passed, 0 failed** (solc 0.8.26, eth-tester).
- Dry-run sample (WETH/USDC/DAI/LINK): 4 priced, 0 skipped, 0 above-market, nothing signed/written. Maker balance/allowance 0.
- No mainnet tx/signing/funding performed in hardening.
