#Adapted from Week 6 testing and the Week 8 TestClient pattern
#test both the booking state and the result of a later read

from concurrent.futures import ThreadPoolExecutor
from threading import Barrier

import pytest


@pytest.fixture
def student(sign_in):
    return sign_in("student", "student@example.com")


@pytest.fixture
def offer(client, tutor):
    def create(mode="both", price="35.00"):
        data = {"name": "Piano", "capacity": 1, "price": price, "payment_mode": mode}
        result = client.post("/courses/", headers=tutor, json=data)
        assert result.status_code == 201
        assert result.json()["payment_mode"] == mode
        return result.json()["id"]
    return create


def reserve(client, student, course):
    result = client.post("/bookings/", headers=student,
                         json={"course_id": course, "join_waitlist": True})
    assert result.status_code == 201
    return result.json()["id"]


def pay(client, booking, user, method="online"):
    return client.post(f"/bookings/{booking}/pay", headers=user, json={"method": method})


def history(client, user, path="/bookings/history"):
    result = client.get(path, headers=user)
    assert result.status_code == 200
    return result.json()


def test_online_cancellation_and_rebooking(client, offer, student, tutor):
    course = offer("online")
    booking = reserve(client, student, course)
    path = f"/bookings/{booking}"
    assert history(client, student)[0]["payment_status"] == "unpaid"
    assert client.get(path + "/receipt", headers=student).status_code == 409
    paid = pay(client, booking, student)
    assert paid.status_code == 200
    receipt = paid.json()
    assert receipt["amount"] == "35.00"
    assert receipt["currency"] == "EUR"
    assert receipt["simulated"] is True
    assert receipt["payment_status"] == "paid"
    assert pay(client, booking, student).status_code == 409
    assert client.get(path + "/receipt", headers=tutor).json() == receipt

    #a later change to the course cannot change the payment record
    new = {"name": "Jazz", "capacity": 1, "price": "80.00"}
    updated = client.put(f"/courses/{course}", headers=tutor, json=new)
    assert updated.json()["payment_mode"] == "online"
    assert client.get(path + "/receipt", headers=student).json() == receipt
    assert client.delete(path, headers=student).status_code == 200
    assert client.get("/bookings/mine", headers=student).json() == []
    cancelled = history(client, student)[0]
    assert cancelled["status"] == "cancelled"
    assert cancelled["payment_status"] == "refunded"
    assert cancelled["cancelled_at"] >= cancelled["created_at"]
    assert cancelled["refunded_at"] >= cancelled["paid_at"]
    assert cancelled["course_name"] == "Piano"
    assert pay(client, booking, student).status_code == 409

    again = reserve(client, student, course)
    assert again != booking
    latest, old = history(client, student)
    assert old == cancelled
    assert latest["price_at_booking"] == "80.00"
    assert latest["payment_status"] == "unpaid"


def test_cash_refund_after_course_deletion(client, offer, student, tutor, sign_in):
    other = sign_in("tutor", "other@example.com")
    course = offer("cash")
    booking = reserve(client, student, course)
    path = f"/bookings/{booking}"
    assert pay(client, booking, student).status_code == 409
    assert pay(client, booking, student, "cash").status_code == 403
    assert pay(client, booking, other, "cash").status_code == 404
    assert pay(client, booking, tutor, "cash").json()["simulated"] is False
    assert client.post(path + "/refund", headers=tutor).status_code == 409
    assert client.delete(path, headers=student).status_code == 200
    assert history(client, student)[0]["payment_status"] == "refund_pending"
    assert client.delete(f"/courses/{course}", headers=tutor).status_code == 200
    assert client.post(path + "/refund", headers=student).status_code == 403
    assert client.post(path + "/refund", headers=other).status_code == 404
    refund = client.post(path + "/refund", headers=tutor)
    assert refund.status_code == 200
    assert refund.json()["payment_status"] == "refunded"
    assert refund.json()["refunded_at"] is not None
    assert client.post(path + "/refund", headers=tutor).status_code == 409
    assert history(client, tutor, "/tutor/bookings")[0]["payment_status"] == "refunded"
    assert history(client, other, "/tutor/bookings") == []
    assert client.get(path + "/receipt", headers=student).json() == refund.json()


def test_waiting_student_can_pay_only_after_promotion(client, offer, student, sign_in, tutor):
    second = sign_in("student", "second@example.com")
    course = offer()
    first = reserve(client, student, course)
    waiting = reserve(client, second, course)
    assert history(client, second)[0]["status"] == "waitlisted"
    assert pay(client, waiting, second).status_code == 409
    assert pay(client, waiting, tutor, "cash").status_code == 409
    assert client.delete(f"/bookings/{first}", headers=student).status_code == 200
    assert history(client, student)[0]["payment_status"] == "void"
    assert history(client, second)[0]["status"] == "confirmed"
    assert pay(client, waiting, second).status_code == 200


def test_free_course_and_waitlist_exit(client, offer, student, tutor, sign_in):
    course = offer(price="0.00")
    first = reserve(client, student, course)
    other = sign_in("student", "other@example.com")
    waiting = reserve(client, other, course)
    assert pay(client, first, student).status_code == 409
    assert pay(client, first, tutor, "cash").status_code == 409
    assert history(client, student)[0]["payment_status"] == "free"
    assert client.delete(f"/bookings/{waiting}", headers=other).status_code == 200
    row = history(client, other)[0]
    assert row["cancelled_from"] == "waitlisted"
    assert row["refunded_at"] is None


def test_receipt_download_and_privacy(client, offer, student, sign_in, tutor):
    other = sign_in("student", "other@example.com")
    booking = reserve(client, student, offer())
    path = f"/bookings/{booking}"
    assert pay(client, booking, other).status_code == 404
    assert pay(client, booking, tutor).status_code == 403
    assert pay(client, booking, student).status_code == 200
    assert history(client, other) == []
    for suffix in ["/receipt", "/receipt.txt"]:
        assert client.get(path + suffix).status_code == 401
        assert client.get(path + suffix, headers=other).status_code == 404
    download = client.get(path + "/receipt.txt", headers=student)
    assert download.status_code == 200
    assert "attachment" in download.headers["content-disposition"]
    assert download.headers["cache-control"] == "no-store"
    assert "EUR 35.00" in download.text and "simulated" in download.text.lower()
    assert "@" not in download.text and "password" not in download.text


@pytest.mark.parametrize("data", [
    {"method": "card"}, {"method": "online", "amount": "0.01"},
    {"method": "online", "card_number": "example"}, {"status": "paid"},
])
def test_reject_payment_overrides(client, student, data):
    response = client.post("/bookings/1/pay", headers=student, json=data)
    assert response.status_code == 422
    assert "example" not in response.text


def test_reject_invalid_mode(client, tutor):
    data = {"name": "Piano", "capacity": 1, "price": "1.00", "payment_mode": "unknown"}
    assert client.post("/courses/", headers=tutor, json=data).status_code == 422


def test_single_payment_when_requests_overlap(client, offer, student, tutor):
    booking = reserve(client, student, offer())
    start = Barrier(2, timeout=10)

    def attempt(user, method):
        start.wait()
        return pay(client, booking, user, method).status_code

    with ThreadPoolExecutor(max_workers=2) as pool:
        a = pool.submit(attempt, student, "online")
        b = pool.submit(attempt, tutor, "cash")
        assert sorted([a.result(), b.result()]) == [200, 409]
    assert history(client, student)[0]["payment_status"] == "paid"


def test_booking_keeps_original_terms(client, offer, student, tutor):
    course = offer("online")
    booking = reserve(client, student, course)
    data = {"name": "Jazz", "capacity": 2, "price": "60.00", "payment_mode": "cash"}
    assert client.put(f"/courses/{course}", headers=tutor, json=data).status_code == 200
    assert pay(client, booking, tutor, "cash").status_code == 409
    assert pay(client, booking, student).json()["amount"] == "35.00"


def test_checkout_during_cancellation(client, student, offer):
    booking = reserve(client, student, offer())
    start = Barrier(2, timeout=10)

    def checkout():
        start.wait()
        return pay(client, booking, student).status_code

    def cancel():
        start.wait()
        return client.delete(f"/bookings/{booking}", headers=student).status_code

    with ThreadPoolExecutor(max_workers=2) as pool:
        payment = pool.submit(checkout)
        cancellation = pool.submit(cancel)
        assert cancellation.result() == 200
        code = payment.result()

    #either the payment completed and was refunded or it was rejected
    entry = history(client, student)[0]
    assert entry["status"] == "cancelled"
    assert (code, entry["payment_status"]) in [(200, "refunded"), (409, "void")]


def test_double_cash_refund(client, student, tutor, offer):
    booking = reserve(client, student, offer("cash"))
    assert pay(client, booking, tutor, "cash").status_code == 200
    assert client.delete(f"/bookings/{booking}", headers=student).status_code == 200
    start = Barrier(2, timeout=10)

    def confirm():
        start.wait()
        return client.post(f"/bookings/{booking}/refund", headers=tutor).status_code

    with ThreadPoolExecutor(max_workers=2) as pool:
        attempts = [pool.submit(confirm) for _ in range(2)]
        assert sorted(request.result() for request in attempts) == [200, 409]


def test_history_access_and_pagination(client, tutor, student, offer):
    course = offer()
    first = reserve(client, student, course)
    assert client.delete(f"/bookings/{first}", headers=student).status_code == 200
    second = reserve(client, student, course)
    assert client.get("/bookings/history").status_code == 401
    assert client.get("/bookings/history", headers=tutor).status_code == 403
    assert client.get("/tutor/bookings", headers=student).status_code == 403
    assert client.get("/bookings/history?limit=101", headers=student).status_code == 422
    assert history(client, student, "/bookings/history?limit=1")[0]["booking_id"] == second
    assert history(client, student, "/bookings/history?limit=1&skip=1")[0]["booking_id"] == first
    assert "student_name" not in history(client, student)[0]
