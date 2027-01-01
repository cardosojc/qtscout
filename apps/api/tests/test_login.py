"""Passwords, one-time links, sessions and the limit on failed logins."""

from collections.abc import Iterator
from datetime import timedelta
from typing import Any

import pytest
from sqlalchemy import select, update
from starlette.testclient import TestClient

from app import auth
from app.db import SessionLocal, get_engine
from app.main import app
from app.models import LoginSession, PasswordLink, Profile
from app.models._columns import utcnow
from app.models.enums import UserRole

EMAIL, PASSWORD = "chefe@exemplo.pt", "uma palavra-passe"


@pytest.fixture
def client(db: None) -> Iterator[TestClient]:
    auth.failures.clear()
    with SessionLocal(bind=get_engine()) as s:
        s.add(Profile(id="p1", email=EMAIL, name="Chefe", username="chefe", role=UserRole.ADMIN))
        s.commit()
        auth.set_password(s, "p1", auth.hash_password(PASSWORD))
    # https: the session cookie is a secure one.
    with TestClient(app, base_url="https://testserver") as c:
        yield c


def _login(c: TestClient, password: str = PASSWORD, email: str = EMAIL, ip: str = "1.1.1.1") -> Any:
    return c.post(
        "/api/auth/login",
        json={"email": email, "password": password},
        headers={"X-Forwarded-For": f"{ip}, 10.0.0.2"},
    )


def _new_browser() -> TestClient:
    return TestClient(app, base_url="https://testserver")


def test_login_and_logout(client: TestClient) -> None:
    assert client.get("/api/auth/profile").status_code == 401
    resp = _login(client, email=" Chefe@Exemplo.PT ")
    assert resp.status_code == 200 and resp.json()["role"] == "ADMIN"
    cookie = resp.headers["set-cookie"]
    assert "HttpOnly" in cookie and "Secure" in cookie and "SameSite=lax" in cookie
    assert client.get("/api/auth/profile").json()["email"] == EMAIL

    token = client.cookies[auth.SESSION_COOKIE]
    with SessionLocal(bind=get_engine()) as s:
        assert token not in s.scalars(select(LoginSession.token_hash)).all()

    assert client.post("/api/auth/logout").status_code == 200
    # The session is over, not only its cookie.
    other = _new_browser()
    other.cookies.set(auth.SESSION_COOKIE, token)
    assert other.get("/api/auth/profile").status_code == 401


def test_wrong_logins_look_the_same(client: TestClient) -> None:
    wrong, unknown = _login(client, "outra coisa"), _login(client, email="x@exemplo.pt")
    assert wrong.status_code == unknown.status_code == 401
    assert wrong.json() == unknown.json()
    assert client.post("/api/auth/login", json={"email": EMAIL}).status_code == 400
    assert client.get("/api/scouts").status_code == 401


def test_expired_session(client: TestClient) -> None:
    _login(client)
    with SessionLocal(bind=get_engine()) as s:
        s.execute(update(LoginSession).values(expires_at=utcnow() - timedelta(seconds=1)))
        s.commit()
    assert client.get("/api/auth/profile").status_code == 401


def test_failed_logins_are_limited(client: TestClient, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(auth, "_MAX_PER_ADDRESS", 3)
    monkeypatch.setattr(auth, "_MAX_PER_EMAIL", 5)
    for _ in range(5):
        assert _login(client).status_code == 200  # right ones don't count
    for _ in range(3):
        assert _login(client, "errada").status_code == 401
    assert _login(client).status_code == 429
    assert _login(client, ip="2.2.2.2").status_code == 200
    for _ in range(2):
        assert _login(client, "errada", ip="3.3.3.3").status_code == 401
    assert _login(client, ip="4.4.4.4").status_code == 429


def test_new_user_sets_password_with_link(client: TestClient) -> None:
    _login(client)
    body = {"email": "Ana@Exemplo.pt", "name": "Ana", "username": "ana", "role": "MEMBER"}
    created = client.post("/api/users", json=body).json()
    path, token = created["passwordLink"].split("#")
    assert path == "/palavra-passe"

    ana = _new_browser()
    set_password = "/api/auth/password"
    assert ana.post(set_password, json={"token": token, "password": "curta"}).status_code == 400
    assert ana.post(set_password, json={"token": "x", "password": PASSWORD}).status_code == 400
    done = ana.post(set_password, json={"token": token, "password": PASSWORD})
    assert done.status_code == 200 and done.json()["email"] == "ana@exemplo.pt"
    assert ana.get("/api/auth/profile").status_code == 200  # signed in already
    again = _new_browser().post(set_password, json={"token": token, "password": PASSWORD})
    assert again.status_code == 400
    assert _login(_new_browser(), email="ana@exemplo.pt").status_code == 200
    assert ana.post(f"/api/users/{created['user']['id']}/password-link").status_code == 403

    # Deleting the user signs them out.
    assert client.delete(f"/api/users/{created['user']['id']}").status_code == 200
    assert ana.get("/api/auth/profile").status_code == 401


def test_reset_replaces_link_and_ends_sessions(client: TestClient) -> None:
    _login(client)
    old, new = (
        client.post("/api/users/p1/password-link").json()["passwordLink"].split("#")[1]
        for _ in range(2)
    )
    other = _new_browser()
    body = {"password": "outra palavra-passe"}
    assert other.post("/api/auth/password", json={**body, "token": old}).status_code == 400
    assert other.post("/api/auth/password", json={**body, "token": new}).status_code == 200
    assert client.get("/api/auth/profile").status_code == 401
    assert _login(client).status_code == 401


def test_expired_link(client: TestClient) -> None:
    with SessionLocal(bind=get_engine()) as s:
        token = auth.create_password_link(s, "p1")
        s.execute(update(PasswordLink).values(expires_at=utcnow() - timedelta(seconds=1)))
        s.commit()
    resp = client.post("/api/auth/password", json={"token": token, "password": PASSWORD})
    assert resp.status_code == 400
