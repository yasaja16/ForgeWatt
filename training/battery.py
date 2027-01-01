import numpy as np
from scipy.optimize import linprog
from scipy.sparse import coo_matrix

from plant import CONFIG

BATTERY = CONFIG["battery"]
CAPACITY = BATTERY["capacityKwh"]
STEP = BATTERY["powerKw"] / 4
EFFICIENCY = BATTERY["efficiency"]
WEAR = BATTERY["wearPerKwh"]
DEMAND = CONFIG["tariff"]["demandPerKw"]


def apply_action(energy, request, ceiling, load):
    wanted = np.clip(request, -1.0, 1.0) * STEP
    wanted = np.maximum(np.minimum(wanted, ceiling / 4 - load), -STEP)
    charge = np.minimum(np.maximum(wanted, 0), (CAPACITY - energy) / EFFICIENCY)
    discharge = np.minimum(np.minimum(np.maximum(-wanted, 0), energy * EFFICIENCY), load)
    return energy + charge * EFFICIENCY - discharge / EFFICIENCY, load + charge - discharge, charge + discharge


def rule_action(tier, peak, floor):
    return np.where(tier == 0, 1.0, np.where(tier == 2, -1.0, 0.0)), np.maximum(peak, floor)


def simulate(plant, start, stop, decide):
    energy, peak, month = CAPACITY / 2, 0.0, None
    grid, stored, moved = [], [], 0.0
    bill = 0.0
    for t in range(start, stop):
        if plant.month[t] != month:
            bill += peak * DEMAND
            peak, month = 0.0, plant.month[t]
        energy, drawn, used = apply_action(energy, *decide(t, energy, peak), plant.load[t])
        bill += drawn * plant.price[t] + used * WEAR
        moved += used
        peak = max(peak, drawn * 4)
        grid.append(drawn)
        stored.append(energy)
    bill += peak * DEMAND
    return {"bill": float(bill), "grid": np.array(grid, dtype=float), "stored": np.array(stored, dtype=float), "moved": float(moved)}


def best_schedule(plant, start, stop):
    n = stop - start
    months = sorted(set(plant.month[start:stop]))
    peaks = {m: i for i, m in enumerate(months)}
    load, price = plant.load[start:stop], plant.price[start:stop]
    cost = np.concatenate([price + WEAR, WEAR - price, np.full(len(months), DEMAND)])
    rows, cols, data, limit = [], [], [], []
    step = np.arange(n)
    rows += [step, step, step]
    cols += [step, n + step, 2 * n + np.array([peaks[m] for m in plant.month[start:stop]])]
    data += [np.ones(n), -np.ones(n), np.full(n, -0.25)]
    limit.append(-load)
    size = 2 * n + len(months)
    offset = size
    total = size + n
    upper = coo_matrix((np.concatenate(data), (np.concatenate(rows), np.concatenate(cols))), shape=(n, total))
    balance_rows = np.concatenate([step, step, step, step[1:]])
    balance_cols = np.concatenate([offset + step, step, n + step, offset + step[:-1]])
    balance_data = np.concatenate([np.ones(n), np.full(n, -EFFICIENCY), np.full(n, 1 / EFFICIENCY), -np.ones(n - 1)])
    balance = coo_matrix((balance_data, (balance_rows, balance_cols)), shape=(n, total))
    target = np.zeros(n)
    target[0] = CAPACITY / 2
    bounds = [(0, STEP)] * n + [(0, min(STEP, v)) for v in load] + [(0, None)] * len(months) + [(0, CAPACITY)] * n
    answer = linprog(np.concatenate([cost, np.zeros(n)]), A_ub=upper.tocsr(), b_ub=limit[0], A_eq=balance.tocsr(), b_eq=target, bounds=bounds, method="highs")
    if not answer.success:
        raise RuntimeError(answer.message)
    charge, discharge = answer.x[:n], answer.x[n:2 * n]
    return {"bill": float(answer.fun + (load * price).sum()), "action": (charge - discharge) / STEP,
            "grid": load + charge - discharge, "stored": answer.x[offset:]}
