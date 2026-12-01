from uuid import uuid4

from sqlalchemy import select

from .auth import passwords
from .config import DEMO_ENABLED
from .content import seed_catalog
from .db import SessionLocal
from .models import State, User
from .policy import DAY, MODEL_VERSION, interval
from .schemas import Settings
from .service import now


def seed_demos(db):
    for name, memory, days in [("Maya", 3, 2.4), ("Dev", 12, 2.4)]:
        email = f"{name.lower()}@recallquest.test"
        if db.scalar(select(User).where(User.email == email)):
            continue
        user = User(id=str(uuid4()), email=email, name=name,
                    password=passwords.hash("recallquest-demo"), settings=Settings().model_dump(), synthetic=True)
        db.add(user)
        db.flush()
        for index, item in enumerate(["values-1", "values-2", "values-3", "conditions-1",
                                      "functions-4", "recursion-1", "lists-5", "stacks-1"]):
            half_life = memory + index / 4
            last = now() - int(DAY * days)
            if name == "Dev" and item == "functions-4":
                half_life, last = 5.0, now() - int(DAY * .6)
            due = last + interval(half_life)
            if name == "Dev" and item == "functions-4":
                due = now()
            db.add(State(user_id=user.id, item_id=item, last=last, due=due, half_life=half_life,
                         uncertainty=.12, mastery=2 if name == "Maya" else 4,
                         seen=4 if name == "Maya" else 16, successes=3 if name == "Maya" else 15,
                         game="rush", model_version=MODEL_VERSION))
        # Concepts that have a Fix the Machine game, due now so the game appears in today's plan.
        for item in ["values-6", "loops-7", "loops-8", "stacks-4", "stacks-7"]:
            last = now() - int(DAY * 2.4)
            db.add(State(user_id=user.id, item_id=item, last=last, due=last + interval(5.0), half_life=5.0,
                         uncertainty=.12, mastery=2 if name == "Maya" else 4,
                         seen=4 if name == "Maya" else 16, successes=3 if name == "Maya" else 15,
                         game="rush", model_version=MODEL_VERSION))
        db.commit()


def main():
    with SessionLocal() as db:
        seed_catalog(db)
        if DEMO_ENABLED:
            seed_demos(db)


if __name__ == "__main__":
    main()
