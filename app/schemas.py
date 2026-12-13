#Pydantic schemas for request and response validation
#Reference: CAD_backend_app-with-rds
#CAD_backend_app-main/app/schemas.py

from pydantic import BaseModel, condecimal, conint, constr


#schema for creating and updating a course
class CourseCreate(BaseModel):
    name: constr(strip_whitespace=True, min_length=1, max_length=100)
    description: constr(max_length=255) | None = None
    price: condecimal(ge=0, max_digits=10, decimal_places=2)
    capacity: conint(strict=True, gt=0, le=2147483647)


#schema for reading and returning a course
class Course(CourseCreate):
    id: int

    model_config = {"from_attributes": True}