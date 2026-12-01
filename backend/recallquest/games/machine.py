"""Fix the Machine: a tiny declarative program the learner must debug.

The LLM (or a hand-authored library) only fills a validated JSON spec. Nothing in a spec is ever executed as
code: steps are interpreted by the pure interpreter below, which is also the referee that grades the learner.
"""
import re
from random import SystemRandom
from typing import Literal

from pydantic import BaseModel, Field, StrictInt

RANDOM = SystemRandom()
NAME = r"^[a-z_][a-z0-9_]{0,15}$"
LIMIT = 10 ** 6
Value = StrictInt | list[StrictInt]


class MachineError(ValueError):
    pass


class Step(BaseModel):
    op: Literal["set", "copy", "add", "sub", "mul", "push", "pop", "popfront"]
    target: str = Field(pattern=NAME)
    arg: StrictInt | str


class Fix(BaseModel):
    step: Step
    tag: str = Field(max_length=60)    # the misconception a wrong part reveals (empty for the repair)
    why: str = Field(max_length=200)   # shown after a wrong attempt


class MachineSpec(BaseModel):
    type: Literal["fix_machine"] = "fix_machine"
    theme: str = Field(max_length=40)
    title: str = Field(min_length=1, max_length=80)
    story: str = Field(min_length=1, max_length=400)
    init: dict[str, Value] = Field(min_length=1, max_length=5)
    steps: list[Step] = Field(min_length=3, max_length=8)
    bug_index: int = Field(ge=0)
    fixes: list[Fix] = Field(min_length=3, max_length=4)
    expected: dict[str, Value] = Field(min_length=1)


def render(step):
    t, a = step.target, step.arg
    return {"set": f"{t} = {a}", "copy": f"{t} = {a}", "add": f"{t} += {a}", "sub": f"{t} -= {a}",
            "mul": f"{t} *= {a}", "push": f"{t}.append({a})", "pop": f"{t} = {a}.pop()",
            "popfront": f"{t} = {a}.pop(0)"}[step.op]


def _number(state, arg):
    if isinstance(arg, int):
        return arg
    value = state.get(arg)
    if not isinstance(value, int):
        raise MachineError(f"{arg} does not hold a number.")
    return value


def apply(state, step):
    target = state.get(step.target)
    if target is None:
        raise MachineError(f"There is no register named {step.target}.")
    if step.op == "push":
        if not isinstance(target, list):
            raise MachineError(f"{step.target} is not a list.")
        target.append(_number(state, step.arg))
    elif step.op in {"pop", "popfront"}:
        source = state.get(step.arg) if isinstance(step.arg, str) else None
        if not isinstance(source, list) or not source:
            raise MachineError("There is nothing to take out.")
        if not isinstance(target, int):
            raise MachineError(f"{step.target} cannot hold a taken-out value.")
        state[step.target] = source.pop() if step.op == "pop" else source.pop(0)
    else:
        if not isinstance(target, int):
            raise MachineError(f"{step.target} does not hold a number.")
        n = _number(state, step.arg)
        state[step.target] = {"set": n, "copy": n, "add": target + n, "sub": target - n, "mul": target * n}[step.op]
    for value in state.values():
        if (isinstance(value, int) and abs(value) > LIMIT) or (isinstance(value, list) and len(value) > 20):
            raise MachineError("The machine overflowed.")


def _copy(state):
    return {key: list(value) if isinstance(value, list) else value for key, value in state.items()}


def run(init, steps):
    """Return (trace, error). trace[0] is the initial state; trace[i + 1] is the state after step i."""
    state = _copy(init)
    trace = [_copy(state)]
    for step in steps:
        try:
            apply(state, step)
        except MachineError as error:
            return trace, str(error)
        trace.append(_copy(state))
    return trace, None


def matches(state, expected):
    return all(state.get(key) == value for key, value in expected.items())


def grade(spec, step_index, option_index):
    """Referee: swap the chosen part into the chosen line, run the machine, compare to the target."""
    fix = spec.fixes[option_index]
    program = list(spec.steps)
    program[step_index] = fix.step
    trace, error = run(spec.init, program)
    correct = error is None and matches(trace[-1], spec.expected)
    tags = [] if correct else [fix.tag, *(["mislocated"] if step_index != spec.bug_index else [])]
    return {"correct": correct, "trace": trace, "error": error, "tags": tags, "why": fix.why}


def correct_option(spec):
    return next(i for i in range(len(spec.fixes)) if grade(spec, spec.bug_index, i)["correct"])


def check(spec):
    """Validator: refuse any spec that is unsolvable, ambiguous, trivially solved, or that leaks its answer."""
    if any(not re.fullmatch(NAME, key) for key in [*spec.init, *spec.expected]):
        raise ValueError("Register names must be simple identifiers.")
    if spec.bug_index >= len(spec.steps) or not set(spec.expected) <= set(spec.init):
        raise ValueError("The bug index or target refers to something that does not exist.")
    trace, error = run(spec.init, spec.steps)
    if error or matches(trace[-1], spec.expected):
        raise ValueError("The original machine must run cleanly and produce the wrong result.")
    good = [i for i in range(len(spec.fixes)) if grade(spec, spec.bug_index, i)["correct"]]
    if len(good) != 1:
        raise ValueError("Exactly one replacement part must repair the machine.")
    if any(not (fix.tag.strip() and fix.why.strip()) for i, fix in enumerate(spec.fixes) if i != good[0]):
        raise ValueError("Every wrong part needs a misconception tag and an explanation.")
    labels = [render(spec.steps[spec.bug_index]), *(render(fix.step) for fix in spec.fixes)]
    if len(set(labels)) != len(labels):
        raise ValueError("Replacement parts must all differ from each other and from the faulty line.")
    if render(spec.fixes[good[0]].step).lower() in f"{spec.title} {spec.story}".lower():
        raise ValueError("The story gives away the answer.")
    return spec


def prepare(spec):
    fixes = list(spec.fixes)
    RANDOM.shuffle(fixes)
    return spec.model_copy(update={"fixes": fixes})


def public(spec):
    """What the browser may see. The bug location and the correct part stay on the server."""
    trace, _ = run(spec.init, spec.steps)
    return {"theme": spec.theme, "story": spec.story, "registers": list(spec.init),
            "steps": [render(step) for step in spec.steps], "trace": trace, "expected": spec.expected,
            "options": [render(fix.step) for fix in spec.fixes]}


def reveal(spec):
    return f"Line {spec.bug_index + 1} should be: {render(spec.fixes[correct_option(spec)].step)}"


def hint(spec):
    return f"The faulty line changes {spec.steps[spec.bug_index].target}."
