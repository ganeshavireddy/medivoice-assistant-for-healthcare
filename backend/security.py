"""
MediVoice AI - Security Module

Handles password hashing, JWT tokens, and database-backed authorization.
"""

import hashlib
import secrets
from datetime import datetime, timedelta
from jose import JWTError, jwt
from typing import Optional, Dict, Any, List
from fastapi import Depends, HTTPException, status
from fastapi.security import OAuth2PasswordBearer

from config import API_V1_PREFIX, SECRET_KEY, ALGORITHM, ACCESS_TOKEN_EXPIRE_MINUTES

# OAuth2 schemes
oauth2_scheme = OAuth2PasswordBearer(tokenUrl=f"{API_V1_PREFIX}/auth/login")
oauth2_scheme_optional = OAuth2PasswordBearer(tokenUrl=f"{API_V1_PREFIX}/auth/login", auto_error=False)


def hash_password(password: str) -> str:
    """Hash a password using SHA-256 with salt."""
    salt = secrets.token_hex(16)
    hashed = hashlib.sha256((password + salt).encode()).hexdigest()
    return f"{salt}${hashed}"


def verify_password(password: str, hashed: str) -> bool:
    """Verify a password against its hash."""
    try:
        salt, stored_hash = hashed.split("$")
        computed = hashlib.sha256((password + salt).encode()).hexdigest()
        return computed == stored_hash
    except ValueError:
        return False


def create_access_token(data: Dict[str, Any], expires_delta: Optional[timedelta] = None) -> str:
    """Create a JWT access token."""
    to_encode = data.copy()
    expire = datetime.utcnow() + (expires_delta or timedelta(minutes=ACCESS_TOKEN_EXPIRE_MINUTES))
    to_encode.update({"exp": expire})
    return jwt.encode(to_encode, SECRET_KEY, algorithm=ALGORITHM)


def decode_token(token: str) -> Optional[Dict[str, Any]]:
    """Decode and validate JWT token."""
    try:
        payload = jwt.decode(token, SECRET_KEY, algorithms=[ALGORITHM])
        return {
            "username": payload.get("sub"),
            "role": payload.get("role"),
            "expires": payload.get("exp"),
            "iat": payload.get("iat"),
        }
    except JWTError:
        return None


def _resolve_user_from_token(token: Optional[str]) -> Optional[Dict[str, Any]]:
    if not token:
        return None
    payload = decode_token(token)
    if not payload or not payload.get("username"):
        return None

    from database import SessionLocal, User
    username = payload["username"]
    with SessionLocal() as db:
        user = db.query(User).filter(User.username == username).first()
        if not user or not user.is_active:
            return None
        return {
            "id": user.id,
            "username": user.username,
            "email": user.email,
            "full_name": user.full_name,
            "role": user.role,
            "type": "authenticated",
        }


def get_optional_user(
    token: Optional[str] = Depends(oauth2_scheme_optional),
) -> Optional[Dict[str, Any]]:
    """Return authenticated user dict if a valid bearer token is provided, else None."""
    return _resolve_user_from_token(token)


def get_current_user(
    token: str = Depends(oauth2_scheme),
) -> Dict[str, Any]:
    """Require a valid JWT token and return the authenticated user."""
    user = _resolve_user_from_token(token)
    if not user:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Could not validate credentials",
            headers={"WWW-Authenticate": "Bearer"},
        )
    return user


def require_role(allowed_roles: List[str]):
    """Dependency to require specific user role."""
    def role_checker(current_user: Dict[str, Any] = Depends(get_current_user)):
        if current_user.get("role") not in allowed_roles:
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail=f"Required role: {', '.join(allowed_roles)}",
            )
        return current_user
    return role_checker
