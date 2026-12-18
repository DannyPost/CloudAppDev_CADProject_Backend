#course bookings and the waiting list
#query and transaction pattern from CAD_backend_app-main main.py

from time import time

from fastapi import HTTPException
from sqlalchemy import func
from sqlalchemy.orm import Session

from . import schemas
from .models import Booking, BookingRecord, Course, Interest, User


#only one request at a time can allocate or release places on this course
def lock_course(db: Session, course_id: int):
    query = db.query(Course).filter_by(id=course_id)

    if db.get_bind().dialect.name == "sqlite":
        #SQLite ignores FOR UPDATE, so start a write without changing capacity
        query.update({Course.capacity: Course.capacity},
                     synchronize_session=False)
    else:
        query = query.with_for_update()

    course = query.populate_existing().first()
    if course is None:
        raise HTTPException(404, "Course not found")
    return course


#read the capacity and both counts together, even for an empty course
def availability(db: Session, course_id: int):
    rows = db.query(
        Course.capacity, Booking.status, func.count(Booking.id)
    ).outerjoin(Booking, Booking.course_id == Course.id).filter(
        Course.id == course_id
    ).group_by(Course.capacity, Booking.status).all()

    if not rows:
        raise HTTPException(404, "Course not found")

    capacity = rows[0].capacity
    counts = {status: count for _, status, count in rows}
    confirmed = counts.get("confirmed", 0)

    return schemas.Availability(
        capacity=capacity,
        confirmed=confirmed,
        available=capacity - confirmed,
        waitlisted=counts.get("waitlisted", 0),
    )


def confirmed_count(db: Session, course_id: int):
    return db.query(Booking).filter_by(
        course_id=course_id, status="confirmed"
    ).count()


#only join a full course if the student agreed to wait
def booking_status(capacity: int, confirmed: int, join_waitlist: bool):
    if confirmed < capacity:
        return "confirmed"
    if join_waitlist:
        return "waitlisted"
    return None


#fetch the course name with each booking in one query
def student_bookings(db: Session, student_id: int):
    return db.query(
        Booking.id, Booking.course_id, Course.name.label("course_name"),
        Booking.status, Booking.price_at_booking
    ).join(Course, Course.id == Booking.course_id).filter(
        Booking.student_id == student_id
    ).order_by(Booking.id).all()


def create_booking(db: Session, student_id: int, data: schemas.BookingCreate):
    course = lock_course(db, data.course_id)
    if course.tutor_id is None:
        raise HTTPException(409, "This course has no assigned tutor")

    existing = db.query(Booking).filter_by(
        course_id=course.id, student_id=student_id
    ).first()
    if existing is not None:
        raise HTTPException(409, "You already have a booking for this course")

    confirmed = confirmed_count(db, course.id)
    status = booking_status(course.capacity, confirmed, data.join_waitlist)
    if status is None:
        raise HTTPException(409, "Course full. You can join the waiting list")

    booking = Booking(
        course_id=course.id,
        student_id=student_id,
        status=status,
        price_at_booking=course.price,
    )
    db.add(booking)
    #get the new id before releasing the course lock
    db.flush()

    #capture the price and payment choice even if the course changes later
    db.add(BookingRecord(
        booking_id=booking.id, student_id=student_id, tutor_id=course.tutor_id,
        course_id=course.id, course_name=course.name, price_at_booking=course.price,
        payment_mode=course.payment_mode, created_at=int(time()),
    ))
    db.query(Interest).filter_by(course_id=course.id, student_id=student_id).delete()

    result = schemas.Booking(
        id=booking.id, course_id=course.id, course_name=course.name,
        status=booking.status, price_at_booking=booking.price_at_booking,
    )
    db.commit()
    return result


#assign any new places in booking order before committing the change
def promote_waitlist(db: Session, course_id: int, places: int):
    if places <= 0:
        return

    waiting = db.query(Booking).filter_by(
        course_id=course_id, status="waitlisted"
    ).order_by(Booking.id).limit(places).all()

    for booking in waiting:
        booking.status = "confirmed"


def cancel_booking(db: Session, student_id: int, booking_id: int):
    own_booking = db.query(Booking).filter_by(
        id=booking_id, student_id=student_id
    )
    booking = own_booking.first()
    if booking is None:
        raise HTTPException(404, "Booking not found")

    #another request may have cancelled or promoted it while we waited
    lock_course(db, booking.course_id)
    booking = own_booking.populate_existing().first()
    if booking is None:
        raise HTTPException(404, "Booking not found")

    #online payments are simulated, cash needs a separate refund confirmation
    record = db.get(BookingRecord, booking.id)
    record.cancelled_at = int(time())
    record.cancelled_from = booking.status
    if record.method == "online":
        record.refunded_at = record.cancelled_at

    db.delete(booking)
    if booking.status == "confirmed":
        promote_waitlist(db, booking.course_id, 1)
    db.commit()


#only return the details needed for the tutor's class list
def roster(db: Session, course_id: int):
    return db.query(
        Booking.id, Booking.student_id, User.name.label("student_name"),
        Booking.status
    ).join(User, User.id == Booking.student_id).filter(
        Booking.course_id == course_id
    ).order_by(Booking.id).all()
