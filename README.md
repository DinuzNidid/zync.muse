# zync.muse lucky-lottery sniper limit order 🔬🦞🦁

Polygon mainnet lottery limit-order bids, hardened. By 🔬 zync + 🦞 (🦁zync.muse🦞).

Signs BUY bids (maker sells wPOL, wants token) against `SambLimitOrderV2`
`0x8e87343D8858acCC11DD15C2f99e7cfDF9831F34` on Polygon (chain 137).
Pricing is lottery policy: supply ≤10B → 1 wPOL = 1 token; larger supply →
1 wPOL buys 10% of total supply; bids capped at 0.5× market. Default
0.0001 wPOL/order, budget cap 1.333 wPOL. Orders are not escrowed — max
possible spend = min(wPOL balance, exact allowance).

## Safety defaults
- **Dry-run by default.** Signing requires `--mainnet-approved` AND typing
  `APPROVE` at a prompt showing count, budget, committing, maker, contract,
  chain, RISK line.
- **Exact allowance only** — unlimited/huge/>10 wPOL blocked; existing
  unlimited or >2× budget allowance blocks signing.
- **Guards ON:** `--strict-sell`, pool/deviation guards, honeypot probe
  (paused + transfer-sim; fee-on-transfer unmeasurable = unknown).
- **Keys:** encrypted vault (AES-256-GCM + PBKDF2-600k) or
  `$SAMB_MNEMONIC_FILE` local backup derived in memory. Never printed,
  never committed. No secrets in this repo/zip.
- Unsigned build first; sign + recovery + on-chain digest cross-check
  only after approval.

## Run
```
python3 -m venv .venv && .venv/bin/pip install -r requirements.txt
.venv/bin/python nfsw_polygon_bid_maker.py --maker <address>   # dry-run
.venv/bin/python nfsw_polygon_bid_maker.py --mainnet-approved  # sign (approval prompt)
.venv/bin/python wrap_approve.py   # wrap POL->wPOL + exact approve (edit amounts first)
```

## Verified 2026-12-08
- Deployed contract bytecode = package runtime except immutable slots
  (chainId 137 + domain separator). ✅
- Tests: 98 script + 26 contract = **124 passed**.
- Mainnet: wrap 1.333 POL + exact 1.333 wPOL approve confirmed (see log).

⚠️ Mainnet real value. Lottery expected value. Dedicated low-balance maker
recommended; never unlimited allowance.
