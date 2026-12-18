#database models for courses, bookings, users and login sessions
#Reference: CAD_backend_app-with-rds
#CAD_backend_app-main models.py

from sqlalchemy import BigInteger, CheckConstraint, Column, ForeignKey
from sqlalchemy import Integer, Numeric, String, UniqueConstraint
from sqlalchemy.orm import relationship

from .database import Base


#database model for students and tutors
class User(Base):
    __tablename__ = "users"
    __table_args__ = (CheckConstraint("role IN ('student', 'tutor')"),)

    id = Column(Integer, primary_key=True)
    name = Column(String(100), nullable=False)
    email = Column(String(254), unique=True, nullable=False)
    password_hash = Column(String(255), nullable=False)
    role = Column(String(10), nullable=False)


#store a hash of the session token
class LoginSession(Base):
    __tablename__ = "login_sessions"

    token_hash = Column(String(64), primary_key=True)
    user_id = Column(Integer, ForeignKey("users.id"), nullable=False)
    expires_at = Column(BigInteger, nullable=False, index=True)
    user = relationship("User")


#database model for courses
class Course(Base):
    __tablename__ = "courses"

    id = Column(Integer, primary_key=True)
    name = Column(String(100), index=True, nullable=False)
    description = Column(String(255))
    price = Column(Numeric(10, 2), nullable=False)
    capacity = Column(Integer, nullable=False)
    payment_mode = Column(String(6), nullable=False, default="both")

    #older courses have no recorded owner
    tutor_id = Column(Integer, ForeignKey("users.id"), nullable=True)


#one active booking per student and course
#adapted from Week 9 Validations, slides 5 to 7 and the Week 8 Item model
class Booking(Base):
    __tablename__ = "bookings"
    __table_args__ = (
        UniqueConstraint("course_id", "student_id"),
        CheckConstraint("status IN ('confirmed', 'waitlisted')"),
        CheckConstraint("price_at_booking >= 0"),
        #do not reuse a cancelled booking id on SQLite
        {"sqlite_autoincrement": True},
    )

    id = Column(Integer, primary_key=True)
    course_id = Column(Integer, ForeignKey("courses.id"), nullable=False)
    student_id = Column(Integer, ForeignKey("users.id"), nullable=False,
                        index=True)
    status = Column(String(12), nullable=False)
    price_at_booking = Column(Numeric(10, 2), nullable=False)


#keep the agreed details after the active place or course is removed
#Week 8 models.py and Week 9 validation examples, see docs/backend-sources.md
class BookingRecord(Base):
    __tablename__ = "booking_records"
    __table_args__ = (
        CheckConstraint("price_at_booking >= 0"),
        CheckConstraint("payment_mode IN ('cash', 'online', 'both')"),
        CheckConstraint("method IN ('cash', 'online')"),
        CheckConstraint("(paid_at IS NULL) = (method IS NULL)"),
        CheckConstraint("refunded_at IS NULL OR (paid_at IS NOT NULL AND cancelled_at IS NOT NULL)"),
        CheckConstraint("cancelled_from IN ('confirmed', 'waitlisted')"),
    )

    #these two ids are historical references and survive cancellation and course deletion
    booking_id = Column(Integer, primary_key=True, autoincrement=False)
    course_id = Column(Integer, nullable=False)
    course_name = Column(String(100), nullable=False)
    student_id = Column(Integer, ForeignKey("users.id"), nullable=False, index=True)
    tutor_id = Column(Integer, ForeignKey("users.id"), index=True)
    price_at_booking = Column(Numeric(10, 2), nullable=False)
    payment_mode = Column(String(6), nullable=False)
    method = Column(String(6))
    created_at = Column(BigInteger)
    paid_at = Column(BigInteger)
    cancelled_at = Column(BigInteger)
    cancelled_from = Column(String(12))
    refunded_at = Column(BigInteger)

    @property
    def payment_status(self):
        if self.price_at_booking == 0:
            return "free"
        if self.refunded_at is not None:
            return "refunded"
        if self.cancelled_at is not None:
            return "refund_pending" if self.paid_at is not None else "void"
        return "paid" if self.paid_at is not None else "unpaid"


#interest does not reserve a place or join the waiting list
class Interest(Base):
    __tablename__ = "interests"

    course_id = Column(Integer, ForeignKey("courses.id", ondelete="CASCADE"), primary_key=True)
    student_id = Column(Integer, ForeignKey("users.id"), primary_key=True, index=True)
    created_at = Column(BigInteger, nullable=False)
