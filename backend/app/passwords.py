from hashlib import scrypt
from hmac import compare_digest
from secrets import token_bytes


def _derive(password: str, salt: bytes) -> bytes:
    return scrypt(password.encode(), salt=salt, n=2**15, r=8, p=3, maxmem=64 * 1024**2, dklen=32)


def hash_password(password: str) -> str:
    salt = token_bytes(16)
    return f"scrypt-v1:{salt.hex()}:{_derive(password, salt).hex()}"


def verify_password(password: str, encoded: str | None) -> bool:
    if encoded is None:
        _derive(password, bytes(16))
        return False

    try:
        scheme, salt_hex, digest_hex = encoded.split(":")
        salt = bytes.fromhex(salt_hex)
        digest = bytes.fromhex(digest_hex)
    except ValueError:
        return False
    return (
        scheme == "scrypt-v1"
        and len(salt) == 16
        and len(digest) == 32
        and compare_digest(_derive(password, salt), digest)
    )
