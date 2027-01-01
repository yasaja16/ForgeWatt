import numpy as np
import torch
from torch import nn

from plant import HORIZON, SLOTS, forecast_inputs

FIRST = 7 * SLOTS


def build(size):
    return nn.Sequential(nn.Linear(size, 96), nn.ReLU(), nn.Linear(96, 64), nn.ReLU(), nn.Linear(64, HORIZON))


def targets(plant, moments):
    return plant.load[np.asarray(moments)[:, None] + np.arange(HORIZON)] / 100


def fit(plant, moments, seed, epochs=24):
    torch.manual_seed(seed)
    inputs = torch.tensor(forecast_inputs(plant, moments), dtype=torch.float32)
    wanted = torch.tensor(targets(plant, moments), dtype=torch.float32)
    network = build(inputs.shape[1])
    optimiser = torch.optim.AdamW(network.parameters(), lr=1.5e-3, weight_decay=1e-2)
    steps = epochs * (len(inputs) // 256 + 1)
    pace = torch.optim.lr_scheduler.OneCycleLR(optimiser, max_lr=3e-3, total_steps=steps)
    for _ in range(epochs):
        for part in torch.randperm(len(inputs)).split(256):
            noisy = inputs[part] + 0.02 * torch.randn_like(inputs[part])
            loss = nn.functional.smooth_l1_loss(network(noisy), wanted[part], beta=0.1)
            optimiser.zero_grad()
            loss.backward()
            optimiser.step()
            pace.step()
    return network


def predict(network, plant, moments):
    with torch.no_grad():
        values = network(torch.tensor(forecast_inputs(plant, moments), dtype=torch.float32)).numpy()
    return np.maximum(values * 100, 0).astype(float)
