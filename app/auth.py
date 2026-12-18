#authentication for students and tutors
#sources for password hashing, bearer tokens and random values:
#https://fastapi.tiangolo.com/tutorial/security/oauth2-jwt/
#https://fastapi.tiangolo.com/reference/security/
#https://docs.python.org/3/library/secrets.html

#Week 8 AWS RDS adapted for creating this code

from hashlib import sha256
from os import environ
from secrets import token_urlsafe
from time import time

from fastapi import Depends, HTTPException
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from pwdlib import PasswordHash
from sqlalchemy.orm import Session

from . import models, schemas
from .database import get_db


#set session expiry to one hour
SESSION_SECONDS = 3600

#configure password hashing
#adapted from FastAPI: "OAuth2 with Password (and hashing), Bearer with JWT tokens"
#source: https://fastapi.tiangolo.com/tutorial/security/oauth2-jwt/
#original line: "password_hash = PasswordHash.recommended()"
passwords = PasswordHash.recommended()
dummy_hash = passwords.hash(token_urlsafe(32))

#retrieve bearer authentication tokens
#adapted from FastAPI "Security Tools" article
#source: https://fastapi.tiangolo.com/reference/security/
#original line: security = HTTPBearer()
bearer = HTTPBearer(auto_error=False)


#authenticate user login details
def login_user(data: schemas.Login, db: Session):
    email = data.email.lower()

    #adapted from Week 8 code
    #original lines: "item = db.query(models.Item).filter(models.Item.id == item_id).first()"
    user = db.query(models.User).filter_by(email=email).first()

    #check a password even when the email is unknown
    stored = user.password_hash if user else dummy_hash
    valid = passwords.verify(data.password.get_secret_value(), stored)

    if not user or not valid:
        raise HTTPException(401, "Incorrect email or password")

    #remove expired sessions from the database
    now = int(time())

    db.query(models.LoginSession).filter(
        models.LoginSession.expires_at <= now
    ).delete(synchronize_session=False)

    #only save a hash of the random token in the database
    #used Python "secrets — Generate secure random numbers for managing secrets" documentation for this
    #source: https://docs.python.org/3/library/secrets.html#module-secrets
    #original line: token_urlsafe(16)
    #using 32 instead of 16 because it generates a more secure random authentication token
    token = token_urlsafe(32)

    session = models.LoginSession(
        token_hash=sha256(token.encode()).hexdigest(),
        user_id=user.id,
        expires_at=now + SESSION_SECONDS,
    )

    #save the new login session
    #adapted from Week 8 code
    #original lines: "db.add(db_item)" and "db.commit()"
    db.add(session)
    db.commit()

    return schemas.Token(
        access_token=token,
        expires_in=SESSION_SECONDS
    )


#reject missing, expired or revoked sessions
def current_session(
    credentials: HTTPAuthorizationCredentials | None = Depends(bearer),
    db: Session = Depends(get_db),
):
    error = HTTPException(
        401,
        "Please log in",
        headers={"WWW-Authenticate": "Bearer"}
    )

    #check if authentication credentials were provided
    if credentials is None:
        raise error

    #hash the supplied authentication token
    digest = sha256(credentials.credentials.encode()).hexdigest()

    #retrieve the corresponding login session
    session = db.get(models.LoginSession, digest)

    #check if the session exists and has not expired
    if session is None or session.expires_at <= int(time()):
        raise error

    return session


#retrieve the currently authenticated user
def current_user(session: models.LoginSession = Depends(current_session)):
    return session.user


#restrict course management to tutors
def require_tutor(user: models.User = Depends(current_user)):
    if user.role != "tutor":
        raise HTTPException(403, "Tutor account required")

    return user


#use the same role check as require_tutor for student bookings
def require_student(user: models.User = Depends(current_user)):
    if user.role != "student":
        raise HTTPException(403, "Student account required")

    return user


#assign reporting access to one existing account through server settings
def require_admin(user: models.User = Depends(current_user)):
    account_id = environ.get("ADMIN_USER_ID", "").strip()
    email = environ.get("ADMIN_EMAIL", "").strip().lower()
    if not account_id or not email or str(user.id) != account_id or user.email != email:
        raise HTTPException(403, "Administrator access required")

    return user
