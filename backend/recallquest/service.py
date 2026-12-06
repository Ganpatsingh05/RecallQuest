from collections import defaultdict
from datetime import datetime, timezone
from time import time
from uuid import uuid4

from fastapi import HTTPException
from sqlalchemy import select

from .content import make_prompt
from .games import generator, machine
from .models import Item, Recommendation, Review, Reward, Session, State, Topic
from .policy import COST, DAY, MODEL_VERSIONS, POLICY_VERSION, observe, predict, schedule


def now():
    return int(time())


def active_subject(user):
    return user.settings.get("subject", "python")


def subject_item_ids(subject):
    return select(Item.id).join(Topic).where(Topic.subject == subject)


def catalog(db, user):
    subject = active_subject(user)
    topics = {topic.id: topic for topic in db.scalars(
        select(Topic).where(Topic.subject == subject).order_by(Topic.position)
    )}
    items = db.scalars(select(Item).where(Item.topic_id.in_(topics)).order_by(Item.id)).all()
    states = {state.item_id: state for state in db.scalars(select(State).where(
        State.user_id == user.id, State.item_id.in_(subject_item_ids(subject))
    ))}
    return items, topics, states


def used_minutes(db, user, at):
    used_games = db.scalars(select(Review.game).where(
        Review.user_id == user.id, Review.at >= at - at % DAY, Review.stage == "first"
    ))
    return sum(COST[game] for game in used_games)


def agenda(db, user, budget, at):
    spent = used_minutes(db, user, at)
    items, topics, states = catalog(db, user)
    return {"budget": budget, "spent": spent,
            "quests": schedule(items, states, topics, max(0, budget - spent), at,
                               MODEL_VERSIONS[active_subject(user)])}


def active_item(db, user, item_id):
    item = db.scalar(select(Item).join(Topic).where(Item.id == item_id, Topic.subject == active_subject(user)))
    if not item:
        raise HTTPException(404, "Concept unavailable in the selected subject.")
    return item


def completed_baseline(db, user_id, subject):
    return db.scalar(select(Review.id).where(
        Review.user_id == user_id, Review.game == "baseline", Review.item_id.in_(subject_item_ids(subject))
    ).limit(1)) is not None


def session_view(session):
    return {"id": session.id, "item_id": session.item_id, "game": session.game,
            "level": session.level, "prompt": session.prompt, "status": session.status}


def start_session(db, user, item_id, budget, diagnostic=None, selected_game=None):
    at = now()
    item = active_item(db, user, item_id)
    plan = agenda(db, user, budget, at)
    expected_game = {"delayed": "probe", "baseline": "baseline"}.get(diagnostic, selected_game)
    active_sessions = select(Session).where(
        Session.user_id == user.id, Session.item_id == item_id,
        Session.status == "ready", Session.started >= at - 3600,
        Session.game == expected_game if expected_game else Session.game.not_in(("probe", "baseline")),
    )
    active = db.scalar(active_sessions.order_by(Session.started.desc(), Session.id).limit(1))
    if active:
        return session_view(active)
    state = db.get(State, (user.id, item_id))
    quest = next((entry for entry in plan["quests"] if entry["item_id"] == item_id), None)
    if diagnostic == "baseline":
        baseline_exists = completed_baseline(db, user.id, active_subject(user))
        if not state or state.game != "match" or at - state.last >= DAY or baseline_exists or plan["spent"] >= budget:
            raise HTTPException(409, "The baseline is available once, after an introductory match and within your daily budget.")
        quest = {"game": "baseline", "level": 3, "reason": "Initial unaided recall after instruction", "minutes": 1}
    elif diagnostic == "delayed" and state and at - state.last >= 2 * DAY and plan["spent"] < budget:
        quest = {"game": "probe", "level": 3, "reason": "Standardized delayed unaided recall check", "minutes": 1}
    elif diagnostic:
        raise HTTPException(409, "A recall check needs 48 hours without practice and one minute of budget.")
    elif selected_game:
        if quest is None or selected_game not in quest["available_games"]:
            raise HTTPException(409, "That game is unavailable for this concept at your current mastery. Choose one of the offered formats.")
        if plan["spent"] + COST[selected_game] > budget:
            raise HTTPException(409, "That game exceeds the minutes left in today’s budget.")
        quest = {**quest, "game": selected_game, "minutes": COST[selected_game]}
    if quest is None:
        raise HTTPException(409, "This quest is no longer in today’s plan. Refresh your quests.")
    prior = db.scalars(select(Review.id).where(
        Review.user_id == user.id, Review.item_id == item_id, Review.stage == "first"
    )).all()
    prompt, key = make_prompt(db, item, quest["game"], quest["level"], len(prior), state is None)
    if quest["game"] == "fix":
        spec = generator.pick(item, user.settings.get("theme", ""))
        if spec is None:
            raise HTTPException(409, "No machine is available for this concept yet.")
        prompt = {"concept": None, "instruction": item.definition if state is None else None, "text": spec.title,
                  "kind": "machine", "options": [], "labels": [], "machine": machine.public(spec)}
        key = [spec.model_dump_json()]
    if quest["game"] in {"probe", "baseline"}:
        probe = item.variants[0]
        prompt.update(text=probe["prompt"], kind="text", options=[], instruction=None,
                      case_sensitive=probe["answer"] in {"None", "True", "False", "RecursionError", "A", "B"})
        key = [probe["answer"]]
    recommendation = Recommendation(id=str(uuid4()), user_id=user.id, item_id=item_id,
                                    created=at, budget=budget, decision=quest)
    db.add(recommendation)
    db.flush()
    session = Session(id=str(uuid4()), user_id=user.id, item_id=item_id, recommendation_id=recommendation.id,
                      game=quest["game"], level=quest["level"], started=at, prompt=prompt, answer_key=key)
    db.add(session)
    db.commit()
    return session_view(session)


def owned_session(db, user, session_id):
    session = db.scalar(select(Session).where(Session.id == session_id, Session.user_id == user.id).with_for_update())
    if not session:
        raise HTTPException(404, "Session unavailable.")
    return session


def reveal(session):
    if session.prompt["kind"] == "machine":
        return [machine.reveal(machine.MachineSpec.model_validate_json(session.answer_key[0]))]
    return session.answer_key


def normalize(text, kind, case_sensitive):
    text = " ".join(text.split())
    return text.casefold() if kind == "text" and not case_sensitive else text


def submit(db, user, session_id, attempt):
    session = owned_session(db, user, session_id)
    event_id = str(attempt.idempotency_key)
    existing = db.get(Review, event_id)
    if existing:
        if existing.session_id != session.id or existing.stage != attempt.stage or existing.answer != attempt.answer:
            raise HTTPException(409, "This submission key has already been used.")
        return existing.response
    stage = attempt.stage
    if session.status != {"first": "ready", "retry": "retry"}[stage]:
        raise HTTPException(409, "This attempt has already been submitted or is unavailable.")
    at = now()
    if at - session.started > 3600:
        raise HTTPException(409, "This session expired. Start a new quest.")
    recommendation = db.get(Recommendation, session.recommendation_id)
    if stage == "first":
        if used_minutes(db, user, at) + COST[session.game] > recommendation.budget:
            raise HTTPException(409, "Today’s quest budget has been reached.")
    kind = session.prompt["kind"]
    details = graded = None
    if kind == "machine":
        spec = machine.MachineSpec.model_validate_json(session.answer_key[0])
        try:
            line, part = (int(value) for value in attempt.answer)
        except ValueError:
            line = part = -1
        if not (0 <= line < len(spec.steps) and 0 <= part < len(spec.fixes)):
            raise HTTPException(422, "Choose a line to replace and a replacement part.")
        graded = machine.grade(spec, line, part)
        correct = graded["correct"]
        details = {"line": line, "part": part, "tags": graded["tags"]}
    else:
        if len(attempt.answer) != len(session.answer_key):
            raise HTTPException(422, "Complete all answers before submitting.")
        if kind != "text" and any(answer not in session.prompt["options"] for answer in attempt.answer):
            raise HTTPException(422, "Choose from the available options.")
        if kind in {"match", "sequence"} and len(set(attempt.answer)) != len(attempt.answer):
            raise HTTPException(422, "Use each option once.")
        case_sensitive = session.prompt.get("case_sensitive", False)
        correct = all(normalize(answer, kind, case_sensitive) == normalize(key, kind, case_sensitive)
                      for answer, key in zip(attempt.answer, session.answer_key))
    state = db.get(State, (user.id, session.item_id))
    item = db.get(Item, session.item_id)
    subject = db.get(Topic, item.topic_id).subject
    independent = stage == "first" and kind in {"text", "sequence", "machine"} and not session.hinted
    gap = max(0, at - state.last) if state else 0
    if stage == "first" and session.game == "probe" and gap < 2 * DAY:
        raise HTTPException(409, "This concept was practiced recently. Refresh your plan.")
    if stage == "first" and session.game == "baseline" and completed_baseline(db, user.id, subject):
        raise HTTPException(409, "You have already completed the baseline.")
    xp = 0
    if stage == "first" and session.game != "baseline":
        recent = db.scalars(select(Review).where(
            Review.user_id == user.id, Review.item_id == item.id, Review.independent.is_(True)
        ).order_by(Review.at.desc(), Review.id.desc()).limit(5)).all()
        values = observe(state, recent, at=at, correct=correct, independent=independent, game=session.game,
                         model_version=MODEL_VERSIONS[subject])
        if not state:
            state = State(user_id=user.id, item_id=item.id, **values)
            db.add(state)
        else:
            for attr, value in values.items():
                setattr(state, attr, value)
        if gap >= DAY // 4 or not gap and not recent:
            rewarded = db.scalar(select(Reward.event_id).join(Review).where(
                Reward.user_id == user.id, Review.item_id == item.id, Reward.at >= at - DAY // 4
            ).limit(1))
            if not rewarded:
                xp = 15 if correct and independent else 8 if correct else 4
    session.status = "done" if correct or stage == "retry" or session.game in {"probe", "baseline"} else "retry"
    response = {
        "correct": correct, "independent": independent, "xp": xp,
        "can_retry": session.status == "retry",
        "explanation": item.definition if session.status == "done" else None,
        "answer": reveal(session) if session.status == "done" else None,
        "due": state.due if state else None, "mastery": state.mastery if state else 0,
    }
    if graded:
        response.update(trace=graded["trace"], error=graded["error"])
        if not correct:
            response["explanation"] = graded["why"]
    db.add(Review(id=event_id, user_id=user.id, item_id=item.id, session_id=session.id, stage=stage, at=at,
                  elapsed_seconds=gap, latency_ms=max(0, at - session.started) * 1000,
                  answer=attempt.answer, correct=correct, independent=independent, hints=int(session.hinted),
                  game=session.game, level=session.level, policy_version=POLICY_VERSION, response=response, details=details))
    if xp:
        db.flush()
        db.add(Reward(event_id=event_id, user_id=user.id, at=at, xp=xp))
    db.commit()
    return response


def hint(db, user, session_id):
    session = owned_session(db, user, session_id)
    if session.status != "retry":
        raise HTTPException(409, "Hints unlock after an independent first attempt.")
    if now() - session.started > 3600:
        raise HTTPException(409, "This session expired. Start a new quest.")
    session.hinted = True
    item = db.get(Item, session.item_id)
    key = session.answer_key[0]
    if session.prompt["kind"] == "machine":
        guidance = machine.hint(machine.MachineSpec.model_validate_json(key))
    else:
        guidance = f"The first step is: {key}" if session.game == "sequence" else item.definition
        if session.prompt["kind"] == "text":
            guidance += f" The answer begins with {key[0]!r}."
    db.commit()
    return {"hint": guidance}


def finish(db, user, session_id):
    session = owned_session(db, user, session_id)
    first = db.scalar(select(Review).where(Review.session_id == session.id, Review.stage == "first"))
    if not first:
        raise HTTPException(409, "Submit a first attempt before finishing.")
    if session.status == "retry":
        session.status = "done"
        db.commit()
    item = db.get(Item, session.item_id)
    return {**first.response, "can_retry": False, "explanation": item.definition,
            "answer": reveal(session)}


def day_label(at):
    return datetime.fromtimestamp(at, timezone.utc).strftime("%Y-%m-%d")


def analytics(db, user):
    at = now()
    subject = active_subject(user)
    items, topics, states = catalog(db, user)
    reviews = db.scalars(select(Review).where(
        Review.user_id == user.id, Review.stage == "first", Review.item_id.in_(subject_item_ids(subject))
    ).order_by(Review.at)).all()
    xp = sum(db.scalars(select(Reward.xp).join(Review).where(
        Reward.user_id == user.id, Review.item_id.in_(subject_item_ids(subject))
    )))
    active_days = {day_label(review.at) for review in reviews}
    today = at if day_label(at) in active_days else at - DAY
    streak = 0
    while day_label(today - streak * DAY) in active_days:
        streak += 1
    delayed = defaultdict(list)
    for review in reviews:
        if review.game == "probe" and review.independent and review.elapsed_seconds >= 2 * DAY:
            delayed[day_label(review.at)].append(review.correct)
    item_rows = {key: [] for key in topics}
    for item in items:
        state = states.get(item.id)
        item_rows[item.topic_id].append({
            "id": item.id, "name": item.concept, "mastery": state.mastery if state else 0,
            "readiness": predict(state, at).p_recall if state else None, "due": state.due if state else None,
        })
    return {
        "xp": xp, "streak": streak, "reviewed": len(states), "total": len(items),
        "practice_minutes": round(sum(review.latency_ms for review in reviews) / 60000, 1),
        "baseline_available": not any(review.game == "baseline" for review in reviews),
        "at_risk": sum(predict(state, at).p_recall < .8 for state in states.values()),
        "mastered": sum(state.mastery >= 3 for state in states.values()),
        "achievements": [label for earned, label in [
            (bool(reviews), "First quest"), (len(states) >= 5, "Curious learner"),
            (any(delayed.values()), "Delayed recall"), (streak >= 3, "Three-day rhythm")
        ] if earned],
        "trend": [{"date": day, "accuracy": sum(values) / len(values), "count": len(values)}
                  for day, values in sorted(delayed.items())],
        "topics": [{"id": topic.id, "name": topic.name, "summary": topic.summary,
                    "prerequisites": topic.prerequisites, "items": item_rows[topic.id]} for topic in topics.values()],
        "model_version": MODEL_VERSIONS[subject],
    }
