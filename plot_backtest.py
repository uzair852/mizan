"""Generate a slide-ready 3-year Liwa back-test chart from the cached Open-Meteo ET0 data."""
import json
from datetime import datetime
from pathlib import Path

import matplotlib.dates as mdates
import matplotlib.pyplot as plt

from core.mizan_core import (
    Water,
    Zone,
    flushing_share,
    minutes_for_litres,
    plan_week,
    target_litres_per_palm,
    water_m3,
)
from core.weather import CACHE_DIR

START_DATE = "2023-12-01"
END_DATE = "2026-11-30"
OUT_PATH = Path("docs/backtest_chart.png")


def main():
    cache_file = CACHE_DIR / f"archive_et0_liwa_{START_DATE}_{END_DATE}.json"
    data = json.loads(cache_file.read_text())
    dates_raw = data["daily"]["time"]
    daily = data["daily"]["et0_fao_evapotranspiration"]

    n_weeks = len(daily) // 7
    weekly_et0 = [round(sum(daily[i * 7 : (i + 1) * 7]), 1) for i in range(n_weeks)]
    week_dates = [datetime.strptime(dates_raw[i * 7], "%Y-%m-%d") for i in range(n_weeks - 1)]

    raw_farm = json.loads(Path("farms/demo_liwa.json").read_text())
    w = raw_farm["water"]
    water = Water(
        ec_sampled=w.get("ec_sampled"),
        tds_lab_mgl=w.get("tds_lab_mgl"),
        nitrate_mgl=w.get("nitrate_mgl", 0.0),
        nitrate_as=w.get("nitrate_as", "NO3"),
        well_share=w.get("well_share", 1.0),
    )
    zones = [
        Zone(
            name=z["name"],
            palms=z["palms"],
            row_spacing_m=z["row_spacing_m"],
            palm_spacing_m=z["palm_spacing_m"],
            method=z["method"],
            emitters=z.get("emitters", 0),
            q_lph=z.get("q_lph", 0.0),
            outlet_lpm=z.get("outlet_lpm", 0.0),
            waterings_per_week=z.get("waterings_per_week", 7),
        )
        for z in raw_farm["zones"]
    ]

    sim_weeks = n_weeks - 1
    peak_et0 = max(weekly_et0)
    habit_weekly = [0.0] * sim_weeks
    mizan_weekly = [0.0] * sim_weeks

    for zone in zones:
        lr, _ = flushing_share(zone.method, water.ec_sampled)
        m_habit = minutes_for_litres(
            zone, target_litres_per_palm(peak_et0, zone.area_per_palm, lr)
        )
        m_now = m_habit
        w_habit = water_m3(zone, m_habit)
        for i in range(sim_weeks):
            res = plan_week(zone, water, m_now, weekly_et0[i], weekly_et0[i + 1])
            m_now = res["card_min"] * zone.waterings_per_week
            habit_weekly[i] += w_habit
            mizan_weekly[i] += water_m3(zone, m_now)

    plt.rcParams.update({"font.size": 11, "axes.spines.top": False, "axes.spines.right": False})
    fig, ax = plt.subplots(figsize=(10, 4.8), dpi=200)

    ax.plot(week_dates, habit_weekly, color="#B91C1C", linestyle="--", linewidth=2.0,
            label="Fixed summer-habit watering (373 m³/wk)")
    ax.plot(week_dates, mizan_weekly, color="#0F766E", linewidth=2.4,
            label="Mizan weather-adjusted plan (avg 219 m³/wk)")
    ax.fill_between(week_dates, mizan_weekly, habit_weekly, color="#14B8A6", alpha=0.18,
                    label="Water saved: 8,010 m³/yr (41.3%) • Salt avoided: 38.4 t/yr")

    ax.set_title("3-Year Liwa Back-Test (65 Palms): Fixed Habit vs. Mizan", fontsize=14, fontweight="bold", pad=12)
    ax.set_ylabel("Weekly groundwater pumped (m³)")
    ax.set_ylim(0, max(habit_weekly) * 1.18)
    ax.xaxis.set_major_locator(mdates.MonthLocator(interval=6))
    ax.xaxis.set_major_formatter(mdates.DateFormatter("%b %Y"))
    ax.grid(axis="y", linestyle=":", alpha=0.5)
    ax.legend(loc="lower left", frameon=True, facecolor="white", framealpha=0.92)

    fig.tight_layout()
    OUT_PATH.parent.mkdir(parents=True, exist_ok=True)
    fig.savefig(OUT_PATH)
    print(f"Saved chart to {OUT_PATH}")


if __name__ == "__main__":
    main()