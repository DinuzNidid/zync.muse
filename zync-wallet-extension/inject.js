// Injected into the page (MAIN world) — the EIP-1193 provider dApps talk to.
// zync Wallet v0.3.6. Registered as a MAIN-world content script in manifest.json
// (no <script> tag, no web_accessible_resources, works under strict page CSP).
// Built with 🤍 by multi-ai-agent · 🐉 dra69on · 👾 aoxy · 🦋 agnarez · ❤️‍🔥 0xindy · 🐇 0xfinu · 🔬 zync · 🦞 claude.ai research © 2026
// Talks to content.js only via window.postMessage, channel DWIF_WALLET_BRIDGE.
// Never holds a seed or private key. Never signs locally — signing happens in
// background.js, only after the user approves in an approval window.
//
// OKX Wallet learnings (applied here since v0.3.0):
// - OKX injects `window.okxwallet` as the EVM provider itself, AND overrides
//   `window.ethereum` with the same provider, setting `isMetaMask: true` on it.
//   dApps that only look for MetaMask (including OpenSea's "MetaMask" button)
//   therefore detect OKX. We do the same for zync Wallet: our provider
//   is `window.dwifWallet` and `window.ethereum`, with `isMetaMask: true`
//   (a detection flag only — we are not MetaMask, and `isDwifWallet: true`
//   is the honest identifier). OKX also sets `isOKExWallet`/`isOkxWallet`.
// - OKX supports EIP-6963 multi-provider discovery: it announces itself with
//   info { name, icon, rdns: 'com.okex.wallet' } on `eip6963:announceProvider`
//   and answers `eip6963:requestProvider`. We announce with
//   rdns 'com.dwif.wallet', name 'zync Wallet', so EIP-6963 dApps
//   (wagmi, RainbowKit, OpenSea) can list us by name instead of guessing
//   from `window.ethereum` alone.
// - OKX's content script re-injects after every navigation, because SPA route
//   changes can stale the provider reference. Our content script runs at
//   document_start on every navigation; this script also re-announces on
//   `eip6963:requestProvider` and on `popstate`/`hashchange`.
// - OKX exposes chain-specific sub-providers under `window.okxwallet`
//   (`.ethereum`, `.solana`, `.bitcoin`, …). We expose `.ethereum` on
//   `window.dwifWallet` for the same shape; other chains are EVM-only here.
(function () {
  if (window.ethereum && window.ethereum.isDwifWallet) return;

  let requestId = 0;
  const pending = new Map();
  const listeners = {};

  function emit(event, data) {
    (listeners[event] || []).forEach((fn) => { try { fn(data); } catch (e) {} });
  }

  window.addEventListener('message', (event) => {
    if (event.source !== window) return;
    const data = event.data;
    if (!data || data.channel !== 'DWIF_WALLET_BRIDGE_RESPONSE') return;
    const entry = pending.get(data.id);
    if (!entry) return;
    pending.delete(data.id);
    if (data.ok) entry.resolve(data.result);
    else {
      const err = new Error(data.error || 'Wallet request failed');
      err.code = typeof data.code === 'number' ? data.code : -32603; // EIP-1193 code (4001 rejected, 4100, 4200, 4902…)
      entry.reject(err);
    }
  });

  // Wallet events pushed by content.js (chainChanged / accountsChanged / connect).
  window.addEventListener('message', (event) => {
    if (event.source !== window) return;
    const data = event.data;
    if (!data || data.channel !== 'DWIF_WALLET_EVENT') return;
    if (data.event === 'chainChanged' && typeof data.data === 'string') {
      provider.chainId = data.data;
      provider.networkVersion = String(parseInt(data.data, 16));
    } else if (data.event === 'accountsChanged' && Array.isArray(data.data)) {
      provider.selectedAddress = data.data[0] || null;
    }
    emit(data.event, data.data);
  });

  function request(method, params) {
    return new Promise((resolve, reject) => {
      const id = ++requestId;
      pending.set(id, { resolve, reject });
      window.postMessage({ channel: 'DWIF_WALLET_BRIDGE', id, method, params: params || [] }, '*');
      setTimeout(() => {
        if (pending.has(id)) { pending.delete(id); reject(new Error('Wallet request timed out (5 min).')); }
      }, 5 * 60 * 1000);
    });
  }

  const provider = {
    isDwifWallet: true,
    isZyncWallet: true,
    // OKX-style detection flag: dApps that check isMetaMask (OpenSea, etc.)
    // will treat this injected provider as a usable browser wallet.
    // isDwifWallet is the true identifier; isMetaMask is for compatibility.
    isMetaMask: true, // true only in "takeover" mode (default); see applyMode()
    // OKX-compat detection flags, takeover only (see applyMode). Honest
    // identity stays isDwifWallet + EIP-6963 name/rdns; these only let
    // dApps that probe for OKX find a usable injected provider.
    isOKExWallet: true,
    isOkxWallet: true,
    isConnected: () => true,
    chainId: '0xaa36a7', // Sepolia testnet by default; background is source of truth
    networkVersion: '11155111',
    selectedAddress: null,
    request: async (args) => {
      if (!args || typeof args !== 'object' || typeof args.method !== 'string') {
        const err = new Error('Invalid request: expected { method, params }.'); err.code = -32600; throw err;
      }
      const method = args.method;
      const result = await request(method, args.params);
      if (method === 'eth_requestAccounts' || method === 'eth_accounts') {
        provider.selectedAddress = (result && result[0]) || null;
      }
      if (method === 'eth_chainId' && typeof result === 'string') {
        provider.chainId = result;
        provider.networkVersion = String(parseInt(result, 16));
      }
      return result;
    },
    // Legacy dApp compatibility
    send: async (method, params) => {
      if (typeof method === 'string') return provider.request({ method, params });
      return provider.request({ method: method.method, params: method.params });
    },
    sendAsync: (payload, callback) => {
      provider.request({ method: payload.method, params: payload.params || [] })
        .then((result) => callback(null, { jsonrpc: '2.0', id: payload.id, result }))
        .catch((err) => callback(err, null));
    },
    on: (event, fn) => { (listeners[event] = listeners[event] || []).push(fn); return provider; },
    removeListener: (event, fn) => {
      if (listeners[event]) listeners[event] = listeners[event].filter((f) => f !== fn);
      return provider;
    },
    addListener: (event, fn) => provider.on(event, fn),
    off: (event, fn) => provider.removeListener(event, fn),
    once: (event, fn) => {
      const wrapped = (d) => { provider.removeListener(event, wrapped); fn(d); };
      return provider.on(event, wrapped);
    },
    enable: () => provider.request({ method: 'eth_requestAccounts' }),
    removeAllListeners: (event) => {
      if (event) delete listeners[event]; else for (const k in listeners) delete listeners[k];
      return provider;
    },
    _emit: emit
  };
  provider.ethereum = provider;

  // EIP-6963 provider discovery (like OKX: rdns com.okex.wallet)
  const EIP6963_INFO = {
    uuid: 'zync-wallet-v1.0.0',
    name: 'zync Wallet',
    icon: 'data:image/svg+xml,<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 100 100"><circle cx="50" cy="50" r="45" fill="%237c3aed"/><text x="50" y="62" font-size="48" text-anchor="middle" fill="white" font-family="sans-serif">z</text></svg>',
    rdns: 'com.zync.wallet'
  };
  function announceProvider() {
    try {
      window.dispatchEvent(new CustomEvent('eip6963:announceProvider', { detail: { info: EIP6963_INFO, provider } }));
    } catch (e) {}
  }
  window.addEventListener('eip6963:requestProvider', announceProvider);
  // Re-announce on SPA route changes, like OKX re-injecting after navigation.
  window.addEventListener('popstate', announceProvider);
  window.addEventListener('hashchange', announceProvider);

  // ---- window.ethereum handling: compatibility modes (v0.3.5) ---------------------------------
  // takeover (default, OKX-style): window.ethereum = this provider, isMetaMask: true, the previous
  //   provider stays reachable through .providers.
  // coexist: this provider only takes window.ethereum if nobody else did; isMetaMask is false;
  //   a previous provider is left in place and this one is added to its .providers list.
  // eip6963: window.ethereum is never touched; dApps find the wallet via EIP-6963 only.
  // The default (takeover) is installed synchronously so dApps that read window.ethereum at load
  // keep working; the saved mode arrives from content.js a moment later and re-applies. Switching
  // to a different mode in the popup applies live; reload open dApp tabs to be sure.
  const prior = (window.ethereum && !window.ethereum.isDwifWallet) ? window.ethereum : null;
  let addedToPrior = false;
  function listIn(p) { return Array.isArray(p && p.providers) ? p.providers : null; }
  function leavePrior() {
    if (prior && addedToPrior) {
      const l = listIn(prior); if (l) { const i = l.indexOf(provider); if (i >= 0) l.splice(i, 1); }
      addedToPrior = false;
    }
  }
  function applyMode(mode) {
    if (mode !== 'takeover' && mode !== 'coexist' && mode !== 'eip6963') return;
    provider.isMetaMask = (mode === 'takeover');
    provider.isOKExWallet = (mode === 'takeover');
    provider.isOkxWallet = (mode === 'takeover');
    if (mode === 'takeover') {
      // OKX-style alias so dApps probing window.okxwallet detect us.
      // Never overwrite a real OKX provider.
      if (!window.okxwallet || window.okxwallet === provider) window.okxwallet = provider;
      if (prior) {
        const l = listIn(prior) || (prior.providers = [prior]);
        if (!l.includes(provider)) { l.push(provider); addedToPrior = true; }
        provider.providers = [prior, provider];
      } else {
        provider.providers = [provider];
      }
      window.ethereum = provider;
    } else if (mode === 'coexist') {
      if (window.okxwallet === provider) { try { delete window.okxwallet; } catch (e) { window.okxwallet = undefined; } }
      if (prior) {
        const l = listIn(prior) || (prior.providers = [prior]);
        if (!l.includes(provider)) { l.push(provider); addedToPrior = true; }
        window.ethereum = prior;
      } else {
        provider.providers = [provider];
        window.ethereum = provider;
      }
    } else { // eip6963
      if (window.okxwallet === provider) { try { delete window.okxwallet; } catch (e) { window.okxwallet = undefined; } }
      leavePrior();
      if (prior) window.ethereum = prior;
      else if (window.ethereum === provider) { try { delete window.ethereum; } catch (e) { window.ethereum = undefined; } }
    }
    currentMode = mode;
  }
  let currentMode = null;
  window.addEventListener('message', (event) => {
    if (event.source !== window) return;
    const data = event.data;
    if (data && data.channel === 'DWIF_WALLET_CONFIG' && data.mode !== currentMode) applyMode(data.mode);
  });
  applyMode('takeover');
  window.dwifWallet = provider;
    window.zyncWallet = provider;
  window.dwifwallet = provider;
  window.dispatchEvent(new Event('ethereum#initialized'));
  announceProvider();
  // Sync chainId from background on load (MetaMask/OKX/Bitget/Trust all
  // report the live chain, not a hardcoded default). If the wallet is
  // locked this just fails silently and the default stays.
  request('eth_chainId', []).then((cid) => {
    if (typeof cid === 'string') { provider.chainId = cid; provider.networkVersion = String(parseInt(cid, 16)); }
  }).catch(() => {});

  // ---- Solana: wallet-standard + Phantom-style provider (v1.0.0) ----------
  // Auto-detect: dApps discover us via wallet-standard register-wallet and
  // window.solana (only if free). Cluster defaults to devnet; mainnet
  // requests are approval-gated in background with a REAL VALUE warning.
  const B58A = '123456789ABCDEFGHJKLMNPQRSTUVWXYZabcdefghijkmnopqrstuvwxyz';
  function b58decode(str) {
    const bytes = [0];
    for (const ch of str) { const v = B58A.indexOf(ch); if (v < 0) throw new Error('bad base58'); let carry = v; for (let j = 0; j < bytes.length; j++) { carry += bytes[j] * 58; bytes[j] = carry & 0xff; carry >>= 8; } while (carry) { bytes.push(carry & 0xff); carry >>= 8; } }
    let zeros = 0; while (zeros < str.length && str[zeros] === '1') zeros++;
    return new Uint8Array([...new Array(zeros).fill(0), ...(zeros === str.length ? [] : bytes.reverse())]);
  }
  const b64enc = (b) => btoa(String.fromCharCode(...b));
  const b64dec = (s) => Uint8Array.from(atob(s), (c) => c.charCodeAt(0));
  let solAccount = null;
  const solListeners = {};
  function solEmit(ev, data) { (solListeners[ev] || []).forEach((f) => { try { f(data); } catch (e) {} }); }
  async function solConnect(cluster) {
    const r = await request('solana:connect', [{ cluster: cluster || 'devnet' }]);
    solAccount = { address: r.address, publicKey: b58decode(r.address), chains: ['solana:devnet', 'solana:mainnet'], features: ['solana:signMessage', 'solana:signTransaction', 'solana:signAndSendTransaction'] };
    solanaProvider.publicKey = { toString: () => r.address, toBytes: () => solAccount.publicKey, toBase58: () => r.address };
    solanaProvider.isConnected = true;
    solEmit('connect', solanaProvider.publicKey);
    return solAccount;
  }
  const solanaProvider = {
    isZyncWallet: true, isDwifWallet: true, isPhantom: false,
    publicKey: null, isConnected: false,
    connect: async (opts) => { const a = await solConnect(opts && opts.cluster); return { publicKey: solanaProvider.publicKey }; },
    disconnect: async () => { solAccount = null; solanaProvider.publicKey = null; solanaProvider.isConnected = false; solEmit('disconnect'); },
    signMessage: async (message) => {
      const r = await request('solana:signMessage', [{ message: b64enc(message) }]);
      return { signature: b64dec(r.signature), publicKey: solanaProvider.publicKey };
    },
    signTransaction: async (tx) => {
      const raw = tx.serialize ? tx.serialize({ requireAllSignatures: false }) : tx;
      const r = await request('solana:signTransaction', [{ transaction: b64enc(raw) }]);
      return b64dec(r.transaction);
    },
    signAndSendTransaction: async (tx, opts) => {
      const raw = tx.serialize ? tx.serialize({ requireAllSignatures: false }) : tx;
      const r = await request('solana:signAndSendTransaction', [{ transaction: b64enc(raw), cluster: opts && opts.cluster }]);
      return { signature: r.signature };
    },
    on: (ev, fn) => { (solListeners[ev] = solListeners[ev] || []).push(fn); return solanaProvider; },
    off: (ev, fn) => { if (solListeners[ev]) solListeners[ev] = solListeners[ev].filter((f) => f !== fn); return solanaProvider; }
  };
  provider.solana = solanaProvider;
  if (!window.solana) window.solana = solanaProvider;
  const solWallet = {
    version: '1.0.0', name: 'zync Wallet',
    icon: EIP6963_INFO.icon,
    chains: ['solana:devnet', 'solana:mainnet'],
    get accounts() { return solAccount ? [solAccount] : []; },
    features: {
      'standard:connect': { version: '1.0.0', connect: async () => ({ accounts: [await solConnect('devnet')] }) },
      'standard:disconnect': { version: '1.0.0', disconnect: async () => solanaProvider.disconnect() },
      'standard:events': { version: '1.0.0', on: (ev, fn) => { solanaProvider.on(ev, fn); return () => solanaProvider.off(ev, fn); } },
      'solana:signMessage': { version: '1.0.0', signMessage: async ({ message }) => { const r = await solanaProvider.signMessage(message); return [{ signedMessage: message, signature: r.signature }]; } },
      'solana:signTransaction': { version: '1.0.0', supportedTransactionVersions: ['legacy', 0], signTransaction: async ({ transaction, chain }) => { const raw = transaction; const r = await request('solana:signTransaction', [{ transaction: b64enc(raw), chain }]); return [{ signedTransaction: b64dec(r.transaction) }]; } },
      'solana:signAndSendTransaction': { version: '1.0.0', supportedTransactionVersions: ['legacy', 0], signAndSendTransaction: async ({ transaction, chain }) => { const r = await request('solana:signAndSendTransaction', [{ transaction: b64enc(transaction), chain }]); return [{ signature: b58decode(r.signature) }]; } }
    }
  };
  function registerSolWallet() {
    try { window.dispatchEvent(new CustomEvent('wallet-standard:register-wallet', { detail: { register: (cb) => cb(solWallet) } })); } catch (e) {}
  }
  window.addEventListener('wallet-standard:app-ready', registerSolWallet);
  registerSolWallet();
})();
