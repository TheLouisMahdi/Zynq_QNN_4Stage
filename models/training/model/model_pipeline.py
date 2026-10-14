from __future__ import annotations

from pathlib import Path as _LayoutPath
import sys as _LayoutSys
_PROJECT_ROOT = next(p for p in _LayoutPath(__file__).resolve().parents if (p / "code/01_host").is_dir())
_LayoutSys.path[:0] = [str(_PROJECT_ROOT / "code/01_host"), str(_PROJECT_ROOT / "models/training")]

import argparse
import csv
import hashlib
import json
import random
import sys
from dataclasses import dataclass
from pathlib import Path
from typing import Iterable, Sequence

import numpy as np

from model.metrics import classification_metrics, write_metrics_bundle

try:
    import torch
    from torch import nn
    from torch.utils.data import DataLoader, Dataset
except ImportError as exc:  # delayed, clearer failure for host-only protocol tests
    torch = None
    nn = object
    Dataset = object
    DataLoader = object
    _TORCH_ERROR = exc
else:
    _TORCH_ERROR = None

CLASSES = ["alert", "low_vigilant", "drowsy"]
OUTPUT_LOGIT_SCALE = 1.0 / 32.0


class TinyFatigueCNN(nn.Module if torch else object):
    def __init__(self):
        if torch is None:
            raise RuntimeError("PyTorch is required") from _TORCH_ERROR
        super().__init__()
        self.features = nn.Sequential(
            nn.Conv2d(3, 16, 3, padding=1), nn.ReLU(), nn.MaxPool2d(2),
            nn.Conv2d(16, 32, 3, padding=1), nn.ReLU(), nn.MaxPool2d(2),
            nn.Conv2d(32, 64, 3, padding=1), nn.ReLU(), nn.MaxPool2d(2),
        )
        self.gap = nn.AdaptiveAvgPool2d(1)
        self.fc = nn.Linear(64, 3)

    def forward(self, x):
        x = self.features(x)
        return self.fc(self.gap(x).flatten(1))


@dataclass(frozen=True)
class Record:
    path: str
    label: int
    subject: str


def load_index(csv_path: str | Path) -> list[Record]:
    csv_path = Path(csv_path).resolve()
    with csv_path.open(newline="", encoding="utf-8") as f:
        rows = list(csv.DictReader(f))
    required = {"path", "label", "subject"}
    if rows and not required.issubset(rows[0]):
        raise ValueError(f"dataset index requires columns: {sorted(required)}")
    out = []
    seen_paths = set()
    for row in rows:
        path = Path(row["path"])
        if not path.is_absolute():
            path = csv_path.parent / path
        path = path.resolve()
        label = int(row["label"])
        subject = str(row["subject"]).strip()
        if label not in range(len(CLASSES)):
            raise ValueError(f"invalid label {label} for {path}")
        if not subject:
            raise ValueError(f"empty subject for {path}")
        if path in seen_paths:
            raise ValueError(f"duplicate sample path: {path}")
        seen_paths.add(path)
        out.append(Record(str(path), label, subject))
    if not out:
        raise ValueError("dataset index is empty")
    return out


def subject_independent_folds(records: Iterable[Record], folds: int = 5) -> list[list[str]]:
    subjects = sorted({r.subject for r in records})
    if folds < 3:
        raise ValueError("at least three folds are required for train/validation/test")
    if len(subjects) < folds:
        raise ValueError(f"{len(subjects)} subjects cannot populate {folds} folds")
    return [subjects[i::folds] for i in range(folds)]


def split_records(records: list[Record], test_fold: int = 0, val_fold: int = 1, folds: int = 5):
    groups = subject_independent_folds(records, folds)
    if test_fold == val_fold or not (0 <= test_fold < folds and 0 <= val_fold < folds):
        raise ValueError("test and validation folds must be distinct valid indices")
    test_s, val_s = set(groups[test_fold]), set(groups[val_fold])
    train, val, test = [], [], []
    for r in records:
        (test if r.subject in test_s else val if r.subject in val_s else train).append(r)
    if not train or not val or not test:
        raise ValueError("subject split produced an empty train, validation, or test partition")
    train_s = {r.subject for r in train}
    if train_s & val_s or train_s & test_s or val_s & test_s:
        raise AssertionError("subject leakage detected")
    return train, val, test


class IndexedImageDataset(Dataset if torch else object):
    def __init__(self, records: list[Record], size: int = 64):
        if torch is None:
            raise RuntimeError("PyTorch is required") from _TORCH_ERROR
        import cv2
        self.records, self.size, self.cv2 = records, size, cv2

    def __len__(self):
        return len(self.records)

    def __getitem__(self, index):
        r = self.records[index]
        image = self.cv2.imread(r.path, self.cv2.IMREAD_COLOR)
        if image is None:
            raise FileNotFoundError(r.path)
        image = self.cv2.cvtColor(image, self.cv2.COLOR_BGR2RGB)
        image = self.cv2.resize(image, (self.size, self.size), interpolation=self.cv2.INTER_AREA)
        x = torch.from_numpy(image.copy()).permute(2, 0, 1).float() / 127.5 - 1.0
        return x, r.label


def set_reproducible(seed: int) -> None:
    random.seed(seed)
    np.random.seed(seed)
    if torch is not None:
        torch.manual_seed(seed)
        if torch.cuda.is_available():
            torch.cuda.manual_seed_all(seed)
        torch.backends.cudnn.deterministic = True
        torch.backends.cudnn.benchmark = False


def _resolve_device(requested: str):
    if requested == "auto":
        return torch.device("cuda" if torch.cuda.is_available() else "cpu")
    device = torch.device(requested)
    if device.type == "cuda" and not torch.cuda.is_available():
        raise RuntimeError("CUDA was requested but is unavailable")
    return device


def predict_float(model, loader, device="cpu") -> tuple[list[int], list[int]]:
    model.eval()
    truth, predicted = [], []
    with torch.no_grad():
        for x, y in loader:
            pred = model(x.to(device)).argmax(1).cpu()
            truth.extend(int(v) for v in y.tolist())
            predicted.extend(int(v) for v in pred.tolist())
    return truth, predicted


def evaluate(model, loader, device="cpu") -> float:
    truth, predicted = predict_float(model, loader, device)
    return classification_metrics(truth, predicted, CLASSES)["accuracy"]


def _dataset_digest(records: Sequence[Record]) -> str:
    canonical = "\n".join(f"{r.subject}\t{r.label}\t{Path(r.path).as_posix()}" for r in records)
    return hashlib.sha256(canonical.encode("utf-8")).hexdigest()


def _split_description(train: Sequence[Record], val: Sequence[Record], test: Sequence[Record]) -> dict:
    def describe(items: Sequence[Record]) -> dict:
        counts = [sum(r.label == i for r in items) for i in range(len(CLASSES))]
        return {
            "samples": len(items),
            "subjects": sorted({r.subject for r in items}),
            "class_counts": dict(zip(CLASSES, counts)),
        }
    result = {"train": describe(train), "validation": describe(val), "test": describe(test)}
    sets = [set(result[key]["subjects"]) for key in ("train", "validation", "test")]
    result["subject_leakage"] = bool((sets[0] & sets[1]) or (sets[0] & sets[2]) or (sets[1] & sets[2]))
    return result


def _class_weights(records: Sequence[Record]):
    counts = np.bincount([r.label for r in records], minlength=len(CLASSES)).astype(np.float64)
    if np.any(counts == 0):
        missing = [CLASSES[i] for i, value in enumerate(counts) if value == 0]
        raise ValueError(f"training split has no samples for: {missing}")
    weights = counts.sum() / (len(CLASSES) * counts)
    return torch.tensor(weights, dtype=torch.float32)


def calibrate_activation_scales(model, loader, device="cpu", percentile: float = 99.9,
                                max_batches: int | None = 32, sample_limit: int = 250_000) -> list[float]:
    """Calibrate the four per-tensor activation scales used by the fixed accelerator."""
    if not 90.0 <= percentile <= 100.0:
        raise ValueError("calibration percentile must be in [90, 100]")
    if sample_limit <= 0 or (max_batches is not None and max_batches <= 0):
        raise ValueError("calibration budgets must be positive")
    samples: list[list[np.ndarray]] = [[] for _ in range(4)]
    keys = [np.empty(0) for _ in range(4)]
    rng = np.random.default_rng(0)
    per_batch = max(1, sample_limit // (max_batches or 32))
    batch_count = sample_count = 0

    def hook(index: int):
        def collect(_module, _inputs, output):
            values = output.detach().abs().reshape(-1).cpu().numpy()
            if values.size == 0:
                return
            # Sample every batch, including later subjects. Random priorities bound
            # memory even when max_batches=None; the first batch cannot fill it.
            take = min(per_batch, values.size)
            positions = rng.choice(values.size, take, replace=False)
            previous = samples[index][0] if samples[index] else np.empty(0, dtype=np.float32)
            merged = np.concatenate((previous, values[positions].astype(np.float32)))
            priorities = np.concatenate((keys[index], rng.random(take)))
            keep = np.argsort(priorities)[:sample_limit]
            samples[index] = [merged[keep]]
            keys[index] = priorities[keep]
        return collect

    handles = [
        model.features[1].register_forward_hook(hook(0)),
        model.features[4].register_forward_hook(hook(1)),
        model.features[7].register_forward_hook(hook(2)),
        model.fc.register_forward_hook(hook(3)),
    ]
    model.eval()
    try:
        with torch.no_grad():
            for batch_index, (x, _y) in enumerate(loader):
                if max_batches is not None and batch_index >= max_batches:
                    break
                model(x.to(device))
                batch_count += 1
                sample_count += len(x)
    finally:
        for handle in handles:
            handle.remove()
    scales = []
    model._zqnn_calibration_stats = {'batches': batch_count, 'samples': sample_count,
        'activation_values_retained': [len(chunks[0]) if chunks else 0 for chunks in samples],
        'sampling': 'seeded per-batch random subsets with bounded priority reservoir', 'sampling_seed': 0}
    for index, chunks in enumerate(samples):
        if not chunks:
            raise ValueError(f"no calibration samples collected for activation {index}")
        limit = float(np.percentile(np.concatenate(chunks), percentile))
        scales.append(max(limit / 127.0, 1e-8))
    return scales


def _load_rgb_u8(record: Record, size: int = 64) -> np.ndarray:
    import cv2
    image = cv2.imread(record.path, cv2.IMREAD_COLOR)
    if image is None:
        raise FileNotFoundError(record.path)
    image = cv2.cvtColor(image, cv2.COLOR_BGR2RGB)
    return cv2.resize(image, (size, size), interpolation=cv2.INTER_AREA)


def evaluate_int8(records: Sequence[Record], manifest_path: str | Path) -> tuple[dict, list[int]]:
    from golden.golden_int8 import run_manifest
    truth, predicted = [], []
    for record in records:
        logits = run_manifest(_load_rgb_u8(record), manifest_path)
        truth.append(record.label)
        predicted.append(int(np.argmax(logits)))
    return classification_metrics(truth, predicted, CLASSES), predicted


def train_float(index_csv: str | Path, output: str | Path, epochs: int = 30, batch_size: int = 64,
                test_fold: int = 0, val_fold: int = 1, folds: int = 5, seed: int = 2026,
                device: str = "auto", patience: int = 7, report_dir: str | Path | None = None,
                export_dir: str | Path | None = None, calibration_percentile: float = 99.9,
                config_version: int | None = None,
                application_metrics_output: str | Path | None = None):
    if torch is None:
        raise RuntimeError("PyTorch is required") from _TORCH_ERROR
    if epochs <= 0 or batch_size <= 0 or patience <= 0:
        raise ValueError("epochs, batch size, and patience must be positive")
    set_reproducible(seed)
    device_obj = _resolve_device(device)
    records = load_index(index_csv)
    train_r, val_r, test_r = split_records(records, test_fold, val_fold, folds)
    generator = torch.Generator().manual_seed(seed)
    train_loader = DataLoader(IndexedImageDataset(train_r), batch_size=batch_size, shuffle=True,
                              generator=generator)
    val_loader = DataLoader(IndexedImageDataset(val_r), batch_size=batch_size)
    test_loader = DataLoader(IndexedImageDataset(test_r), batch_size=batch_size)
    calibration_loader = DataLoader(IndexedImageDataset(train_r), batch_size=batch_size, shuffle=True,
                                    generator=torch.Generator().manual_seed(seed + 1))
    model = TinyFatigueCNN().to(device_obj)
    opt = torch.optim.Adam(model.parameters(), lr=1e-3)
    loss_fn = nn.CrossEntropyLoss(weight=_class_weights(train_r).to(device_obj))
    best = -1.0
    stale_epochs = 0
    history = []
    output = Path(output)
    output.parent.mkdir(parents=True, exist_ok=True)
    report_path = Path(report_dir) if report_dir else output.with_suffix("").parent / f"{output.stem}_reports"
    report_path.mkdir(parents=True, exist_ok=True)
    split_info = _split_description(train_r, val_r, test_r)
    split_info.update({
        "folds": folds, "test_fold": test_fold, "validation_fold": val_fold,
        "dataset_index_sha256": _dataset_digest(records),
    })
    (report_path / "split_manifest.json").write_text(json.dumps(split_info, indent=2) + "\n", encoding="utf-8")
    for epoch in range(epochs):
        model.train()
        epoch_loss = 0.0
        seen = 0
        for x, y in train_loader:
            x, y = x.to(device_obj), y.to(device_obj)
            opt.zero_grad(set_to_none=True)
            loss = loss_fn(model(x), y)
            loss.backward()
            opt.step()
            epoch_loss += float(loss.detach().cpu()) * len(y)
            seen += len(y)
        val_truth, val_pred = predict_float(model, val_loader, device_obj)
        val_metrics = classification_metrics(val_truth, val_pred, CLASSES)
        score = val_metrics["macro_f1"]
        row = {"epoch": epoch + 1, "train_loss": epoch_loss / max(seen, 1),
               "val_accuracy": val_metrics["accuracy"], "val_macro_f1": score}
        history.append(row)
        print(f"epoch={epoch + 1} train_loss={row['train_loss']:.6f} "
              f"val_accuracy={row['val_accuracy']:.4f} val_macro_f1={score:.4f}")
        if score > best:
            best = score
            stale_epochs = 0
            torch.save({
                "model": model.state_dict(), "classes": CLASSES, "architecture": "TinyFatigueCNN-v1",
                "seed": seed, "folds": folds, "test_fold": test_fold, "validation_fold": val_fold,
                "best_validation_macro_f1": best,
            }, output)
        else:
            stale_epochs += 1
            if stale_epochs >= patience:
                print(f"early_stop epoch={epoch + 1} patience={patience}")
                break

    with (report_path / "training_history.csv").open("w", newline="", encoding="utf-8") as f:
        writer = csv.DictWriter(f, fieldnames=["epoch", "train_loss", "val_accuracy", "val_macro_f1"])
        writer.writeheader(); writer.writerows(history)
    checkpoint = torch.load(output, map_location=device_obj, weights_only=False)
    model.load_state_dict(checkpoint["model"])
    float_truth, float_pred = predict_float(model, test_loader, device_obj)
    float_metrics = classification_metrics(float_truth, float_pred, CLASSES)
    write_metrics_bundle(float_metrics, report_path, "float_test")

    summary = {
        "status": "COMPLETE",
        "device": str(device_obj),
        "seed": seed,
        "epochs_completed": len(history),
        "best_validation_macro_f1": best,
        "float_test": float_metrics,
    }
    if export_dir is not None:
        measured_scales = calibrate_activation_scales(
            model, calibration_loader, device_obj, percentile=calibration_percentile
        )
        scales = [*measured_scales[:3], OUTPUT_LOGIT_SCALE]
        manifest, _weights = export_quantized(
            model.cpu(), export_dir, model_version=f"trained-seed{seed}", activation_scales=scales,
            calibration={"method": "percentile", "percentile": calibration_percentile,
                         **model._zqnn_calibration_stats, "source_partition": "train",
                         "measured_output_logit_scale": measured_scales[3],
                         "deployed_output_logit_scale": OUTPUT_LOGIT_SCALE},
        )
        int8_metrics, int8_pred = evaluate_int8(test_r, manifest)
        write_metrics_bundle(int8_metrics, report_path, "int8_test")
        agreement = float(np.mean(np.asarray(float_pred) == np.asarray(int8_pred))) if float_pred else 0.0
        summary.update({
            "activation_scales": scales,
            "int8_test": int8_metrics,
            "float_to_int8_accuracy_delta": int8_metrics["accuracy"] - float_metrics["accuracy"],
            "float_to_int8_macro_f1_delta": int8_metrics["macro_f1"] - float_metrics["macro_f1"],
            "float_int8_prediction_agreement": agreement,
            "manifest": str(manifest.resolve()),
        })
        if config_version is not None:
            if config_version <= 0:
                raise ValueError("config version must be positive")
            tools_dir = _PROJECT_ROOT / "fpga/source/tools"
            sys.path.insert(0, str(tools_dir))
            from pack_model import pack
            qcfg = Path(export_dir) / f"config_v{config_version}.qcfg"
            pack(manifest, qcfg, config_version)
            summary["qcfg"] = str(qcfg.resolve())
        application = {
            "status": "PASS" if int8_metrics["macro_f1"] >= 0.75 else "FAIL",
            "dataset": "user-supplied-index",
            "split": "subject-independent",
            "macro_f1": int8_metrics["macro_f1"],
            "float_macro_f1": float_metrics["macro_f1"],
            "must": 0.75,
            "target": 0.8,
            "evidence": str((report_path / "int8_test_metrics.json").resolve()),
            "manifest_sha256": hashlib.sha256(manifest.read_bytes()).hexdigest(),
            "weights_sha256": json.loads(manifest.read_text())["weights_sha256"],
            "metrics_sha256": hashlib.sha256((report_path / 'int8_test_metrics.json').read_bytes()).hexdigest(),
            "split_manifest": str((report_path / 'split_manifest.json').resolve()),
            "split_sha256": hashlib.sha256((report_path / 'split_manifest.json').read_bytes()).hexdigest(),
        }
        application_text = json.dumps(application, indent=2) + "\n"
        (report_path / "application_metrics.json").write_text(application_text, encoding="utf-8")
        if application_metrics_output is not None:
            app_output = Path(application_metrics_output)
            app_output.parent.mkdir(parents=True, exist_ok=True)
            app_output.write_text(application_text, encoding="utf-8")
    (report_path / "experiment_summary.json").write_text(json.dumps(summary, indent=2) + "\n", encoding="utf-8")
    print(f"test_records={len(test_r)} float_macro_f1={float_metrics['macro_f1']:.4f} reports={report_path}")
    return summary


def _symmetric_qweight(weight: np.ndarray) -> tuple[np.ndarray, float]:
    max_abs = float(np.max(np.abs(weight)))
    scale = max(max_abs / 127.0, 1e-12)
    scaled = weight / scale
    rounded = np.where(scaled >= 0, np.floor(scaled + 0.5), np.ceil(scaled - 0.5))
    q = np.clip(rounded, -127, 127).astype(np.int8)
    return q, scale


def _fixed_multiplier(real_scale: float, shift: int = 24) -> tuple[int, int]:
    multiplier = int(round(real_scale * (1 << shift)))
    while abs(multiplier) > 0x7FFFFFFF and shift > 0:
        shift -= 1
        multiplier = int(round(real_scale * (1 << shift)))
    return multiplier, shift


def export_quantized(model: TinyFatigueCNN, out_dir: str | Path, model_version: str = "1.0",
                     activation_scales: Sequence[float] | None = None,
                     calibration: dict | None = None,
                     fixed_weight_scales: Sequence[float] | None = None) -> tuple[Path, Path]:
    if torch is None:
        raise RuntimeError("PyTorch is required") from _TORCH_ERROR
    out = Path(out_dir)
    out.mkdir(parents=True, exist_ok=True)
    state = model.state_dict()
    names = [("conv1", "features.0"), ("conv2", "features.3"), ("conv3", "features.6"), ("fc", "fc")]
    blob = bytearray()
    layers = []
    input_scale = 1.0 / 127.0
    if activation_scales is None:
        activation_scales = [1/64, 1/64, 1/64, 1/32]
        calibration = calibration or {"method": "fixed-demo-scales", "dataset_calibrated": False}
    if len(activation_scales) != 4 or any(float(x) <= 0 for x in activation_scales):
        raise ValueError("four positive activation scales are required")
    if not np.isclose(float(activation_scales[3]), OUTPUT_LOGIT_SCALE, rtol=0.0, atol=1e-12):
        raise ValueError("final output scale must match the deployed ARM logit scale (1/32)")
    if fixed_weight_scales is not None and (len(fixed_weight_scales)!=4 or
            any(not np.isfinite(float(x)) or float(x)<=0 for x in fixed_weight_scales)):
        raise ValueError('four finite positive fixed weight scales are required')

    for idx, (name, key) in enumerate(names):
        w_float = state[f"{key}.weight"].detach().cpu().numpy()
        b_float = state[f"{key}.bias"].detach().cpu().numpy()
        if name.startswith("conv"):
            # PyTorch OIHW -> accelerator/golden OHWI
            w_float = np.transpose(w_float, (0, 2, 3, 1))
        if fixed_weight_scales is None:
            q_w, w_scale = _symmetric_qweight(w_float)
        else:
            w_scale=float(fixed_weight_scales[idx]); scaled=w_float/w_scale
            q_w=np.clip(np.where(scaled>=0,np.floor(scaled+.5),np.ceil(scaled-.5)),-127,127).astype(np.int8)
        out_scale = activation_scales[idx]
        bias_scale = input_scale * w_scale
        b_scaled = b_float / bias_scale
        rounded_bias = np.where(b_scaled >= 0, np.floor(b_scaled + 0.5), np.ceil(b_scaled - 0.5))
        if np.any(rounded_bias < np.iinfo(np.int32).min) or np.any(rounded_bias > np.iinfo(np.int32).max):
            raise OverflowError(f"{name} quantized bias exceeds int32")
        q_b = rounded_bias.astype("<i4")
        real_scale = bias_scale / out_scale
        multiplier, shift = _fixed_multiplier(real_scale)

        w_offset = len(blob); w_raw = q_w.tobytes(order="C"); blob.extend(w_raw)
        b_offset = len(blob); b_raw = q_b.tobytes(order="C"); blob.extend(b_raw)
        layer = {
            "name": name,
            "op": "fc" if name == "fc" else "conv2d",
            "weight_shape": list(q_w.shape),
            "weight": {"offset": w_offset, "size": len(w_raw)},
            "bias": {"offset": b_offset, "size": len(b_raw)},
            "quant": {"input_scale": input_scale, "weight_scale": w_scale,
                      "output_scale": out_scale, "multiplier": multiplier, "shift": shift,
                      "zero_point": 0, "rounding": "nearest_ties_away_from_zero",
                      "clamp": [-128, 127]},
            "layout": "OHWI" if name != "fc" else "OC",
            "padding": "same" if name != "fc" else "none",
        }
        layers.append(layer)
        input_scale = out_scale
        if name != "fc":
            layers.append({"name": f"{name}_pool", "op": "maxpool2x2"})

    # Golden expects explicit GAP between conv3 and FC; normalize manifest order.
    compact = []
    conv_seen = 0
    for layer in layers:
        if layer["op"] == "conv2d":
            compact.append(layer); conv_seen += 1
        elif layer["op"] == "maxpool2x2":
            # Pooling is fused after each conv in the Golden conv step.
            continue
        elif layer["op"] == "fc":
            compact.append({"name": "gap", "op": "gap"})
            compact.append(layer)

    weights_path = out / "weights.bin"
    weights_path.write_bytes(blob)
    digest = hashlib.sha256(blob).hexdigest()
    manifest = {
        "model_id": "tiny-fatigue-cnn",
        "model_version": model_version,
        "classes": CLASSES,
        "input": {"shape": [64, 64, 3], "dtype": "uint8", "pixel_format": "RGB", "layout": "HWC",
                  "quantized_dtype": "int8", "mapping": "round(((u8/255)*2-1)*127)"},
        "numeric_contract": {"weights": "int8_symmetric", "activations": "int8_symmetric",
                             "bias": "int32", "accumulator": "int32", "zero_point": 0,
                             "rounding": "nearest_ties_away_from_zero"},
        "layers": compact,
        "weights_file": "weights.bin",
        "weights_sha256": digest,
        "accelerator_compatibility": {"protocol": 1, "model_family": "tiny_cnn_v1"},
        "calibration": calibration,
    }
    manifest_path = out / "model_manifest.json"
    manifest_path.write_text(json.dumps(manifest, indent=2), encoding="utf-8")
    return manifest_path, weights_path


def main() -> None:
    p = argparse.ArgumentParser()
    sub = p.add_subparsers(dest="cmd", required=True)
    t = sub.add_parser("train")
    t.add_argument("index_csv"); t.add_argument("output")
    t.add_argument("--epochs", type=int, default=30)
    t.add_argument("--batch-size", type=int, default=64)
    t.add_argument("--folds", type=int, default=5)
    t.add_argument("--test-fold", type=int, default=0)
    t.add_argument("--val-fold", type=int, default=1)
    t.add_argument("--seed", type=int, default=2026)
    t.add_argument("--device", default="auto")
    t.add_argument("--patience", type=int, default=7)
    t.add_argument("--report-dir")
    t.add_argument("--export-dir")
    t.add_argument("--calibration-percentile", type=float, default=99.9)
    t.add_argument("--config-version", type=int)
    t.add_argument("--application-metrics-output")
    e = sub.add_parser("export-demo")
    e.add_argument("out_dir")
    args = p.parse_args()
    if args.cmd == "train":
        train_float(args.index_csv, args.output, args.epochs, args.batch_size,
                    args.test_fold, args.val_fold, args.folds, args.seed, args.device,
                    args.patience, args.report_dir, args.export_dir,
                    args.calibration_percentile, args.config_version,
                    args.application_metrics_output)
    else:
        torch.manual_seed(1)
        export_quantized(TinyFatigueCNN().eval(), args.out_dir)

if __name__ == "__main__":
    main()
