#Course Ready Backend
#Reference: CAD_backend_app-with-rds
#CAD_backend_app-main main.py

import logging
from os import environ
from fastapi import Depends, FastAPI, HTTPException, Query, Request, Response
from fastapi.exceptions import RequestValidationError
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session
from . import auth, bookings, management, models, payments, schemas
from .database import get_db, lifespan


#create FastAPI application
app = FastAPI(title="CourseReady API", lifespan=lifespan)
app.include_router(payments.router)
app.include_router(management.router)


#Week 8 main.py lines 22-29, allow only the configured frontend origins
local_origins = ("http://localhost:5173,http://127.0.0.1:5173,"
                 "http://localhost:3000,http://127.0.0.1:3000")
origins = environ.get("FRONTEND_ORIGINS", local_origins).split(",")
app.add_middleware(
    CORSMiddleware,
    allow_origins=[origin.strip().rstrip("/") for origin in origins if origin.strip() not in ("", "*")],
    allow_methods=["GET", "POST", "PUT", "DELETE"],
    allow_headers=["Authorization", "Content-Type"],
    expose_headers=["Content-Disposition"],
)


#Week 9 logging, use the route template so search terms and submitted values stay private
logging.basicConfig(level=logging.INFO)
logger = logging.getLogger("courseready")


@app.middleware("http")
async def log_request(request: Request, call_next):
    response = await call_next(request)
    route = request.scope.get("route")
    logger.info("%s %s %s", request.method, getattr(route, "path", "unmatched"), response.status_code)
    if "authorization" in request.headers or request.url.path in ("/login", "/register"):
        response.headers["Cache-Control"] = "no-store"
    return response


#handle validation errors
@app.exception_handler(RequestValidationError)
async def validation_error(request: Request, exc: RequestValidationError):

    #leave passwords and other submitted values out of validation errors
    details = [{"loc": e["loc"], "msg": e["msg"], "type": e["type"]}
               for e in exc.errors()]

    return JSONResponse(status_code=422, content={"detail": details})


#root endpoint
@app.get("/")
def read_root():
    return {"message": "API is running"}


#register a student or tutor
@app.post("/register", response_model=schemas.User, status_code=201)
def register(data: schemas.Registration, db: Session = Depends(get_db)):

    #create a new user and hash their password
    user = models.User(
        name=data.name,
        email=data.email.lower(),
        role=data.role,
        password_hash=auth.passwords.hash(data.password.get_secret_value()),
    )

    db.add(user)

    try:
        db.commit()

    except IntegrityError:
        db.rollback()

        #check whether the email is already registered
        existing = db.query(models.User).filter_by(email=data.email.lower())

        if existing.first() is not None:
            raise HTTPException(409, "Email already registered")

        raise

    db.refresh(user)
    return user


#check the credentials and start a login session
@app.post("/login", response_model=schemas.Token)
def login(data: schemas.Login, response: Response,
          db: Session = Depends(get_db)):

    response.headers["Cache-Control"] = "no-store"

    return auth.login_user(data, db)


#end the current session
@app.post("/logout")
def logout(session: models.LoginSession = Depends(auth.current_session),
           db: Session = Depends(get_db)):

    db.delete(session)
    db.commit()

    return {"message": "Logged out"}


#return the signed-in user's profile
@app.get("/users/me", response_model=schemas.User)
def profile(user: models.User = Depends(auth.current_user)):
    return user


#CREATE - Add a new course
@app.post("/courses/", response_model=schemas.Course, status_code=201)
def create_course(course: schemas.CourseCreate,
                  tutor: models.User = Depends(auth.require_tutor),
                  db: Session = Depends(get_db)):

    #use the signed-in tutor as the owner
    record = models.Course(**course.model_dump(), tutor_id=tutor.id)

    db.add(record)
    db.commit()
    db.refresh(record)

    return record


#READ - Get all courses
@app.get("/courses/", response_model=list[schemas.Course])
def read_courses(skip: int = Query(0, ge=0),
                 limit: int = Query(100, ge=1, le=100),
                 db: Session = Depends(get_db)):

    courses = db.query(models.Course).order_by(models.Course.id)

    return courses.offset(skip).limit(limit).all()


#SEARCH - Search courses by name
@app.get("/search/{keyword}", response_model=list[schemas.Course])
def search_courses(keyword: str, db: Session = Depends(get_db)):

    courses = db.query(models.Course).filter(
        models.Course.name.icontains(keyword, autoescape=True)
    )

    return courses.order_by(models.Course.id).limit(100).all()


#retrieve courses belonging to the authenticated tutor
@app.get("/courses/mine", response_model=list[schemas.Course])
def my_courses(tutor: models.User = Depends(auth.require_tutor),
               db: Session = Depends(get_db)):

    courses = db.query(models.Course).filter_by(tutor_id=tutor.id)

    return courses.order_by(models.Course.id).all()


#find a course by its ID
def find_course(course_id: schemas.RecordId, db: Session = Depends(get_db)):

    course = db.get(models.Course, course_id)

    if course is None:
        raise HTTPException(404, "Course not found")

    return course


#only the tutor who created a course can change or delete it
def check_owner(tutor: models.User, course: models.Course):

    if course.tutor_id != tutor.id:
        raise HTTPException(403, "Only the owner can manage this course")

    return course


#lock the course before checking its bookings for an edit or deletion
def owned_course(course_id: schemas.RecordId,
                 tutor: models.User = Depends(auth.require_tutor),
                 db: Session = Depends(get_db)):
    course = bookings.lock_course(db, course_id)
    return check_owner(tutor, course)


#READ - Get a single course by ID
@app.get("/courses/{course_id}", response_model=schemas.Course)
def read_course(course: models.Course = Depends(find_course)):
    return course


#UPDATE - Update an existing course
@app.put("/courses/{course_id}", response_model=schemas.Course)
def update_course(course: schemas.CourseCreate,
                  record: models.Course = Depends(owned_course),
                  db: Session = Depends(get_db)):

    if course.capacity != record.capacity:
        confirmed = bookings.confirmed_count(db, record.id)
        if course.capacity < confirmed:
            raise HTTPException(409, "Capacity below confirmed bookings")

        if course.capacity > record.capacity:
            places = course.capacity - confirmed
            bookings.promote_waitlist(db, record.id, places)

    values = course.model_dump()
    #older clients may edit a course without sending its payment mode
    if "payment_mode" not in course.model_fields_set:
        values.pop("payment_mode")

    for field, value in values.items():
        setattr(record, field, value)

    db.commit()
    db.refresh(record)

    return record


#DELETE - Delete an existing course
@app.delete("/courses/{course_id}")
def delete_course(record: models.Course = Depends(owned_course),
                  db: Session = Depends(get_db)):

    if db.query(models.Booking).filter_by(course_id=record.id).first():
        raise HTTPException(409, "Cannot delete a course with bookings")

    db.delete(record)
    db.commit()

    return {"message": "Course deleted successfully"}


#public availability for the course details page
@app.get("/courses/{course_id}/availability",
         response_model=schemas.Availability)
def course_availability(course_id: schemas.RecordId,
                        db: Session = Depends(get_db)):
    return bookings.availability(db, course_id)


#only the course owner can view the class list
@app.get("/courses/{course_id}/bookings",
         response_model=list[schemas.RosterEntry])
def course_bookings(tutor: models.User = Depends(auth.require_tutor),
                    course: models.Course = Depends(find_course),
                    db: Session = Depends(get_db)):
    check_owner(tutor, course)
    return bookings.roster(db, course.id)


#book a place or join the waiting list if requested
@app.post("/bookings/", response_model=schemas.Booking, status_code=201)
def create_booking(data: schemas.BookingCreate,
                   student: models.User = Depends(auth.require_student),
                   db: Session = Depends(get_db)):
    return bookings.create_booking(db, student.id, data)


#list the signed-in student's bookings
@app.get("/bookings/mine", response_model=list[schemas.Booking])
def my_bookings(student: models.User = Depends(auth.require_student),
                db: Session = Depends(get_db)):
    return bookings.student_bookings(db, student.id)


#cancel a confirmed booking or leave a waiting list
@app.delete("/bookings/{booking_id}")
def cancel_booking(booking_id: schemas.RecordId,
                   student: models.User = Depends(auth.require_student),
                   db: Session = Depends(get_db)):
    bookings.cancel_booking(db, student.id, booking_id)
    return {"message": "Booking cancelled"}
