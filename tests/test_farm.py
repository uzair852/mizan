"""Tests for farm profile loading and checks. Run from the repo root: python -m pytest -q"""
import json

import pytest

from core.farm import load_farm


def write_profile(tmp_path, **changes):
    profile = {
        "farm_id": "T01",
        "site": "liwa",
        "water": {"ec_sampled": 6.0, "nitrate_mgl": 90, "nitrate_as": "NO3", "well_share": 1.0},
        "zones": [{"name": "Z1", "palms": 40, "row_spacing_m": 8, "palm_spacing_m": 8, "method": "drip",
                   "emitters": 80, "q_lph": 60, "waterings_per_week": 7, "minutes_per_watering": 180}],
    }
    profile.update(changes)
    path = tmp_path / "farm.json"
    path.write_text(json.dumps(profile), encoding="utf-8")
    return path


def test_demo_profile_loads():
    farm = load_farm("farms/demo_liwa.json")
    assert farm.site == "liwa" and len(farm.zones) == 2
    assert farm.zones[0].minutes_this_week == 1260


def test_valid_profile(tmp_path):
    farm = load_farm(write_profile(tmp_path))
    assert farm.zones[0].zone.emitters == 80 and farm.water.ec_sampled == 6.0


def test_unknown_method(tmp_path):
    zones = [{"name": "Z1", "palms": 40, "row_spacing_m": 8, "palm_spacing_m": 8, "method": "sprinkler",
              "minutes_per_watering": 60}]
    with pytest.raises(ValueError, match="method must be"):
        load_farm(write_profile(tmp_path, zones=zones))


def test_drip_needs_emitters(tmp_path):
    zones = [{"name": "Z1", "palms": 40, "row_spacing_m": 8, "palm_spacing_m": 8, "method": "drip",
              "minutes_per_watering": 60}]
    with pytest.raises(ValueError, match="drip needs"):
        load_farm(write_profile(tmp_path, zones=zones))


def test_minutes_sanity_limit(tmp_path):
    zones = [{"name": "Z1", "palms": 40, "row_spacing_m": 8, "palm_spacing_m": 8, "method": "drip",
              "emitters": 80, "q_lph": 60, "minutes_per_watering": 900}]
    with pytest.raises(ValueError, match="minutes_per_watering"):
        load_farm(write_profile(tmp_path, zones=zones))


def test_unknown_site(tmp_path):
    with pytest.raises(ValueError, match="site"):
        load_farm(write_profile(tmp_path, site="dubai"))


def test_water_needs_salinity(tmp_path):
    with pytest.raises(ValueError, match="ec_sampled"):
        load_farm(write_profile(tmp_path, water={"nitrate_mgl": 10}))