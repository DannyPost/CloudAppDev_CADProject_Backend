#booking tests based on the Week 8 TestClient example
#CAD_backend_app-main test_endpoints.py, lines 39-95

from concurrent.futures import ThreadPoolExecutor
from threading import Barrier

import pytest


course_data = {"name": "Guitar", "capacity": 1, "price": "25.00"}


@pytest.fixture
def course_id(client, tutor):
    result = client.post("/courses/", json=course_data, headers=tutor)
    assert result.status_code == 201
    return result.json()["id"]


@pytest.fixture
def student(sign_in):
    return sign_in("student", "student@example.com")


def book(client, course_id, student, wait=False):
    data = {"course_id": course_id, "join_waitlist": wait}
    return client.post("/bookings/", json=data, headers=student)


def mine(client, student):
    result = client.get("/bookings/mine", headers=student)
    assert result.status_code == 200
    return result.json()


def availability(client, course_id):
    response = client.get(f"/courses/{course_id}/availability")
    assert response.status_code == 200
    return response.json()


#book, cancel and rebook without reusing the cancelled booking id
def test_booking_lifecycle(client, course_id, student):
    response = client.post("/bookings/", json={"course_id": course_id},
                           headers=student)
    assert response.status_code == 201
    booking = response.json()
    assert booking == {
        "id": booking["id"], "course_id": course_id,
        "course_name": "Guitar", "price_at_booking": "25.00",
        "status": "confirmed",
    }
    assert mine(client, student) == [booking]
    assert availability(client, course_id) == {
        "capacity": 1, "confirmed": 1, "available": 0, "waitlisted": 0,
    }

    path = f"/bookings/{booking['id']}"
    assert client.delete(path, headers=student).status_code == 200
    assert mine(client, student) == []
    assert availability(client, course_id)["available"] == 1

    new = book(client, course_id, student)
    assert new.status_code == 201
    assert new.json()["id"] != booking["id"]
    assert client.delete(path, headers=student).status_code == 404
    assert mine(client, student) == [new.json()]


#joining a full course needs agreement from the student
def test_full_course_and_duplicates(client, course_id, student, sign_in):
    other = sign_in("student", "second@example.com")
    assert book(client, course_id, student).status_code == 201
    assert book(client, course_id, student, True).status_code == 409
    assert book(client, course_id, other).status_code == 409
    assert mine(client, other) == []

    result = book(client, course_id, other, True)
    assert result.status_code == 201
    assert result.json()["status"] == "waitlisted"
    assert book(client, course_id, other, True).status_code == 409
    assert availability(client, course_id)["waitlisted"] == 1


#promote the first student in the queue when a seat becomes free
def test_waitlist_order(client, course_id, student, sign_in):
    second = sign_in("student", "second@example.com")
    third = sign_in("student", "third@example.com")
    first = book(client, course_id, student).json()
    waiting = book(client, course_id, second, True).json()
    last = book(client, course_id, third, True).json()
    assert waiting["status"] == last["status"] == "waitlisted"

    path = f"/bookings/{first['id']}"
    assert client.delete(path, headers=student).status_code == 200
    assert mine(client, second) == [dict(waiting, status="confirmed")]
    assert mine(client, third) == [last]
    assert availability(client, course_id)["waitlisted"] == 1

    #leaving the queue must not free a confirmed place
    path = f"/bookings/{last['id']}"
    assert client.delete(path, headers=third).status_code == 200
    assert availability(client, course_id) == {
        "capacity": 1, "confirmed": 1, "available": 0, "waitlisted": 0,
    }


#increasing capacity admits waiting students in the same transaction
def test_capacity_and_price_change(client, course_id, tutor, student, sign_in):
    students = [student, sign_in("student", "b@example.com"),
                sign_in("student", "c@example.com")]
    for user in students:
        assert book(client, course_id, user, True).status_code == 201

    path = f"/courses/{course_id}"
    larger = dict(course_data, capacity=3, price="50.00")
    assert client.put(path, json=larger, headers=tutor).status_code == 200
    for user in students:
        booking = mine(client, user)[0]
        assert booking["status"] == "confirmed"
        assert booking["price_at_booking"] == "25.00"

    assert client.put(path, json=course_data, headers=tutor).status_code == 409
    assert client.get(path).json()["capacity"] == 3
    assert client.delete(path, headers=tutor).status_code == 409

    for user in students:
        booking = mine(client, user)[0]
        result = client.delete(f"/bookings/{booking['id']}", headers=user)
        assert result.status_code == 200
    assert client.delete(path, headers=tutor).status_code == 200


#students can only see and cancel their own bookings
def test_booking_privacy(client, course_id, student, sign_in):
    other = sign_in("student", "someone@example.com")
    booking = book(client, course_id, student).json()
    assert mine(client, other) == []
    path = f"/bookings/{booking['id']}"
    assert client.delete(path, headers=other).status_code == 404
    assert mine(client, student) == [booking]


#the tutor sees names and booking status only for their own course
def test_course_roster(client, course_id, tutor, student, sign_in):
    other = sign_in("tutor", "other@example.com")
    booking = book(client, course_id, student).json()
    profile = client.get("/users/me", headers=student).json()
    path = f"/courses/{course_id}/bookings"
    assert client.get(path).status_code == 401
    assert client.get(path, headers=student).status_code == 403
    assert client.get(path, headers=other).status_code == 403
    result = client.get(path, headers=tutor)
    assert result.status_code == 200
    assert result.json() == [{
        "id": booking["id"], "student_id": profile["id"],
        "student_name": profile["name"], "status": "confirmed",
    }]


def test_student_only_actions(client, tutor, course_id):
    for headers, code in [({}, 401), (tutor, 403)]:
        assert book(client, course_id, headers).status_code == code
        listing = client.get("/bookings/mine", headers=headers)
        assert listing.status_code == code
        result = client.delete("/bookings/1", headers=headers)
        assert result.status_code == code


def test_unknown_records(client, student):
    result = book(client, 999, student)
    assert result.status_code == 404
    assert result.json()["detail"] == "Course not found"
    assert client.get("/courses/999/availability").status_code == 404
    missing = client.delete("/bookings/999", headers=student)
    assert missing.status_code == 404
    assert missing.json()["detail"] == "Booking not found"


#the server takes the student, price and status from the database
@pytest.mark.parametrize("changes", [
    {"course_id": 0}, {"course_id": True}, {"course_id": "1"},
    {"student_id": 2}, {"status": "confirmed"}, {"price_at_booking": 0},
    {"join_waitlist": "yes"},
])
def test_invalid_booking(client, student, changes):
    data = {"course_id": 1, **changes}
    response = client.post("/bookings/", json=data, headers=student)
    assert response.status_code == 422


#release two requests together for one place
#threading examples from the supplied environment are in the source notes
def test_last_place(client, course_id, student, sign_in):
    other = sign_in("student", "other@example.com")
    start = Barrier(2, timeout=10)

    def try_booking(user):
        start.wait()
        return book(client, course_id, user, True)

    with ThreadPoolExecutor(max_workers=2) as pool:
        requests = [pool.submit(try_booking, u) for u in (student, other)]
        results = [request.result() for request in requests]

    assert all(result.status_code == 201 for result in results)
    statuses = sorted(result.json()["status"] for result in results)
    assert statuses == ["confirmed", "waitlisted"]
    assert availability(client, course_id)["available"] == 0


#cancellation can only promote someone from the same course
def test_independent_courses(client, tutor, student, sign_in, course_id):
    other = sign_in("student", "other@example.com")
    data = dict(course_data, name="Piano", price="0.00")
    second = client.post("/courses/", json=data, headers=tutor).json()["id"]

    first = book(client, course_id, student).json()
    free = book(client, second, student).json()
    assert free["price_at_booking"] == "0.00"
    waiting = book(client, second, other, True).json()
    assert waiting["status"] == "waitlisted"

    result = client.delete(f"/bookings/{first['id']}", headers=student)
    assert result.status_code == 200
    assert mine(client, student) == [free]
    assert mine(client, other) == [waiting]
    assert availability(client, course_id)["available"] == 1


#older courses without a tutor stay readable but cannot take bookings
def test_no_tutor(client, student):
    from app.models import Course

    with client.app.state.SessionLocal() as db:
        course = Course(**course_data)
        db.add(course)
        db.commit()
        course_id = course.id

    assert client.get(f"/courses/{course_id}").status_code == 200
    assert book(client, course_id, student).status_code == 409
    assert mine(client, student) == []


#unit test for a single booking decision without an API or database
@pytest.mark.parametrize("confirmed, wait, expected", [
    (0, False, "confirmed"),
    (0, True, "confirmed"),
    (1, True, "waitlisted"),
    (1, False, None),
])
def test_booking_status(confirmed, wait, expected):
    from app.bookings import booking_status

    assert booking_status(1, confirmed, wait) == expected


#reject ids outside the range of the database key before issuing a query
@pytest.mark.parametrize("value", [0, -1, 2 ** 64])
def test_invalid_path_ids(client, student, tutor, value):
    path = f"/courses/{value}"
    assert client.get(f"{path}/availability").status_code == 422
    assert client.get(f"{path}/bookings", headers=tutor).status_code == 422
    result = client.delete(f"/bookings/{value}", headers=student)
    assert result.status_code == 422
