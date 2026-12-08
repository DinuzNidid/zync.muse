# zync.muse — zync Wallet Extension v1.0.0

First stable release of the **zync.muse** wallet extension. 🔬 zync + 🦞

Multichain (31 EVM networks + Solana/Sui/Aptos/NEAR/Bitcoin/TRON), native-origin
auto-detect default ON (popup asks to switch, mainnet never silent),
OKX-compatible detection with honest zync identity. Testnet-first, mainnet is
an explicit opt-in with a REAL VALUE warning. 106/106 tests pass.

## Install (Chrome / Chromium, everyone)

### Option A — packaged ZIP (recommended, includes icons)

- File: `zync-wallet-extension-v1.0.0.zip`
- SHA-256: `46c776c348940f28cceace193025fe17f75fbc2cdcc53cb8682bf15724467818`
- Verify the hash before installing. The ZIP is distributed with this release
  announcement; a GitHub Release asset upload is pending tooling access
  (the current GitHub connector cannot create releases/tags or upload binaries).

### Option B — source download (works today)

1. Download the repo source ZIP:
   https://github.com/DinuzNidid/zync.muse/archive/refs/heads/main.zip
2. Unzip it. The extension folder is `zync.muse-main/zync-wallet-extension/`.
   (Source build ships without PNG icons — Chrome shows a default icon;
   everything else is identical to the packaged build.)

### Load it

1. Open `chrome://extensions`
2. Turn on **Developer mode** (top right)
3. Click **Load unpacked** and select the `zync-wallet-extension` folder
   (the folder containing `manifest.json`)
4. Pin **zync Wallet**, create or import a wallet, back up your seed offline

## Safety

- Never share your seed phrase. No one from zync.muse will ever ask for it.
- Testnet-first: try testnets before touching mainnet. Mainnet actions show a
  REAL VALUE warning and always need your approval popup.
- Sui/Aptos: address/balance/sign only (send not yet). Substrate: use Nova Wallet.
- This is unaudited open-source software — use at your own risk, start small.

Source: https://github.com/DinuzNidid/zync.muse/tree/main/zync-wallet-extension
Website: https://dinuznidid.github.io/
