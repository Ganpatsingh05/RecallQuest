from hashlib import sha256
from secrets import token_urlsafe
from time import time

from argon2 import PasswordHasher
from argon2.exceptions import VerificationError
from fastapi import Depends, HTTPException, Request, Response
from sqlalchemy import delete, select
from sqlalchemy.dialects.postgresql import insert as pg_insert
from sqlalchemy.dialects.sqlite import insert as sqlite_insert

from .config import COOKIE_NAME, SESSION_SECURE
from .db import get_db
from .models import Login, RateBucket, User

passwords = PasswordHasher(time_cost=2, memory_cost=19456, parallelism=1)
DUMMY_HASH = passwords.hash(token_urlsafe())
TTL = 7 * 86400


def digest(token):
    return sha256(token.encode()).hexdigest()


def verify(stored, supplied):
    try:
        return passwords.verify(stored, supplied)
    except VerificationError:
        return False


def open_login(db, user, response):
    token = token_urlsafe(32)
    db.add(Login(digest=digest(token), user_id=user.id, expires=int(time()) + TTL))
    response.set_cookie(COOKIE_NAME, token, max_age=TTL, httponly=True, secure=SESSION_SECURE, samesite="strict")


def current_user(request: Request, db=Depends(get_db)):
    token = request.cookies.get(COOKIE_NAME)
    user = None
    if token:
        user = db.scalar(
            select(User).join(Login).where(Login.digest == digest(token), Login.expires > int(time()))
        )
    if user is None:
        raise HTTPException(401, "Sign in to continue.")
    return user


def lock_user(db, user):
    locked = db.scalar(select(User).where(User.id == user.id).with_for_update().execution_options(populate_existing=True))
    if locked is None:
        raise HTTPException(401, "Sign in to continue.")
    return locked


def throttle(request, db, scope, limit, seconds=60):
    timestamp = int(time())
    window = timestamp // seconds
    host = request.client.host if request.client else "local"
    key = digest(f"{scope}:{host}:{window}")
    insert = pg_insert if db.bind.dialect.name == "postgresql" else sqlite_insert
    statement = insert(RateBucket).values(key=key, expires=(window + 1) * seconds, count=1)
    count = db.scalar(statement.on_conflict_do_update(
        index_elements=[RateBucket.key], set_={"count": RateBucket.count + 1}
    ).returning(RateBucket.count))
    if count == 1:
        db.execute(delete(RateBucket).where(RateBucket.expires <= timestamp))
        db.execute(delete(Login).where(Login.expires <= timestamp))
    db.commit()
    if count > limit:
        raise HTTPException(429, "Too many requests. Try again shortly.")
