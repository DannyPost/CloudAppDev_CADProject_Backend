#Adapted from Week 8 session and query pattern

from datetime import datetime, timezone
from time import time

from fastapi import APIRouter, Depends, HTTPException, Query
from fastapi.responses import PlainTextResponse
from sqlalchemy.orm import Session

from . import auth, bookings, schemas
from .database import get_db
from .models import Booking, BookingRecord, User


router = APIRouter(tags=["Booking history and payments"])


#the snapshot survives course edits and deletion, the active row supplies the current place
def history(db, user, skip, limit):
    query = db.query(BookingRecord, Booking.status, User.name).outerjoin(
        Booking, Booking.id == BookingRecord.booking_id
    ).join(User, User.id == BookingRecord.student_id)

    if user.role == "student":
        query = query.filter(BookingRecord.student_id == user.id)
    else:
        query = query.filter(BookingRecord.tutor_id == user.id)

    rows = query.order_by(BookingRecord.booking_id.desc()).offset(skip).limit(limit).all()
    results = []
    for record, status, student_name in rows:
        item = {
            "booking_id": record.booking_id, "course_id": record.course_id,
            "course_name": record.course_name, "price_at_booking": record.price_at_booking,
            "status": status or "cancelled", "payment_mode": record.payment_mode,
            "payment_status": record.payment_status, "method": record.method,
            "created_at": record.created_at, "paid_at": record.paid_at,
            "cancelled_at": record.cancelled_at, "cancelled_from": record.cancelled_from,
            "refunded_at": record.refunded_at,
        }
        if user.role == "tutor":
            item.update(student_name=student_name, student_id=record.student_id)
        results.append(item)
    return results


@router.get("/bookings/history", response_model=list[schemas.HistoryItem])
def student_history(skip: int = Query(0, ge=0), limit: int = Query(100, ge=1, le=100),
                    student: User = Depends(auth.require_student), db: Session = Depends(get_db)):
    return history(db, student, skip, limit)


@router.get("/tutor/bookings", response_model=list[schemas.TutorHistoryItem])
def tutor_history(skip: int = Query(0, ge=0), limit: int = Query(100, ge=1, le=100),
                  tutor: User = Depends(auth.require_tutor), db: Session = Depends(get_db)):
    return history(db, tutor, skip, limit)


#only the student and the original course owner can access this record
def find_record(db: Session, booking_id: int, user: User):
    query = db.query(BookingRecord).filter_by(booking_id=booking_id)
    if user.role == "student":
        query = query.filter_by(student_id=user.id)
    else:
        query = query.filter_by(tutor_id=user.id)

    record = query.first()
    if record is None:
        raise HTTPException(404, "Booking not found")
    return record


def make_receipt(record):
    if record.paid_at is None:
        raise HTTPException(409, "No payment has been recorded")

    return schemas.Receipt(
        reference=f"CR-{record.booking_id:06d}", booking_id=record.booking_id,
        course_name=record.course_name, amount=record.price_at_booking,
        method=record.method, simulated=record.method == "online",
        payment_status=record.payment_status, paid_at=record.paid_at,
        refunded_at=record.refunded_at,
    )


#online checkout is a simulation and accepts no card details
@router.post("/bookings/{booking_id}/pay", response_model=schemas.Receipt)
def pay(booking_id: schemas.RecordId, data: schemas.PaymentRequest,
        user: User = Depends(auth.current_user), db: Session = Depends(get_db)):
    if data.method == "online" and user.role != "student":
        raise HTTPException(403, "Only the student can simulate online payment")
    if data.method == "cash" and user.role != "tutor":
        raise HTTPException(403, "Only the tutor can record cash received")

    record = find_record(db, booking_id, user)
    if record.cancelled_at is not None:
        raise HTTPException(409, "Booking already cancelled")

    #share the lock used by cancellations, then read the current payment state
    bookings.lock_course(db, record.course_id)
    db.refresh(record)
    active = db.get(Booking, booking_id)
    if active is None or active.status != "confirmed":
        raise HTTPException(409, "Only a confirmed place can be paid for")
    if record.payment_status != "unpaid":
        raise HTTPException(409, "No payment is due")
    if record.payment_mode not in ("both", data.method):
        raise HTTPException(409, "Payment method unavailable for this booking")

    record.method = data.method
    record.paid_at = int(time())
    result = make_receipt(record)
    db.commit()
    return result


#the tutor confirms that the money has already been handed back
@router.post("/bookings/{booking_id}/refund", response_model=schemas.Receipt)
def refund(booking_id: schemas.RecordId, tutor: User = Depends(auth.require_tutor),
           db: Session = Depends(get_db)):
    record = find_record(db, booking_id, tutor)

    #a second request cannot confirm the same refund
    changed = db.query(BookingRecord).filter_by(
        booking_id=booking_id, tutor_id=tutor.id, method="cash", refunded_at=None
    ).filter(BookingRecord.cancelled_at.is_not(None)).update(
        {"refunded_at": int(time())}, synchronize_session=False
    )
    if changed != 1:
        raise HTTPException(409, "No cash refund is pending")
    db.refresh(record)
    result = make_receipt(record)
    db.commit()
    return result


@router.get("/bookings/{booking_id}/receipt", response_model=schemas.Receipt)
def receipt(booking_id: schemas.RecordId, user: User = Depends(auth.current_user),
            db: Session = Depends(get_db)):
    return make_receipt(find_record(db, booking_id, user))


@router.get("/bookings/{booking_id}/receipt.txt", response_class=PlainTextResponse)
def download_receipt(booking_id: schemas.RecordId, user: User = Depends(auth.current_user),
                     db: Session = Depends(get_db)):
    receipt = make_receipt(find_record(db, booking_id, user))
    method = "Online (simulated, no money transferred)" if receipt.simulated else "Cash"
    course = " ".join(receipt.course_name.split())
    lines = [
        "CourseReady payment receipt", receipt.reference, f"Course: {course}",
        f"Amount: EUR {receipt.amount:.2f}", f"Method: {method}",
        f"Paid: {datetime.fromtimestamp(receipt.paid_at, timezone.utc).isoformat()}",
        f"Status: {receipt.payment_status}",
    ]
    if receipt.refunded_at is not None:
        date = datetime.fromtimestamp(receipt.refunded_at, timezone.utc)
        lines.append(f"Refunded: {date.isoformat()}")

    return PlainTextResponse(
        "\n".join(lines) + "\n",
        headers={"Content-Disposition": f'attachment; filename="{receipt.reference}.txt"'},
    )
