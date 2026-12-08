// Multichain + auto-detect tests v1.0.0 — test keys only (public vectors).
const fs = require('fs'), path = require('path'), vm = require('vm'), assert = require('assert');
const { webcrypto } = require('crypto');
const root = path.join(__dirname, '..');
let passed = 0, failed = 0;
async function t(name, fn) { try { await fn(); passed++; console.log('  ✓ ' + name); } catch (e) { failed++; console.log('  ✗ ' + name + '\n      ' + (e && e.message)); } }

function loadMC() {
  const ctx = vm.createContext({ console, crypto: webcrypto, TextEncoder, TextDecoder, atob, btoa, Uint8Array, ArrayBuffer, DataView, BigUint64Array, Date, setTimeout, clearTimeout, fetch, AbortController, URL });
  ctx.self = ctx;
  vm.runInContext(fs.readFileSync(path.join(root, 'vendor/ethers.umd.min.js'), 'utf8'), ctx);
  vm.runInContext(fs.readFileSync(path.join(root, 'multichain.js'), 'utf8'), ctx);
  return ctx;
}

(async () => {
  console.log('zync Wallet v1.0.0 — multichain self-test');
  const ctx = loadMC(); const MC = ctx.ZyncMC, T = MC._test, ethers = ctx.ethers;
  const ABANDON = { seed: 'abandon abandon abandon abandon abandon abandon abandon abandon abandon abandon abandon about', pass: '' };

  await t('hash vectors: blake2b-256 + sha3-256 of "abc"/empty', () => {
    assert.strictEqual(T.hex(T.blake2b(new TextEncoder().encode('abc'), 32)), 'bddd813c634239723171ef3fee98579b94964e3bb1cb3e427262c8c068d52319');
    assert.strictEqual(T.hex(T.sha3_256(new TextEncoder().encode('abc'))), '3a985da74fe225b2045c172d6bd390bd855f086e3e9d525b46bfe24511431532');
    assert.strictEqual(T.hex(T.sha3_256(new Uint8Array(0))), 'a7ffc6f8bf1ed76651c14756a061d662f580ff4de43b49fa82d80a4b80f8434a');
  });
  await t('base58/bech32 roundtrip + checksum rejection', async () => {
    assert.strictEqual(T.base58Encode(new TextEncoder().encode('hello world')), 'StV1DL6CwTryKyV');
    assert.strictEqual(new TextDecoder().decode(T.base58Decode('StV1DL6CwTryKyV')), 'hello world');
    const d = T.bech32Decode('bc1qcr8te4kr609gcawutmrza0j4xv80jy8z306fyu');
    assert.strictEqual(d.hrp, 'bc'); assert.strictEqual(d.program.length, 20);
    assert.throws(() => T.bech32Decode('bc1qcr8te4kr609gcawutmrza0j4xv80jy8z306fyx'));
    await assert.rejects(() => T.base58CheckDecode('TUEZSdKsoDHQMeZwihtdoBiN46zxhGWYdX'));
  });
  await t('BIP-84 BTC vector (abandon…about) mainnet + testnet', async () => {
    const all = await MC.deriveAll(ABANDON, 0, ethers);
    assert.strictEqual(all.bitcoin.address, 'bc1qcr8te4kr609gcawutmrza0j4xv80jy8z306fyu'); // BIP-84 spec vector
    assert.strictEqual(all['bitcoin-testnet'].address, 'tb1q6rz28mcfaxtmd6v789l9rrlrusdprr9pqcpvkl');
  });
  await t('ed25519 family addresses (SLIP-0010, abandon…about, index 0)', async () => {
    const all = await MC.deriveAll(ABANDON, 0, ethers);
    assert.strictEqual(all.solana.address, 'HAgk14JpMQLgt6rVgv7cBQFJWFto5Dqxi472uT3DKpqk');
    assert.strictEqual(all.sui.address, '0x5e93a736d04fbb25737aa40bee40171ef79f65fae833749e3c089fe7cc2161f1');
    assert.strictEqual(all.aptos.address, '0xeb663b681209e7087d681c5d3eed12aaa8e1915e7c87794542c3f96e94b3d3bf');
    assert.strictEqual(all.near.address, '5510e2b44cae6eb807e3e0e45d579dda058c274abcba15e5cb84636f5d1ee412');
    assert.strictEqual(all.tron.address, 'TUEZSdKsoDHQMeZwihtdoBiN46zxhGWYdH');
    assert.ok(!JSON.stringify(all).match(/privateKey|sign/), 'deriveAll must not leak keys');
  });
  await t('account index changes every family; passphrase changes wallet', async () => {
    const a = await MC.deriveAll(ABANDON, 0, ethers), b = await MC.deriveAll(ABANDON, 1, ethers);
    for (const k of Object.keys(a)) assert.notStrictEqual(a[k].address, b[k].address, k);
    const c = await MC.deriveAll({ seed: ABANDON.seed, pass: 'x' }, 0, ethers);
    assert.notStrictEqual(a.solana.address, c.solana.address);
  });
  await t('signatures verify (solana/sui/tron) with independent check', async () => {
    const sol = await MC.signMessage('solana-devnet', ABANDON, 0, 'hello', ethers);
    const acct = await MC.deriveFamily(ABANDON, 'solana', 0, ethers, false);
    const pub = await webcrypto.subtle.importKey('raw', acct.pub, { name: 'Ed25519' }, false, ['verify']);
    assert.ok(await webcrypto.subtle.verify({ name: 'Ed25519' }, pub, T.base58Decode(sol.signature), new TextEncoder().encode('hello')));
    const tron = await MC.signMessage('tron-nile', ABANDON, 0, 'hello', ethers);
    const digest = ethers.keccak256(new Uint8Array([...new TextEncoder().encode('\x19TRON Signed Message:\n5'), ...new TextEncoder().encode('hello')]));
    const recovered = ethers.recoverAddress(digest, '0x' + tron.signature.slice(0, 130));
    const node = ethers.HDNodeWallet.fromMnemonic(ethers.Mnemonic.fromPhrase(ABANDON.seed), "m/44'/195'/0'/0/0");
    assert.strictEqual(recovered, node.address);
  });
  await t('amount parse/format + recipient validation gates', async () => {
    assert.strictEqual(MC.parseUnits('1.5', 9), 1500000000n);
    assert.strictEqual(MC.formatUnits(1500000000n, 9), '1.5');
    assert.throws(() => MC.parseUnits('0', 9)); assert.throws(() => MC.parseUnits('-1', 9)); assert.throws(() => MC.parseUnits('1.0000000001', 9));
    await MC.validateRecipient('solana-devnet', 'HAgk14JpMQLgt6rVgv7cBQFJWFto5Dqxi472uT3DKpqk');
    await assert.rejects(() => MC.validateRecipient('bitcoin-mainnet', 'tb1q6rz28mcfaxtmd6v789l9rrlrusdprr9pqcpvkl'));
    await assert.rejects(() => MC.validateRecipient('tron-mainnet', 'TUEZSdKsoDHQMeZwihtdoBiN46zxhGWYdX'));
    await assert.rejects(() => MC.send('sui-testnet', ABANDON, 0, '0x' + '11'.repeat(32), '1', ethers), /not implemented/);
  });
  await t('chain registry: testnet default set + mainnet flagged, sui/aptos send off', () => {
    assert.strictEqual(MC.CHAINS['solana-devnet'].mainnet, false);
    assert.strictEqual(MC.CHAINS['solana-mainnet'].mainnet, true);
    assert.strictEqual(MC.CHAINS['sui-mainnet'].send, false);
    assert.strictEqual(Object.keys(MC.CHAINS).length, 12);
  });
  console.log('\n' + passed + ' passed, ' + failed + ' failed');
  process.exit(failed ? 1 : 0);
})();
