"""Password hashing & secure session tokens for Heads-Up CEO user accounts (stdlib only)."""
import hashlib
import hmac
import secrets
from datetime import datetime, timedelta

PBKDF2_ITERATIONS = 310_000
SESSION_TTL_DAYS = 30
SESSION_COOKIE_NAME = "headsup_session"


def hash_password(password: str) -> str:
    """Hashes a password using PBKDF2-HMAC-SHA256 with a 16-byte random salt."""
    salt = secrets.token_bytes(16)
    dk = hashlib.pbkdf2_hmac("sha256", password.encode("utf-8"), salt, PBKDF2_ITERATIONS)
    return f"pbkdf2_sha256${PBKDF2_ITERATIONS}${salt.hex()}${dk.hex()}"


def verify_password(password: str, stored_hash: str) -> bool:
    """Verifies a plaintext password against a stored PBKDF2 hash in constant time."""
    if not password or not stored_hash or "$" not in stored_hash:
        return False
    try:
        scheme, iters_s, salt_hex, dk_hex = stored_hash.split("$", 3)
        if scheme != "pbkdf2_sha256":
            return False
        iters = int(iters_s)
        salt = bytes.fromhex(salt_hex)
        expected = bytes.fromhex(dk_hex)
        actual = hashlib.pbkdf2_hmac("sha256", password.encode("utf-8"), salt, iters)
        return hmac.compare_digest(actual, expected)
    except Exception:
        return False


def generate_session_token() -> tuple[str, str, str]:
    """Returns (raw_token, sha256_token_hash, expires_at_iso)."""
    raw = secrets.token_urlsafe(32)
    token_hash = hash_session_token(raw)
    expires = (datetime.now() + timedelta(days=SESSION_TTL_DAYS)).isoformat()
    return raw, token_hash, expires


def hash_session_token(raw_token: str) -> str:
    return hashlib.sha256((raw_token or "").encode("utf-8")).hexdigest()
