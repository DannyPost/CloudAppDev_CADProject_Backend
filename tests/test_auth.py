#test registration, login and logout
#reference for the test client
#module example in CAD_backend_app-main/tests/test_endpoints.py

from hashlib import sha256

import pytest


#test student and tutor registration
@pytest.mark.parametrize("role", ["student", "tutor"])
def test_registration(client, account, role):
    account["role"] = role
    response = client.post("/register", json=account)

    assert response.status_code == 201

    user = response.json()
    assert user == {"id": user["id"], "name": account["name"],
                    "email": account["email"], "role": role}

    #check the stored password hash
    from app.models import User

    with client.app.state.SessionLocal() as db:
        stored = db.get(User, user["id"])
        assert stored.password_hash.startswith("$argon2id$")


#test invalid registration details
@pytest.mark.parametrize("changes", [
    {"name": "   "},
    {"email": "wrong"},
    {"role": "admin"},
    {"password": "pw-small!"},
    {"id": 99},
])
def test_invalid_registration(client, account, changes):
    data = {**account, **changes}
    response = client.post("/register", json=data)

    assert response.status_code == 422
    assert data["password"] not in response.text


#test registration with an existing email
def test_duplicate_email(client, account):
    assert client.post("/register", json=account).status_code == 201

    account["email"] = account["email"].upper()

    assert client.post("/register", json=account).status_code == 409


#test user login and logout
def test_login_logout(client, account):
    registered = client.post("/register", json=account)

    credentials = {
        "email": account["email"].upper(),
        "password": account["password"]
    }

    result = client.post("/login", json=credentials)

    assert result.status_code == 200
    assert result.json()["token_type"] == "bearer"

    #retrieve authentication token
    token = result.json()["access_token"]
    headers = {"Authorization": f"Bearer {token}"}

    #check authenticated user details
    assert client.get("/users/me", headers=headers).json() == registered.json()

    #check that the authentication token is stored as a hash
    from app.models import LoginSession

    with client.app.state.SessionLocal() as db:
        row = db.query(LoginSession).one()
        assert row.token_hash == sha256(token.encode()).hexdigest()

    #logout and check that access is denied
    assert client.post("/logout", headers=headers).status_code == 200
    assert client.get("/users/me", headers=headers).status_code == 401


#test incorrect login credentials
def test_bad_credentials(client, account):
    client.post("/register", json=account)

    #test incorrect password
    data = {
        "email": account["email"],
        "password": "incorrect password"
    }

    wrong = client.post("/login", json=data)

    #test an email that does not exist
    data["email"] = "missing@example.com"
    unknown = client.post("/login", json=data)

    assert wrong.status_code == unknown.status_code == 401
    assert wrong.json() == unknown.json()


#test expired user session
def test_expired_session(client, tutor):
    from app.models import LoginSession

    with client.app.state.SessionLocal() as db:
        #expire the session without waiting an hour
        db.query(LoginSession).one().expires_at = 0
        db.commit()

    assert client.get("/users/me", headers=tutor).status_code == 401


#test missing or invalid authentication token
def test_missing_or_invalid_token(client):
    assert client.get("/users/me").status_code == 401

    headers = {"Authorization": "Bearer invalid"}

    assert client.get("/users/me", headers=headers).status_code == 401
    assert client.post("/logout", headers=headers).status_code == 401