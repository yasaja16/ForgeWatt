import json
from pathlib import Path

import numpy as np
import pandas as pd

ROOT = Path(__file__).resolve().parent.parent
SLOTS = 96
HORIZON = 16
TIERS = {"Light_Load": 0, "Medium_Load": 1, "Maximum_Load": 2}
CONFIG = json.loads((ROOT / "config.json").read_text(encoding="utf-8"))


def season_of(month):
    if month in (6, 7, 8):
        return "summer"
    if month in (11, 12, 1, 2):
        return "winter"
    return "springAutumn"


class Plant:
    def __init__(self):
        frame = pd.read_csv(ROOT / "data" / "steel_industry_2018.csv.gz")
        self.load = frame["Usage_kWh"].to_numpy(float)
        self.tier = frame["Load_Type"].map(TIERS).to_numpy(int)
        self.size = len(self.load)
        days = pd.date_range("2018-01-01", periods=self.size // SLOTS, freq="D")
        self.month = np.repeat(days.month.to_numpy(), SLOTS)
        self.weekday = np.repeat(days.dayofweek.to_numpy(), SLOTS)
        self.slot = np.tile(np.arange(SLOTS), len(days))
        rates = CONFIG["tariff"]["energy"]
        self.price = np.array([rates[season_of(m)][t] for m, t in zip(self.month, self.tier)], dtype=float)

    def start_of(self, month):
        return int(np.argmax(self.month == month))


def forecast_inputs(plant, moments):
    moments = np.asarray(moments)
    back = moments[:, None] - np.arange(1, 33)[None, :]
    ahead = moments[:, None] + np.arange(HORIZON)[None, :]
    inside = np.minimum(ahead, plant.size - 1)
    angle = 2 * np.pi * plant.slot[moments] / SLOTS
    return np.concatenate([
        plant.load[back] / 100,
        plant.load[ahead - SLOTS] / 100,
        plant.load[ahead - 7 * SLOTS] / 100,
        plant.tier[inside] / 2,
        np.sin(angle)[:, None], np.cos(angle)[:, None],
        np.eye(7)[plant.weekday[moments]],
        np.eye(7)[plant.weekday[inside[:, -1]]],
    ], axis=1)
