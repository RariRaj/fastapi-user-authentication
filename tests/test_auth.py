
import secrets
import sqlite3
from contextlib import closing
from pathlib import Path
from time import time

import jwt
import pytest
from fastapi.testclient import TestClient

from app.main import app
from app import rate_limiter


# Fictional input shared by the tests. Each test starts with an empty database.
LOGIN = {"email": "learner@example.com", "password": "practice password only"}
USER = {**LOGIN, "username": "learner"}


@pytest.fixture
def client(tmp_path, monkeypatch):
    # Phase 12 uses a relative database path. Change folders BEFORE startup.
    monkeypatch.chdir(tmp_path)
    monkeypatch.setenv("JWT_SECRET", secrets.token_hex(32))
    monkeypatch.setenv("AUTH_DB", str(tmp_path / "users.db"))
    with TestClient(app) as session:
        # Refuse to send requests if the database is outside this test folder.
        assert Path(app.state.path).resolve().parent == tmp_path.resolve()
        yield session


@pytest.fixture
def registered(client):
    response = client.post("/auth/register", json=USER)
    assert response.status_code == 201
    return response.json()


def login_token(client, credentials=LOGIN):
    response = client.post("/auth/login", json=credentials)
    assert response.status_code == 200
    return response.json()["access_token"]


def profile(client, token):
    return client.get("/users/me", headers={"Authorization": f"Bearer {token}"})


# 1. Start here. This test checks that startup and routing work.
def test_health(client):
    response = client.get("/health")
    assert response.status_code == 200
    assert response.json()["status"] == "healthy"


# 2. Registration, database storage and validation.
def test_registration(client, registered):
    assert registered == {
        "id": 1, "email": LOGIN["email"], "username": "learner", "is_active": True
    }
    with closing(sqlite3.connect(app.state.path)) as db:
        stored = db.execute("SELECT password_hash FROM users").fetchone()[0]
    assert stored.startswith("$argon2id$")
    assert LOGIN["password"] not in stored


@pytest.mark.parametrize("change", [
    {"email": "LEARNER@example.com", "username": "different"},
    {"email": "other@example.com", "username": "Learner"},
], ids=["duplicate-email", "duplicate-username"])
def test_duplicates(client, registered, change):
    result = client.post("/auth/register", json={**USER, **change})
    assert result.status_code == 409
    with closing(sqlite3.connect(app.state.path)) as db:
        assert db.execute("SELECT COUNT(*) FROM users").fetchone()[0] == 1


@pytest.mark.parametrize("change", [
    {"email": "invalid"}, {"username": "bad name"},
    {"password": "too-short"}, {"is_active": True},
], ids=["email", "username", "password", "extra-field"])
def test_bad_registration(client, change):
    data = {**USER, **change}
    result = client.post("/auth/register", json=data)
    assert result.status_code == 422
    assert data["password"] not in result.text


# 3. Login and protected profiles.
def test_login_and_profile(client, registered):
    result = client.post("/auth/login", json={**LOGIN, "email": "LEARNER@example.com"})
    assert result.status_code == 200
    assert result.headers["cache-control"] == "no-store"
    body = result.json()
    assert set(body) == {"access_token", "token_type", "expires_in"}
    assert body["token_type"] == "bearer"
    assert body["expires_in"] == 900
    claims = jwt.decode(body["access_token"], app.state.jwt_secret, algorithms=["HS256"])
    assert claims["exp"] - claims["iat"] == 900
    assert claims["sub"] == str(registered["id"])
    assert "password" not in claims and "password_hash" not in claims
    me = profile(client, body["access_token"])
    assert me.status_code == 200
    assert me.json() == registered


def test_invalid_credentials(client, registered):
    wrong = client.post("/auth/login", json={**LOGIN, "password": "wrong"})
    unknown = client.post("/auth/login", json={**LOGIN, "email": "other@example.com"})
    assert wrong.status_code == unknown.status_code == 401
    assert wrong.json() == unknown.json()
    assert "access_token" not in wrong.json()


def test_missing_token(client):
    response = client.get("/users/me")
    assert response.status_code == 401
    assert response.headers["www-authenticate"] == "Bearer"


def test_profile_isolation(client, registered):
    first_token = login_token(client)
    other = {**LOGIN, "email": "second@example.com"}
    second = client.post("/auth/register", json={**other, "username": "second"})
    assert second.status_code == 201
    second_token = login_token(client, other)
    assert registered["id"] != second.json()["id"]
    assert profile(client, first_token).json() == registered
    assert profile(client, second_token).json() == second.json()


# 4. Use the real test key and an existing account so expiry is the only failure.
@pytest.mark.parametrize("case", ["expired", "missing-exp", "wrong-key", "malformed"])
def test_invalid_token(client, registered, case):
    now = int(time())
    key = app.state.jwt_secret
    claims = {"sub": str(registered["id"]), "iat": now - 100, "exp": now + 800}
    if case == "expired":
        claims["exp"] = now - 1
    elif case == "missing-exp":
        del claims["exp"]
    elif case == "wrong-key":
        key = secrets.token_hex(32)
    token = jwt.encode(claims, key, algorithm="HS256")
    if case == "malformed":
        token = "invalid-token"
    assert profile(client, token).status_code == 401


def test_inactive_account(client, registered):
    token = login_token(client)
    assert profile(client, token).status_code == 200
    # Only modify this test's temporary database.
    with closing(sqlite3.connect(app.state.path)) as db:
        db.execute("UPDATE users SET is_active = 0 WHERE id = ?", (registered["id"],))
        db.commit()
    assert profile(client, token).status_code == 401
    assert client.post("/auth/login", json=LOGIN).status_code == 401


# 5. Replace only the limiter clock. JWT time keeps running normally.
def test_login_limit(client, registered, monkeypatch):
    now = 100.0
    monkeypatch.setattr(rate_limiter, "monotonic", lambda: now)
    bad = {**LOGIN, "password": "wrong"}
    for _ in range(5):
        assert client.post("/auth/login", json=bad).status_code == 401
    blocked = client.post("/auth/login", json=LOGIN)
    assert blocked.status_code == 429
    assert blocked.headers["retry-after"] == "60"
    assert client.get("/health").status_code == 200
    now = 160.0
    assert client.post("/auth/login", json=LOGIN).status_code == 200


# Unit test. No FastAPI, SQLite or real waiting is needed here.
def test_sliding_window(monkeypatch):
    limiter = rate_limiter.LoginLimiter()
    monkeypatch.setattr(rate_limiter, "monotonic", lambda: now)
    for now in [100, 110, 120, 130, 140]:
        assert limiter.check("client-a") == 0
    now = 145
    assert limiter.check("client-a") == 15
    assert limiter.check("client-b") == 0
    now = 160
    assert limiter.check("client-a") == 0
    assert limiter.check("client-a") == 10  # The next slot opens at 170.
