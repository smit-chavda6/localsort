"""Locked folder: photos encrypted with your passphrase.

How it works
- Setting up creates a key pair (X25519). The public key is stored as is; the
  private key is stored encrypted twice: once with a key derived from your
  passphrase (scrypt) and once with a random recovery key shown to you once.
- Each locked photo gets a fresh one-time key pair. Combined with the vault's
  public key (X25519 + HKDF-SHA256) it gives a 256-bit key that encrypts the
  photo and its details with AES-256-GCM. Anyone with the public key can lock
  a photo (so `localsort watch` can lock new IDs without your passphrase), but
  only your passphrase or recovery key can open it.
- The photo's name, folder, date and the text read from it are encrypted too,
  in a small separate part of the file so a list of locked photos can be shown
  without decrypting every photo.

Encrypted file layout ("LSV1"):
  MAGIC(4) | one-time public key(32) | header nonce(12) | header length(4) |
  header ciphertext | photo nonce(12) | photo ciphertext
The magic and one-time key are authenticated with both parts, so swapping or
editing any byte makes decryption fail instead of returning wrong data.

If both the passphrase and the recovery key are lost, locked photos cannot be
recovered. That is the point of encryption.
"""

from __future__ import annotations

import base64
import json
import os
import secrets
import struct
from pathlib import Path

from cryptography.exceptions import InvalidTag
from cryptography.hazmat.primitives import hashes, serialization
from cryptography.hazmat.primitives.asymmetric.x25519 import X25519PrivateKey, X25519PublicKey
from cryptography.hazmat.primitives.ciphers.aead import AESGCM
from cryptography.hazmat.primitives.kdf.hkdf import HKDF
from cryptography.hazmat.primitives.kdf.scrypt import Scrypt

MAGIC = b"LSV1"
VAULT_FILE = "vault.json"
LOCKED_FOLDER = "_Locked"
SCRYPT_N = 2 ** 17  # ~128 MB of memory per guess: slows down passphrase guessing
MIN_PASSPHRASE = 10


class VaultError(Exception):
    pass


class WrongPassphrase(VaultError):
    pass


def _b64(b: bytes) -> str:
    return base64.b64encode(b).decode()


def _unb64(s: str) -> bytes:
    return base64.b64decode(s)


def _kdf(secret: str, salt: bytes, n: int) -> bytes:
    return Scrypt(salt=salt, length=32, n=n, r=8, p=1).derive(secret.encode("utf-8"))


def _wrap(private_raw: bytes, secret: str, n: int) -> dict:
    salt, nonce = os.urandom(16), os.urandom(12)
    ct = AESGCM(_kdf(secret, salt, n)).encrypt(nonce, private_raw, b"localsort vault key")
    return {"salt": _b64(salt), "nonce": _b64(nonce), "n": n, "key": _b64(ct)}


def _unwrap(wrapped: dict, secret: str) -> bytes:
    key = _kdf(secret, _unb64(wrapped["salt"]), wrapped["n"])
    try:
        return AESGCM(key).decrypt(_unb64(wrapped["nonce"]), _unb64(wrapped["key"]),
                                   b"localsort vault key")
    except InvalidTag:
        raise WrongPassphrase("Wrong passphrase or recovery key.") from None


def new_recovery_key() -> str:
    raw = base64.b32encode(secrets.token_bytes(20)).decode()  # 32 characters
    return "-".join(raw[i:i + 4] for i in range(0, 32, 4))


def _normalize_recovery(key: str) -> str:
    raw = "".join(c for c in key.upper() if c.isalnum())
    return "-".join(raw[i:i + 4] for i in range(0, len(raw), 4))


def check_passphrase(passphrase: str) -> None:
    if len(passphrase) < MIN_PASSPHRASE:
        raise VaultError(f"Use a passphrase of at least {MIN_PASSPHRASE} characters "
                         "(a few unrelated words work well).")


def _file_key(shared: bytes, eph_pub: bytes, vault_pub: bytes) -> bytes:
    return HKDF(algorithm=hashes.SHA256(), length=32, salt=eph_pub + vault_pub,
                info=b"localsort locked file v1").derive(shared)


def _raw_pub(key: X25519PublicKey) -> bytes:
    return key.public_bytes(serialization.Encoding.Raw, serialization.PublicFormat.Raw)


class Vault:
    """The locked folder of one library. Locking needs no passphrase; opening does."""

    def __init__(self, library: Path):
        self.library = Path(library).resolve()
        self.folder = self.library / LOCKED_FOLDER
        self.path = self.folder / VAULT_FILE
        self._data: dict | None = None

    # --- setup ----------------------------------------------------------------
    def exists(self) -> bool:
        return self.path.is_file()

    def create(self, passphrase: str, scrypt_n: int = SCRYPT_N) -> str:
        """Set up the locked folder. Returns the recovery key (show it once)."""
        if self.exists():
            raise VaultError("This library already has a locked folder.")
        check_passphrase(passphrase)
        private = X25519PrivateKey.generate()
        raw = private.private_bytes(serialization.Encoding.Raw,
                                    serialization.PrivateFormat.Raw,
                                    serialization.NoEncryption())
        recovery = new_recovery_key()
        data = {
            "version": 1,
            "public_key": _b64(_raw_pub(private.public_key())),
            "by_passphrase": _wrap(raw, passphrase, scrypt_n),
            "by_recovery_key": _wrap(raw, _normalize_recovery(recovery), scrypt_n),
        }
        self.folder.mkdir(parents=True, exist_ok=True)
        tmp = self.path.with_suffix(".tmp")
        tmp.write_text(json.dumps(data, indent=2))
        tmp.replace(self.path)
        self._data = data
        return recovery

    def _load(self) -> dict:
        if self._data is None:
            if not self.exists():
                raise VaultError("No locked folder yet. Set one up with `localsort lock-setup`.")
            self._data = json.loads(self.path.read_text())
        return self._data

    @property
    def public_key(self) -> X25519PublicKey:
        return X25519PublicKey.from_public_bytes(_unb64(self._load()["public_key"]))

    # --- opening ---------------------------------------------------------------
    def unlock(self, passphrase: str | None = None, recovery_key: str | None = None) -> "OpenVault":
        data = self._load()
        if recovery_key:
            raw = _unwrap(data["by_recovery_key"], _normalize_recovery(recovery_key))
        else:
            raw = _unwrap(data["by_passphrase"], passphrase or "")
        return OpenVault(self, X25519PrivateKey.from_private_bytes(raw))

    def change_passphrase(self, new_passphrase: str, passphrase: str | None = None,
                          recovery_key: str | None = None) -> None:
        check_passphrase(new_passphrase)
        opened = self.unlock(passphrase, recovery_key)
        raw = opened._private.private_bytes(serialization.Encoding.Raw,
                                            serialization.PrivateFormat.Raw,
                                            serialization.NoEncryption())
        data = dict(self._load())
        data["by_passphrase"] = _wrap(raw, new_passphrase, data["by_passphrase"]["n"])
        tmp = self.path.with_suffix(".tmp")
        tmp.write_text(json.dumps(data, indent=2))
        tmp.replace(self.path)
        self._data = data

    # --- locking (no passphrase needed) ---------------------------------------------
    def encrypt(self, photo: bytes, header: dict) -> bytes:
        eph = X25519PrivateKey.generate()
        eph_pub = _raw_pub(eph.public_key())
        vault_pub = _raw_pub(self.public_key)
        key = AESGCM(_file_key(eph.exchange(self.public_key), eph_pub, vault_pub))
        aad = MAGIC + eph_pub
        hn, dn = os.urandom(12), os.urandom(12)
        hct = key.encrypt(hn, json.dumps(header).encode(), aad + b"header")
        dct = key.encrypt(dn, photo, aad + b"photo")
        return MAGIC + eph_pub + hn + struct.pack(">I", len(hct)) + hct + dn + dct

    def new_file_path(self) -> Path:
        """A random, meaningless file name inside the locked folder."""
        self.folder.mkdir(parents=True, exist_ok=True)
        while True:
            p = self.folder / f"{secrets.token_hex(12)}.lsv"
            if not p.exists():
                return p


class OpenVault:
    """An unlocked vault: holds the private key in memory until dropped."""

    def __init__(self, vault: Vault, private: X25519PrivateKey):
        self.vault = vault
        self._private = private

    def _parse(self, blob: bytes):
        if len(blob) < 4 + 32 + 12 + 4 or blob[:4] != MAGIC:
            raise VaultError("Not a LocalSort locked file.")
        eph_pub = blob[4:36]
        hn = blob[36:48]
        (hlen,) = struct.unpack(">I", blob[48:52])
        hct = blob[52:52 + hlen]
        rest = blob[52 + hlen:]
        if len(hct) != hlen or len(rest) < 12:
            raise VaultError("Locked file is damaged.")
        shared = self._private.exchange(X25519PublicKey.from_public_bytes(eph_pub))
        key = AESGCM(_file_key(shared, eph_pub, _raw_pub(self.vault.public_key)))
        return key, MAGIC + eph_pub, hn, hct, rest[:12], rest[12:]

    def header(self, blob: bytes) -> dict:
        key, aad, hn, hct, _, _ = self._parse(blob)
        try:
            return json.loads(key.decrypt(hn, hct, aad + b"header"))
        except InvalidTag:
            raise VaultError("Locked file is damaged or was changed.") from None

    def decrypt(self, blob: bytes) -> tuple[dict, bytes]:
        key, aad, hn, hct, dn, dct = self._parse(blob)
        try:
            return (json.loads(key.decrypt(hn, hct, aad + b"header")),
                    key.decrypt(dn, dct, aad + b"photo"))
        except InvalidTag:
            raise VaultError("Locked file is damaged or was changed.") from None


def best_effort_erase(path: Path) -> None:
    """Overwrite a file with random bytes, then delete it.

    On SSDs, phones and copy-on-write or journaling file systems the old data
    may survive somewhere on the disk anyway; full-disk encryption (BitLocker,
    FileVault, LUKS) is what protects against that."""
    try:
        size = path.stat().st_size
        with open(path, "r+b") as f:
            remaining = size
            while remaining > 0:
                chunk = min(remaining, 1 << 20)
                f.write(os.urandom(chunk))
                remaining -= chunk
            f.flush()
            os.fsync(f.fileno())
    except OSError:
        pass
    path.unlink(missing_ok=True)
