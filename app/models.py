#SQLAlchemy database models for courses, users and bookings
# Reference: CAD_backend_app-with-rds
# CAD_backend_app-main/app/models.py

from sqlalchemy import Column, Integer, String, Numeric
from .database import Base


#database model for courses
class Course(Base):
    __tablename__ = "courses"

    id = Column(Integer, primary_key=True)
    name = Column(String(100), index=True, nullable=False)
    description = Column(String(255))
    price = Column(Numeric(10, 2), nullable=False)
    capacity = Column(Integer, nullable=False)