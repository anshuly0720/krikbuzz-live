"""Contract: health, signup, login (and that roles can't be chosen by the client)."""

from uuid import uuid4

import httpx
import pytest


def _body(**changes: str) -> dict[str, str]:
    return {
        "email": f"fan-{uuid4().hex}@krik.test",
        "password": "secret123",
        "name": "Test Fan",
    } | changes


def test_health(api: httpx.Client) -> None:
    response = api.get("/api/health")
    assert response.status_code == 200
    assert response.json() == {"status": "ok"}
    # Uptime monitors ask with HEAD: the same answer without the body
    assert api.head("/api/health").status_code == 200


def test_signup_then_login(api: httpx.Client) -> None:
    body = _body()
    signup = api.post("/api/auth/signup", json=body)
    assert signup.status_code == 201
    user = signup.json()["user"]
    assert user == {"id": user["id"], "email": body["email"], "name": "Test Fan", "role": "fan"}

    # Email is not case-sensitive
    login = api.post(
        "/api/auth/login", json={"email": body["email"].upper(), "password": body["password"]}
    )
    assert login.status_code == 200
    assert login.json()["user"] == user

    me = api.get("/api/auth/me", headers={"Authorization": f"Bearer {login.json()['token']}"})
    assert me.status_code == 200
    assert me.json() == user


def test_role_in_signup_body_is_ignored(api: httpx.Client) -> None:
    response = api.post("/api/auth/signup", json=_body(role="admin"))
    assert response.status_code == 201
    assert response.json()["user"]["role"] == "fan"


def test_duplicate_email_is_409(api: httpx.Client) -> None:
    body = _body()
    assert api.post("/api/auth/signup", json=body).status_code == 201
    assert api.post("/api/auth/signup", json=body).status_code == 409


@pytest.mark.parametrize(
    "changes",
    [{"email": "not-an-email"}, {"password": "12345"}, {"name": "   "}, {"name": "a\x00b"}],
)
def test_invalid_signup_is_422(api: httpx.Client, changes: dict[str, str]) -> None:
    response = api.post("/api/auth/signup", json=_body(**changes))
    assert response.status_code == 422
    assert "12345" not in response.text  # never echo a password back


def test_failed_logins_look_the_same(api: httpx.Client) -> None:
    body = _body()
    api.post("/api/auth/signup", json=body)
    wrong_password = api.post("/api/auth/login", json=body | {"password": "wrong-password"})
    unknown_email = api.post("/api/auth/login", json=_body())
    assert wrong_password.status_code == unknown_email.status_code == 401
    assert wrong_password.json() == unknown_email.json()


def test_repeated_failed_logins_are_429(api: httpx.Client) -> None:
    body = _body()
    codes = [api.post("/api/auth/login", json=body).status_code for _ in range(11)]
    assert codes == [401] * 10 + [429]


@pytest.mark.parametrize("header", [None, "Bearer nonsense", "Basic abc"])
def test_missing_or_bad_token_is_401(api: httpx.Client, header: str | None) -> None:
    headers = {"Authorization": header} if header else {}
    assert api.get("/api/auth/me", headers=headers).status_code == 401


def test_seeded_admin_has_the_admin_role(api: httpx.Client, admin: dict[str, str]) -> None:
    assert api.get("/api/auth/me", headers=admin).json()["role"] == "admin"
