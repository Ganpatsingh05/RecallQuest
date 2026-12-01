"""Reproduce the held-out language benchmark with a validation-only model selection step."""
import argparse
import hashlib
import json
from pathlib import Path

import numpy as np
from scipy.optimize import minimize
from sklearn.linear_model import LogisticRegression

from .features import SCHEMA, history_features, logistic_features, prior_sessions, read_traces

RECALL_THRESHOLD = 0.5


def probabilities(log_half, days):
    return np.clip(np.exp2(-np.maximum(days, 1 / 86400) / np.exp2(np.clip(log_half, -8, 12))), 1e-7, 1 - 1e-7)


def event_loss(rows, p):
    return -rows["correct"] * np.log(p) - (rows["total"] - rows["correct"]) * np.log1p(-p)


def fit_hlr(rows, *, generic=False, personalized=False, regularization=8.0):
    x = history_features(rows)[:, :1] if generic else history_features(rows)
    split = x.shape[1]
    users, user_indices = np.unique(rows["user"], return_inverse=True)
    items, item_indices = np.unique(rows["item"], return_inverse=True)
    n_users, n_items = len(users), len(items)
    offsets = split + n_users
    n_params = offsets + n_items if personalized else split
    total = rows["total"].sum()
    days = np.maximum(rows["days"], 1 / 86400)

    def objective(weights):
        log_half = x @ weights[:split]
        if personalized:
            log_half += weights[split:offsets][user_indices] + weights[offsets:][item_indices]
        p = probabilities(log_half, days)
        loss = event_loss(rows, p).sum()
        d_p = p * (np.log(2) ** 2) * days / np.exp2(np.clip(log_half, -8, 12))
        d_p[(p <= 1e-7) | (p >= 1 - 1e-7) | (log_half <= -8) | (log_half >= 12)] = 0
        d_eta = (rows["total"] * p - rows["correct"]) / (p * (1 - p)) * d_p
        gradient = x.T @ d_eta
        if personalized:
            effects = weights[split:]
            loss += .5 * regularization * np.dot(effects, effects)
            effects_gradient = np.r_[np.bincount(user_indices, d_eta, minlength=n_users),
                                     np.bincount(item_indices, d_eta, minlength=n_items)]
            gradient = np.r_[gradient, effects_gradient + regularization * effects]
        return loss / total, gradient / total

    result = minimize(objective, np.zeros(n_params), jac=True, method="L-BFGS-B",
                      options={"maxiter": 450, "ftol": 1e-11, "gtol": 1e-8})
    if not result.success:
        raise RuntimeError(f"HLR optimization failed: {result.message}")
    weights = result.x
    return {
        "weights": weights[:split].tolist(),
        "user_effects": {str(key): float(value) for key, value in zip(users, weights[split:offsets])} if personalized else {},
        "item_effects": {str(key): float(value) for key, value in zip(items, weights[offsets:])} if personalized else {},
        "regularization": regularization if personalized else 0,
        "feature_schema": SCHEMA[:split],
    }


def infer_hlr(model, rows):
    weights = model["weights"]
    log_half = history_features(rows)[:, :len(weights)] @ weights
    for field, effects in [("user", model["user_effects"]), ("item", model["item_effects"])]:
        if effects:
            log_half += np.fromiter((effects.get(str(key), 0.0) for key in rows[field]), dtype=float, count=len(rows))
    return probabilities(log_half, rows["days"])


def score(rows, p):
    if not len(rows):
        return {"rows": 0, "exercises": 0, "nll": None, "mae": None}
    return {"rows": len(rows), "exercises": int(rows["total"].sum()),
            "nll": float(event_loss(rows, p).sum() / rows["total"].sum()),
            "mae": float(np.abs(rows["correct"] / rows["total"] - p).mean())}


def classification_scores(rows, probabilities):
    # All exercises in one event share the event's prediction. Count their
    # individual outcomes without turning the entire event into one label.
    predicts_recall = probabilities >= RECALL_THRESHOLD
    recalled = rows["correct"]
    forgotten = rows["total"] - recalled
    matrix = {
        "true_positive": int(recalled[predicts_recall].sum()),
        "false_positive": int(forgotten[predicts_recall].sum()),
        "false_negative": int(recalled[~predicts_recall].sum()),
        "true_negative": int(forgotten[~predicts_recall].sum()),
    }
    return {
        "accuracy": (matrix["true_positive"] + matrix["true_negative"]) / sum(matrix.values()),
        "confusion_matrix": matrix,
    }


def calibration(rows, p):
    result = []
    for index in range(10):
        group = (p >= index / 10) & (p < (index + 1) / 10)
        weights = rows["total"][group]
        if weights.size:
            result.append({"predicted": float(np.average(p[group], weights=weights)),
                           "observed": float(rows["correct"][group].sum() / weights.sum()),
                           "exercises": int(weights.sum())})
    return result


def gain_interval(rows, p, reference, seed=42):
    _, group = np.unique(rows["user"], return_inverse=True)
    gain = np.bincount(group, event_loss(rows, reference) - event_loss(rows, p))
    count = np.bincount(group, rows["total"])
    rng = np.random.default_rng(seed)
    boots = []
    for _ in range(500):
        sample = rng.integers(0, len(gain), len(gain))
        boots.append(gain[sample].sum() / count[sample].sum())
    return np.quantile(boots, [.025, .975]).tolist()


def split_masks(data):
    first, last = np.quantile(data["time"], [.70, .85], method="lower")
    cold = ((data["user"] // np.uint64(100)) % np.uint64(5)) == 0
    mask = data["time"] > last
    return (
        int(first), int(last), cold,
        {"train": (data["time"] <= first) & ~cold,
         "validation": (data["time"] > first) & (data["time"] <= last) & ~cold, "test": mask},
    )


def benchmark(data, description):
    first, last, cold, masks = split_masks(data)
    train, val, test = (data[masks[name]] for name in ("train", "validation", "test"))
    mask = masks["test"]
    if min(len(train), len(val), len(test)) == 0:
        raise ValueError("Chronological splits require timestamp diversity.")
    generic = fit_hlr(train, generic=True)
    hlr = fit_hlr(train)
    candidates = [fit_hlr(train, personalized=True, regularization=value) for value in (4, 16)]
    chosen = min(candidates, key=lambda model: score(val, infer_hlr(model, val))["nll"])
    x = logistic_features(train)
    logistic = LogisticRegression(max_iter=400).fit(
        np.r_[x, x], np.repeat([1, 0], len(x)),
        sample_weight=np.r_[train["correct"], train["total"] - train["correct"]])
    predictions = {
        "Population curve": infer_hlr(generic, test),
        "Logistic regression": logistic.predict_proba(logistic_features(test))[:, 1].clip(1e-7, 1-1e-7),
        "Half-life regression": infer_hlr(hlr, test),
        "Personalized HLR": infer_hlr(chosen, test),
    }
    comparison = {name: {**score(test, values), **classification_scores(test, values),
                         "calibration": calibration(test, values)}
                  for name, values in predictions.items()}
    prior = prior_sessions(data)[mask]
    bands = {"0": prior == 0, "1–5": (prior >= 1) & (prior <= 5),
             "6–20": (prior >= 6) & (prior <= 20), ">20": prior > 20}
    cold_start = {}
    for label, band in bands.items():
        cold_start[label] = {}
        for cohort, cohort_mask in {"held_out": cold[mask], "training_cohort": ~cold[mask]}.items():
            selection = band & cohort_mask
            cold_start[label][cohort] = {
                name: score(test[selection], predictions[name][selection])
                for name in ("Population curve", "Half-life regression", "Personalized HLR")
            }
    ablated = dict(chosen, user_effects={})
    result = {
        **description, "split": {"train": len(train), "validation": len(val), "test": len(test),
                                 "train_through": int(first), "validation_through": int(last),
                                 "excluded_held_out_pretest": int((~mask & cold).sum())},
        "models": comparison, "cold_start": cold_start,
        "classification_threshold": RECALL_THRESHOLD,
        "always_recall_accuracy": float(test["correct"].sum() / test["total"].sum()),
        "validation_nll": {str(m["regularization"]): score(val, infer_hlr(m, val))["nll"] for m in candidates},
        "learner_effect_ablation": score(test, infer_hlr(ablated, test)),
        "personalized_gain_nll_ci95": gain_interval(test, predictions["Personalized HLR"], predictions["Half-life regression"]),
        "regularization": chosen["regularization"],
    }
    return result, {"version": "duolingo-hlr-1", "dataset": description,
                    "population": generic, "hlr": hlr, "personalized": chosen,
                    "logistic": {"features": ["log1p_history_correct", "log1p_history_wrong", "log1p_elapsed_days"],
                                 "coef": logistic.coef_.tolist(), "intercept": logistic.intercept_.tolist()}}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("csv", type=Path)
    parser.add_argument("--sample-percent", type=int, choices=range(1, 101), default=1, metavar="1..100")
    parser.add_argument("--out", type=Path, default=Path("research/runs"))
    args = parser.parse_args()
    data, stats = read_traces(args.csv, args.sample_percent)
    with args.csv.open("rb") as source:
        checksum = hashlib.file_digest(source, "sha256").hexdigest() if hasattr(hashlib, "file_digest") else None
        if checksum is None:
            sha = hashlib.sha256()
            for chunk in iter(lambda: source.read(1024 * 1024), b""):
                sha.update(chunk)
            checksum = sha.hexdigest()
    result, model = benchmark(data, {"source": "Duolingo 2016 public learning traces",
                                    "sha256": checksum, "sample_percent": args.sample_percent,
                                    "bootstrap_seed": 42, "data_quality": stats})
    args.out.mkdir(parents=True, exist_ok=True)
    # Indices refer to the deterministic cleaned chronology described by the dataset digest.
    _, _, cold, masks = split_masks(data)
    np.savez_compressed(args.out / "splits.npz", **{
        **{f"{name}_row_ids": np.flatnonzero(mask) for name, mask in masks.items()},
        "held_out_row_ids": np.flatnonzero(cold),
    })
    for name, value in [("benchmark", result), ("model", model)]:
        (args.out / f"{name}.json").write_text(json.dumps(value, indent=2) + "\n", encoding="utf-8")
    print(json.dumps(result["split"], indent=2))


if __name__ == "__main__":
    main()
