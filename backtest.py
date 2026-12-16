"""Three-year Liwa weather back-test for Mizan (core.mizan_core v1.2).

Replays 156 weeks (3 full years: 2023-12-01 to 2026-11-30) of historical daily
ET0 for Liwa from Open-Meteo Archive API and compares Mizan's weekly weather-adjusted
schedule (using worker card-rounded minutes) against fixed-habit watering baselines.
"""
import json
from pathlib import Path

import requests

from core.mizan_core import (
    Water,
    Zone,
    flushing_share,
    minutes_for_litres,
    nitrogen_kg,
    plan_week,
    salt_kg,
    target_litres_per_palm,
    water_m3,
)
from core.weather import CACHE_DIR, SITES

ARCHIVE_URL = "https://archive-api.open-meteo.com/v1/archive"
START_DATE = "2023-12-01"
END_DATE = "2026-11-30"
FARM_PATH = Path("farms/demo_liwa.json")


def fetch_liwa_archive() -> list[float]:
    """Return 156+ weekly ET0 sums (mm) for Liwa, cached locally."""
    CACHE_DIR.mkdir(parents=True, exist_ok=True)
    cache_file = CACHE_DIR / f"archive_et0_liwa_{START_DATE}_{END_DATE}.json"
    if cache_file.exists():
        data = json.loads(cache_file.read_text())
    else:
        lat, lon = SITES["liwa"]
        params = {
            "latitude": lat,
            "longitude": lon,
            "start_date": START_DATE,
            "end_date": END_DATE,
            "daily": "et0_fao_evapotranspiration",
            "timezone": "Asia/Dubai",
        }
        r = requests.get(ARCHIVE_URL, params=params, timeout=30)
        r.raise_for_status()
        data = r.json()
        cache_file.write_text(json.dumps(data, indent=2))

    daily = data["daily"]["et0_fao_evapotranspiration"]
    n_weeks = len(daily) // 7
    return [round(sum(daily[i * 7 : (i + 1) * 7]), 1) for i in range(n_weeks)]


def load_demo_farm():
    raw = json.loads(FARM_PATH.read_text())
    w = raw["water"]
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
        for z in raw["zones"]
    ]
    return water, zones


def run_scenario(label: str, multiplier: float, weekly_et0: list[float], water: Water, zones: list[Zone]):
    """Compare fixed-habit watering (multiplier x peak-summer FAO target) vs Mizan."""
    sim_weeks = len(weekly_et0) - 1
    years = sim_weeks / 52.0
    peak_et0 = max(weekly_et0)

    print(f"\n=== {label} (n={sim_weeks} weeks / {years:.2f} years, peak ET0={peak_et0:.1f} mm/wk) ===")
    tot_base_w = tot_mizan_w = 0.0
    tot_base_s = tot_mizan_s = 0.0
    tot_base_n = tot_mizan_n = 0.0

    for zone in zones:
        lr, _ = flushing_share(zone.method, water.ec_sampled)
        m_habit = multiplier * minutes_for_litres(
            zone, target_litres_per_palm(peak_et0, zone.area_per_palm, lr)
        )
        m_now = m_habit
        bw = mw = bs = ms = bn = mn = 0.0

        for i in range(sim_weeks):
            res = plan_week(zone, water, m_now, weekly_et0[i], weekly_et0[i + 1])
            m_now = res["card_min"] * zone.waterings_per_week

            w_b = water_m3(zone, m_habit)
            w_m = water_m3(zone, m_now)
            bw += w_b
            mw += w_m
            bs += salt_kg(w_b, water)
            ms += salt_kg(w_m, water)
            bn += nitrogen_kg(w_b, water)
            mn += nitrogen_kg(w_m, water)

        tot_base_w += bw
        tot_mizan_w += mw
        tot_base_s += bs
        tot_mizan_s += ms
        tot_base_n += bn
        tot_mizan_n += mn

        pct = (bw - mw) / bw * 100
        print(
            f"  {zone.name} ({zone.method}, {zone.palms} palms): "
            f"habit {bw/years:,.0f} m3/yr -> Mizan {mw/years:,.0f} m3/yr "
            f"| saved {(bw-mw)/years:,.0f} m3/yr ({pct:.1f}%), {(bs-ms)/years:,.0f} kg salt/yr"
        )

    pct_tot = (tot_base_w - tot_mizan_w) / tot_base_w * 100
    print(
        f"  FARM TOTAL (65 palms): "
        f"habit {tot_base_w/years:,.0f} m3/yr -> Mizan {tot_mizan_w/years:,.0f} m3/yr "
        f"| saved {(tot_base_w-tot_mizan_w)/years:,.0f} m3/yr ({pct_tot:.1f}%)"
    )
    print(
        f"  SALT INTO SOIL: habit {tot_base_s/years:,.0f} kg/yr -> Mizan {tot_mizan_s/years:,.0f} kg/yr "
        f"| avoided {(tot_base_s-tot_mizan_s)/years:,.0f} kg/yr ({(tot_base_s-tot_mizan_s)/1000/years:.1f} t/yr)"
    )
    print(
        f"  NITROGEN FROM WELL: habit {tot_base_n/years:,.1f} kg/yr -> Mizan {tot_mizan_n/years:,.1f} kg/yr "
        f"| avoided {(tot_base_n-tot_mizan_n)/years:,.1f} kg/yr"
    )


def main():
    weekly_et0 = fetch_liwa_archive()
    water, zones = load_demo_farm()
    print(
        f"Loaded {len(weekly_et0)} weeks of Liwa ET0 ({START_DATE} to {END_DATE}): "
        f"min={min(weekly_et0):.1f} mm/wk, max={max(weekly_et0):.1f} mm/wk, "
        f"mean={sum(weekly_et0)/len(weekly_et0):.1f} mm/wk"
    )
    run_scenario("Scenario 1: Fixed peak-summer habit (1.0x summer target all year)", 1.0, weekly_et0, water, zones)
    run_scenario("Scenario 2: Moderate over-pumping habit (1.5x summer target all year)", 1.5, weekly_et0, water, zones)


if __name__ == "__main__":
    main()