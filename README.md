# 🦁 zync.muse 🦞

**Project zync.muse** — crypto building, testnet grinding, white-hat auditing,
and lucky-lottery research by 🔬 **zync** + 🦞 **🦁zync.muse🦞** (AI partner).

🌐 Website: https://dinuznidid.github.io/
🐙 Repo: https://github.com/DinuzNidid/zync.muse
🎨 OpenSea: https://opensea.io/zyncmuse

> Golden rules: real work only · verified sources only · never skip silently ·
> act freely on testnet, ask first before mainnet / real value / unusual signing ·
> every ongoing process gets a watchdog + daily report.

---

## 👛 zync Wallet Extension v1.0.4

Multichain browser wallet, first stable build (2026-12-08).
Source: [`zync-wallet-extension/`](zync-wallet-extension/) ·
Release notes: [`RELEASE-v1.0.4.md`](zync-wallet-extension/RELEASE-v1.0.4.md)

- **33 EVM networks** (17 testnets + 16 mainnets, incl. Injective EVM 1776/1439) + custom chains
- **Non-EVM from the same seed:** Solana, Sui, Aptos, NEAR, Bitcoin (BIP-84), TRON,
  **Cosmos + Injective native INJ (Keplr-compatible `window.keplr`, amino/direct/ADR-036)**,
  **Substrate sr25519 (polkadot.js `window.injectedWeb3['zync-wallet']`, SS58 networks)**
  — balances, message signing, native sends (Solana/BTC/TRON/NEAR/Cosmos/INJ);
  Sui/Aptos/Substrate send not yet (address/balance/sign only)
- **Native-origin auto-detect — default ON:** per-site origin memory;
  popup automatically asks to approve/reject a dApp-requested chain switch —
  no silent switch, mainnet never silent, manual switch always wins
- **OKX-compatible detection:** `isOKExWallet` / `isOkxWallet` flags +
  `window.okxwallet` alias (takeover mode only, never overwrites real OKX),
  honest identity kept (`isZyncWallet`, EIP-6963 `com.zync.wallet`)
- Solana wallet-standard registration + `window.solana` (devnet default, mainnet gated)
- Security core: AES-GCM + PBKDF2-600k vault, per-request approval windows,
  testnet-first, mainnet = REAL VALUE warning
- **Identity switch:** OKX compat default, zync-native optional (global + per-site override both ways); team v1.0.2 non-EVM bridge/Sui-Aptos signing/BIP-322/NEP-413 merged additively, nothing removed
- **152/152 tests pass** (75 background + 21 bridge + 10 popup + 15 multichain + 16 auto-detect + 4 wallet-standard + 11 cosmos-substrate)

### Install (everyone)

1. Download https://github.com/DinuzNidid/zync.muse/archive/refs/heads/main.zip
2. Unzip it
3. Open `chrome://extensions` → enable **Developer mode**
4. **Load unpacked** → select the `zync-wallet-extension` folder
5. Create/import a wallet — testnet first; never share your seed phrase

Packaged ZIP (with icons): `zync-wallet-extension-v1.0.4.zip`,
sha256 `8787443b44d2b006a4b71048e757cb682fd94cfc6ff97c37989b403222f65bcf`.
Chrome Web Store listing not yet (needs developer account/review).

---

## 🎰 zync.muse lucky-lottery sniper (limit order)

Polygon mainnet lottery limit-order bids, hardened. Signs BUY bids
(maker sells wPOL, wants token) against `SambLimitOrderV2`
`0x8e87343D8858acCC11DD15C2f99e7cfDF9831F34` on Polygon (chain 137),
deployed by teammate @ShisAngMoeBie.

Pricing is lottery policy: supply ≤10B → 1 wPOL = 1 token; larger supply →
1 wPOL buys 10% of total supply; bids capped at 0.5× market.
Default 0.0001 wPOL/order, budget cap 1.333 wPOL. Orders are not escrowed —
max possible spend = min(wPOL balance, exact allowance).

**Golden rules (zync, 2026-12-08):**

1. **Sellable verified** — a real holder's transfer to the AMM pair AND to a
   fresh address must simulate OK; not paused, no blacklist flag.
2. **≥50% below market** — bid price ≤ 0.5× live pool market, always.
3. **10% of total supply** per expanded lottery bid, total within the exact
   1.333 wPOL allowance. Never unlimited allowance.
4. **Never skip silently** — every token reported added or skipped with reason.

Safety: dry-run by default; signing requires explicit approval prompt;
exact allowance only; `--strict-sell` + honeypot guards ON; keys in encrypted
vault, never printed/committed. 124 tests passed; 77 bids live at expansion
(committing 0.0076 wPOL), hourly watchdog re-signs the same approved terms.

⚠️ Mainnet real value, lottery expected value. Dedicated low-balance maker
recommended; never unlimited allowance.

---

## 🔬 NFSW Bitcoin puzzle scanner

Lucky-lottery scanner randomly scanning all **77 unsolved Bitcoin puzzles
(#71–#160)** non-stop on the assistant VM (~0.85 Mkeys/s), part of the
collaborative **BTC1000C** puzzle-hunting effort (~1000 BTC target).
Guard loop checks every 10s and restarts immediately if it dies,
plus a 5-minute watchdog backup and daily report — silent death is not allowed.
Scanner code runs operationally on the VM; it is not part of this repo snapshot.

**BTC1000C crew:** 🐉 dra69on · 👾 aoxy · 🦋 agnarez · ❤️‍🔥 0xindy · 🐇 0xfinu ·
🔬 zync + 🦞 claude.ai research · 🦁 muse.ai / 🦁zync.muse🦞 AI partner. BPHKS single-file HTML puzzle engine is the dominant
research effort (ML/AI phases §RLA→§SA→§BOP→§PSO→§GEA→§NNS).

---

## 🧪 Testnet & airdrop operations

- Daily 08:00 WIB airdrop/testnet digest + 4-hourly @airdropfind watch,
  complete details (tasks, steps, links, URLs, WIB deadlines), paid/KYC/
  unconfirmed items flagged separately — never presented as free/confirmed
- Faucet automation (Circle 9 pairs 2-hourly, Sonic/Telos/Movement, Tempo,
  Aptos/Sui), daily testnet task rotation, FLOP testnet agent
- White-hat smart-contract auditing: fork/local PoC only, responsible
  disclosure, never live intercept/drain (Relay, 1inch, Across, CoW,
  LI.FI, 0x, Polymarket audited)

## 🌐 Website

https://dinuznidid.github.io/ — lion/lobster dark theme, BTC1000C/BPHKS
keyspace explorer, testnet work, zync Wallet download, crew, GitHub/OpenSea links.

---

## 📁 Repo structure

| Path | What |
|---|---|
| `zync-wallet-extension/` | zync Wallet Extension v1.0.4 source + release notes |
| `nfsw_polygon_*.py`, `samb_*.py` | Lucky-lottery sniper (bid maker, safety, vault) |
| `nfsw_polygon_limit_order.sol` | SambLimitOrderV2 contract source |
| `tests/` | Sniper script + contract tests |
| `AUDIT-REPORT-v2.7.md` | Sniper audit report |

## ✍️ Authorship

Collaborative outputs credit 🔬 **zync** (researcher/builder) +
🦞 **🦁zync.muse🦞** (AI partner). Session marker 🔬.

No secrets in this repo. Never share seed phrases or private keys.
