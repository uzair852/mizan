"""Mizan weekly plan: live ET0 from core.weather fed into the frozen formulas in core.mizan_core."""
from core.mizan_core import Zone, Water, plan_week
from core.weather import get_et0


def weekly_plan(zone: Zone, water: Water, minutes_this_week: float, site: str) -> dict:
    """Plan next week's minutes for one zone, using this week's actual and next week's forecast ET0."""
    et0 = get_et0(site)
    plan = plan_week(zone, water, minutes_this_week, et0["et0_this_mm"], et0["et0_next_mm"])
    plan.update(site=site, et0_this_mm=et0["et0_this_mm"], et0_next_mm=et0["et0_next_mm"],
                et0_source=et0["source"], minutes_this_week=minutes_this_week,
                card_min_this_week=round(minutes_this_week / zone.waterings_per_week))
    return plan


def print_plan(zone: Zone, p: dict) -> None:
    print(f"Zone {zone.name} at {p['site']} (ET0 source: {p['et0_source']})")
    print(f"  ET0: this week {p['et0_this_mm']} mm, next week {p['et0_next_mm']} mm")
    print(f"  Water salinity (blended): {p['ec_mix']:.1f} dS/m, flushing share {p['flushing_share']:.3f} "
          f"({p['extra_water'] * 100:.1f} % extra water)")
    print(f"  Target per palm next week: {p['target_l_palm']:.0f} L; zone target {p['target_min']:.0f} min/week")
    print(f"  This week: {p['minutes_this_week']:.0f} min/week ({p['card_min_this_week']} min a day)")
    print(f"  Next week: {p['next_min']:.0f} min/week -> CARD: {p['card_min']} min per watering")
    print(f"  Water used this week: {p['water_m3']:.1f} m3")
    print(f"  Salt into the soil this week: {p['salt_kg']:.0f} kg")
    print(f"  Nitrogen from the well this week: {p['n_kg']:.2f} kg")
    if p["warnings"]:
        print(f"  Warnings: {', '.join(p['warnings'])}")
    if p["flag"]:
        print(f"  Flag: {p['flag']}")
    if p["drinking_warning"]:
        print("  Note: well water is above the WHO nitrate guideline for drinking")


if __name__ == "__main__":
    # Illustrative reference farm from the blueprint's worked example (not a real farm):
    # 40 palms at 8 m x 8 m, 2 bubblers per palm at 60 L/h, watered 180 min a day,
    # well water EC 6 dS/m, nitrate 90 mg/L as NO3, unblended.
    zone = Zone("Z1", palms=40, row_spacing_m=8, palm_spacing_m=8, method="drip",
                emitters=80, q_lph=60, waterings_per_week=7)
    water = Water(ec_sampled=6.0, nitrate_mgl=90, nitrate_as="NO3", well_share=1.0)
    for site in ("madinat_zayed", "liwa"):
        print_plan(zone, weekly_plan(zone, water, minutes_this_week=180 * 7, site=site))
        print()