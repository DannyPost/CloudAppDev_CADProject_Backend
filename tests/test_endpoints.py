#Automated endpoint tests for Course Ready
#Reference: CAD_backend_app-with-rds
#CAD_backend_app-main/tests/test_endpoints.py

from tempfile import TemporaryDirectory
from unittest.mock import patch

import pytest
from fastapi.testclient import TestClient


#create a temporary database for testing
@pytest.fixture(scope="module")
def client():
    with TemporaryDirectory() as folder:
        url = f"sqlite:///{folder}/test.db"

        with patch.dict("os.environ", DATABASE_URL=url):
            from app.main import app, engine

            with TestClient(app) as test_client:
                yield test_client

            engine.dispose()


#sample course data for testing
payload = {
    "name": "Intermediate Spanish",
    "description": "Conversation",
    "price": "45.50",
    "capacity": 12
}


#test root endpoint
def test_root(client):
    response = client.get("/")

    assert response.status_code == 200
    assert response.json() == {"message": "API is running"}


#test CRUD operations and course search
def test_course_lifecycle(client):

    #CREATE - Create a new course
    response = client.post("/courses/", json=payload)

    assert response.status_code == 201

    course = response.json()
    path = f"/courses/{course['id']}"

    assert course == dict(payload, id=course["id"])

    #READ - Retrieve an individual course
    assert client.get(path).json() == course

    #READ - Retrieve all courses
    assert course in client.get("/courses/").json()

    #SEARCH - Search for an existing course
    assert course in client.get("/search/spanish").json()

    #SEARCH - Search for a course that does not exist
    assert client.get("/search/woodwork").json() == []

    #UPDATE - Update course capacity and price
    updated = dict(payload, capacity=15, price="0.00")

    assert client.put(path, json=updated).status_code == 200
    assert client.get(path).json() == dict(updated, id=course["id"])

    #DELETE - Delete the course
    assert client.delete(path).status_code == 200

    #check that the deleted course cannot be accessed
    assert client.get(path).status_code == 404
    assert client.put(path, json=payload).status_code == 404
    assert client.delete(path).status_code == 404


# Test invalid course inputs
@pytest.mark.parametrize("changes", [
    {"name": "   "},
    {"name": "x" * 101},
    {"description": "x" * 256},
    {"price": -1},
    {"price": "2.555"},
    {"capacity": 0},
    {"capacity": 1.5},
])
def test_invalid_course(client, changes):
    response = client.post("/courses/", json={**payload, **changes})

    assert response.status_code == 422


# Test invalid pagination parameters
def test_invalid_pagination(client):
    assert client.get("/courses/?skip=-1").status_code == 422
    assert client.get("/courses/?limit=101").status_code == 422