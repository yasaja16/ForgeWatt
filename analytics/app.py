import json
from pathlib import Path

import numpy as np
import pandas as pd
import streamlit as st

ROOT = Path(__file__).resolve().parent.parent
DAYS = ["Monday", "Tuesday", "Wednesday", "Thursday", "Friday", "Saturday", "Sunday"]
TIERS = {"Light_Load": "Cheap rate", "Medium_Load": "Middle rate", "Maximum_Load": "Top rate"}


@st.cache_data
def load_plant():
    frame = pd.read_csv(ROOT / "data" / "steel_industry_2018.csv.gz")
    slots = len(frame)
    frame["day"] = pd.Timestamp("2018-01-01") + pd.to_timedelta(np.arange(slots) // 96, unit="D")
    frame["hour"] = np.arange(slots) % 96 / 4
    frame["month"] = frame["day"].dt.month
    frame["weekday"] = pd.Categorical(frame["day"].dt.day_name(), DAYS, ordered=True)
    frame["rate"] = frame["Load_Type"].map(TIERS)
    frame["kW"] = frame["Usage_kWh"] * 4
    return frame


@st.cache_data
def load_evidence():
    return json.loads((ROOT / "site" / "data" / "evidence.json").read_text(encoding="utf-8"))["windows"]


def variance_analysis(frame):
    daily = frame.groupby(["day", "weekday"], observed=True)["Usage_kWh"].sum().reset_index()
    groups = [part["Usage_kWh"].to_numpy() for _, part in daily.groupby("weekday", observed=True)]
    centre = daily["Usage_kWh"].mean()
    between = sum(len(g) * (g.mean() - centre) ** 2 for g in groups)
    within = sum(((g - g.mean()) ** 2).sum() for g in groups)
    first, second = len(groups) - 1, len(daily) - len(groups)
    observed = (between / first) / (within / second)
    random = np.random.default_rng(1)
    values, sizes = daily["Usage_kWh"].to_numpy(), np.cumsum([len(g) for g in groups])[:-1]
    larger = 0
    rounds = 2000
    for _ in range(rounds):
        shuffled = np.split(random.permutation(values), sizes)
        spread = sum(len(g) * (g.mean() - centre) ** 2 for g in shuffled)
        rest = sum(((g - g.mean()) ** 2).sum() for g in shuffled)
        larger += (spread / first) / (rest / second) >= observed
    return observed, first, second, (larger + 1) / (rounds + 1), between / (between + within)


st.set_page_config(page_title="ForgeWatt analyst view", layout="wide")
plant = load_plant()
windows = load_evidence()

st.title("ForgeWatt analyst view")
st.write("Explore the plant's 2018 electricity use and compare the battery plans.")

first, last = st.sidebar.select_slider("Months", options=list(range(1, 13)), value=(1, 12))
chosen_days = st.sidebar.multiselect("Days of the week", DAYS, default=DAYS)
view = plant[plant["month"].between(first, last) & plant["weekday"].isin(chosen_days)]

if view.empty:
    st.info("Choose at least one day of the week.")
    st.stop()

one, two, three = st.columns(3)
one.metric("Energy used", f"{view['Usage_kWh'].sum() / 1000:,.0f} MWh")
two.metric("Highest draw", f"{view['kW'].max():,.0f} kW")
three.metric("Used at the top rate", f"{view.loc[view['rate'] == 'Top rate', 'Usage_kWh'].sum() / view['Usage_kWh'].sum():.0%}")

profile, weekly, plans = st.tabs(["Typical day", "Weekdays compared", "Battery plans"])

with profile:
    st.subheader("Average draw through the day, kW")
    st.line_chart(view.pivot_table(index="hour", columns="weekday", values="kW", observed=True), x_label="Hour", y_label="kW")

with weekly:
    st.subheader("Average daily energy, kWh")
    daily = view.groupby(["day", "weekday"], observed=True)["Usage_kWh"].sum().reset_index()
    st.bar_chart(daily.groupby("weekday", observed=True)["Usage_kWh"].mean(), y_label="kWh", color="#F0792B")
    if len(chosen_days) > 1:
        ratio, between, within, chance, share = variance_analysis(view)
        st.write(f"One-way ANOVA with a permutation test: F({between}, {within}) = {ratio:.1f}, p {'< 0.001' if chance < 0.001 else f'= {chance:.3f}'}. The day of the week explains {share:.0%} of the variation in daily use.")

with plans:
    names = {"none": "No battery", "rule": "Fixed rule", "agent": "ForgeWatt agent", "best": "Perfect foresight"}
    table = pd.DataFrame({window["name"]: {names[k]: window["savings"][k] * 100 for k in names} for window in windows})
    st.subheader("Share of the bill saved, %")
    st.bar_chart(table, stack=False, y_label="% saved", color=["#6FA8DC", "#F0792B"])
    st.dataframe(table.style.format("{:.1f}%"))
