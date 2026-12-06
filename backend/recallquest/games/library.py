"""Free, offline machine generator: parameterized templates, re-themed and re-numbered on every session.

Each builder returns a raw spec. `get` validates it with machine.check and retries with new numbers, so an invalid
variant can never reach a learner. No network, no API key, no cost.
"""
import random
from random import SystemRandom

from pydantic import ValidationError

from .machine import MachineSpec, check

THEMES = {
    "": dict(place="workshop counter", unit="items", actor="the operator"),
    "football": dict(place="stadium scoreboard", unit="goals", actor="the referee"),
    "cricket": dict(place="scorebook", unit="runs", actor="the scorer"),
    "space": dict(place="mission console", unit="samples", actor="the flight engineer"),
    "cooking": dict(place="kitchen pass", unit="orders", actor="the head chef"),
    "music": dict(place="studio mixer", unit="tracks", actor="the producer"),
    "gaming": dict(place="game server", unit="points", actor="the game master"),
}


def s(op, target, arg):
    return {"op": op, "target": target, "arg": arg}


def fix(op, target, arg, tag="", why=""):
    return {"step": s(op, target, arg), "tag": tag, "why": why}


def accumulator(r, t):
    a, b, c = r.sample(range(2, 10), 3)
    return dict(
        title=f"The {t['place']} that forgets",
        story=f"{t['actor'].capitalize()} should keep a running total of {t['unit']} at the {t['place']}. "
              f"Three batches arrive ({a}, {b} and {c}) but the total shown is wrong.",
        init={"total": 0, "count": 0},
        steps=[s("set", "total", 0), s("add", "total", a), s("set", "total", b), s("add", "total", c)],
        bug_index=2, expected={"total": a + b + c},
        fixes=[fix("add", "total", b),
               fix("mul", "total", b, "multiplies instead of accumulating", "Multiplying scales the total; an accumulator adds each new value to it."),
               fix("add", "count", b, "updates the wrong register", "That adds to count, so total never receives the batch."),
               fix("sub", "total", b, "subtracts instead of adding", "Subtracting removes the batch from the total instead of adding it.")])


def counter(r, t):
    n = r.randint(4, 6)
    bug = r.randint(1, n - 2)
    steps = [s("add", "visits", 1) for _ in range(n)]
    steps[bug] = s("add", "errors", 1)
    return dict(
        title=f"The {t['place']} that blames itself",
        story=f"{t['actor'].capitalize()} should count {n} arrivals at the {t['place']}. "
              "The count looks right, but the error register claims something broke when nothing did.",
        init={"visits": 0, "errors": 0}, steps=steps, bug_index=bug, expected={"visits": n, "errors": 0},
        fixes=[fix("add", "visits", 1),
               fix("add", "visits", 2, "counts by the wrong amount", "A counter moves by exactly one each time an event happens."),
               fix("sub", "visits", 1, "counts down instead of up", "Subtracting moves the counter backwards."),
               fix("set", "visits", 0, "resets the counter", "Setting the counter to 0 throws away everything counted so far.")])


def swap(r, t):
    a, b = r.sample(range(1, 10), 2)
    return dict(
        title=f"Two slots, one value at the {t['place']}",
        story=f"Two slots at the {t['place']} must trade contents. {t['actor'].capitalize()} parks the first value on a "
              "shelf (tmp) before starting, yet afterwards both slots hold the same value.",
        init={"a": a, "b": b, "tmp": 0},
        steps=[s("copy", "tmp", "a"), s("copy", "a", "b"), s("copy", "b", "a")],
        bug_index=2, expected={"a": b, "b": a},
        fixes=[fix("copy", "b", "tmp"),
               fix("copy", "tmp", "b", "copies in the wrong direction", "That overwrites the shelf copy and never puts the saved value into b."),
               fix("copy", "a", "tmp", "overwrites a value that was already replaced", "That puts the saved value back into a, undoing the first half of the swap."),
               fix("add", "b", "tmp", "adds instead of assigning", "Adding combines the two values; assignment replaces one with the other.")])


def stack(r, t):
    base = r.sample(range(1, 10), 3)
    x, y = r.sample(range(10, 20), 2)
    return dict(
        title=f"The {t['actor']} who grabs the wrong one",
        story=f"{t['unit'].capitalize()} are added to a stack at the {t['place']} one at a time, and {t['actor']} should "
              "take off the one added last. A different one keeps coming off.",
        init={"stack": base, "top": 0},
        steps=[s("push", "stack", x), s("push", "stack", y), s("popfront", "top", "stack")],
        bug_index=2, expected={"stack": [*base, x], "top": y},
        fixes=[fix("pop", "top", "stack"),
               fix("set", "top", y, "reads the value without removing it", "Setting top copies the number but leaves the item on the stack."),
               fix("push", "stack", "top", "pushes instead of popping", "Pushing adds another item; popping takes the newest one off.")])


def queue(r, t):
    base = r.sample(range(1, 10), 3)
    x, y = r.sample(range(10, 20), 2)
    return dict(
        title=f"The {t['actor']} who skips the line",
        story=f"{t['unit'].capitalize()} join a queue at the {t['place']} and {t['actor']} serves them. "
              "The newest keeps getting served while the oldest waits.",
        init={"queue": base, "served": 0},
        steps=[s("push", "queue", x), s("push", "queue", y), s("pop", "served", "queue")],
        bug_index=2, expected={"served": base[0], "queue": [*base[1:], x, y]},
        fixes=[fix("popfront", "served", "queue"),
               fix("set", "served", base[0], "reads the front without removing it", "Setting served copies the number but the item stays in the queue."),
               fix("push", "queue", "served", "puts the value back instead of removing it", "Pushing adds another item to the back of the queue.")])


BUILDERS = {"loops-8": accumulator, "loops-7": counter, "values-6": swap, "stacks-4": stack, "stacks-7": queue}


def has_machine(item_id):
    return item_id in BUILDERS


def get(item_id, theme="", rng=None):
    """A validated, freshly numbered machine for this concept, or None if the concept has none."""
    build = BUILDERS.get(item_id)
    if build is None:
        return None
    info, name = THEMES.get(theme, THEMES[""]), theme if theme in THEMES and theme else "general"
    rng = rng or SystemRandom()
    for _ in range(25):
        try:
            return check(MachineSpec(theme=name, **build(rng, info)))
        except (ValueError, ValidationError):
            continue
    return check(MachineSpec(theme="general", **build(random.Random(0), THEMES[""])))
