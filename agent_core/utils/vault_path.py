"""Kasa dosyası yolunun TEK çözüm kuralı (P1-33).

Öncelik: ``PINEAL_VAULT_FILE`` (açık ayar) > ``/app/vault-data`` (birim
bağlıysa) > çalışma dizini. Eskiden her çağıran kendi kararını veriyordu:
API CWD-göreli okurken compose/railway /app/vault-data birimini bağlıyordu —
hacim kalıcı diye belgelenmişti ama uygulama hiç okumuyordu.
"""

from __future__ import annotations

import base64
import json
import logging
import os
import stat
from typing import Any

logger = logging.getLogger(__name__)

#: Kasa hacminin bağlandığı kanonik yol (docker-compose.yml / railway.toml).
VAULT_DATA_DIR = "/app/vault-data"
VAULT_ENC_HEADER = "aes-256-gcm-v1"


def default_vault_file() -> str:
    env = os.getenv("PINEAL_VAULT_FILE", "").strip()
    if env:
        return env
    if os.path.isdir(VAULT_DATA_DIR):
        return f"{VAULT_DATA_DIR}/.pineal_vault.json"
    return ".pineal_vault.json"


def _vault_passphrase(explicit: str | None = None) -> bytes | None:
    secret = (
        explicit
        if explicit is not None
        else (
            os.getenv("PINEAL_VAULT_PASSPHRASE", "").strip()
            or os.getenv("PINEAL_VAULT_MASTER_KEY", "").strip()
        )
    )
    return secret.encode("utf-8") if secret else None


def _derive_aead_key(passphrase: bytes, salt: bytes) -> bytes:
    from cryptography.hazmat.primitives.kdf.scrypt import Scrypt

    kdf = Scrypt(salt=salt, length=32, n=2**14, r=8, p=1)
    return kdf.derive(passphrase)


def seal_vault_file(
    data: dict[str, Any],
    path: str | None = None,
    *,
    passphrase: str | None = None,
) -> str:
    """[GENESIS G0.6] Kasayı AES-256-GCM + 0o600 + symlink reddi ile diske mühürler."""
    from cryptography.hazmat.primitives.ciphers.aead import AESGCM

    if not isinstance(data, dict):
        raise ValueError("Vault payload must be a dict")
    target = path or default_vault_file()
    if os.path.islink(target):
        raise PermissionError("VAULT_SYMLINK_FORBIDDEN")
    secret = _vault_passphrase(passphrase)
    if not secret:
        raise ValueError("PINEAL_VAULT_PASSPHRASE required for encrypted vault write")
    salt = os.urandom(16)
    nonce = os.urandom(12)
    key = _derive_aead_key(secret, salt)
    plaintext = json.dumps(data, ensure_ascii=False, sort_keys=True).encode("utf-8")
    ciphertext = AESGCM(key).encrypt(nonce, plaintext, b"pineal-vault-v1")
    envelope = {
        "__pineal_vault_enc__": VAULT_ENC_HEADER,
        "salt": base64.b64encode(salt).decode("ascii"),
        "nonce": base64.b64encode(nonce).decode("ascii"),
        "ciphertext": base64.b64encode(ciphertext).decode("ascii"),
    }
    parent = os.path.dirname(os.path.abspath(target))
    if parent:
        os.makedirs(parent, exist_ok=True)
    flags = os.O_WRONLY | os.O_CREAT | os.O_TRUNC
    if hasattr(os, "O_NOFOLLOW"):
        flags |= os.O_NOFOLLOW
    fd = os.open(target, flags, 0o600)
    try:
        with os.fdopen(fd, "w", encoding="utf-8") as handle:
            json.dump(envelope, handle, ensure_ascii=False)
        try:
            os.chmod(target, stat.S_IRUSR | stat.S_IWUSR)
        except OSError:
            pass
    except Exception:
        raise
    return target


def read_vault_dict(
    path: str | None = None,
    *,
    passphrase: str | None = None,
) -> tuple[dict[str, Any], str]:
    """[GENESIS G0.6] Kasa dosyasını okur (symlink reddi + AES-256-GCM zarf çözümü).

    Döner: ``(veri_dict, durum_kodu)`` — hata/symlink durumunda ``({}, sebep)`` fail-closed.
    """
    target = path or os.getenv("PINEAL_VAULT_FILE", "").strip() or default_vault_file()
    if os.path.islink(target):
        logger.error("VAULT_SYMLINK_REJECTED: %s sembolik bağ olamaz", target)
        return {}, "symlink_rejected"
    if not os.path.exists(target):
        return {}, "not_found"
    try:
        with open(target, "r", encoding="utf-8") as handle:
            raw = json.load(handle)
    except (OSError, json.JSONDecodeError, UnicodeDecodeError) as exc:
        logger.warning("VAULT_READ_FAILED: %s (%s: %s)", target, type(exc).__name__, exc)
        return {}, f"read_failed:{type(exc).__name__}"
    if not isinstance(raw, dict):
        logger.error("VAULT_SCHEMA_INVALID: %s JSON nesnesi değil (%s)", target, type(raw).__name__)
        return {}, "schema_invalid"
    if raw.get("__pineal_vault_enc__") == VAULT_ENC_HEADER:
        secret = _vault_passphrase(passphrase)
        if not secret:
            logger.error("VAULT_PASSPHRASE_MISSING: şifreli kasa için PINEAL_VAULT_PASSPHRASE gerekli")
            return {}, "passphrase_missing"
        try:
            from cryptography.hazmat.primitives.ciphers.aead import AESGCM

            salt = base64.b64decode(str(raw["salt"]))
            nonce = base64.b64decode(str(raw["nonce"]))
            ciphertext = base64.b64decode(str(raw["ciphertext"]))
            key = _derive_aead_key(secret, salt)
            decrypted = AESGCM(key).decrypt(nonce, ciphertext, b"pineal-vault-v1")
            parsed = json.loads(decrypted.decode("utf-8"))
        except Exception as exc:
            logger.error("VAULT_DECRYPT_FAILED: %s (%s)", target, type(exc).__name__)
            return {}, f"decrypt_failed:{type(exc).__name__}"
        if not isinstance(parsed, dict):
            return {}, "schema_invalid"
        return parsed, "ok_encrypted"
    return raw, "ok_plaintext"
