import json
import random

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import select

from recallquest.db import SessionLocal
from recallquest.games import generator, library, machine
from recallquest.main import app
from recallquest.models import Review, Session, State
from recallquest.policy import DAY
from recallquest.service import now

from test_api import account, send


def base():
    return library.get("loops-8", rng=random.Random(1))


def spec(**changes):
    return machine.MachineSpec(**{**base().model_dump(), **changes})


def test_every_theme_and_seed_yields_a_valid_solvable_machine():
    for item_id, build in library.BUILDERS.items():
        for theme, info in library.THEMES.items():
            for seed in range(60):
                built = machine.check(machine.MachineSpec(theme="x", **build(random.Random(seed), info)))
                assert machine.grade(built, built.bug_index, machine.correct_option(built))["correct"]
    assert library.get("values-1") is None


def test_machines_vary_between_sessions_and_follow_the_theme():
    stories = {library.get("loops-8", "cricket").story for _ in range(12)}
    assert len(stories) > 1 and all("scorer" in story for story in stories)
    assert library.get("loops-8", "cricket").theme == "cricket" and library.get("loops-8").theme == "general"


def test_interpreter_errors_are_contained():
    steps = [machine.Step(op="popfront", target="x", arg="q")]
    trace, error = machine.run({"x": 0, "q": []}, steps)
    assert error and len(trace) == 1
    _, error = machine.run({"x": 0}, [machine.Step(op="add", target="nope", arg=1)])
    assert "no register" in error
    _, error = machine.run({"x": 10 ** 6}, [machine.Step(op="mul", target="x", arg=10)])
    assert "overflowed" in error


def test_validator_rejects_ambiguous_leaky_and_trivial_specs():
    good = base().model_dump()
    fixes = good["fixes"]
    line = machine.render(base().fixes[0].step)
    with pytest.raises(ValueError):  # two parts both repair the machine
        machine.check(spec(fixes=[fixes[0], {**fixes[0], "tag": "x", "why": "y"}, fixes[1]]))
    with pytest.raises(ValueError):  # the story reveals the repaired line
        machine.check(spec(story=f"Just write {line} and you are done."))
    steps = [*good["steps"]]
    steps[good["bug_index"]] = fixes[0]["step"]
    with pytest.raises(ValueError):  # the original machine is already right
        machine.check(spec(steps=steps))
    with pytest.raises(ValueError):  # wrong parts need a misconception tag
        machine.check(spec(fixes=[fixes[0], {**fixes[1], "tag": ""}, fixes[2]]))


def test_referee_accepts_any_repair_and_tags_misconceptions():
    built = library.get("values-6")
    right = machine.correct_option(built)
    wrong = next(i for i in range(len(built.fixes)) if i != right)
    assert machine.grade(built, built.bug_index, right)["correct"]
    missed = machine.grade(built, built.bug_index, wrong)
    assert not missed["correct"] and missed["tags"] == [built.fixes[wrong].tag]
    assert "mislocated" in machine.grade(built, 0, wrong)["tags"]


def test_generator_needs_no_network_or_key():
    item = type("Item", (), {"id": "stacks-4"})
    assert generator.pick(item, "gaming").theme == "gaming"
    assert generator.pick(type("Item", (), {"id": "values-1"}), "gaming") is None


@pytest.fixture
def learner():
    with TestClient(app) as client:
        user = account(client)
        yield client, user
        client.delete("/api/me")


def prime(user, item_id="loops-8"):
    with SessionLocal() as db:
        db.add(State(user_id=user["id"], item_id=item_id, last=now() - 3 * DAY, due=now() - 60, half_life=20.0,
                     uncertainty=.1, mastery=2, seen=3, successes=3, game="gap", recovery=False, model_version="test"))
        db.commit()


def test_fix_the_machine_round_trip(learner):
    client, user = learner
    prime(user)
    assert client.patch("/api/me", json={"theme": "pirates"}).status_code == 422
    assert client.patch("/api/me", json={"theme": "cricket"}).json()["settings"]["theme"] == "cricket"
    quest = next(q for q in client.get("/api/quests/today").json()["quests"] if q["item_id"] == "loops-8")
    assert quest["game"] == "fix" and "fix" in quest["available_games"]
    session = client.post("/api/sessions", json={"item_id": "loops-8"}).json()
    prompt = session["prompt"]
    assert prompt["kind"] == "machine" and prompt["machine"]["theme"] == "cricket" and len(prompt["machine"]["trace"]) == len(prompt["machine"]["steps"]) + 1
    assert "bug_index" not in json.dumps(session) and "fixes" not in json.dumps(session)
    with SessionLocal() as db:
        private = machine.MachineSpec.model_validate_json(db.get(Session, session["id"]).answer_key[0])
    right = machine.correct_option(private)
    wrong = next(i for i in range(len(private.fixes)) if i != right)

    assert send(client, session, ["0"]).status_code == 422
    miss = send(client, session, [str(private.bug_index), str(wrong)]).json()
    assert not miss["correct"] and miss["can_retry"] and miss["explanation"] and miss["trace"]
    assert client.post(f"/api/sessions/{session['id']}/hint").json()["hint"].startswith("The faulty line changes")
    hit = send(client, session, [str(private.bug_index), str(right)], stage="retry").json()
    assert hit["correct"] and not hit["can_retry"] and hit["answer"][0].startswith("Line ")

    with SessionLocal() as db:
        rows = db.scalars(select(Review).where(Review.session_id == session["id"]).order_by(Review.at)).all()
        assert rows[0].details["tags"] == [private.fixes[wrong].tag] and rows[0].independent
        assert db.get(State, (user["id"], "loops-8")).game == "fix"


def test_demo_accounts_see_fix_the_machine_in_their_plan():
    from recallquest.models import User
    from recallquest.seed import seed_demos
    from recallquest.service import agenda
    with SessionLocal() as db:
        seed_demos(db)
        for email in ("maya@recallquest.test", "dev@recallquest.test"):
            user = db.scalar(select(User).where(User.email == email))
            plan = agenda(db, user, 12, now())
            assert {q["item_id"] for q in plan["quests"] if q["game"] == "fix"}, email
