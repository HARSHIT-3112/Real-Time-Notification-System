"""
app/security.py
===============
Security helpers. For now: password hashing.

We NEVER store raw passwords — only bcrypt hashes. bcrypt gives us the three
properties we need:
  - one-way   (cannot be reversed back to the password)
  - salted    (same password -> different hash every time, defeats rainbow tables)
  - slow      (a tunable "cost" makes brute-forcing impractical)

These are plain functions (no framework, no DB). They just transform strings,
so they are trivial to test in isolation — which we do right after writing them.
"""

from datetime import datetime, timedelta, timezone

import bcrypt
import jwt  # the PyJWT library (imported as `jwt`)

from app.config import settings


def hash_password(plain_password: str) -> str:
    """
    Turn a raw password into a bcrypt hash string suitable for storing.

    bcrypt.gensalt() generates a NEW random salt on every call, so calling this
    twice with the same password returns two DIFFERENT hashes. The salt is not
    secret — bcrypt embeds it INSIDE the returned hash string, so verification
    can find it later.
    """
    salt = bcrypt.gensalt()  # random salt (default cost factor = 12 rounds)
    hashed = bcrypt.hashpw(plain_password.encode("utf-8"), salt)  # bytes in, bytes out
    return hashed.decode("utf-8")  # store it as a normal string


def verify_password(plain_password: str, hashed_password: str) -> bool:
    """
    Check a login attempt against a stored hash.

    bcrypt.checkpw reads the salt (and cost) embedded in `hashed_password`,
    re-hashes `plain_password` the same way, and compares. Returns True on match.
    We never decrypt anything — we re-hash and compare, because hashing is one-way.
    """
    return bcrypt.checkpw(
        plain_password.encode("utf-8"),
        hashed_password.encode("utf-8"),
    )


def create_access_token(subject: str) -> str:
    """
    Build and SIGN a JWT for the given subject (we pass the user's id as a string).

    The payload carries two standard claims:
      - "sub": who this token is about (the user id)
      - "exp": when it expires (now + configured minutes). PyJWT stores this and
               will reject the token automatically once that time passes.

    jwt.encode(...) serializes the payload and appends the HMAC-SHA256 signature
    computed with our SECRET_KEY. Without the secret, no one can forge this.
    """
    expire = datetime.now(timezone.utc) + timedelta(
        minutes=settings.access_token_expire_minutes
    )
    payload = {"sub": subject, "exp": expire}
    return jwt.encode(payload, settings.secret_key, algorithm=settings.algorithm)


def decode_access_token(token: str) -> dict:
    """
    Verify a token's signature and expiry, and return its payload.

    jwt.decode(...) recomputes the signature with our SECRET_KEY and compares. If
    it doesn't match (tampered/forged) it raises InvalidTokenError; if "exp" has
    passed it raises ExpiredSignatureError. Either way, a bad token cannot pass.
    """
    return jwt.decode(token, settings.secret_key, algorithms=[settings.algorithm])
