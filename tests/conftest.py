#test configuration for Course Ready
#Reference: CAD_backend_app-with-rds
#CAD_backend_app-main test_endpoints.py

import pytest
from fastapi.testclient import TestClient


#create temporary SQLite database for each test
@pytest.fixture
def client(tmp_path, monkeypatch):
    url = f"sqlite:///{tmp_path}/test.db"
    monkeypatch.setenv("DATABASE_URL", url)

    #keep local deployment settings out of the access and browser tests
    for name in ("ADMIN_USER_ID", "ADMIN_EMAIL", "FRONTEND_ORIGINS"):
        monkeypatch.delenv(name, raising=False)

    from app.main import app

    with TestClient(app) as test_client:
        yield test_client


#sample user account for testing
@pytest.fixture
def account():
    return {
        "name": "Alex Kelly",
        "email": "alex@example.com",
        "password": "CourseReady test phrase 42",
        "role": "student",
    }


#register and log in a test user
@pytest.fixture
def sign_in(client, account):
    def register_and_login(role="tutor", email="tutor@example.com"):
        data = dict(account, role=role, email=email)

        #register user
        created = client.post("/register", json=data)
        assert created.status_code == 201

        #log in user
        login = {"email": email, "password": data["password"]}
        result = client.post("/login", json=login)
        assert result.status_code == 200

        #get authentication token
        token = result.json()["access_token"]

        return {"Authorization": f"Bearer {token}"}

    return register_and_login


#create an authenticated tutor for testing
@pytest.fixture
def tutor(sign_in):
    return sign_in()
