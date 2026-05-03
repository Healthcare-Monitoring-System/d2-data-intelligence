"""
PyTorch model definitions for D2 risk scoring.

Two models:
  - RiskLevelMLP   : predicts *current* risk level (0/1/2) from a flat feature row.
  - RiskLevelLSTM  : predicts *future* risk level 30 min ahead from a 60-step vital-sign sequence.
"""

from __future__ import annotations

import torch
from torch import nn


class RiskLevelMLP(nn.Module):
    """
    Baseline MLP for current risk-level classification (0 = low, 1 = medium, 2 = high).

    Input : flat feature vector built by d2.features.vitals_window.build_feature_row
            and normalised with the training-set mean / std stored in the checkpoint.
    Output: logits of shape (batch, n_out); apply softmax for probabilities.
    """

    def __init__(self, n_in: int, n_out: int) -> None:
        super().__init__()
        self.net = nn.Sequential(
            nn.Linear(n_in, 128),
            nn.ReLU(),
            nn.BatchNorm1d(128),
            nn.Dropout(p=0.2),
            nn.Linear(128, 64),
            nn.ReLU(),
            nn.BatchNorm1d(64),
            nn.Dropout(p=0.2),
            nn.Linear(64, n_out),
        )

    def forward(self, x: torch.Tensor) -> torch.Tensor:
        return self.net(x)


class RiskLevelLSTM(nn.Module):
    """
    2-layer LSTM for *future* risk-level prediction (30-minute horizon).

    Inputs
    ------
    x_seq  : (batch, seq_len, n_seq_features)
        Time-series of raw vitals (heart_rate, spo2, temperature_c, resp_rate),
        normalised with per-feature mean/std from training.
    x_stat : (batch, n_stat_features)
        Static patient features (age, sex_encoded), normalised.

    Output : logits of shape (batch, n_out).
    """

    def __init__(self, n_seq_features: int, n_stat_features: int, n_out: int) -> None:
        super().__init__()
        self.lstm = nn.LSTM(
            input_size=n_seq_features,
            hidden_size=64,
            num_layers=2,
            batch_first=True,
            dropout=0.2,
        )
        self.fc1 = nn.Linear(64 + n_stat_features, 64)
        self.fc2 = nn.Linear(64, n_out)
        self.relu = nn.ReLU()
        self.dropout = nn.Dropout(0.2)

    def forward(self, x_seq: torch.Tensor, x_stat: torch.Tensor) -> torch.Tensor:
        lstm_out, _ = self.lstm(x_seq)
        last_out = lstm_out[:, -1, :]
        x = torch.cat([last_out, x_stat], dim=1)
        x = self.relu(self.fc1(x))
        x = self.dropout(x)
        return self.fc2(x)
