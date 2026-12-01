from pathlib import Path
import json
from typing import Annotated
from uuid import uuid4

from fastapi import APIRouter, Depends, HTTPException, Query, Request, Response
from sqlalchemy import select
from sqlalchemy.exc import IntegrityError

from .auth import DUMMY_HASH, current_user, digest, lock_user, open_login, passwords, throttle, verify
from .config import COOKIE_NAME, DEMO_ENABLED
from .db import get_db
from .models import Item, Login, Review, State, User
from .policy import DAY, MODEL_VERSIONS, TARGET, predict
from .schemas import SUBJECTS, Attempt, Credentials, Diagnostic, Register, Settings, Start
from .service import active_item, active_subject, agenda, analytics, catalog, finish, hint, now, owned_session, start_session, subject_item_ids, submit

router = APIRouter()
DB = Annotated[object, Depends(get_db)]
Learner = Annotated[User, Depends(current_user)]
RESULTS = Path(__file__).resolve().parents[2] / "research" / "results"


def profile(user):
    return {"id": user.id, "name": user.name, "email": user.email,
            "settings": Settings(**user.settings), "synthetic": user.synthetic}


@router.get("/health")
def health(db: DB):
    from sqlalchemy import text
    db.execute(text("SELECT 1"))
    return {"status": "ok"}


@router.post("/auth/register", status_code=201)
def register(payload: Register, request: Request, response: Response, db: DB):
    throttle(request, db, "register", 15, 900)
    user = User(id=str(uuid4()), email=payload.email, name=payload.name,
                password=passwords.hash(payload.password), settings=Settings(onboarded=False).model_dump())
    db.add(user)
    try:
        db.flush()
        open_login(db, user, response)
        db.commit()
    except IntegrityError as error:
        db.rollback()
        raise HTTPException(409, "This email is already registered.") from error
    return profile(user)


@router.post("/auth/login")
def login(payload: Credentials, request: Request, response: Response, db: DB):
    throttle(request, db, "login", 30, 900)
    user = db.scalar(select(User).where(User.email == payload.email))
    if not verify(user.password if user else DUMMY_HASH, payload.password) or not user or user.synthetic and not DEMO_ENABLED:
        raise HTTPException(401, "The email or password is incorrect.")
    open_login(db, user, response)
    db.commit()
    return profile(user)


@router.post("/auth/logout", status_code=204)
def logout(request: Request, response: Response, db: DB):
    token = request.cookies.get(COOKIE_NAME)
    if token and (record := db.get(Login, digest(token))):
        db.delete(record)
        db.commit()
    response.delete_cookie(COOKIE_NAME)


@router.get("/me")
def me(user: Learner):
    return profile(user)


@router.patch("/me")
def settings(payload: Settings, db: DB, user: Learner):
    user = lock_user(db, user)
    user.settings = payload.model_dump()
    db.commit()
    return profile(user)


@router.delete("/me", status_code=204)
def delete_account(response: Response, db: DB, user: Learner):
    db.delete(lock_user(db, user))
    db.commit()
    response.delete_cookie(COOKIE_NAME)


@router.get("/subjects")
def subjects(user: Learner):
    return [{"id": key, "name": name} for key, name in SUBJECTS.items()]


@router.get("/topics")
def topics(db: DB, user: Learner):
    return [{"id": t.id, "name": t.name, "summary": t.summary, "prerequisites": t.prerequisites}
            for t in catalog(db, user)[1].values()]


@router.get("/items")
def items(db: DB, user: Learner, topic_id: str | None = None):
    statement = select(Item).where(Item.id.in_(subject_item_ids(active_subject(user)))).order_by(Item.id)
    if topic_id:
        statement = statement.where(Item.topic_id == topic_id)
    return [{"id": i.id, "topic_id": i.topic_id, "concept": i.concept, "version": i.version}
            for i in db.scalars(statement)]


@router.get("/quests/today")
def quests(db: DB, user: Learner, budget: Annotated[int | None, Query(ge=2, le=60)] = None):
    return agenda(db, user, budget if budget is not None else user.settings["budget"], now())


@router.post("/sessions", status_code=201)
def sessions(payload: Start, db: DB, user: Learner):
    user = lock_user(db, user)
    return start_session(db, user, payload.item_id, payload.budget or user.settings["budget"],
                         selected_game=payload.game)


@router.post("/diagnostics", status_code=201)
def diagnostics(payload: Diagnostic, db: DB, user: Learner):
    user = lock_user(db, user)
    return start_session(db, user, payload.item_id, payload.budget or user.settings["budget"], diagnostic=payload.mode)


@router.get("/sessions/{session_id}")
def resume(session_id: str, db: DB, user: Learner):
    from .service import session_view
    return session_view(owned_session(db, user, session_id))


@router.post("/sessions/{session_id}/attempts")
def attempt(session_id: str, payload: Attempt, db: DB, user: Learner):
    user = lock_user(db, user)
    try:
        return submit(db, user, session_id, payload)
    except IntegrityError as error:
        db.rollback()
        raise HTTPException(409, "This submission key has already been used.") from error


@router.post("/sessions/{session_id}/hint")
def session_hint(session_id: str, db: DB, user: Learner):
    return hint(db, lock_user(db, user), session_id)


@router.post("/sessions/{session_id}/finish")
def session_finish(session_id: str, db: DB, user: Learner):
    return finish(db, lock_user(db, user), session_id)


@router.get("/analytics")
def progress(db: DB, user: Learner):
    return analytics(db, user)


@router.get("/items/{item_id}/curve")
def memory_curve(item_id: str, db: DB, user: Learner):
    item = active_item(db, user, item_id)
    state = db.get(State, (user.id, item_id))
    at = now()
    current = predict(state, at, MODEL_VERSIONS[active_subject(user)])
    horizon = max(7, min(180, round(current.half_life * 2)))
    points = []
    if state:
        for index in range(25):
            day = horizon * index / 24
            result = predict(state, int(at + day * DAY))
            points.append({"day": round(day, 2), "recall": result.p_recall,
                           "band": [max(0, result.p_recall - result.uncertainty),
                                    min(1, result.p_recall + result.uncertainty)], "target": TARGET})
    events = db.scalars(select(Review).where(
        Review.user_id == user.id, Review.item_id == item_id, Review.stage == "first"
    ).order_by(Review.at.desc()).limit(12))
    plan = agenda(db, user, user.settings["budget"], at)
    quest = next((q for q in plan["quests"] if q["item_id"] == item_id), None)
    return {
        "name": item.concept, "points": points, "model_version": current.model_version,
        "p_recall": current.p_recall if state else None, "half_life": current.half_life if state else None,
        "uncertainty": current.uncertainty if state else None, "due": state.due if state else None,
        "mastery": state.mastery if state else 0, "reason": quest["reason"] if quest else None,
        "reviews": [{"at": e.at, "correct": e.correct, "independent": e.independent, "game": e.game} for e in events],
    }


@router.get("/research")
def research(user: Learner):
    return {key: json.loads(path.read_text(encoding="utf-8")) if path.is_file() else None
            for key in ("benchmark", "simulation") if (path := RESULTS / f"{key}.json")}
