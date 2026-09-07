"""Self-check for run_eval.metrics(). Run: python eval/test_metrics.py

Deliberately not pytest -- one file, one command, no fixtures.
"""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent))
from run_eval import metrics  # noqa: E402

LABELS = ["A", "B", "C"]


def rec(true, ranked, score):
    return {"true": true, "ranked": ranked, "max_score": score}


def test_perfect():
    m = metrics(LABELS, [rec("A", ["A", "B", "C"], 0.9), rec("B", ["B", "A", "C"], 0.8)])
    assert m["top1_accuracy"] == 1.0
    assert m["top3_accuracy"] == 1.0
    assert m["per_class"]["A"]["f1"] == 1.0
    assert m["per_class"]["C"] == {"precision": 0.0, "recall": 0.0, "f1": 0.0,
                                   "support": 0, "predicted": 0}


def test_confusion_orientation():
    # One A misread as B: the count belongs at [true=A][pred=B], not the transpose.
    m = metrics(LABELS, [rec("A", ["B", "A", "C"], 0.5)])
    cm = m["confusion_matrix"]["rows_true_cols_pred"]
    assert cm[0][1] == 1 and cm[1][0] == 0
    assert m["per_class"]["A"]["recall"] == 0.0
    assert m["per_class"]["B"]["precision"] == 0.0  # predicted once, never correct


def test_top3_is_not_top1():
    # True label ranked 2nd: misses top-1, makes top-3.
    m = metrics(LABELS, [rec("A", ["B", "A", "C"], 0.4)])
    assert m["top1_accuracy"] == 0.0 and m["top3_accuracy"] == 1.0


def test_baselines_and_score_stats():
    recs = [rec("A", ["A", "B", "C"], 0.6), rec("A", ["A", "B", "C"], 0.4),
            rec("B", ["A", "B", "C"], 0.5)]
    m = metrics(LABELS, recs)
    assert abs(m["baseline_random"] - 1 / 3) < 1e-9
    assert abs(m["baseline_majority"] - 2 / 3) < 1e-9  # A is 2 of 3
    assert abs(m["mean_max_softmax"] - 0.5) < 1e-9
    assert m["stdev_max_softmax"] > 0
    # A: 2 correct out of 3 predictions -> precision 2/3, recall 1.0
    assert abs(m["per_class"]["A"]["precision"] - 2 / 3) < 1e-9
    assert m["per_class"]["A"]["recall"] == 1.0


if __name__ == "__main__":
    for name, fn in sorted(globals().items()):
        if name.startswith("test_"):
            fn()
            print("ok  " + name)
    print("all passed")
