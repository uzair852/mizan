"""Weekly reference evapotranspiration (ET0) for Mizan, from the Open-Meteo API.

et0_this_mm: sum of the last 7 complete days (yesterday and the 6 days before), in mm
et0_next_mm: sum of today plus the next 6 days (forecast), in mm

Results are cached per site and per day in data/cache/. If the API fails,
the newest cached result for that site is used instead.
"""
import json
from datetime import date
from pathlib import Path

import requests

FORECAST_URL = "https://api.open-meteo.com/v1/forecast"
CACHE_DIR = Path(__file__).resolve().parent.parent / "data" / "cache"

# Approximate town centres, not farm locations.
SITES = {
    "madinat_zayed": (23.68, 53.70),
    "liwa": (23.12, 53.77),
}


def _fetch(lat: float, lon: float):
    """Return (dates, daily ET0 values): 7 past days followed by today and 6 forecast days."""
    params = {
        "latitude": lat,
        "longitude": lon,
        "daily": "et0_fao_evapotranspiration",
        "past_days": 7,
        "forecast_days": 7,
        "timezone": "Asia/Dubai",
    }
    r = requests.get(FORECAST_URL, params=params, timeout=20)
    r.raise_for_status()
    daily = r.json()["daily"]
    return daily["time"], daily["et0_fao_evapotranspiration"]


def _weekly_sums(values):
    """Split 14 daily values into (this week, next week) totals in mm."""
    if len(values) != 14 or any(v is None for v in values):
        raise ValueError(f"Expected 14 complete daily ET0 values, got {values}")
    return round(sum(values[:7]), 1), round(sum(values[7:]), 1)


def get_et0(site: str) -> dict:
    """Weekly ET0 for a site, from today's cache, the API, or the newest older cache."""
    if site not in SITES:
        raise KeyError(f"Unknown site '{site}'. Known sites: {list(SITES)}")
    lat, lon = SITES[site]
    CACHE_DIR.mkdir(parents=True, exist_ok=True)
    cache_file = CACHE_DIR / f"et0_{site}_{date.today().isoformat()}.json"

    if cache_file.exists():
        return json.loads(cache_file.read_text())

    try:
        days, values = _fetch(lat, lon)
        this_week, next_week = _weekly_sums(values)
        result = {
            "site": site,
            "fetched": date.today().isoformat(),
            "source": "open-meteo",
            "days": days,
            "et0_daily_mm": values,
            "et0_this_mm": this_week,
            "et0_next_mm": next_week,
        }
        cache_file.write_text(json.dumps(result, indent=2))
        return result
    except (requests.RequestException, KeyError, ValueError) as err:
        older = sorted(CACHE_DIR.glob(f"et0_{site}_*.json"))
        if not older:
            raise RuntimeError(f"No ET0 data available for {site}: {err}") from err
        result = json.loads(older[-1].read_text())
        result["source"] = f"cache ({older[-1].name})"
        return result


if __name__ == "__main__":
    for name in SITES:
        d = get_et0(name)
        print(f"{name}: this week {d['et0_this_mm']} mm, next week {d['et0_next_mm']} mm "
              f"(source: {d['source']})")