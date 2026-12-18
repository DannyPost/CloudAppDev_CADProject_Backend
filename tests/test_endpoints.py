#Automated endpoint tests for Course Ready
#Reference: CAD_backend_app-with-rds
#CAD_backend_app-main test_endpoints.py

import sqlite3

import pytest
from fastapi.testclient import TestClient


#sample course data for testing
payload = {
    "name": "Intermediate Spanish",
    "description": "Conversation",
    "price": "45.50",
    "capacity": 12,
}


#test root endpoint
def test_root(client):
    response = client.get("/")

    assert response.status_code == 200
    assert response.json() == {"message": "API is running"}


#test CRUD operations and course search
def test_course_lifecycle(client, tutor):

    #retrieve the authenticated tutor ID
    owner = client.get("/users/me", headers=tutor).json()["id"]

    #CREATE - Create a new course
    response = client.post("/courses/", json=payload, headers=tutor)

    assert response.status_code == 201

    course = response.json()
    path = f"/courses/{course['id']}"

    assert course == dict(payload, id=course["id"], tutor_id=owner, payment_mode="both")

    #READ - Retrieve an individual course
    assert client.get(path).json() == course

    #READ - Retrieve all courses
    assert course in client.get("/courses/").json()

    #SEARCH - Search for an existing course
    assert course in client.get("/search/spanish").json()

    #SEARCH - Search for a course that does not exist
    assert client.get("/search/woodwork").json() == []

    #retrieve courses belonging to the authenticated tutor
    assert client.get("/courses/mine", headers=tutor).json() == [course]

    #UPDATE - Update course capacity and price
    updated = dict(payload, capacity=15, price="0.00")

    assert client.put(path, json=updated, headers=tutor).status_code == 200
    assert client.get(path).json() == dict(course, capacity=15, price="0.00")

    #DELETE - Delete the course
    assert client.delete(path, headers=tutor).status_code == 200

    #check that the deleted course cannot be accessed
    assert client.get(path).status_code == 404
    assert client.put(path, json=payload, headers=tutor).status_code == 404
    assert client.delete(path, headers=tutor).status_code == 404


#test invalid course inputs
@pytest.mark.parametrize("changes", [
    {"name": "   "},
    {"name": "x" * 101},
    {"description": "x" * 256},
    {"price": -1},
    {"price": "2.555"},
    {"capacity": 0},
    {"capacity": 1.5},
    {"tutor_id": 99},
])
def test_invalid_course(client, tutor, changes):
    data = {**payload, **changes}
    result = client.post("/courses/", json=data, headers=tutor)

    assert result.status_code == 422


#test invalid pagination parameters
def test_invalid_pagination(client):
    assert client.get("/courses/?skip=-1").status_code == 422
    assert client.get("/courses/?limit=101").status_code == 422


#test that guests cannot manage courses
def test_guests_cannot_manage_courses(client):
    assert client.post("/courses/", json=payload).status_code == 401
    assert client.put("/courses/1", json=payload).status_code == 401
    assert client.delete("/courses/1").status_code == 401
    assert client.get("/courses/mine").status_code == 401


#test that students can view courses but cannot manage them
def test_students_cannot_manage_courses(client, tutor, sign_in):

    #create a course using a tutor account
    course = client.post("/courses/", json=payload, headers=tutor).json()
    path = f"/courses/{course['id']}"

    #sign in as a student
    student = sign_in("student", "student@example.com")

    #check that students can view courses
    assert client.get(path, headers=student).json() == course

    #check that students cannot manage courses
    assert client.get("/courses/mine", headers=student).status_code == 403

    result = client.post("/courses/", json=payload, headers=student)

    assert result.status_code == 403
    assert client.put(path, json=payload, headers=student).status_code == 403
    assert client.delete(path, headers=student).status_code == 403


#test that tutors cannot manage another tutor's course
def test_other_tutor_cannot_manage_course(client, tutor, sign_in):

    #create a course using the first tutor account
    course = client.post("/courses/", json=payload, headers=tutor).json()
    path = f"/courses/{course['id']}"

    #sign in using another tutor account
    other = sign_in("tutor", "another@example.com")

    assert client.get("/courses/mine", headers=other).json() == []

    #attempt to update and delete another tutor's course
    edits = dict(payload, price="1.00")

    assert client.put(path, json=edits, headers=other).status_code == 403
    assert client.delete(path, headers=other).status_code == 403

    #check that the original course remains unchanged
    assert client.get(path).json() == course


#test that a tutor cannot change course ownership
def test_owner_cannot_transfer_course(client, tutor):
    course = client.post("/courses/", json=payload, headers=tutor).json()
    path = f"/courses/{course['id']}"

    edits = dict(payload, tutor_id=99)

    assert client.put(path, json=edits, headers=tutor).status_code == 422
    assert client.get(path).json() == course


#check that a course from the previous database survives two restarts
def test_previous_database(tmp_path, monkeypatch):
    path = tmp_path / "old.db"

    #recreate the previous course table
    with sqlite3.connect(path) as db:
        db.execute("CREATE TABLE courses (id INTEGER PRIMARY KEY, "
                   "name VARCHAR(100), description VARCHAR(255), "
                   "price NUMERIC(10, 2), capacity INTEGER)")

        db.execute("INSERT INTO courses VALUES (1, 'Art', NULL, 5, 12)")

    db.close()

    monkeypatch.setenv("DATABASE_URL", f"sqlite:///{path}")

    from app.main import app

    #check that existing course data is preserved
    for _ in range(2):
        with TestClient(app) as client:
            course = client.get("/courses/1").json()

            assert course["name"] == "Art"
            assert course["tutor_id"] is None
