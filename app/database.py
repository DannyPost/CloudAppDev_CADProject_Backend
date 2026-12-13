#database connection and session management for Course Ready

# reference: CAD_backend_app-with-rds
# CAD_backend_app-main/app/database.py

from os import environ
from sqlalchemy import create_engine
from sqlalchemy.orm import declarative_base, sessionmaker


#database URL for local development and cloud deployment
database_url = environ.get("DATABASE_URL", "sqlite:///./courseready.db")

#created database engine for SQLite
if database_url.startswith("sqlite:"):
    engine = create_engine(
        database_url,
        connect_args={"check_same_thread": False}
    )

# created database engine for PostgreSQL
else:
    engine = create_engine(database_url)


#created a SessionLocal class for database sessions
SessionLocal = sessionmaker(autocommit=False, autoflush=False, bind=engine)

#created a Base class for database models
Base = declarative_base()