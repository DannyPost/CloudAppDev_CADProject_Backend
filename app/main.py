#Course Ready Backend
#Reference: CAD_backend_app-with-rds
#CAD_backend_app-main/app/main.py

from fastapi import FastAPI, Depends, HTTPException, Query
from sqlalchemy.orm import Session
from .database import SessionLocal, engine
from . import models
from . import schemas


#create all tables in the database
models.Base.metadata.create_all(bind=engine)


#create FastAPI application
app = FastAPI(title="CourseReady API")


#dependency to get database session
def get_db():
    db = SessionLocal()
    try:
        yield db
    finally:
        db.close()


#root endpoint
@app.get("/")
def read_root():
    return {"message": "API is running"}


#CREATE - Add a new course
@app.post("/courses/", response_model=schemas.Course, status_code=201)
def create_course(course: schemas.CourseCreate, db: Session = Depends(get_db)):
    db_course = models.Course(**course.model_dump())
    db.add(db_course)
    db.commit()
    db.refresh(db_course)
    return db_course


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


#find a course by its ID
def find_course(course_id: int, db: Session):
    course = db.query(models.Course).filter(
        models.Course.id == course_id
    ).first()

    if course is None:
        raise HTTPException(status_code=404, detail="Course not found")

    return course


#READ - Get a single course by ID
@app.get("/courses/{course_id}", response_model=schemas.Course)
def read_course(course_id: int, db: Session = Depends(get_db)):
    return find_course(course_id, db)


#UPDATE - Update an existing course
@app.put("/courses/{course_id}", response_model=schemas.Course)
def update_course(course_id: int, course: schemas.CourseCreate,
                  db: Session = Depends(get_db)):
    db_course = find_course(course_id, db)

    for field, value in course.model_dump().items():
        setattr(db_course, field, value)

    db.commit()
    db.refresh(db_course)
    return db_course


#DELETE - Delete an existing course
@app.delete("/courses/{course_id}")
def delete_course(course_id: int, db: Session = Depends(get_db)):
    db_course = find_course(course_id, db)

    db.delete(db_course)
    db.commit()
    return {"message": "Course deleted successfully"}