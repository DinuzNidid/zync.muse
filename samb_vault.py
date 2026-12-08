"""SAMB maker vault — AES-GCM + PBKDF2-600k. 🔬 zync + 🦞
Key/mnemonic never printed. Password: $SAMB_VAULT_PASSWORD, else password file
in secrets dir (600), else getpass prompt."""
import base64, getpass, json, os, secrets as _secrets
from cryptography.hazmat.primitives.ciphers.aead import AESGCM
from cryptography.hazmat.primitives.kdf.pbkdf2 import PBKDF2HMAC
from cryptography.hazmat.primitives import hashes

SECRETS = os.path.expanduser("~/workspace/secrets/samb-maker")
VAULT = os.path.join(SECRETS, "maker-vault.json")
PWFILE = os.path.join(SECRETS, "vault-password.txt")
BACKUP = os.path.join(SECRETS, "maker-backup.txt")
ITER = 600_000

def _password(create=False):
    pw = os.environ.get("SAMB_VAULT_PASSWORD")
    if pw: return pw
    if os.path.exists(PWFILE):
        return open(PWFILE).read().strip()
    if create:
        pw = _secrets.token_urlsafe(32)
        os.makedirs(SECRETS, exist_ok=True); os.chmod(SECRETS, 0o700)
        fd = os.open(PWFILE, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
        os.write(fd, pw.encode()); os.close(fd)
        return pw
    return getpass.getpass("SAMB vault password: ")

def _key(pw, salt):
    return PBKDF2HMAC(hashes.SHA256(), 32, salt, ITER).derive(pw.encode())

def create_maker():
    """Generate fresh dedicated maker; returns public address only."""
    if os.path.exists(VAULT):
        return json.load(open(VAULT))["address"]
    from eth_account import Account
    Account.enable_unaudited_hdwallet_features()
    acct, mnemonic = Account.create_with_mnemonic()
    os.makedirs(SECRETS, exist_ok=True); os.chmod(SECRETS, 0o700)
    salt, nonce = os.urandom(16), os.urandom(12)
    pt = json.dumps({"private_key": acct.key.hex(), "mnemonic": mnemonic}).encode()
    ct = AESGCM(_key(_password(create=True), salt)).encrypt(nonce, pt, b"samb-maker-v1")
    blob = {"version": 1, "address": acct.address, "kdf": "PBKDF2-HMAC-SHA256",
            "iterations": ITER, "cipher": "AES-256-GCM",
            "salt": base64.b64encode(salt).decode(), "nonce": base64.b64encode(nonce).decode(),
            "ciphertext": base64.b64encode(ct).decode()}
    fd = os.open(VAULT, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
    os.write(fd, json.dumps(blob, indent=1).encode()); os.close(fd)
    fd = os.open(BACKUP, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
    os.write(fd, (f"SAMB dedicated maker — MAINNET, keep offline\naddress: {acct.address}\n"
                  f"mnemonic: {mnemonic}\nprivate_key: {acct.key.hex()}\n").encode()); os.close(fd)
    return acct.address

def load_account():
    """Decrypt vault in memory; returns eth_account LocalAccount. Never prints key.
    Alt: $SAMB_MNEMONIC_FILE points to a local backup file containing a BIP-39
    mnemonic (24 words); EVM account derived m/44'/60'/0'/0/0 in memory only."""
    from eth_account import Account
    mf = os.environ.get("SAMB_MNEMONIC_FILE")
    if mf:
        import re
        txt = open(os.path.expanduser(mf)).read()
        m = re.search(r"24 words\):\s*([a-z]+(?: [a-z]+){23})", txt) or re.search(r"\b([a-z]+(?: [a-z]+){23})\b", txt)
        assert m, "mnemonic not found in SAMB_MNEMONIC_FILE"
        Account.enable_unaudited_hdwallet_features()
        return Account.from_mnemonic(m.group(1).strip(), account_path="m/44'/60'/0'/0/0")
    blob = json.load(open(VAULT))
    assert blob["iterations"] >= 600_000, "vault KDF too weak"
    pt = AESGCM(_key(_password(), base64.b64decode(blob["salt"]))).decrypt(
        base64.b64decode(blob["nonce"]), base64.b64decode(blob["ciphertext"]), b"samb-maker-v1")
    acct = Account.from_key(json.loads(pt)["private_key"])
    assert acct.address == blob["address"], "vault address mismatch"
    return acct

def maker_address():
    return json.load(open(VAULT))["address"] if os.path.exists(VAULT) else None

if __name__ == "__main__":
    print(create_maker())
