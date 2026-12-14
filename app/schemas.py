#Pydantic schemas for request and response validation
#Reference: CAD_backend_app-with-rds
#CAD_backend_app-main/app/schemas.py

from decimal import Decimal
from typing import Annotated, Literal

from pydantic import BaseModel, ConfigDict, EmailStr, Field, SecretStr
from pydantic import StringConstraints


#validation constraints for names and user roles
Name = Annotated[str, StringConstraints(
    strip_whitespace=True, min_length=1, max_length=100
)]

Role = Literal["student", "tutor"]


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


#schema for reading and returning a course
class Course(CourseCreate):
    model_config = ConfigDict(from_attributes=True)

    id: int
    tutor_id: int | None