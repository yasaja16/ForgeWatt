import argparse
import json
from concurrent.futures import ProcessPoolExecutor

import numpy as np
import torch

import forecaster
from agent import Agent, View, imitate, improve
from battery import best_schedule, rule_action, simulate
from plant import CONFIG, HORIZON, ROOT, SLOTS, Plant

SITE = ROOT / "site" / "data"
WINDOWS = [
    {"key": "autumn", "name": "September and October", "first": 9, "after": 11, "seed": 1},
    {"key": "winter", "name": "November and December", "first": 11, "after": 13, "seed": 1},
]
FLOORS = range(200, 621, 20)


def layers(network):
    return [{"weights": np.round(m.weight.detach().numpy(), 5).tolist(), "biases": np.round(m.bias.detach().numpy(), 5).tolist()}
            for m in network if isinstance(m, torch.nn.Linear)]


def honest_forecasts(plant, start, stop, seed):
    known = np.arange(forecaster.FIRST, start - HORIZON)
    result = np.zeros((plant.size, HORIZON))
    result[:forecaster.FIRST] = np.array([plant.load[t:t + HORIZON] for t in range(forecaster.FIRST)])
    for number, part in enumerate(np.array_split(known, 4)):
        others = np.setdiff1d(known, np.arange(part[0] - 32, part[-1] + 33))
        result[part] = forecaster.predict(forecaster.fit(plant, others, seed + 10 + number), plant, part)
    network = forecaster.fit(plant, known, seed)
    later = np.arange(start - HORIZON, stop)
    result[later] = forecaster.predict(network, plant, later)
    return network, result


def forecast_errors(plant, forecasts, start, stop):
    moments = np.arange(start, min(stop, plant.size - HORIZON))
    ahead = moments[:, None] + np.arange(HORIZON)
    truth = plant.load[ahead]
    choices = {
        "Neural network": forecasts[moments],
        "Same time last week": plant.load[ahead - 7 * SLOTS],
        "Same time yesterday": plant.load[ahead - SLOTS],
        "Latest reading held": np.repeat(plant.load[moments - 1][:, None], HORIZON, axis=1),
    }
    return [{"name": name, "error": round(float(np.abs(guess - truth).mean()), 2),
             "byStep": np.round(np.abs(guess - truth).mean(axis=0), 2).tolist()} for name, guess in choices.items()]


def run(window, rounds):
    torch.set_num_threads(1)
    torch.manual_seed(window["seed"])
    rng = np.random.default_rng(window["seed"])
    plant = Plant()
    start = plant.start_of(window["first"])
    stop = plant.size if window["after"] > 12 else plant.start_of(window["after"])
    network, forecasts = honest_forecasts(plant, start, stop, window["seed"])
    view = View(plant, forecasts)
    agent = Agent()
    imitate(agent, view, [(0, best_schedule(plant, 0, start))], rng)
    curve = improve(agent, view, start, rng, rounds)

    def bill(first, last, decide):
        return simulate(plant, first, last, decide)

    floor = min(FLOORS, key=lambda f: bill(0, start, lambda t, e, k: rule_action(plant.tier[t], k, f))["bill"])
    outcomes = {
        "none": bill(start, stop, lambda t, e, k: (0.0, 1e9)),
        "rule": bill(start, stop, lambda t, e, k: rule_action(plant.tier[t], k, floor)),
        "agent": bill(start, stop, lambda t, e, k: agent.act(view, t, e, k)),
    }
    best = best_schedule(plant, start, stop)
    base = outcomes["none"]["bill"]
    record = {
        "key": window["key"], "name": window["name"], "start": start, "stop": stop, "floor": floor,
        "bills": {**{k: round(v["bill"]) for k, v in outcomes.items()}, "best": round(best["bill"])},
        "savings": {**{k: round(1 - v["bill"] / base, 4) for k, v in outcomes.items()}, "best": round(1 - best["bill"] / base, 4)},
        "forecast": forecast_errors(plant, forecasts, start, stop), "learning": curve,
    }
    SITE.mkdir(parents=True, exist_ok=True)
    (SITE / f"model-{window['key']}.json").write_text(json.dumps({
        "window": window["key"], "start": start, "stop": stop, "floor": floor,
        "forecaster": layers(network), "policy": layers(agent.policy),
    }, separators=(",", ":")), encoding="utf-8")
    (ROOT / "tests" / f"expected-{window['key']}.json").write_text(json.dumps({
        "bills": record["bills"], "moved": outcomes["agent"]["moved"],
        "grid": np.round(outcomes["agent"]["grid"][:SLOTS * 3], 4).tolist(),
        "forecast": np.round(forecasts[start + 40], 4).tolist(),
    }), encoding="utf-8")
    np.save(ROOT / "training" / f"best-{window['key']}.npy", best["grid"])
    print(window["name"], record["savings"], "floor", floor, flush=True)
    return record


def write_plant(plant):
    best = {w["key"]: np.load(ROOT / "training" / f"best-{w['key']}.npy") for w in WINDOWS}
    (SITE / "plant.json").write_text(json.dumps({
        "slots": SLOTS, "load": [round(v, 2) for v in plant.load], "tier": "".join(map(str, plant.tier)),
        "config": CONFIG, "best": {k: np.round(v, 2).tolist() for k, v in best.items()},
    }, separators=(",", ":")), encoding="utf-8")
    for window in WINDOWS:
        (ROOT / "training" / f"best-{window['key']}.npy").unlink()


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--rounds", type=int, default=500)
    options = parser.parse_args()
    with ProcessPoolExecutor(2) as pool:
        records = list(pool.map(run, WINDOWS, [options.rounds] * 2))
    write_plant(Plant())
    (SITE / "evidence.json").write_text(json.dumps({"windows": records}, indent=1), encoding="utf-8")
