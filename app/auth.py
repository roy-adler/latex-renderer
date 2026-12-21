import logging
import os
import secrets
import jwt
import bcrypt
from datetime import datetime, timedelta, timezone
from fastapi import Request, HTTPException

from database import get_user_by_id

# Values that must never sign tokens: the old defaults, and the placeholder that ran in production.
_KNOWN_WEAK_SECRETS = {"dev-secret-change-me", "change-me-in-production", "change-me", "changeme", "secret"}


def _load_jwt_secret() -> str:
    """Use JWT_SECRET if it is strong; otherwise a random per-process secret, so tokens can't be forged."""
    configured = os.environ.get("JWT_SECRET", "")
    if len(configured) >= 32 and configured.lower() not in _KNOWN_WEAK_SECRETS:
        return configured
    logging.getLogger(__name__).warning(
        "JWT_SECRET is missing, a known default or shorter than 32 characters. Using a random "
        "secret for this process: users are logged out on every restart until JWT_SECRET is set."
    )
    return secrets.token_urlsafe(48)


JWT_SECRET = _load_jwt_secret()
JWT_ALGORITHM = "HS256"
TOKEN_EXPIRE_HOURS = 72

def hash_password(password: str) -> str:
    return bcrypt.hashpw(password.encode(), bcrypt.gensalt(rounds=12)).decode()

def verify_password(password: str, hashed: str) -> bool:
    return bcrypt.checkpw(password.encode(), hashed.encode())

def create_token(user_id: str) -> str:
    payload = {
        "sub": user_id,
        "exp": datetime.now(timezone.utc) + timedelta(hours=TOKEN_EXPIRE_HOURS),
    }
    return jwt.encode(payload, JWT_SECRET, algorithm=JWT_ALGORITHM)

def decode_token(token: str) -> str | None:
    try:
        payload = jwt.decode(token, JWT_SECRET, algorithms=[JWT_ALGORITHM])
        return payload.get("sub")
    except (jwt.ExpiredSignatureError, jwt.InvalidTokenError):
        return None

def get_current_user(request: Request) -> dict | None:
    auth_header = request.headers.get("Authorization", "")
    if not auth_header.startswith("Bearer "):
        return None
    token = auth_header[7:]
    user_id = decode_token(token)
    if not user_id:
        return None
    return get_user_by_id(user_id)

def require_user(request: Request) -> dict:
    user = get_current_user(request)
    if not user:
        raise HTTPException(status_code=401, detail="Authentication required")
    return user
