"""
Training entry point for D2 risk-level models.

Trains one of two models depending on --model:

  mlp   Current risk-level MLP from data/processed/training_dataset.csv.
        Uses patient-level (stay_id) train/val split to prevent leakage.
        Checkpoint: checkpoints/risk_level_mlp.pt

  lstm  Future risk-level LSTM (30-min horizon) from a VitalDB-style CSV.
        Uses case_id-level split. Default CSV: notebooks/models/data/processed/vitaldb_training_dataset.csv
        Checkpoint: checkpoints/risk_level_lstm_vitaldb.pt

Usage
-----
  python -m d2.models.train --model mlp
  python -m d2.models.train --model lstm
  python -m d2.models.train --model lstm --data notebooks/models/data/processed/vitaldb_training_dataset.csv
  python -m d2.models.train --model mlp --epochs 12 --batch-size 512 --val-frac 0.2
"""

from __future__ import annotations

import argparse
import json
import logging
import warnings
from dataclasses import dataclass
from pathlib import Path
from typing import Any

import numpy as np
import pandas as pd
import torch
from torch import nn
from torch.utils.data import DataLoader, TensorDataset, WeightedRandomSampler

from d2.models.model import RiskLevelLSTM, RiskLevelMLP

log = logging.getLogger(__name__)

_REPO_ROOT = Path(__file__).resolve().parents[3]
_RISK_STATUS = {0: "normal", 1: "warning", 2: "critical"}

# MLP: columns to drop from training_dataset.csv.
# resp_rate and all rr_*/resp_* columns are excluded — no respiratory sensor in hardware.
_MLP_DROP_COLS = {
    "subject_id", "stay_id", "time", "gender", "risk_level",
    "resp_rate", "resp_status",
    "rr_mean_1h", "rr_std_1h", "rr_trend",
}

# LSTM: raw vital time-series columns — resp_rate excluded (no sensor).
_LSTM_SEQ_COLS = ["heart_rate", "spo2", "temperature_c"]
_LSTM_STATIC_COLS = ["age", "sex_encoded"]
_LSTM_SEQ_LEN = 60
_LSTM_HORIZON_MIN = 30


# ---------------------------------------------------------------------------
# Shared helpers
# ---------------------------------------------------------------------------

@dataclass
class TrainResult:
    best_val_acc: float
    per_class_acc: dict[int, float]
    checkpoint_path: Path


@dataclass
class _Metrics:
    loss: float
    acc: float
    per_class_acc: dict[int, float]


@torch.no_grad()
def _evaluate(
    model: nn.Module,
    loader: DataLoader,
    criterion: nn.Module,
    n_classes: int,
    device: torch.device,
    *,
    lstm: bool = False,
) -> _Metrics:
    model.eval()
    total_loss = total = correct = 0
    per_class_total = np.zeros(n_classes, dtype=np.int64)
    per_class_correct = np.zeros(n_classes, dtype=np.int64)

    for batch in loader:
        if lstm:
            xb_seq, xb_stat, yb = (t.to(device) for t in batch)
            logits = model(xb_seq, xb_stat)
        else:
            xb, yb = batch[0].to(device), batch[1].to(device)
            logits = model(xb)

        loss = criterion(logits, yb)
        total_loss += float(loss.item()) * yb.size(0)

        pred = logits.argmax(1)
        correct += int((pred == yb).sum().item())
        total += int(yb.size(0))

        for k in range(n_classes):
            mask = yb == k
            per_class_total[k] += int(mask.sum().item())
            per_class_correct[k] += int(((pred == yb) & mask).sum().item())

    per_class_acc = {
        k: (float(per_class_correct[k]) / float(per_class_total[k]) if per_class_total[k] else 0.0)
        for k in range(n_classes)
    }
    return _Metrics(
        loss=total_loss / max(total, 1),
        acc=correct / max(total, 1),
        per_class_acc=per_class_acc,
    )


def _normalise_array(
    arr: np.ndarray,
    *,
    mean: np.ndarray | None = None,
    std: np.ndarray | None = None,
) -> tuple[np.ndarray, np.ndarray, np.ndarray]:
    """
    Compute (or reuse) mean/std from arr, replace NaNs, and z-score.
    Returns (normalised_arr, mean, std).
    """
    with warnings.catch_warnings():
        warnings.simplefilter("ignore", RuntimeWarning)
        m = np.nanmean(arr, axis=0) if mean is None else mean
        s = np.nanstd(arr, axis=0) if std is None else std

    m = np.where(np.isnan(m), 0.0, m)
    s = np.where(np.isnan(s) | (s < 1e-6), 1.0, s)

    arr = arr.copy()
    nan_mask = np.isnan(arr)
    if nan_mask.any():
        # Broadcast mean to match arr shape before indexing.
        fill = np.broadcast_to(m, arr.shape)
        arr[nan_mask] = fill[nan_mask]

    return (arr - m) / s, m, s


def _save_checkpoint(path: Path, payload: dict[str, Any]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    torch.save(payload, path)
    log.info("checkpoint saved → %s", path)


def _print_metrics(epoch: int, train_loss: float, val: _Metrics, *, prefix: str = "") -> None:
    pca = " ".join(f"cls{k}={v:.3f}" for k, v in val.per_class_acc.items())
    log.info(
        "%s epoch=%02d  train_loss=%.4f  val_loss=%.4f  val_acc=%.4f  [%s]",
        prefix, epoch, train_loss, val.loss, val.acc, pca,
    )


# ---------------------------------------------------------------------------
# MLP training
# ---------------------------------------------------------------------------

def train_mlp(args: argparse.Namespace) -> TrainResult:
    device = torch.device("cuda" if torch.cuda.is_available() else "cpu")
    log.info("MLP training on %s", device)

    csv_path = Path(args.data)
    if not csv_path.exists():
        raise FileNotFoundError(f"Dataset not found: {csv_path}")

    df = pd.read_csv(csv_path)
    target_col = "risk_level"
    feature_cols = [c for c in df.columns if c not in _MLP_DROP_COLS]

    df = df[df[target_col].notna()].copy()
    y = df[target_col].astype("int64").to_numpy()
    X = df[feature_cols].copy().apply(pd.to_numeric, errors="coerce")

    # Patient-level split by stay_id to avoid row-level leakage.
    group_col = "stay_id" if "stay_id" in df.columns else None
    if group_col:
        groups = df[group_col].to_numpy()
        unique_groups = np.unique(groups)
        np.random.shuffle(unique_groups)
        n_val = max(1, int(len(unique_groups) * args.val_frac))
        val_groups = set(unique_groups[:n_val].tolist())
        is_val = np.isin(groups, list(val_groups))
    else:
        # Stratified row split as fallback.
        is_val = np.zeros(len(y), dtype=bool)
        for k in np.unique(y):
            idxs = np.where(y == k)[0]
            np.random.shuffle(idxs)
            is_val[idxs[: int(len(idxs) * args.val_frac)]] = True

    train_idx = np.where(~is_val)[0]
    val_idx = np.where(is_val)[0]
    log.info("split: train=%d  val=%d", len(train_idx), len(val_idx))

    X_train_raw = X.iloc[train_idx].to_numpy(dtype=np.float32)
    X_val_raw = X.iloc[val_idx].to_numpy(dtype=np.float32)

    X_train_n, feat_mean, feat_std = _normalise_array(X_train_raw)
    X_val_n, _, _ = _normalise_array(X_val_raw, mean=feat_mean, std=feat_std)

    y_train = y[train_idx].astype(np.int64)
    y_val = y[val_idx].astype(np.int64)
    n_classes = int(np.max(y) + 1)

    train_ds = TensorDataset(
        torch.from_numpy(X_train_n), torch.from_numpy(y_train)
    )
    val_ds = TensorDataset(torch.from_numpy(X_val_n), torch.from_numpy(y_val))

    train_counts = np.bincount(y_train, minlength=n_classes).astype(np.float32)
    class_weights = train_counts.sum() / np.maximum(train_counts, 1.0)
    class_weights = class_weights / class_weights.mean()
    w = torch.tensor(class_weights, dtype=torch.float32, device=device)

    train_loader = DataLoader(train_ds, batch_size=args.batch_size, shuffle=True)
    val_loader = DataLoader(val_ds, batch_size=args.batch_size, shuffle=False)

    model = RiskLevelMLP(n_in=len(feature_cols), n_out=n_classes).to(device)
    criterion = nn.CrossEntropyLoss(weight=w)
    optimizer = torch.optim.AdamW(model.parameters(), lr=args.lr, weight_decay=1e-2)

    best_val_acc = -1.0
    best_state: dict[str, Any] | None = None
    best_per_class: dict[int, float] = {}

    for epoch in range(1, args.epochs + 1):
        model.train()
        running_loss = seen = 0
        for xb, yb in train_loader:
            xb, yb = xb.to(device), yb.to(device)
            optimizer.zero_grad(set_to_none=True)
            loss = criterion(model(xb), yb)
            loss.backward()
            nn.utils.clip_grad_norm_(model.parameters(), 1.0)
            optimizer.step()
            running_loss += float(loss.item()) * xb.size(0)
            seen += xb.size(0)

        val_m = _evaluate(model, val_loader, criterion, n_classes, device)
        _print_metrics(epoch, running_loss / max(seen, 1), val_m, prefix="[MLP]")

        if val_m.acc > best_val_acc:
            best_val_acc = val_m.acc
            best_per_class = val_m.per_class_acc
            best_state = {k: v.detach().cpu().clone() for k, v in model.state_dict().items()}

    if best_state:
        model.load_state_dict(best_state)

    ckpt_path = Path(args.checkpoint_dir) / "risk_level_mlp.pt"
    _save_checkpoint(
        ckpt_path,
        {
            "model_type": "mlp",
            "model": model.state_dict(),
            "feature_cols": feature_cols,
            "n_classes": n_classes,
            "feat_mean": feat_mean.astype(np.float32),
            "feat_std": feat_std.astype(np.float32),
            "best_val_acc": best_val_acc,
        },
    )
    log.info("[MLP] best_val_acc=%.4f", best_val_acc)
    return TrainResult(best_val_acc, best_per_class, ckpt_path)


# ---------------------------------------------------------------------------
# LSTM training
# ---------------------------------------------------------------------------

class _TimeSeriesDS(torch.utils.data.Dataset):
    def __init__(self, seq: np.ndarray, stat: np.ndarray, y: np.ndarray) -> None:
        self.seq = torch.from_numpy(seq).float()
        self.stat = torch.from_numpy(stat).float()
        self.y = torch.from_numpy(y).long()

    def __len__(self) -> int:
        return len(self.y)

    def __getitem__(self, idx: int) -> tuple[torch.Tensor, torch.Tensor, torch.Tensor]:
        return self.seq[idx], self.stat[idx], self.y[idx]


def _build_lstm_sequences(
    df: pd.DataFrame,
    seq_cols: list[str],
    static_cols: list[str],
    seq_len: int,
    horizon_steps: int,
) -> tuple[np.ndarray, np.ndarray, np.ndarray, np.ndarray]:
    """Slide a window of seq_len rows over each case and build (X_seq, X_stat, y, cases)."""
    case_col = "case_id" if "case_id" in df.columns else df.columns[0]
    sort_col = "t_sec" if "t_sec" in df.columns else None

    X_seq_list: list[np.ndarray] = []
    X_stat_list: list[np.ndarray] = []
    y_list: list[int] = []
    cases_list: list[Any] = []

    for case_id, grp in df.groupby(case_col, sort=False):
        if sort_col:
            grp = grp.sort_values(sort_col)
        grp = grp.reset_index(drop=True)

        # Build future label (shift by horizon_steps within the case).
        future_risk = grp["risk_level"].shift(-horizon_steps)
        grp = grp.assign(_future=future_risk).dropna(subset=["_future"]).reset_index(drop=True)
        if len(grp) < seq_len:
            continue

        v_vals = grp[seq_cols].to_numpy(dtype=np.float32)
        s_vals = grp[static_cols].to_numpy(dtype=np.float32)
        y_vals = grp["_future"].astype("int64").to_numpy()

        for i in range(seq_len - 1, len(grp)):
            X_seq_list.append(v_vals[i - (seq_len - 1): i + 1])
            X_stat_list.append(s_vals[i])
            y_list.append(int(y_vals[i]))
            cases_list.append(case_id)

    return (
        np.stack(X_seq_list),
        np.stack(X_stat_list),
        np.array(y_list, dtype=np.int64),
        np.array(cases_list),
    )


def train_lstm(args: argparse.Namespace) -> TrainResult:
    device = torch.device("cuda" if torch.cuda.is_available() else "cpu")
    log.info("LSTM training on %s", device)

    csv_path = Path(args.data)
    if not csv_path.exists():
        raise FileNotFoundError(f"Dataset not found: {csv_path}")

    df = pd.read_csv(csv_path)

    seq_cols = [c for c in _LSTM_SEQ_COLS if c in df.columns]
    static_cols = [c for c in _LSTM_STATIC_COLS if c in df.columns]
    horizon_steps = int((_LSTM_HORIZON_MIN * 60) // 60)  # 1 step = 60 s in VitalDB CSV

    # Forward-fill raw sequences per case before windowing.
    case_col = "case_id" if "case_id" in df.columns else df.columns[0]
    df[seq_cols] = df.groupby(case_col)[seq_cols].ffill().fillna(0.0)
    df[static_cols] = df[static_cols].fillna(0.0)

    log.info("building %d-step sequences (horizon=%d steps)…", _LSTM_SEQ_LEN, horizon_steps)
    X_seq, X_stat, y, cases = _build_lstm_sequences(
        df, seq_cols, static_cols, _LSTM_SEQ_LEN, horizon_steps
    )
    n_classes = int(np.max(y) + 1)
    log.info("built %d sequences  n_classes=%d", len(y), n_classes)

    # Case-level split to prevent leakage.
    unique_cases = np.unique(cases)
    np.random.shuffle(unique_cases)
    n_val = max(1, int(len(unique_cases) * args.val_frac))
    val_cases = set(unique_cases[:n_val].tolist())
    is_val = np.isin(cases, list(val_cases))
    train_idx = np.where(~is_val)[0]
    val_idx = np.where(is_val)[0]
    log.info("split: train=%d  val=%d", len(train_idx), len(val_idx))

    X_train_seq_raw = X_seq[train_idx]
    X_val_seq_raw = X_seq[val_idx]
    X_train_stat_raw = X_stat[train_idx]
    X_val_stat_raw = X_stat[val_idx]
    y_train = y[train_idx]
    y_val = y[val_idx]

    # Normalise over (batch, time) axes for sequences.
    with warnings.catch_warnings():
        warnings.simplefilter("ignore", RuntimeWarning)
        seq_mean = np.nanmean(X_train_seq_raw, axis=(0, 1))
        seq_std = np.nanstd(X_train_seq_raw, axis=(0, 1))
        stat_mean = np.nanmean(X_train_stat_raw, axis=0)
        stat_std = np.nanstd(X_train_stat_raw, axis=0)

    seq_mean = np.where(np.isnan(seq_mean), 0.0, seq_mean)
    seq_std = np.where(np.isnan(seq_std) | (seq_std < 1e-6), 1.0, seq_std)
    stat_mean = np.where(np.isnan(stat_mean), 0.0, stat_mean)
    stat_std = np.where(np.isnan(stat_std) | (stat_std < 1e-6), 1.0, stat_std)

    X_train_seq_n = (X_train_seq_raw - seq_mean) / seq_std
    X_val_seq_n = (X_val_seq_raw - seq_mean) / seq_std
    X_train_stat_n = (X_train_stat_raw - stat_mean) / stat_std
    X_val_stat_n = (X_val_stat_raw - stat_mean) / stat_std

    # Weighted sampler for class imbalance.
    train_counts = np.bincount(y_train, minlength=n_classes).astype(np.float64)
    sample_weights = (1.0 / np.maximum(train_counts, 1.0))[y_train]
    sampler = WeightedRandomSampler(
        weights=sample_weights, num_samples=len(sample_weights), replacement=True
    )

    train_ds = _TimeSeriesDS(X_train_seq_n, X_train_stat_n, y_train)
    val_ds = _TimeSeriesDS(X_val_seq_n, X_val_stat_n, y_val)
    train_loader = DataLoader(train_ds, batch_size=args.batch_size, sampler=sampler)
    val_loader = DataLoader(val_ds, batch_size=args.batch_size, shuffle=False)

    model = RiskLevelLSTM(
        n_seq_features=len(seq_cols),
        n_stat_features=len(static_cols),
        n_out=n_classes,
    ).to(device)
    criterion = nn.CrossEntropyLoss()
    optimizer = torch.optim.AdamW(model.parameters(), lr=args.lr, weight_decay=1e-2)

    best_val_acc = -1.0
    best_state: dict[str, Any] | None = None
    best_per_class: dict[int, float] = {}

    for epoch in range(1, args.epochs + 1):
        model.train()
        running_loss = seen = 0
        for xb_seq, xb_stat, yb in train_loader:
            xb_seq, xb_stat, yb = xb_seq.to(device), xb_stat.to(device), yb.to(device)
            optimizer.zero_grad(set_to_none=True)
            loss = criterion(model(xb_seq, xb_stat), yb)
            loss.backward()
            nn.utils.clip_grad_norm_(model.parameters(), 1.0)
            optimizer.step()
            running_loss += float(loss.item()) * yb.size(0)
            seen += yb.size(0)

        val_m = _evaluate(model, val_loader, criterion, n_classes, device, lstm=True)
        _print_metrics(epoch, running_loss / max(seen, 1), val_m, prefix="[LSTM]")

        if val_m.acc > best_val_acc:
            best_val_acc = val_m.acc
            best_per_class = val_m.per_class_acc
            best_state = {k: v.detach().cpu().clone() for k, v in model.state_dict().items()}

    if best_state:
        model.load_state_dict(best_state)

    ckpt_path = Path(args.checkpoint_dir) / "risk_level_lstm_vitaldb.pt"
    _save_checkpoint(
        ckpt_path,
        {
            "model_type": "lstm",
            "model": model.state_dict(),
            "seq_cols": seq_cols,
            "static_cols": static_cols,
            "n_classes": n_classes,
            "seq_mean": seq_mean.astype(np.float32),
            "seq_std": seq_std.astype(np.float32),
            "stat_mean": stat_mean.astype(np.float32),
            "stat_std": stat_std.astype(np.float32),
            "seq_len": _LSTM_SEQ_LEN,
            "horizon_min": _LSTM_HORIZON_MIN,
            "best_val_acc": best_val_acc,
        },
    )
    log.info("[LSTM] best_val_acc=%.4f", best_val_acc)
    return TrainResult(best_val_acc, best_per_class, ckpt_path)


# ---------------------------------------------------------------------------
# CLI entry point
# ---------------------------------------------------------------------------

def main() -> None:
    logging.basicConfig(
        level=logging.INFO,
        format="%(asctime)s [%(levelname)s] %(name)s — %(message)s",
    )

    parser = argparse.ArgumentParser(description="Train D2 risk-level models.")
    parser.add_argument(
        "--model",
        choices=["mlp", "lstm"],
        default="mlp",
        help="Which model to train (default: mlp).",
    )
    parser.add_argument(
        "--data",
        default=None,
        help=(
            "Path to the training CSV. "
            "Default for mlp: data/processed/training_dataset.csv. "
            "Default for lstm: notebooks/models/data/processed/vitaldb_training_dataset.csv."
        ),
    )
    parser.add_argument(
        "--checkpoint-dir",
        default=str(_REPO_ROOT / "checkpoints"),
        help="Directory to write the checkpoint into.",
    )
    parser.add_argument("--epochs", type=int, default=8)
    parser.add_argument("--batch-size", type=int, default=256)
    parser.add_argument("--lr", type=float, default=1e-3)
    parser.add_argument("--val-frac", type=float, default=0.2)
    parser.add_argument("--seed", type=int, default=0)
    args = parser.parse_args()

    if args.data is None:
        if args.model == "mlp":
            args.data = str(_REPO_ROOT / "data" / "processed" / "training_dataset.csv")
        else:
            args.data = str(
                _REPO_ROOT
                / "notebooks"
                / "models"
                / "data"
                / "processed"
                / "vitaldb_training_dataset.csv"
            )

    torch.manual_seed(args.seed)
    np.random.seed(args.seed)

    if args.model == "mlp":
        result = train_mlp(args)
    else:
        result = train_lstm(args)

    summary = {
        "model": args.model,
        "checkpoint": str(result.checkpoint_path),
        "best_val_acc": result.best_val_acc,
        "per_class_acc": result.per_class_acc,
    }
    print(json.dumps(summary, indent=2))


if __name__ == "__main__":
    main()
