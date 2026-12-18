#Pydantic schemas for request and response validation
#Reference: CAD_backend_app-with-rds
#CAD_backend_app-main schemas.py

from decimal import Decimal
from typing import Annotated, Literal

from pydantic import BaseModel, ConfigDict, EmailStr, Field, SecretStr
from pydantic import StringConstraints


#validation constraints for names and user roles
Name = Annotated[str, StringConstraints(
    strip_whitespace=True, min_length=1, max_length=100
)]

Role = Literal["student", "tutor"]
PaymentMode = Literal["online", "cash", "both"]


#schema for registering a student or tutor
class Registration(BaseModel):
    model_config = ConfigDict(extra="forbid")

    name: Name
    email: EmailStr
    password: SecretStr = Field(min_length=12, max_length=128)
    role: Role


#schema for login details
class Login(BaseModel):
    model_config = ConfigDict(extra="forbid")

    email: EmailStr
    password: SecretStr = Field(min_length=1, max_length=128)


#return public user details without the password hash
class User(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    name: str
    email: str
    role: Role


#return the session token and its lifetime in seconds
class Token(BaseModel):
    access_token: str
    token_type: Literal["bearer"] = "bearer"
    expires_in: int


#schema for creating and updating a course
class CourseCreate(BaseModel):
    model_config = ConfigDict(extra="forbid")

    name: Name
    description: str | None = Field(default=None, max_length=255)
    price: Decimal = Field(ge=0, max_digits=10, decimal_places=2)
    capacity: int = Field(strict=True, gt=0, le=2147483647)
    payment_mode: PaymentMode = "both"


#schema for reading and returning a course
class Course(CourseCreate):
    model_config = ConfigDict(from_attributes=True)

    id: int
    tutor_id: int | None


#booking fields follow Week 9 Validations, Part II, slides 3-8
BookingStatus = Literal["confirmed", "waitlisted"]
RecordId = Annotated[int, Field(gt=0, le=2147483647)]


#only the course and waiting list choice come from the student
class BookingCreate(BaseModel):
    model_config = ConfigDict(extra="forbid")

    course_id: int = Field(strict=True, gt=0, le=2147483647)
    join_waitlist: bool = Field(default=False, strict=True)


#details for the student who made the booking
class Booking(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    course_id: int
    course_name: str
    status: BookingStatus
    price_at_booking: Decimal


#only the course owner can see this list
class RosterEntry(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    student_id: int
    student_name: str
    status: BookingStatus


#public place counts do not identify students
class Availability(BaseModel):
    capacity: int
    confirmed: int
    available: int
    waitlisted: int


#payment details come from the stored booking, never from a submitted amount
class PaymentRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    method: Literal["cash", "online"]


class Receipt(BaseModel):
    reference: str
    booking_id: int
    course_name: str
    amount: Decimal
    currency: Literal["EUR"] = "EUR"
    method: Literal["cash", "online"]
    simulated: bool
    payment_status: Literal["paid", "refunded", "refund_pending"]
    paid_at: int
    refunded_at: int | None


class HistoryItem(BaseModel):
    booking_id: int
    course_id: int
    course_name: str
    price_at_booking: Decimal
    status: Literal["confirmed", "waitlisted", "cancelled"]
    payment_mode: PaymentMode
    payment_status: Literal["unpaid", "paid", "free", "void", "refund_pending", "refunded"]
    method: Literal["cash", "online"] | None
    created_at: int | None
    paid_at: int | None
    cancelled_at: int | None
    cancelled_from: BookingStatus | None
    refunded_at: int | None


class TutorHistoryItem(HistoryItem):
    student_id: int
    student_name: str


class InterestItem(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    course_id: int
    course_name: str
    created_at: int


class AdminSummary(BaseModel):
    students: int
    tutors: int
    courses: int
    confirmed: int
    waitlisted: int
    cancelled: int
    interests: int
    pending_cash_refunds: int


class PendingRefund(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    booking_id: int
    tutor_id: int | None
    course_name: str
    price_at_booking: Decimal
    cancelled_at: int
