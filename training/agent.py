import numpy as np
import torch
from torch import nn

from battery import CAPACITY, DEMAND, STEP, WEAR, apply_action
from plant import HORIZON, SLOTS

SCALE = 1e5
AHEAD = np.arange(0, 64, 4)
SIZE = HORIZON + len(AHEAD) + 9


def ceiling_of(output, peak):
    return np.maximum((output + 1) * 350, peak)


def month_left(plant):
    ends = np.array([np.max(np.nonzero(plant.month == m)[0]) + 1 for m in range(1, 13)])
    return (ends[plant.month - 1] - np.arange(plant.size)) / (31 * SLOTS)


class View:
    def __init__(self, plant, forecasts):
        self.plant = plant
        self.forecasts = forecasts
        self.left = month_left(plant)
        angle = 2 * np.pi * plant.slot / SLOTS
        ahead = np.minimum(np.arange(plant.size)[:, None] + AHEAD, plant.size - 1)
        previous = np.concatenate([[plant.load[0]], plant.load[:-1]])
        self.fixed = np.concatenate([
            forecasts / 100, plant.price[ahead] / 200,
            np.sin(angle)[:, None], np.cos(angle)[:, None],
            (plant.weekday == 5)[:, None], (plant.weekday == 6)[:, None],
            previous[:, None] / 100, self.left[:, None],
        ], axis=1)

    def observe(self, t, energy, peak):
        t = np.atleast_1d(t)
        energy, peak = np.broadcast_to(energy, t.shape), np.broadcast_to(peak, t.shape)
        near = self.forecasts[t].max(axis=1) * 4
        return np.column_stack([self.fixed[t], energy / CAPACITY, peak / 600, np.clip(peak - near, -600, 600) / 600]).astype(np.float32)


class Agent(nn.Module):
    def __init__(self):
        super().__init__()
        self.policy = nn.Sequential(nn.Linear(SIZE, 64), nn.Tanh(), nn.Linear(64, 64), nn.Tanh(), nn.Linear(64, 2), nn.Tanh())
        self.value = nn.Sequential(nn.Linear(SIZE, 128), nn.Tanh(), nn.Linear(128, 64), nn.Tanh(), nn.Linear(64, 1))
        self.spread = nn.Parameter(torch.tensor([-1.6, -2.3]))

    def distribution(self, seen):
        return torch.distributions.Normal(self.policy(seen), self.spread.clamp(-3.5, 0).exp())

    def act(self, view, t, energy, peak):
        with torch.no_grad():
            request, ceiling = self.policy(torch.from_numpy(view.observe(t, energy, peak)))[0].tolist()
        return request, ceiling_of(ceiling, peak)


def imitate(agent, view, schedules, rng, epochs=30):
    seen, wanted = [], []
    for start, plan in schedules:
        n = len(plan["action"])
        moments = np.arange(start, start + n)
        before = np.concatenate([[CAPACITY / 2], plan["stored"][:-1]])
        peak = np.zeros(n)
        final = {m: plan["grid"][view.plant.month[moments] == m].max() * 4 for m in set(view.plant.month[moments])}
        running, month = 0.0, None
        for i, t in enumerate(moments):
            if view.plant.month[t] != month:
                month, running = view.plant.month[t], 0.0
            peak[i] = running
            running = max(running, plan["grid"][i] * 4)
        for target in (peak, np.array([final[m] for m in view.plant.month[moments]])):
            seen.append(view.observe(moments, before, target))
            goal = np.array([final[m] for m in view.plant.month[moments]])
            wanted.append(np.column_stack([plan["action"], goal / 350 - 1]))
    seen = torch.from_numpy(np.concatenate(seen))
    wanted = torch.tensor(np.concatenate(wanted), dtype=torch.float32)
    optimiser = torch.optim.Adam(agent.policy.parameters(), lr=1e-3)
    for _ in range(epochs):
        for part in torch.from_numpy(rng.permutation(len(seen))).split(512):
            loss = nn.functional.mse_loss(agent.policy(seen[part]), wanted[part])
            optimiser.zero_grad()
            loss.backward()
            optimiser.step()


class Yard:
    def __init__(self, view, stop, count, days, rng):
        self.view, self.stop, self.count, self.length, self.rng = view, stop, count, days * SLOTS, rng
        self.t = np.zeros(count, dtype=int)
        self.energy = np.zeros(count)
        self.peak = np.zeros(count)
        self.age = np.zeros(count, dtype=int)
        self.reset(np.ones(count, dtype=bool))
        self.age = rng.integers(0, self.length, count)

    def reset(self, which):
        n = int(which.sum())
        if not n:
            return
        self.t[which] = self.rng.integers(0, (self.stop - self.length) // SLOTS, n) * SLOTS
        self.energy[which] = self.rng.uniform(0, CAPACITY, n)
        self.peak[which] = np.where(self.rng.random(n) < 0.25, 0, self.rng.uniform(250, 560, n))
        self.age[which] = 0

    def observe(self):
        return self.view.observe(self.t, self.energy, self.peak)

    def step(self, action):
        plant = self.view.plant
        self.energy, drawn, used = apply_action(self.energy, action[:, 0], ceiling_of(action[:, 1], self.peak), plant.load[self.t])
        idle = plant.load[self.t] * plant.price[self.t]
        peak = np.maximum(self.peak, drawn * 4)
        cost = drawn * plant.price[self.t] - idle + used * WEAR + (peak - self.peak) * DEMAND
        self.peak = peak
        self.t = self.t + 1
        self.age += 1
        done = (self.age >= self.length) | (self.t >= self.stop - 1)
        turned = (~done) & (plant.month[self.t] != plant.month[self.t - 1])
        self.peak[turned] = 0.0
        final = self.observe()
        self.reset(done)
        return -cost / SCALE, done, final


def improve(agent, view, stop, rng, rounds=500, count=64, length=192, gamma=0.998, trace=0.95):
    yard = Yard(view, stop, count, 7, rng)
    optimiser = torch.optim.Adam([
        {"params": agent.policy.parameters(), "lr": 2e-4},
        {"params": [agent.spread], "lr": 1e-3},
        {"params": agent.value.parameters(), "lr": 1e-3},
    ])
    average = {k: v.clone() for k, v in agent.state_dict().items()}
    history = []
    starting = [group["lr"] for group in optimiser.param_groups]
    for number in range(1, rounds + 1):
        for group, rate in zip(optimiser.param_groups, starting):
            group["lr"] = rate * max(0.05, 1 - number / rounds)
        seen, actions, chances, rewards, stops, worth, after = [], [], [], [], [], [], []
        for _ in range(length):
            look = torch.from_numpy(yard.observe())
            with torch.no_grad():
                spread = agent.distribution(look)
                action = spread.sample()
                chance = spread.log_prob(action).sum(-1)
                value = agent.value(look).squeeze(-1)
            reward, done, final = yard.step(action.numpy().astype(float))
            with torch.no_grad():
                next_value = agent.value(torch.from_numpy(final)).squeeze(-1)
            for store, item in zip((seen, actions, chances, rewards, stops, worth, after),
                                   (look, action, chance, torch.tensor(reward, dtype=torch.float32), torch.tensor(done), value, next_value)):
                store.append(item)
        rewards, stops, worth, after = (torch.stack(item) for item in (rewards, stops, worth, after))
        gains = torch.zeros_like(rewards)
        running = torch.zeros(count)
        for i in reversed(range(length)):
            surprise = rewards[i] + gamma * after[i] - worth[i]
            running = surprise + gamma * trace * running * (~stops[i])
            gains[i] = running
        returns = (gains + worth).flatten()
        flat = [torch.cat(item) for item in (seen, actions, chances)]
        gains = gains.flatten()
        gains = (gains - gains.mean()) / (gains.std() + 1e-8)
        warm = number <= 8
        for _ in range(6):
            for part in torch.from_numpy(rng.permutation(len(returns))).split(1024):
                value_loss = nn.functional.mse_loss(agent.value(flat[0][part]).squeeze(-1), returns[part])
                loss = value_loss
                if not warm:
                    spread = agent.distribution(flat[0][part])
                    ratio = (spread.log_prob(flat[1][part]).sum(-1) - flat[2][part]).exp()
                    gain = gains[part]
                    loss = loss - torch.minimum(ratio * gain, ratio.clamp(0.85, 1.15) * gain).mean() - 0.0005 * spread.entropy().sum(-1).mean()
                optimiser.zero_grad()
                loss.backward()
                nn.utils.clip_grad_norm_(agent.parameters(), 0.5)
                optimiser.step()
        keep = 0.9 if number < 50 else 0.98
        for name, weight in agent.state_dict().items():
            average[name].mul_(keep).add_(weight, alpha=1 - keep)
        history.append(float(rewards.mean()) * SLOTS * SCALE)
        if number % 50 == 0:
            print(f"round {number}, average daily reward {np.mean(history[-20:]):,.0f}", flush=True)
    agent.load_state_dict(average)
    return [round(float(np.mean(history[i:i + 10]))) for i in range(0, len(history), 10)]
