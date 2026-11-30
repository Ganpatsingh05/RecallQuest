from types import SimpleNamespace as Row

import pytest

from recallquest.policy import DAY, interval, observe, predict, schedule


def state(**changes):
    return Row(**({"last": 0, "due": 0, "half_life": 5, "uncertainty": .2, "model_version": "test",
                   "mastery": 4, "seen": 5, "successes": 4, "game": "rush", "recovery": False} | changes))


def test_curve_and_cold_start():
    assert predict(None, 0).uncertainty > 0
    assert predict(state(), 0).p_recall == 1
    assert predict(state(), DAY * 3).p_recall == pytest.approx(.65975, abs=1e-4)
    assert 0 <= predict(state(), 10000 * DAY).p_recall < predict(state(), DAY).p_recall
    assert interval(.001) == DAY // 4
    assert interval(10000) == 90 * DAY


def test_mastery_promotion_and_recovery():
    prior = [Row(at=DAY * 2, correct=True, elapsed_seconds=DAY * 2)]
    promoted = observe(state(mastery=2, last=2 * DAY), prior, at=5 * DAY, correct=True, independent=True, game="gap")
    assert promoted["mastery"] == 3
    immediate = observe(state(mastery=2, last=2 * DAY), [], at=2 * DAY + 60, correct=True, independent=True, game="gap")
    assert immediate["mastery"] == 2
    recent_failure = [Row(at=DAY, correct=False, elapsed_seconds=60)]
    recovery = observe(state(last=DAY), recent_failure, at=2 * DAY, correct=False, independent=True, game="gap")
    assert recovery["recovery"] and recovery["mastery"] == 4
    delayed_failure = [Row(at=2 * DAY, correct=False, elapsed_seconds=DAY * 2)]
    demoted = observe(state(last=2 * DAY), delayed_failure, at=5 * DAY, correct=False, independent=True, game="probe")
    assert demoted["mastery"] == 3
    assert predict(state(), DAY * 180).p_recall < .01
    assert state().mastery == 4


def test_recognition_excluded_from_unaided_history():
    observed = observe(state(), [], at=DAY, correct=True, independent=False, game="match")
    assert observed["seen"] == 5
    assert observed["successes"] == 4
    assert observed["half_life"] == 5
    assert observed["mastery"] == 4


def test_budget_prerequisites_and_application():
    topics = {"a": Row(position=0, name="A", prerequisites=[]), "b": Row(position=1, name="B", prerequisites=["a"])}
    items = [Row(id="intro", topic_id="a", concept="Intro", importance=.8, sequence=[]),
             Row(id="advanced", topic_id="b", concept="Advanced", importance=1, sequence=["1", "2", "3"])]
    seen = {"intro": state(mastery=1)}
    assert "advanced" not in [quest["item_id"] for quest in schedule(items, seen, topics, 8, DAY)]
    seen = {"intro": state(), "advanced": state(due=2 * DAY)}
    plan = schedule(items, seen, topics, 4, int(DAY * .6))
    assert sum(quest["minutes"] for quest in plan) <= 4
    assert next(quest for quest in plan if quest["item_id"] == "advanced")["game"] == "sequence"
    assert not schedule(items, {}, topics, 1, DAY)
    assert schedule(items, {}, topics, 2, DAY)[0]["p_recall"] is None


def test_due_reviews_stay_playable_instead_of_becoming_probe_only():
    topics = {"a": Row(position=0, name="A", prerequisites=[])}
    items = [Row(id="one", topic_id="a", concept="One", importance=.8, sequence=[]),
             Row(id="two", topic_id="a", concept="Two", importance=.8, sequence=[])]
    states = {"one": state(game="rush", half_life=3, last=0, due=0),
              "two": state(game="rush", half_life=4, last=0, due=0)}
    plan = schedule(items, states, topics, 8, 3 * DAY)
    assert {quest["game"] for quest in plan} <= {"match", "rush", "gap", "sequence"}
    assert any(quest["game"] == "gap" for quest in plan)
