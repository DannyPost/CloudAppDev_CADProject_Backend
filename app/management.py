#course interest and read only reports based on the Week 8 query examples

from time import time

from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy.orm import Session

from . import auth, bookings, schemas
from .database import get_db
from .models import Booking, BookingRecord, Course, Interest, User


router = APIRouter(tags=["Interest and administration"])


@router.post("/courses/{course_id}/interest", status_code=201)
def register_interest(course_id: schemas.RecordId,
                      student: User = Depends(auth.require_student), db: Session = Depends(get_db)):
    #a simultaneous booking must either clear the interest or take priority
    course = bookings.lock_course(db, course_id)
    if course.tutor_id is None:
        raise HTTPException(409, "This course has no assigned tutor")
    if db.query(Booking).filter_by(course_id=course_id, student_id=student.id).first():
        raise HTTPException(409, "You already have a booking for this course")
    if db.get(Interest, (course_id, student.id)) is not None:
        raise HTTPException(409, "Interest already registered")

    db.add(Interest(course_id=course_id, student_id=student.id, created_at=int(time())))
    db.commit()
    return {"message": "Interest registered"}


@router.delete("/courses/{course_id}/interest")
def remove_interest(course_id: schemas.RecordId, student: User = Depends(auth.require_student),
                    db: Session = Depends(get_db)):
    count = db.query(Interest).filter_by(course_id=course_id, student_id=student.id).delete()
    if not count:
        raise HTTPException(404, "Interest not found")
    db.commit()
    return {"message": "Interest removed"}


@router.get("/interests/mine", response_model=list[schemas.InterestItem])
def my_interests(student: User = Depends(auth.require_student), db: Session = Depends(get_db)):
    return db.query(
        Interest.course_id, Course.name.label("course_name"), Interest.created_at
    ).join(Course, Course.id == Interest.course_id).filter(
        Interest.student_id == student.id
    ).order_by(Interest.created_at.desc(), Interest.course_id).all()


#show the owner a total without exposing students who have not booked
@router.get("/courses/{course_id}/interest")
def interest_count(course_id: schemas.RecordId, tutor: User = Depends(auth.require_tutor),
                   db: Session = Depends(get_db)):
    course = db.get(Course, course_id)
    if course is None:
        raise HTTPException(404, "Course not found")
    if course.tutor_id != tutor.id:
        raise HTTPException(403, "Only the owner can view interest")
    return {"count": db.query(Interest).filter_by(course_id=course_id).count()}


def pending_cash(db):
    return db.query(BookingRecord).filter_by(method="cash", refunded_at=None).filter(
        BookingRecord.cancelled_at.is_not(None)
    )


@router.get("/admin/summary", response_model=schemas.AdminSummary)
def summary(admin: User = Depends(auth.require_admin), db: Session = Depends(get_db)):
    return schemas.AdminSummary(
        students=db.query(User).filter_by(role="student").count(),
        tutors=db.query(User).filter_by(role="tutor").count(),
        courses=db.query(Course).count(),
        confirmed=db.query(Booking).filter_by(status="confirmed").count(),
        waitlisted=db.query(Booking).filter_by(status="waitlisted").count(),
        cancelled=db.query(BookingRecord).filter(BookingRecord.cancelled_at.is_not(None)).count(),
        interests=db.query(Interest).count(),
        pending_cash_refunds=pending_cash(db).count(),
    )


@router.get("/admin/refunds", response_model=list[schemas.PendingRefund])
def pending_refunds(skip: int = Query(0, ge=0), limit: int = Query(100, ge=1, le=100),
                    admin: User = Depends(auth.require_admin), db: Session = Depends(get_db)):
    return pending_cash(db).order_by(
        BookingRecord.cancelled_at, BookingRecord.booking_id
    ).offset(skip).limit(limit).all()
