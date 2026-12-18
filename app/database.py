#database connection and session management for Course Ready

#reference: CAD_backend_app-with-rds
#CAD_backend_app-main database.py

from contextlib import asynccontextmanager
from os import environ

from fastapi import FastAPI, Request
from sqlalchemy import create_engine, event, inspect
from sqlalchemy.orm import declarative_base, sessionmaker


#created a Base class for database models
Base = declarative_base()


#enforce foreign keys on each SQLite connection
def enable_foreign_keys(connection, _):
    connection.execute("PRAGMA foreign_keys=ON")


#initialise database tables
def initialise_tables(engine):
    with engine.begin() as connection:

        #create all tables in the database
        Base.metadata.create_all(bind=connection)

        #retrieve existing columns from the courses table
        columns = inspect(connection).get_columns("courses")

        names = {column["name"] for column in columns}
        if "tutor_id" not in names:

            #keep older courses without assigning them to a tutor
            connection.exec_driver_sql(
                "ALTER TABLE courses ADD COLUMN tutor_id INTEGER "
                "REFERENCES users(id)"
            )

        if "payment_mode" not in names:
            connection.exec_driver_sql(
                "ALTER TABLE courses ADD COLUMN payment_mode VARCHAR(6) "
                "NOT NULL DEFAULT 'both'"
            )

        #copy active bookings from the previous release once, preserving the original price
        #the original table did not have a creation date
        connection.exec_driver_sql(
            "INSERT INTO booking_records (booking_id, course_id, course_name, student_id, "
            "tutor_id, price_at_booking, payment_mode) "
            "SELECT b.id, c.id, c.name, b.student_id, c.tutor_id, b.price_at_booking, c.payment_mode "
            "FROM bookings b JOIN courses c ON c.id = b.course_id "
            "WHERE NOT EXISTS (SELECT 1 FROM booking_records r WHERE r.booking_id = b.id) "
            "ON CONFLICT (booking_id) DO NOTHING"
        )


#manage database startup and shutdown
@asynccontextmanager
async def lifespan(app: FastAPI):

    #database URL for local development and cloud deployment
    url = environ.get("DATABASE_URL", "sqlite:///./courseready.db")

    #created database engine for SQLite
    if url.startswith("sqlite"):
        engine = create_engine(
            url,
            connect_args={"check_same_thread": False}
        )

        event.listen(engine, "connect", enable_foreign_keys)

    #created database engine for PostgreSQL
    else:
        #use the PostgreSQL driver from requirements.txt
        if url.startswith("postgresql://"):
            url = url.replace("postgresql://", "postgresql+psycopg2://", 1)

        engine = create_engine(url)

    try:
        initialise_tables(engine)

        #created a SessionLocal class for database sessions
        app.state.SessionLocal = sessionmaker(
            autoflush=False,
            bind=engine
        )

        yield

    finally:
        engine.dispose()


#dependency to get database session
def get_db(request: Request):
    with request.app.state.SessionLocal() as db:
        yield db
