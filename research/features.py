"""Shared pre-event feature schema and deterministic data preparation."""
import csv
import gzip
import hashlib
from collections import Counter
from functools import lru_cache

import numpy as np

SCHEMA = ["intercept", "log1p_history_correct", "log1p_history_wrong"]
DTYPE = [("user", "u8"), ("item", "u8"), ("time", "i8"), ("days", "f8"), ("seen", "i4"),
         ("good", "i4"), ("total", "i4"), ("correct", "i4")]


@lru_cache(maxsize=250_000)
def hashed(value):
    return int.from_bytes(hashlib.blake2b(value.encode(), digest_size=8).digest(), "big")


def read_traces(path, percent):
    opener = gzip.open if str(path).endswith(".gz") else open
    rows, stats, keys = [], Counter(), set()
    with opener(path, "rt", encoding="utf-8", newline="") as source:
        for record in csv.DictReader(source):
            stats["raw_rows"] += 1
            if not record.get("user_id") or not record.get("lexeme_id"):
                stats["invalid_id_rows"] += 1
                continue
            user = hashed(record["user_id"])
            if user % 100 >= percent:
                continue
            try:
                item = hashed(record["lexeme_id"])
                at, gap, seen, good, total, correct = (int(record[key]) for key in
                    ["timestamp", "delta", "history_seen", "history_correct", "session_seen", "session_correct"])
                label = float(record["p_recall"])
                if not (at > 0 and gap >= 0 and 0 <= good <= seen and 0 <= correct <= total
                        and total > 0 and 0 <= label <= 1 and abs(correct / total - label) <= .015):
                    raise ValueError("Invalid review counts or target")
            except (TypeError, ValueError, KeyError):
                stats["invalid_sampled_rows"] += 1
                continue
            key = (user, item, at, gap, seen, good, total, correct)
            if key in keys:
                stats["duplicates"] += 1
                continue
            keys.add(key)
            rows.append((user, item, at, gap / 86400, seen, good, total, correct))
    data = np.sort(np.array(rows, dtype=DTYPE), order=["time", "user", "item"])
    if len(data) < 100:
        raise ValueError("Too few valid sampled rows for a chronological benchmark.")
    summary = {
        "raw_rows": stats["raw_rows"],
        "invalid_id_rows": stats["invalid_id_rows"],
        "invalid_sampled_rows": stats["invalid_sampled_rows"],
        "duplicates": stats["duplicates"],
        "sample_rows": len(data),
        "learners": len(np.unique(data["user"])),
        "lexemes": len(np.unique(data["item"])),
        "from_timestamp": int(data["time"][0]),
        "through_timestamp": int(data["time"][-1]),
        "elapsed_days_quantiles_25_50_75": np.quantile(data["days"], [.25, .5, .75]).tolist(),
        "mean_event_recall": float(np.mean(data["correct"] / data["total"])),
        "exercise_weighted_recall": float(data["correct"].sum() / data["total"].sum()),
    }
    return data, summary


def history_features(rows):
    return np.column_stack([np.ones(len(rows)), np.log1p(rows["good"]), np.log1p(rows["seen"] - rows["good"])])


def logistic_features(rows):
    return np.column_stack([history_features(rows)[:, 1:], np.log1p(rows["days"])])


def prior_sessions(rows):
    counts, times = {}, {}
    out = []
    for user, at in zip(rows["user"], rows["time"]):
        if user not in counts:
            counts[user], times[user] = 0, at
        elif times[user] != at:
            counts[user] += 1
            times[user] = at
        out.append(counts[user])
    return np.asarray(out)
