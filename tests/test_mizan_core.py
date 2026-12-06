"""Unit tests for the Mizan formulas (v1.2). Run from the repo root: python -m pytest -q"""
import math
from core.mizan_core import (Zone, Water, q_from_bottle, flushing_share, minutes_for_litres, next_minutes,
                             water_m3, salt_kg, nitrogen_kg, tds_kg_m3, card_minutes, drinking_warning)

close = lambda a, b, tol=1e-3: math.isclose(a, b, rel_tol=tol, abs_tol=tol)


def test_bottle_conversion():
    assert close(q_from_bottle(500, 30), 60.0)          # 500 mL in 30 s = 60 L/h


def test_flushing_drip_and_basin():
    assert close(flushing_share("drip", 6.0)[0], 6 / 64)       # 0.094
    assert close(flushing_share("basin", 6.0)[0], 6 / 28)      # 0.214


def test_flushing_cap_and_warning():
    lr, warn = flushing_share("drip", 25.0)
    assert lr == 0.30 and "flushing_capped" in warn and "salinity_high" in warn


def test_zone_not_palm():
    # 40 palms, 80 emitters at 8 L/h, 500 L per palm -> 1875 min/week, not 46.9 (the palm-vs-zone bug)
    z = Zone("t", palms=40, row_spacing_m=8, palm_spacing_m=8, method="drip", emitters=80, q_lph=8)
    assert close(minutes_for_litres(z, 500), 1875.0)


def test_basin_minutes():
    z = Zone("b", palms=40, row_spacing_m=8, palm_spacing_m=8, method="basin", outlet_lpm=600)
    assert close(minutes_for_litres(z, 1500), 100.0)    # 60,000 L at 600 L/min


def test_salt_piecewise():
    assert close(tds_kg_m3(Water(ec_sampled=4.0)), 2.56)
    assert close(tds_kg_m3(Water(ec_sampled=6.0)), 4.80)
    assert close(tds_kg_m3(Water(ec_sampled=6.0, tds_lab_mgl=4100)), 4.10)   # lab value wins


def test_salt_uses_sampled_value_once():
    w = Water(ec_sampled=6.0, well_share=0.5)          # raw well sample, half the mix is well water
    assert close(salt_kg(100, w), 240.0)               # 100 m3 x 4.8 kg/m3 x 0.5, not x 0.25


def test_nitrogen_units():
    assert close(nitrogen_kg(100, Water(nitrate_mgl=50, nitrate_as="NO3")), 1.1295)
    assert close(nitrogen_kg(100, Water(nitrate_mgl=50, nitrate_as="NO3-N")), 5.0)


def test_step_down_flat_weather():
    nxt, flag = next_minutes(1000, 20, 20, 500)
    assert close(nxt, 900) and flag is None


def test_step_down_never_above_weather_scaled():
    nxt, _ = next_minutes(1000, 20, 14, 500)           # weather drops 30 %
    assert close(nxt, 700)                             # not 850


def test_below_target_is_flagged_not_raised():
    nxt, flag = next_minutes(400, 20, 20, 500)
    assert close(nxt, 400) and flag == "below_target"


def test_card_rounding():
    z = Zone("c", 40, 8, 8, "drip", 80, 60, waterings_per_week=7)
    assert card_minutes(z, 1071) == 155


def test_water_volume():
    z = Zone("w", 40, 8, 8, "drip", 80, 60)
    assert close(water_m3(z, 1260), 100.8)


def test_drinking_warning():
    assert drinking_warning(Water(nitrate_mgl=90)) is True
    assert drinking_warning(Water(nitrate_mgl=40)) is False
    assert drinking_warning(Water(nitrate_mgl=12, nitrate_as="NO3-N")) is True    # 12 mg/L N = 53 mg/L NO3


def test_above_target_farm_never_raised_in_hotter_week():
    # Madinat Zayed case, 6 Dec: 1260 min now, target 1241, ET0 29.8 -> 37.0. v1.1 gave 1408; v1.2 holds.
    nxt, flag = next_minutes(1260, 29.8, 37.0, 1241)
    assert close(nxt, 1260) and flag is None


def test_below_target_farm_can_follow_hotter_week():
    # 400 min now, target 500, weather up 50 %: scaled 600 -> max(500, 540, 340) = 540
    nxt, flag = next_minutes(400, 20, 30, 500)
    assert close(nxt, 540) and flag is None