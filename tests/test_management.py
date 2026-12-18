#course interest, restricted reporting and browser integration
#module references in docs/backend-sources.md

import logging
import sqlite3

import pytest
from fastapi.testclient import TestClient


@pytest.fixture
def student(sign_in):
    return sign_in("student", "student@example.com")


@pytest.fixture
def course(client, tutor):
    data = {"name": "Business", "price": "40.00", "capacity": 1}
    return client.post("/courses/", headers=tutor, json=data).json()["id"]


def test_interest_and_conversion(client, tutor, student, sign_in, course):
    path = f"/courses/{course}/interest"
    other = sign_in("student", "other@example.com")
    assert client.post(path).status_code == 401
    assert client.post(path, headers=tutor).status_code == 403
    assert client.post(path, headers=student).status_code == 201
    assert client.post(path, headers=student).status_code == 409
    assert client.get("/interests/mine", headers=other).json() == []
    mine = client.get("/interests/mine", headers=student).json()
    assert mine[0]["course_id"] == course
    assert client.get(f"/courses/{course}/availability").json()["available"] == 1
    assert client.get(path, headers=tutor).json() == {"count": 1}
    assert client.get(path, headers=student).status_code == 403
    second = sign_in("tutor", "second@example.com")
    assert client.get(path, headers=second).status_code == 403
    assert client.delete(path, headers=other).status_code == 404
    assert client.post("/bookings/", headers=student, json={"course_id": course}).status_code == 201
    assert client.get("/interests/mine", headers=student).json() == []
    assert client.get(path, headers=tutor).json() == {"count": 0}
    assert client.post(path, headers=student).status_code == 409


def test_remove_interest_and_course(client, tutor, student, course):
    path = f"/courses/{course}/interest"
    assert client.post(path, headers=student).status_code == 201
    assert client.delete(path, headers=student).status_code == 200
    assert client.delete(path, headers=student).status_code == 404
    assert client.post(path, headers=student).status_code == 201
    assert client.delete(f"/courses/{course}", headers=tutor).status_code == 200
    assert client.get("/interests/mine", headers=student).json() == []
    assert client.post(path, headers=student).status_code == 404


def test_admin_access_and_totals(client, tutor, student, course, monkeypatch):
    admin = client.get("/users/me", headers=tutor).json()
    path = "/admin/summary"
    assert client.get(path).status_code == 401
    assert client.get(path, headers=tutor).status_code == 403
    monkeypatch.setenv("ADMIN_USER_ID", str(admin["id"]))
    monkeypatch.setenv("ADMIN_EMAIL", "wrong@example.com")
    assert client.get(path, headers=tutor).status_code == 403
    monkeypatch.setenv("ADMIN_EMAIL", admin["email"])
    assert client.get(path, headers=student).status_code == 403
    assert client.get("/admin/refunds", headers=student).status_code == 403
    assert client.get(path, headers=tutor).json()["courses"] == 1
    assert client.get(path, headers=tutor).json()["students"] == 1

    booking = client.post("/bookings/", headers=student, json={"course_id": course}).json()["id"]
    url = f"/bookings/{booking}"
    assert client.post(url + "/pay", headers=tutor, json={"method": "cash"}).status_code == 200
    assert client.delete(url, headers=student).status_code == 200
    summary = client.get(path, headers=tutor).json()
    assert summary["confirmed"] == 0 and summary["cancelled"] == 1
    assert summary["pending_cash_refunds"] == 1
    result = client.get("/admin/refunds", headers=tutor)
    assert result.json()[0]["booking_id"] == booking
    assert "email" not in result.text and "password" not in result.text
    assert client.post(url + "/refund", headers=tutor).status_code == 200
    assert client.get("/admin/refunds", headers=tutor).json() == []


def test_cors_preflight(client):
    headers = {"Origin": "http://localhost:5173",
               "Access-Control-Request-Method": "POST",
               "Access-Control-Request-Headers": "authorization,content-type"}
    response = client.options("/bookings/", headers=headers)
    assert response.status_code == 200
    assert response.headers["access-control-allow-origin"] == headers["Origin"]
    headers["Origin"] = "https://unlisted.example.com"
    denied = client.options("/bookings/", headers=headers)
    assert "access-control-allow-origin" not in denied.headers


def test_route_logging(client, caplog, account):
    with caplog.at_level(logging.INFO, logger="courseready"):
        client.post("/login", json={"email": account["email"], "password": account["password"]})
        client.get("/search/private-search-value", headers={"Authorization": "Bearer do-not-log"})
    messages = [row.getMessage() for row in caplog.records if row.name == "courseready"]
    assert any("POST /login 401" in message for message in messages)
    assert any("GET /search/{keyword} 200" in message for message in messages)
    for value in [account["email"], account["password"], "do-not-log", "private-search-value"]:
        assert all(value not in message for message in messages)


def test_upgrade_active_bookings(tmp_path, monkeypatch):
    from app.main import app

    #reproduce the previous courses, users and active booking tables
    path = tmp_path / "before.db"
    with sqlite3.connect(path) as db:
        db.executescript("""
        CREATE TABLE users (id INTEGER PRIMARY KEY, name TEXT, role TEXT,
                            email TEXT, password_hash TEXT);
        INSERT INTO users VALUES (1,'Tutor','tutor','t@example.com','unused');
        INSERT INTO users VALUES (2,'Student','student','s@example.com','unused');
        CREATE TABLE courses (id INTEGER PRIMARY KEY, name TEXT, description TEXT,
                              price NUMERIC, capacity INTEGER, tutor_id INTEGER);
        INSERT INTO courses VALUES (3,'Art',NULL,50,5,1);
        CREATE TABLE bookings (id INTEGER PRIMARY KEY AUTOINCREMENT, course_id INTEGER,
                               student_id INTEGER, status TEXT, price_at_booking NUMERIC);
        INSERT INTO bookings VALUES (7,3,2,'confirmed',29);
        """)
    db.close()
    monkeypatch.setenv("DATABASE_URL", f"sqlite:///{path}")
    for _ in range(2):
        with TestClient(app) as test_client:
            assert test_client.get("/courses/3").json()["payment_mode"] == "both"
            with sqlite3.connect(path) as conn:
                row = conn.execute("SELECT booking_id, price_at_booking, created_at "
                                   "FROM booking_records").fetchall()
                assert row == [(7, 29, None)]
                assert conn.execute("SELECT COUNT(*) FROM bookings").fetchone()[0] == 1
            conn.close()


#Week 8 smoke test for interactive API documentation
def test_frontend_contract(client):
    assert client.get("/docs").status_code == 200
    paths = client.get("/openapi.json").json()["paths"]
    for path in ("/bookings/history", "/bookings/{booking_id}/pay",
                 "/bookings/{booking_id}/receipt.txt", "/courses/{course_id}/interest",
                 "/tutor/bookings", "/admin/summary"):
        assert path in paths
