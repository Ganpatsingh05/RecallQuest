from concurrent.futures import ThreadPoolExecutor
from uuid import uuid4

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import select

from recallquest.db import SessionLocal
from recallquest.main import app
from recallquest.models import Review, Reward, Session, State
from recallquest.policy import DAY
from recallquest.service import now


def account(client):
    email = f"{uuid4()}@example.test"
    response = client.post("/api/auth/register", json={"email": email, "name": "Test learner", "password": "safe-demo-secret"})
    assert response.status_code == 201, response.text
    assert "HttpOnly" in response.headers["set-cookie"]
    return response.json()


@pytest.fixture
def learner():
    with TestClient(app) as client:
        yield client, account(client)
        client.delete("/api/me")


def start(client, budget=None):
    params = {} if budget is None else {"budget": budget}
    plan = client.get("/api/quests/today", params=params).json()
    item = plan["quests"][0]["item_id"]
    response = client.post("/api/sessions", json={"item_id": item, **params})
    assert response.status_code == 201, response.text
    session = response.json()
    assert "answer_key" not in session and "answer" not in session["prompt"]
    return item, session


def key_for(session):
    with SessionLocal() as db:
        return db.get(Session, session["id"]).answer_key


def send(client, session, answer, stage="first", uuid=None):
    return client.post(f"/api/sessions/{session['id']}/attempts", json={
        "idempotency_key": str(uuid or uuid4()), "stage": stage, "answer": answer,
    })


def test_registration_catalog_budget_and_delete(learner):
    client, user = learner
    assert not user["settings"]["onboarded"]
    assert client.get("/api/health").json() == {"status": "ok"}
    assert len(client.get("/api/items").json()) == 80
    assert len(client.get("/api/topics").json()) == 8
    assert client.patch("/api/me", json={"budget": 99}).status_code == 422
    assert client.patch("/api/me", json={"budget": 2}).json()["settings"]["budget"] == 2
    item, session = start(client)
    result = send(client, session, key_for(session))
    assert result.status_code == 200, result.text
    assert result.json()["correct"] and not result.json()["independent"]
    assert client.get("/api/quests/today").json()["quests"] == []
    assert client.get(f"/api/items/{item}/curve").json()["points"]
    assert client.delete("/api/me").status_code == 204
    assert client.get("/api/me").status_code == 401
    with SessionLocal() as db:
        assert db.get(State, (user["id"], item)) is None
        assert db.get(Session, session["id"]) is None
        assert db.scalar(select(Review).where(Review.session_id == session["id"])) is None


def test_learner_can_choose_a_supported_game_and_sequence_stays_gated(learner):
    client, _ = learner
    plan = client.get("/api/quests/today").json()
    first = plan["quests"][0]
    assert first["available_games"] == ["match", "rush", "gap"]
    selected = client.post("/api/sessions", json={"item_id": first["item_id"], "game": "gap"})
    assert selected.status_code == 201, selected.text
    assert selected.json()["game"] == "gap"
    assert selected.json()["prompt"]["kind"] == "text"
    assert client.post("/api/sessions", json={"item_id": "recursion-1", "game": "sequence"}).status_code == 409


def test_switching_subjects_preserves_separate_practice_and_a_shared_budget(learner):
    client, _ = learner
    assert {subject["id"] for subject in client.get("/api/subjects").json()} == {"python", "dsa"}
    python_item, python_round = start(client)
    assert send(client, python_round, key_for(python_round)).status_code == 200

    assert client.patch("/api/me", json={"subject": "dsa"}).json()["settings"]["subject"] == "dsa"
    assert client.get("/api/quests/today").json()["spent"] == 2
    assert len(client.get("/api/items").json()) == 36
    assert all(topic["id"].startswith("dsa-") for topic in client.get("/api/topics").json())
    assert client.get("/api/analytics").json()["reviewed"] == 0
    assert client.get(f"/api/items/{python_item}/curve").status_code == 404
    assert client.post("/api/sessions", json={"item_id": python_item}).status_code == 404

    dsa_item, dsa_round = start(client)
    assert dsa_item.startswith("dsa-")
    assert send(client, dsa_round, key_for(dsa_round)).json()["correct"]
    assert client.get(f"/api/items/{dsa_item}/curve").json()["model_version"] == "dsa-prior-1"

    assert client.patch("/api/me", json={"subject": "python"}).status_code == 200
    assert client.get("/api/analytics").json()["reviewed"] == 1
    assert client.get("/api/quests/today").json()["spent"] == 4
    assert client.get(f"/api/items/{python_item}/curve").json()["points"]


def test_attempt_hints_idempotency_and_ownership(learner):
    client, user = learner
    item, session = start(client)
    path = f"/api/sessions/{session['id']}"
    assert client.post(path + "/hint").status_code == 409
    with TestClient(app) as other:
        assert other.get("/api/analytics").status_code == 401
        account(other)
        assert other.get(path).status_code == 404
        assert send(other, session, key_for(session)).status_code == 404
        other.delete("/api/me")
    assert send(client, session, ["invalid"] * 4).status_code == 422
    correct = key_for(session)
    wrong = correct[1:] + correct[:1]
    identifier = uuid4()
    response = send(client, session, wrong, uuid=identifier)
    assert response.status_code == 200, response.text
    assert response.json()["can_retry"] and response.json()["answer"] is None
    assert send(client, session, wrong, uuid=identifier).json() == response.json()
    assert send(client, session, correct, uuid=identifier).status_code == 409
    assert client.post(path + "/hint").status_code == 200
    retry = send(client, session, correct, "retry").json()
    assert retry["correct"] and retry["xp"] == 0 and not retry["independent"]
    assert send(client, session, correct, "retry").status_code == 409
    with SessionLocal() as db:
        events = db.scalars(select(Review).where(Review.session_id == session["id"])).all()
        assert sorted(event.hints for event in events) == [0, 1]
        assert db.get(Reward, str(identifier)).xp == response.json()["xp"]
        assert db.get(State, (user["id"], item)).seen == 0


def test_baseline_and_delayed_probe(learner):
    client, user = learner
    item, session = start(client)
    assert send(client, session, key_for(session)).status_code == 200
    response = client.post("/api/diagnostics", json={"item_id": item, "mode": "baseline"})
    assert response.status_code == 201, response.text
    baseline = response.json()
    assert baseline["prompt"]["options"] == []
    assert send(client, baseline, ["guess"]).json()["independent"]
    assert client.post("/api/diagnostics", json={"item_id": item, "mode": "baseline"}).status_code == 409
    assert client.post("/api/diagnostics", json={"item_id": item}).status_code == 409
    with SessionLocal.begin() as db:
        state = db.get(State, (user["id"], item))
        state.last = now() - 3 * DAY
        state.due = now() - DAY
    probe = client.post("/api/diagnostics", json={"item_id": item}).json()
    result = send(client, probe, key_for(probe)).json()
    assert result["correct"] and result["independent"] and not result["can_retry"]
    assert client.get("/api/analytics").json()["trend"][0]["accuracy"] == 1


def test_concurrent_attempts_consume_budget_once(learner):
    client, _ = learner
    assert client.patch("/api/me", json={"budget": 2}).status_code == 200
    item, session = start(client)
    assert sum(quest["minutes"] for quest in client.get("/api/quests/today").json()["quests"]) == 2
    correct = key_for(session)
    token = client.cookies.get("recallquest_session")
    identifier = uuid4()

    def submit_in_thread():
        with TestClient(app, cookies={"recallquest_session": token}) as caller:
            return send(caller, session, correct, uuid=identifier)

    with ThreadPoolExecutor(max_workers=2) as pool:
        left, right = pool.map(lambda _: submit_in_thread(), range(2))
    assert left.status_code == right.status_code == 200
    assert left.json() == right.json()
    assert client.get("/api/quests/today").json()["spent"] == 2


def test_login_logout_and_invalid_origin(learner):
    client, user = learner
    assert client.post("/api/auth/logout").status_code == 204
    creds = {"email": user["email"], "password": "safe-demo-secret"}
    assert client.post("/api/auth/login", json=creds, headers={"sec-fetch-site": "cross-site"}).status_code == 403
    assert client.post("/api/auth/login", json={**creds, "password": "wrong-password"}).status_code == 401
    assert client.post("/api/auth/login", json=creds).status_code == 200
    assert client.get("/api/me").json()["id"] == user["id"]


@pytest.mark.parametrize(("readiness", "prior_game", "game", "kind"), [
    (.55, "match", "rush", "choice"),
    (.72, "rush", "gap", "text"),
    (.89, "rush", "sequence", "sequence"),
])
def test_adaptive_formats_score_server_side(learner, readiness, prior_game, game, kind):
    from math import log2

    client, user = learner
    at = now()
    with SessionLocal.begin() as db:
        for item_id, recall in [("values-1", .99), ("functions-4", readiness)]:
            db.add(State(user_id=user["id"], item_id=item_id, last=at + int(2 * DAY * log2(recall)),
                         due=at - 3600, half_life=2, uncertainty=.12, mastery=4, seen=8, successes=7,
                         game=prior_game, model_version="python-prior-1"))
    response = client.post("/api/sessions", json={"item_id": "functions-4"})
    assert response.status_code == 201, response.text
    session = response.json()
    assert (session["game"], session["prompt"]["kind"]) == (game, kind)
    result = send(client, session, key_for(session))
    assert result.status_code == 200, result.text
    assert result.json()["correct"] and result.json()["independent"] == (kind != "choice")
