from dataclasses import dataclass
from math import log2, sqrt
from datetime import datetime, timezone

from .games.library import has_machine

DAY = 86400
TARGET = 0.8
MODEL_VERSION = "python-prior-1"
MODEL_VERSIONS = {"python": MODEL_VERSION, "dsa": "dsa-prior-1"}
POLICY_VERSION = "budget-mastery-2"
GAMES = {"match": "Memory Match", "rush": "Recall Rush", "gap": "Fill the Gap",
         "sequence": "Sequence Master", "fix": "Fix the Machine", "probe": "Recall Check", "baseline": "Baseline Check"}
COST = {"match": 2, "rush": 1, "gap": 1, "sequence": 2, "fix": 2, "probe": 1, "baseline": 1}


@dataclass(frozen=True)
class Prediction:
    p_recall: float
    half_life: float
    uncertainty: float
    model_version: str = MODEL_VERSION


def curve(age_days, half_life):
    return 2 ** (-max(0, age_days) / half_life)


def predict(state, at, model_version=MODEL_VERSION):
    if state is None:
        return Prediction(0.5, 2, 0.25, model_version)
    age = (at - state.last) / DAY
    probability = curve(age, state.half_life)
    return Prediction(probability, state.half_life, state.uncertainty, state.model_version)


def interval(half_life, target=TARGET):
    return int(DAY * min(90, max(0.25, -half_life * log2(target))))


def recommend(item, state, probability, prerequisites_ready):
    if state is None:
        return "match", 1, "Read a short introduction and match the concept to its meaning."
    if state.recovery:
        game = "rush" if state.game == "match" else "match"
        return game, 1, "Two recent unaided attempts missed. Use supported practice to recover."
    if probability < 0.4:
        return "match", 1, "Recall has dropped below 40%. A supported match helps you rebuild it."
    if probability < 0.65:
        game = "gap" if state.game == "rush" else "rush"
        return game, 2, "Recall is between 40% and 65%. Practice with cues before trying unaided recall."
    if probability > 0.85 and state.mastery >= 4 and prerequisites_ready and item.sequence:
        if state.game != "sequence":
            return "sequence", 4, "Your mastery and prerequisite practice support a procedural challenge."
    if has_machine(item.id) and state.game != "fix":
        return "fix", 3, "Debug a working model of this concept to test understanding, not just recall."
    game = "rush" if state.game == "gap" else "gap"
    return game, 3, "Try retrieving the answer independently to strengthen recall."


def schedule(items, states, topics, budget, at, model_version=MODEL_VERSION):
    topic_levels = {}
    for item in items:
        state = states.get(item.id)
        if state:
            topic_levels[item.topic_id] = max(topic_levels.get(item.topic_id, 0), state.mastery)
    candidates = []
    for item in items:
        state = states.get(item.id)
        topic = topics[item.topic_id]
        ready = all(topic_levels.get(key, 0) >= 2 for key in topic.prerequisites)
        if state is None and not ready:
            continue
        prediction = predict(state, at, model_version)
        game, level, reason = recommend(item, state, prediction.p_recall, ready)
        if state and state.due > at + 6 * 3600 and not (game == "sequence" and at - state.last >= DAY // 2):
            continue
        risk = max(0, TARGET - prediction.p_recall) if state else 0
        priority = risk + .25 * prediction.uncertainty + .10 * item.importance
        if state and state.due <= at:
            priority += .15
        available_games = ["match", "rush", "gap"]
        if state and state.mastery >= 4 and prediction.p_recall > .85 and ready and item.sequence:
            available_games.append("sequence")
        if state and has_machine(item.id):
            available_games.append("fix")
        candidates.append((priority / COST[game], topic.position, item.id, {
            "item_id": item.id, "concept": item.concept, "topic": topic.name, "game": game,
            "available_games": available_games,
            "level": level, "reason": reason, "minutes": COST[game],
            "due": state.due if state else None,
            "p_recall": prediction.p_recall if state else None,
            "mastery": state.mastery if state else 0,
            "model_version": prediction.model_version,
        }))
    ordered = sorted(candidates, key=lambda row: (-row[0], row[1], row[2]))
    results = []
    for _, _, _, quest in ordered:
        if quest["minutes"] <= budget:
            budget -= quest["minutes"]
            results.append(quest)
    return results


def observe(state, recent, *, at, correct, independent, game, model_version=MODEL_VERSION):
    seen = (state.seen if state else 0) + int(independent)
    successes = (state.successes if state else 0) + int(independent and correct)
    last = state.last if state else at
    half = state.half_life if state else 2.0
    mastery = state.mastery if state else 1
    recovery = state.recovery if state else False
    delay = at - last
    if independent:
        # Shrinking history term and bounded evidence updates for the programming prior.
        history = (successes + 3) / (seen + 5)
        if correct:
            half *= 1.30 + .50 * history + .35 * min(1, delay / (2 * DAY))
        else:
            half *= .48 + .24 * history
        today = datetime.fromtimestamp(at, timezone.utc).date()
        past_days = {datetime.fromtimestamp(e.at, timezone.utc).date() for e in recent if e.correct}
        outcomes = [correct, *(e.correct for e in recent[:4])]
        delayed = delay >= 2 * DAY or any(e.correct and e.elapsed_seconds >= 2 * DAY for e in recent)
        if correct and len(past_days | {today}) >= 2 and delayed and sum(outcomes) / len(outcomes) >= .8:
            if mastery < 3 or (mastery == 3 and sum(e.correct and e.elapsed_seconds >= 2 * DAY for e in recent) >= 1):
                mastery += 1
        if not correct and delay >= 2 * DAY and recent and not recent[0].correct and recent[0].elapsed_seconds >= 2 * DAY:
            mastery = max(1, mastery - 1)
        recovery = not correct and bool(recent and not recent[0].correct)
    elif correct:
        if mastery == 1 and state and game != "match":
            mastery = 2
        recovery = False
    # Recognition and retries do not supply independent evidence. A practice exposure still resets time.
    half = max(.3, min(180, half))
    gap = interval(half)
    if independent and not correct and recent and not recent[0].correct:
        gap = min(gap, DAY // 4)
    return {
        "last": at, "due": at + gap, "half_life": half,
        "uncertainty": max(.05, .25 / sqrt(1 + seen / 3)),
        "mastery": mastery, "seen": seen, "successes": successes,
        "game": game, "model_version": model_version, "recovery": recovery,
    }
