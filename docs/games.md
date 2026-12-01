# Game engine: Fix the Machine

Quizzes ask for a fact. Fix the Machine asks the learner to repair a small working model of the concept.

**Flow.** The scheduler picks a concept and, when the concept has a machine and recall is at least 65%, the game `fix`.
The learner runs a faulty machine, picks the faulty line, fits a replacement part and submits. The server swaps the
part into the program, runs it with a pure interpreter and compares the registers to the target. Any repair that
reaches the target is accepted; the answer is never matched as a string.

**Spec.** `backend/recallquest/games/machine.py` defines `MachineSpec` (registers, steps, bug line, 3 to 4 replacement
parts, target). Nothing in a spec is executed as code. Step text is rendered from `op`, `target` and `arg`, so the
display can never disagree with what runs.

**Validation.** `machine.check` rejects a spec unless the original machine runs cleanly and is wrong, exactly one
replacement part repairs it, parts and the faulty line all differ, every wrong part carries a misconception tag and an
explanation, and the story does not contain the repaired line.

**Personalization, free and offline.** `games/library.py` holds parameterized templates. Every session draws fresh
numbers and re-skins the story with the learner's theme from Settings (football, cricket, space, cooking, music,
gaming). Each variant is validated by `machine.check` and retried on failure, so no API key, network call or cost is
involved. An LLM could later be added behind `generator.pick` (for example a local Ollama model) without changing
the spec, validator or referee.

**Evidence.** Each attempt stores `details = {line, part, tags}` on `review_events` (migration 0002). Misconception
tags are the signal for later targeting. A first attempt without a hint counts as independent evidence for the memory
model: the learner must localize the fault and choose among parts, so blind guessing succeeds under 1 in 9.

**Adding a machine.** Write a builder in `games/library.py`, register it in `BUILDERS` by catalog item id and run the
tests; every theme and 60 seeds must produce a valid, solvable machine.

**Known limits.** Five concepts have machines so far, and themes only re-skin the story text. The memory model's
`independent` treatment of this game is an assumption to test in the pilot.
