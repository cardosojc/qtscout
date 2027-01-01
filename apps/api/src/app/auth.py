"""Passwords, one-time links and sessions.

There is no self-registration and no email: an admin creates the user and sends
them a one-time link, with which they set their password (the same link resets a
forgotten one). Signing in creates a row in `sessions` and gives the browser a
random token in an HttpOnly cookie. Only hashes of the tokens are stored, so a
copy of the database lets nobody in.
"""

import hashlib
import hmac
import secrets
import time
from collections import defaultdict, deque
from datetime import timedelta

from fastapi import HTTPException, Request, Response
from sqlalchemy import delete, func, select
from sqlalchemy.orm import Session
from starlette.concurrency import run_in_threadpool

from app.config import get_settings
from app.models import Credential, LoginSession, PasswordLink, Profile
from app.models._columns import utcnow

SESSION_COOKIE = "qtscout_session"
SESSION_TTL = timedelta(days=7)
LINK_TTL = timedelta(days=7)
MIN_PASSWORD_LENGTH = 10
MAX_PASSWORD_LENGTH = 200

# scrypt: 32 MB and ~0.1 s per try.
_N, _R, _P = 2**15, 8, 3
_MAXMEM = 64 * 1024 * 1024


def _scrypt(password: str, salt: bytes, n: int, r: int, p: int) -> bytes:
    return hashlib.scrypt(password.encode(), salt=salt, n=n, r=r, p=p, maxmem=_MAXMEM, dklen=32)


def hash_password(password: str) -> str:
    salt = secrets.token_bytes(16)
    return f"scrypt${_N}${_R}${_P}${salt.hex()}${_scrypt(password, salt, _N, _R, _P).hex()}"


def verify_password(password: str, stored: str) -> bool:
    _, n, r, p, salt, digest = stored.split("$")
    found = _scrypt(password, bytes.fromhex(salt), int(n), int(r), int(p))
    return hmac.compare_digest(found, bytes.fromhex(digest))


# Checked when the email is unknown, so that it takes as long as a wrong password.
_NOBODY = f"scrypt${_N}${_R}${_P}${'00' * 16}${'00' * 32}"


def _token_hash(token: str) -> str:
    return hashlib.sha256(token.encode()).hexdigest()


class _Failures:
    """Failed logins of the last 15 minutes, per key (in memory: one process)."""

    window = 15 * 60

    def __init__(self) -> None:
        self._times: dict[str, deque[float]] = defaultdict(deque)

    def count(self, key: str) -> int:
        times = self._times.get(key)
        if times is None:
            return 0
        while times and times[0] < time.monotonic() - self.window:
            times.popleft()
        if not times:
            del self._times[key]
        return len(times)

    def add(self, key: str) -> None:
        if len(self._times) > 10_000:  # forget the expired ones
            for k in list(self._times):
                self.count(k)
        self._times[key].append(time.monotonic())

    def forgive(self, key: str) -> None:
        """Take back the last one: that login was right."""
        if self.count(key):
            self._times[key].pop()

    def clear(self) -> None:
        self._times.clear()


failures = _Failures()
_MAX_PER_ADDRESS = 20
_MAX_PER_EMAIL = 50


def client_address(request: Request) -> str:
    """The visitor's address: the first of X-Forwarded-For.

    The API is only reachable through the proxy (which replaces what the visitor
    sends in that header) and the web server (which appends to it).
    """
    forwarded = request.headers.get("x-forwarded-for", "").split(",")[0].strip()
    return forwarded or (request.client.host if request.client else "")


async def check_login(session: Session, email: str, password: str, address: str) -> Profile:
    """The profile with this email and password, or HTTP 401/429."""
    email = email.strip().lower()
    keys = (f"address:{address}", f"email:{email}")
    if failures.count(keys[0]) >= _MAX_PER_ADDRESS or failures.count(keys[1]) >= _MAX_PER_EMAIL:
        raise HTTPException(429, "Demasiadas tentativas. Tente novamente daqui a 15 minutos.")
    # Counted before the (slow) check, so that parallel tries count too.
    for key in keys:
        failures.add(key)
    row = session.execute(
        select(Profile, Credential.password_hash)
        .join(Credential, Credential.profile_id == Profile.id)
        .where(func.lower(Profile.email) == email)
    ).first()
    stored = row[1] if row else _NOBODY
    ok = await run_in_threadpool(verify_password, password[:MAX_PASSWORD_LENGTH], stored)
    if row is None or not ok:
        raise HTTPException(401, "Email ou palavra-passe incorretos")
    for key in keys:
        failures.forgive(key)
    profile: Profile = row[0]
    return profile


def start_session(session: Session, response: Response, profile_id: str) -> None:
    now = utcnow()
    session.execute(delete(LoginSession).where(LoginSession.expires_at < now))
    token = secrets.token_urlsafe(32)
    session.add(
        LoginSession(
            token_hash=_token_hash(token), profile_id=profile_id, expires_at=now + SESSION_TTL
        )
    )
    session.commit()
    response.set_cookie(
        SESSION_COOKIE,
        token,
        max_age=int(SESSION_TTL.total_seconds()),
        httponly=True,
        secure=get_settings().cookie_secure,
        samesite="lax",
    )


def end_session(session: Session, response: Response, token: str | None) -> None:
    if token:
        session.execute(delete(LoginSession).where(LoginSession.token_hash == _token_hash(token)))
        session.commit()
    response.delete_cookie(SESSION_COOKIE, httponly=True, samesite="lax")


def session_profile(session: Session, token: str | None) -> Profile | None:
    if not token:
        return None
    return session.scalar(
        select(Profile)
        .join(LoginSession, LoginSession.profile_id == Profile.id)
        .where(LoginSession.token_hash == _token_hash(token), LoginSession.expires_at > utcnow())
    )


def create_password_link(session: Session, profile_id: str) -> str:
    """A new one-time token for this profile; an earlier one stops working."""
    token = secrets.token_urlsafe(32)
    session.merge(
        PasswordLink(
            profile_id=profile_id, token_hash=_token_hash(token), expires_at=utcnow() + LINK_TTL
        )
    )
    session.commit()
    return token


def password_link_path(token: str) -> str:
    # After the "#", so that it's in no server's log.
    return f"/palavra-passe#{token}"


def set_password(session: Session, profile_id: str, password_hash: str) -> None:
    """Also signs the profile out everywhere and uses up its link."""
    session.merge(Credential(profile_id=profile_id, password_hash=password_hash))
    session.execute(delete(PasswordLink).where(PasswordLink.profile_id == profile_id))
    session.execute(delete(LoginSession).where(LoginSession.profile_id == profile_id))
    session.commit()


async def use_password_link(session: Session, token: str, password: str) -> Profile:
    if not MIN_PASSWORD_LENGTH <= len(password) <= MAX_PASSWORD_LENGTH:
        raise HTTPException(
            400, f"A palavra-passe deve ter pelo menos {MIN_PASSWORD_LENGTH} caracteres"
        )
    find = (
        select(Profile)
        .join(PasswordLink, PasswordLink.profile_id == Profile.id)
        .where(PasswordLink.token_hash == _token_hash(token), PasswordLink.expires_at > utcnow())
    )
    invalid = HTTPException(400, "Ligação inválida ou expirada. Peça outra a um administrador.")
    if session.scalar(find) is None:
        raise invalid
    password_hash = await run_in_threadpool(hash_password, password)
    profile = session.scalar(find)  # again: it may have been used meanwhile
    if profile is None:
        raise invalid
    set_password(session, profile.id, password_hash)
    return profile
