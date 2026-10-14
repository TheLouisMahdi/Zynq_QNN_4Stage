from __future__ import annotations

from pathlib import Path as _LayoutPath
import sys as _LayoutSys
_PROJECT_ROOT = next(p for p in _LayoutPath(__file__).resolve().parents if (p / "code/01_host").is_dir())
_LayoutSys.path[:0] = [str(_PROJECT_ROOT / "code/01_host"), str(_PROJECT_ROOT / "models/training")]

import csv
import json
from pathlib import Path
from typing import Sequence

import numpy as np


def classification_metrics(
    y_true: Sequence[int] | np.ndarray,
    y_pred: Sequence[int] | np.ndarray,
    class_names: Sequence[str],
) -> dict:
    """Return dependency-free, JSON-serializable multiclass metrics."""
    truth = np.asarray(y_true, dtype=np.int64).reshape(-1)
    pred = np.asarray(y_pred, dtype=np.int64).reshape(-1)
    n_classes = len(class_names)
    if truth.size != pred.size:
        raise ValueError("y_true and y_pred must have equal length")
    if not n_classes:
        raise ValueError("at least one class is required")
    if truth.size and (
        truth.min() < 0 or pred.min() < 0 or
        truth.max() >= n_classes or pred.max() >= n_classes
    ):
        raise ValueError("class index outside class_names")

    matrix = np.zeros((n_classes, n_classes), dtype=np.int64)
    np.add.at(matrix, (truth, pred), 1)
    per_class = []
    precisions, recalls, f1s, supports = [], [], [], []
    for idx, name in enumerate(class_names):
        tp = int(matrix[idx, idx])
        fp = int(matrix[:, idx].sum() - tp)
        fn = int(matrix[idx, :].sum() - tp)
        support = int(matrix[idx, :].sum())
        precision = tp / (tp + fp) if tp + fp else 0.0
        recall = tp / (tp + fn) if tp + fn else 0.0
        f1 = 2.0 * precision * recall / (precision + recall) if precision + recall else 0.0
        per_class.append({
            "class_id": idx,
            "class_name": str(name),
            "precision": precision,
            "recall": recall,
            "f1": f1,
            "support": support,
        })
        precisions.append(precision)
        recalls.append(recall)
        f1s.append(f1)
        supports.append(support)

    total = int(truth.size)
    weights = np.asarray(supports, dtype=np.float64)
    weighted_f1 = float(np.dot(weights, f1s) / weights.sum()) if weights.sum() else 0.0
    return {
        "samples": total,
        "accuracy": float(np.trace(matrix) / total) if total else 0.0,
        "macro_precision": float(np.mean(precisions)),
        "macro_recall": float(np.mean(recalls)),
        "macro_f1": float(np.mean(f1s)),
        "balanced_accuracy": float(np.mean(recalls)),
        "weighted_f1": weighted_f1,
        "confusion_matrix": matrix.tolist(),
        "class_names": [str(x) for x in class_names],
        "per_class": per_class,
    }


def write_metrics_bundle(metrics: dict, output_dir: str | Path, prefix: str) -> None:
    out = Path(output_dir)
    out.mkdir(parents=True, exist_ok=True)
    (out / f"{prefix}_metrics.json").write_text(
        json.dumps(metrics, indent=2) + "\n", encoding="utf-8"
    )
    names = metrics["class_names"]
    with (out / f"{prefix}_confusion_matrix.csv").open("w", newline="", encoding="utf-8") as f:
        writer = csv.writer(f)
        writer.writerow(["actual\\predicted", *names])
        for name, row in zip(names, metrics["confusion_matrix"]):
            writer.writerow([name, *row])
    with (out / f"{prefix}_per_class.csv").open("w", newline="", encoding="utf-8") as f:
        fields = ["class_id", "class_name", "precision", "recall", "f1", "support"]
        writer = csv.DictWriter(f, fieldnames=fields)
        writer.writeheader()
        writer.writerows(metrics["per_class"])
