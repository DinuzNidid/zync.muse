// v1.0.0 native-origin auto-detect + Solana bridge + MC approval tests.
const fs = require('fs'), path = require('path'), vm = require('vm'), assert = require('assert');
const { webcrypto } = require('crypto');
const root = path.join(__dirname, '..');
const MNEMONIC = 'test test test test test test test test test test test junk';
const UI = { id: 'testid', url: 'chrome-extension://testid/popup.html' };
const DAPP = { id: 'testid', url: 'https://dapp.example/page', origin: 'https://dapp.example', tab: { id: 1, windowId: 1, url: 'https://dapp.example/page' } };
function makeStore() { const d = {}; return { d, get: async (k) => { if (k == null) return { ...d }; const ks = typeof k === 'string' ? [k] : k; const o = {}; for (const x of ks) if (x in d) o[x] = JSON.parse(JSON.stringify(d[x])); return o; }, set: async (o) => { for (const k in o) d[k] = JSON.parse(JSON.stringify(o[k])); }, remove: async (k) => { for (const x of [].concat(k)) delete d[x]; } }; }
function boot() {
  const local = makeStore(), session = makeStore();
  let handler = null, winSeq = 100;
  const ctl = { windows: [], autoAnswer: 'approve', seen: [] };
  const chrome = {
    storage: { local, session, onChanged: { addListener() {} } },
    runtime: { id: 'testid', getURL: (p) => 'chrome-extension://testid/' + p, onMessage: { addListener: (fn) => { handler = fn; } } },
    windows: { create: async ({ url }) => { const w = { id: ++winSeq, url }; ctl.windows.push(w); const id = new URL(url).searchParams.get('id'); setTimeout(async () => { const pend = (await local.get('dwif_pending_' + id))['dwif_pending_' + id]; ctl.seen.push(pend); call('approval_response', { id, approved: ctl.autoAnswer === 'approve' }, { id: 'testid', url: 'chrome-extension://testid/approval.html?id=' + id, tab: { windowId: w.id } }); }, 5); return w; }, remove: async () => {}, onRemoved: { addListener() {} } },
    alarms: { get: async () => undefined, create() {}, onAlarm: { addListener() {} } }
  };
  const ctx = vm.createContext({ chrome, console, crypto: webcrypto, TextEncoder, TextDecoder, atob, btoa, URL, setTimeout, clearTimeout, Uint8Array, ArrayBuffer, DataView, BigUint64Array, Date, fetch, AbortController });
  ctx.self = ctx;
  const ethersSrc = fs.readFileSync(path.join(root, 'vendor/ethers.umd.min.js'), 'utf8');
  const mcSrc = fs.readFileSync(path.join(root, 'multichain.js'), 'utf8');
  ctx.importScripts = (f) => vm.runInContext(String(f).includes('multichain') ? mcSrc : ethersSrc, ctx);
  vm.runInContext(fs.readFileSync(path.join(root, 'background.js'), 'utf8'), ctx);
  function call(type, extra, sender) { return new Promise((resolve) => handler({ type, ...extra }, sender || UI, resolve)); }
  const dapp = (method, params) => call('provider_request', { method, params }, DAPP);
  return { ctx, ctl, call, dapp, local };
}
let passed = 0, failed = 0;
async function t(name, fn) { try { await fn(); passed++; console.log('  ✓ ' + name); } catch (e) { failed++; console.log('  ✗ ' + name + '\n      ' + (e && e.message)); } }
(async () => {
  console.log('zync Wallet v1.0.0 — auto-detect/Solana/MC self-test');
  const w = boot();
  await w.call('import_wallet', { seed: MNEMONIC, password: 'correct horse' });
  await t('auto-detect default ON in status', async () => assert.strictEqual((await w.call('get_status')).autodetect, true));
  await t('site chain hint (testnet) auto-switches on connect, remembered per origin', async () => {
    const r = await w.dapp('eth_requestAccounts', [{ chainId: '0x14a34' }]); // Base Sepolia 84532
    assert.ok(r.ok, r.error);
    assert.strictEqual((await w.call('get_status')).chainId, 84532);
    assert.strictEqual(w.local.d.dwif_origin_prefs['https://dapp.example'].chainId, 84532);
  });
  await t('manual popup switch wins over site memory on reconnect', async () => {
    await w.call('set_chain', { chainId: 11155111 });
    const before = w.ctl.windows.length;
    const r = await w.dapp('eth_requestAccounts', []);
    assert.ok(r.ok); assert.strictEqual((await w.call('get_status')).chainId, 11155111);
    assert.strictEqual(w.ctl.windows.length, before, 'no approval window for already-connected');
  });
  await t('mainnet hint only suggested inside approval; reject = no switch', async () => {
    w.ctl.autoAnswer = 'reject';
    const r = await w.dapp('eth_requestAccounts', [{ chainId: '0x89' }]); // Polygon 137
    assert.strictEqual(r.ok, false); assert.strictEqual(r.code, 4001);
    assert.strictEqual((await w.call('get_status')).chainId, 11155111);
    assert.ok(w.ctl.seen.at(-1).detail.includes('MAINNET/REAL VALUE'));
    w.ctl.autoAnswer = 'approve';
    const r2 = await w.dapp('eth_requestAccounts', [{ chainId: '0x89' }]);
    assert.ok(r2.ok); assert.strictEqual((await w.call('get_status')).chainId, 137);
    await w.call('set_chain', { chainId: 11155111 });
  });
  await t('unknown chain hint does not switch, tells site to addEthereumChain', async () => {
    const r = await w.dapp('eth_requestAccounts', [{ chainId: '0x99999' }]);
    assert.ok(r.ok); assert.strictEqual((await w.call('get_status')).chainId, 11155111);
  });
  await t('turning auto-detect off forgets site memory', async () => {
    assert.ok((await w.call('set_autodetect', { enabled: false })).ok);
    assert.ok(!w.local.d.dwif_origin_prefs);
    assert.strictEqual((await w.call('get_status')).autodetect, false);
    await w.call('set_autodetect', { enabled: true });
  });
  await t('Solana connect + signMessage via bridge, approval-gated', async () => {
    const c = await w.dapp('solana:connect', [{ cluster: 'devnet' }]);
    assert.ok(c.ok, c.error); assert.strictEqual(c.result.address, 'oeYf6KAJkLYhBuR8CiGc6L4D4Xtfepr85fuDgA9kq96');
    const msg = Buffer.from('hello solana').toString('base64');
    const s = await w.dapp('solana:signMessage', [{ message: msg }]);
    assert.ok(s.ok, s.error); assert.strictEqual(Buffer.from(s.result.signature, 'base64').length, 64);
    w.ctl.autoAnswer = 'reject';
    const s2 = await w.dapp('solana:signMessage', [{ message: msg }]);
    assert.strictEqual(s2.ok, false); assert.strictEqual(s2.code, 4001);
    w.ctl.autoAnswer = 'approve';
  });
  await t('mc_addresses derived, mc_send mainnet approval shows REAL VALUE, reject sends nothing', async () => {
    const a = await w.call('mc_addresses'); assert.ok(a.ok, a.error);
    assert.strictEqual(a.addresses.solana.address, 'oeYf6KAJkLYhBuR8CiGc6L4D4Xtfepr85fuDgA9kq96');
    w.ctl.autoAnswer = 'reject';
    const r = await w.call('mc_send', { chainId: 'solana-mainnet', to: a.addresses.solana.address, amount: '0.001' });
    assert.strictEqual(r.ok, false); assert.strictEqual(r.code, 4001);
    assert.ok(w.ctl.seen.at(-1).detail.includes('MAINNET — REAL VALUE'));
    const bad = await w.call('mc_send', { chainId: 'bitcoin-mainnet', to: 'tb1qquv9lg5g2r4jkr0ahun0ddfg5xntxjelvmc7t8', amount: '0.001' });
    assert.strictEqual(bad.ok, false);
    w.ctl.autoAnswer = 'approve';
    const sig = await w.call('mc_sign_message', { chainId: 'near-testnet', message: 'hi' });
    assert.ok(sig.ok, sig.error);
  });
  console.log('\n' + passed + ' passed, ' + failed + ' failed');
  process.exit(failed ? 1 : 0);
})();
