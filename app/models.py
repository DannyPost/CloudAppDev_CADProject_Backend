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