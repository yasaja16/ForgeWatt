# ForgeWatt

A learning battery controller for a steel plant, tested against simple rules and perfect foresight.

![Dashboard](docs/dashboard.jpg)

Factories pay for energy and for their single highest quarter hour each month. A battery can cut both, if it charges and discharges at the right time. ForgeWatt forecasts the plant's next four hours with a neural network, then a reinforcement learning agent (PPO) decides what the battery does.

## Results on months held out of training

| Plan | September and October | November and December |
|---|---|---|
| Fixed rule, tuned on earlier months | 4.0% saved | **13.5% saved** |
| **ForgeWatt agent** | **11.1% saved** | 12.2% saved |
| Perfect foresight, the upper limit | 12.8% saved | 15.0% saved |

The agent wins clearly in the first period and loses narrowly in the second. Over all four months it saved 5.71 million won against 4.55 million for the rule. The rule let September and October peaks reach 492 and 542 kW, while the agent held them to 378 and 408 kW.

The forecast misses by 7.4 kWh per quarter hour on average in September and October. Repeating last week misses by 12.6.

**Limits.** The plant load is real, but the battery is simulated. Rates come from a December 2020 Korean government release, and the plant's real contract is unknown. The demand charge follows each month's peak, while real contracts often look back a year. Savings leave out the price of the battery. This is one plant and one year.

## Run it

You need the .NET 10 SDK. No packages are downloaded, and the models are already trained.

```powershell
dotnet run --project src/ForgeWatt.Server
```

Open <http://localhost:5080>.

### Optional steps

| Goal | Command |
|---|---|
| Run the tests | `dotnet run --project tests/ForgeWatt.Tests` |
| Recalculate the dashboard results in C# | `dotnet run --project src/ForgeWatt.Server -- --export` |
| Open the analyst view | `python -m venv .venv`, `.\.venv\Scripts\python -m pip install -r analytics/requirements.txt`, `.\.venv\Scripts\python -m streamlit run analytics/app.py`, then open <http://localhost:8501> |
| Train the models again | `.\.venv\Scripts\python -m pip install -r training/requirements.txt`, `.\.venv\Scripts\python training/train.py`, then recalculate the results |

PyTorch needs a large download, so train again only if you have the space.

## Where everything is

| Path | What it holds |
|---|---|
| `config.json` | Electricity rates and battery size, used when training. The training step copies them into `site/data/plant.json` |
| `src/ForgeWatt.Engine/Network.cs` | Runs a trained neural network in plain C# |
| `src/ForgeWatt.Engine/Plant.cs` | Plant load, calendar and prices for each quarter hour |
| `src/ForgeWatt.Engine/Battery.cs` | Battery physics: limits, losses and the ceiling on grid draw |
| `src/ForgeWatt.Engine/Controller.cs` | Builds the inputs for the forecaster and the agent, and holds the fixed rule |
| `src/ForgeWatt.Engine/Simulator.cs` | Plays a plan through a test period and adds up the bill |
| `src/ForgeWatt.Engine/Service.cs` | Loads the models and answers requests |
| `src/ForgeWatt.Server/Program.cs` | ASP.NET Core service, website delivery and the export command |
| `src/ForgeWatt.Server/Exporter.cs` | Writes the C# results that the dashboard reads |
| `training/plant.py` | Loads the data and builds the forecast inputs |
| `training/battery.py` | The same physics in Python, and the linear program for perfect foresight |
| `training/forecaster.py` | The four-hour forecast network in PyTorch |
| `training/agent.py` | The PPO agent: imitation start, simulated plant and learning loop |
| `training/train.py` | Trains and tests both periods and saves the models |
| `analytics/app.py` | Streamlit view with load profiles and an ANOVA of weekdays |
| `site/app.js` | The dashboard |
| `site/terrain.js` | The Three.js view of the whole year |
| `site/battery.js` | Battery physics in JavaScript for the "your rule" slider |
| `site/data/` | Models, plant data and results |
| `tests/ForgeWatt.Tests/` | Checks that the C# engine reproduces the Python results |
| `data/steel_industry_2018.csv.gz` | The source dataset |

## How it works

1. **Forecast.** A network with two hidden layers reads the last eight hours, the same hours yesterday and last week, the coming rates and the calendar, and predicts the next 16 quarter hours.
2. **Decide.** The agent sees the forecast, the next 16 hours of prices, the battery level, the month's peak so far and the time left in the month. It sets a charging power and a ceiling for grid draw.
3. **Learn.** The agent first imitates schedules from a linear program that knows the past perfectly. PPO then improves it over 500 rounds on 64 simulated plants, using only months before the test period.
4. **Compare.** The same bill is worked out for no battery, a tuned rule, the agent and perfect foresight.

The online demo is a static website. It shows results that the C# engine calculated in advance, because the host does not run .NET. Locally, the C# service also answers live:

| Route | Purpose |
|---|---|
| `GET /api/simulate/{autumn or winter}/{none, rule or agent}` | Play one plan |
| `GET /api/forecast/{autumn or winter}/{time}` | Forecast from one quarter hour, counted from 1 January |

## Technology

C#, .NET, ASP.NET Core, Python, PyTorch, PPO, SciPy, pandas, Streamlit, JavaScript, Three.js

## Licence

All rights reserved. See [LICENSE](LICENSE). Data and libraries keep their own terms, listed in [NOTICE.md](NOTICE.md).
