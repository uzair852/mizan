"""Farm profile: one JSON file per farm or test site, so a new site needs no code changes.

A profile holds IDs only (no names, phone numbers or exact locations). Example: farms/demo_liwa.json
"""
import json
from dataclasses import dataclass
from pathlib import Path

from core.mizan_core import Water, Zone
from core.weather import SITES

MAX_MINUTES_PER_WATERING = 600   # sanity limit: more than 10 hours per watering is almost surely a typo


@dataclass
class FarmZone:
    zone: Zone
    minutes_per_watering: float

    @property
    def minutes_this_week(self) -> float:
        return self.minutes_per_watering * self.zone.waterings_per_week


@dataclass
class Farm:
    farm_id: str
    site: str
    water: Water
    zones: list


def _check_zone(z: dict) -> list:
    errors = []
    name = z.get("name", "?")
    for key in ("name", "palms", "row_spacing_m", "palm_spacing_m", "method", "minutes_per_watering"):
        if key not in z:
            errors.append(f"zone {name}: missing '{key}'")
    if errors:
        return errors
    if z["palms"] <= 0 or z["row_spacing_m"] <= 0 or z["palm_spacing_m"] <= 0:
        errors.append(f"zone {name}: palms and spacings must be above 0")
    if z["method"] == "drip":
        if z.get("emitters", 0) <= 0 or z.get("q_lph", 0) <= 0:
            errors.append(f"zone {name}: drip needs 'emitters' and 'q_lph' above 0")
    elif z["method"] == "basin":
        if z.get("outlet_lpm", 0) <= 0:
            errors.append(f"zone {name}: basin needs 'outlet_lpm' above 0")
    else:
        errors.append(f"zone {name}: method must be 'drip' or 'basin', not '{z['method']}'")
    if not 1 <= z.get("waterings_per_week", 7) <= 7:
        errors.append(f"zone {name}: waterings_per_week must be 1 to 7")
    if not 0 < z["minutes_per_watering"] <= MAX_MINUTES_PER_WATERING:
        errors.append(f"zone {name}: minutes_per_watering must be 1 to {MAX_MINUTES_PER_WATERING}")
    return errors


def load_farm(path) -> Farm:
    """Read and check a farm profile. Raises ValueError listing every problem found."""
    data = json.loads(Path(path).read_text(encoding="utf-8"))
    errors = []

    for key in ("farm_id", "site", "water", "zones"):
        if key not in data:
            errors.append(f"missing '{key}'")
    if errors:
        raise ValueError(f"{path}: " + "; ".join(errors))

    if data["site"] not in SITES:
        errors.append(f"site '{data['site']}' unknown; use one of {list(SITES)}")

    w = data["water"]
    if w.get("ec_sampled") is None and w.get("tds_lab_mgl") is None:
        errors.append("water needs 'ec_sampled' or 'tds_lab_mgl'")
    if w.get("nitrate_as", "NO3") not in ("NO3", "NO3-N"):
        errors.append("water 'nitrate_as' must be 'NO3' or 'NO3-N'")
    if not 0 < w.get("well_share", 1.0) <= 1:
        errors.append("water 'well_share' must be above 0 and at most 1")

    if not data["zones"]:
        errors.append("at least one zone is needed")
    for z in data["zones"]:
        errors += _check_zone(z)
    names = [z.get("name") for z in data["zones"]]
    if len(names) != len(set(names)):
        errors.append("zone names must be unique")

    if errors:
        raise ValueError(f"{path}: " + "; ".join(errors))

    water = Water(ec_sampled=w.get("ec_sampled"), tds_lab_mgl=w.get("tds_lab_mgl"),
                  nitrate_mgl=w.get("nitrate_mgl", 0.0), nitrate_as=w.get("nitrate_as", "NO3"),
                  well_share=w.get("well_share", 1.0))
    zones = []
    for z in data["zones"]:
        zone = Zone(z["name"], palms=z["palms"], row_spacing_m=z["row_spacing_m"],
                    palm_spacing_m=z["palm_spacing_m"], method=z["method"],
                    emitters=z.get("emitters", 0), q_lph=z.get("q_lph", 0.0),
                    outlet_lpm=z.get("outlet_lpm", 0.0),
                    waterings_per_week=z.get("waterings_per_week", 7))
        zones.append(FarmZone(zone, z["minutes_per_watering"]))
    return Farm(data["farm_id"], data["site"], water, zones)


if __name__ == "__main__":
    import sys

    from core.plan import print_plan, weekly_plan
    from delivery.card import make_card
    from reports.owner_ar import save_report

    path = sys.argv[1] if len(sys.argv) > 1 else "farms/demo_liwa.json"
    farm = load_farm(path)
    zone_plans = []
    for fz in farm.zones:
        plan = weekly_plan(fz.zone, farm.water, fz.minutes_this_week, farm.site)
        print_plan(fz.zone, plan)
        print(f"  card: {make_card(fz.zone, plan)}\n")
        zone_plans.append((fz.zone, plan))
    print(f"report: {save_report(zone_plans, farm.farm_id)}")