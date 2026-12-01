import numpy as np

from research.features import DTYPE, history_features, prior_sessions
from research.simulate import compare
from research.train import classification_scores, fit_hlr, infer_hlr, score


def test_features_do_not_include_current_session():
    rows = np.array([(1, 1, 100, .5, 4, 2, 6, 5), (1, 2, 100, .2, 1, 1, 3, 1),
                     (1, 1, 200, 1, 10, 7, 12, 2)], dtype=DTYPE)
    changed = rows.copy()
    changed["correct"] = 0
    assert np.allclose(history_features(rows), history_features(changed))
    assert prior_sessions(rows).tolist() == [0, 0, 1]


def test_artifact_inference_has_unseen_id_fallback():
    rows = np.array([(i % 3, i % 4, i, i / 12 + .1, 10, 7, 10, max(1, 9 - i // 4))
                     for i in range(30)], dtype=DTYPE)
    model = fit_hlr(rows, personalized=True)
    unseen = rows.copy()
    unseen["user"] = 777
    unseen["item"] = 888
    predicted = infer_hlr(model, unseen)
    assert np.all((predicted > 0) & (predicted < 1))
    assert score(unseen, predicted)["nll"] > 0


def test_classification_counts_individual_outcomes_in_each_event():
    rows = np.array([(1, 1, 100, .5, 4, 2, 6, 5), (1, 2, 100, .2, 1, 1, 3, 1)], dtype=DTYPE)
    result = classification_scores(rows, np.array([.50, .49]))
    assert result["confusion_matrix"] == {
        "true_positive": 5, "false_positive": 1, "false_negative": 1, "true_negative": 2,
    }
    assert result["accuracy"] == 7 / 9


def test_simulation_uses_equal_time_and_reproduces():
    result = compare(seeds=3, days=5)
    assert result == compare(seeds=3, days=5)
    assert len(result["rows"]) == 45
    assert all(row["minutes"] == row["budget"] * 5 and 0 < row["retained"] <= 40 for row in result["rows"])
