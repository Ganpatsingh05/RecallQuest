"""Budget-matched scheduler simulation with common random numbers."""
import argparse
import json
from pathlib import Path

import numpy as np

POLICIES = ("Fixed intervals", "SM-2", "Adaptive threshold", "Uncertainty-aware", "Without mastery gate")


def run(policy, budget, true_half, gains, uniforms, scale):
    n = len(true_half)
    last = np.zeros(n)
    predicted = np.full(n, 2.0)
    actual = true_half.copy() * scale
    difficulty = np.full(n, 2.5)
    repetitions = np.zeros(n, dtype=int)
    intervals = np.ones(n)
    due = np.ones(n)
    independent = np.zeros(n, dtype=int)
    attempts = np.zeros(n, dtype=int)
    delayed = np.zeros(n, dtype=int)
    minutes = 0
    for day in range(1, len(uniforms) + 1):
        p = np.exp2(-(day - last) / predicted)
        if policy in {"Fixed intervals", "SM-2"}:
            order = np.argsort(due)
        else:
            uncertainty = .25 / np.sqrt(1 + attempts / 3)
            lower = p - uncertainty if policy == "Uncertainty-aware" else p
            order = np.argsort(lower)
        # Every policy receives exactly the same daily number and duration of reviews.
        for i in order[:budget]:
            gap = day - last[i]
            success = uniforms[day - 1, i] < np.exp2(-gap / actual[i])
            advanced = p[i] > .85 and (delayed[i] >= 2 or policy == "Without mastery gate")
            if policy in {"Fixed intervals", "SM-2"}:
                advanced = False
            effective_gain = gains[i] * (1.15 if advanced and success else .8 if advanced else 1)
            actual[i] = min(180, actual[i] * (1 + effective_gain * min(gap / 3, 1) * (1 if success else .55)))
            if policy == "Fixed intervals":
                due[i] = day + 3
            elif policy == "SM-2":
                quality = 4 if success else 2
                difficulty[i] = max(1.3, difficulty[i] + .1 - (5 - quality) * (.08 + (5 - quality) * .02))
                repetitions[i] = repetitions[i] + 1 if quality >= 3 else 0
                intervals[i] = (1 if repetitions[i] <= 1 else 6 if repetitions[i] == 2
                                else round(intervals[i] * difficulty[i]))
                due[i] = day + intervals[i]
            attempts[i] += 1
            independent[i] += int(success)
            delayed[i] += int(success and gap >= 2)
            history = (independent[i] + 3) / (attempts[i] + 5)
            factor = 1.30 + .50 * history + .35 * min(1, gap / 2) if success else .48 + .24 * history
            predicted[i] = np.clip(predicted[i] * factor, .3, 180)
            last[i] = day
            minutes += 1
    end = np.exp2(-(len(uniforms) + 2 - last) / actual)
    return float(end.sum()), minutes


def compare(seeds=30, days=28):
    rows = []
    for scale in (.65, 1.0, 1.4):
        for budget in (4, 8, 12):
            values = {name: [] for name in POLICIES}
            for seed in range(seeds):
                rng = np.random.default_rng(seed)
                half = rng.lognormal(.55, .7, 40)
                gains = rng.uniform(.12, .5, 40)
                uniforms = rng.random((days, 40))
                for name in POLICIES:
                    retained, minutes = run(name, budget, half, gains, uniforms, scale)
                    values[name].append(retained)
            for name, sample in values.items():
                mean = float(np.mean(sample))
                half_width = float(1.96 * np.std(sample, ddof=1) / np.sqrt(seeds))
                differences = np.asarray(sample) - values["SM-2"]
                difference = float(differences.mean())
                width = float(1.96 * differences.std(ddof=1) / np.sqrt(seeds))
                rows.append({"policy": name, "budget": budget, "forgetting_scale": scale,
                             "retained": mean, "ci95": [mean - half_width, mean + half_width],
                             "vs_sm2": difference, "vs_sm2_ci95": [difference - width, difference + width],
                             "minutes": days * budget})
    return {"source": "Simulation, no learner data", "seeds": seeds, "days": days, "items": 40, "rows": rows}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--out", type=Path, default=Path("research/results/simulation.json"))
    args = parser.parse_args()
    args.out.parent.mkdir(parents=True, exist_ok=True)
    args.out.write_text(json.dumps(compare(), indent=2) + "\n", encoding="utf-8")
    print(f"Wrote {args.out}")


if __name__ == "__main__":
    main()
