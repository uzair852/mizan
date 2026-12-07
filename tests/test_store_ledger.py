"""Tests for the weekly plan store, the reply ledger and the owner report. No internet needed:
the weather is replaced by fixed ET0 values. Run from the repo root: python -m pytest -q"""
from datetime import date, timedelta

import pytest

import core.store as store
from core.farm import load_farm
from core.ledger import week_ledger
from core.mizan_core import plan_week
from reports.owner_ar import owner_report, report_for_latest

DAY0 = date(2026, 12, 7)
ET0 = {"this": 24.0, "next": 22.0}


@pytest.fixture
def farm():
    return load_farm("farms/demo_liwa.json")


@pytest.fixture(autouse=True)
def fixed_weather(monkeypatch):
    def fake_weekly_plan(zone, water, minutes_this_week, site):
        p = plan_week(zone, water, minutes_this_week, ET0["this"], ET0["next"])
        p.update(site=site, et0_this_mm=ET0["this"], et0_next_mm=ET0["next"], et0_source="test",
                 minutes_this_week=minutes_this_week,
                 card_min_this_week=round(minutes_this_week / zone.waterings_per_week))
        return p
    monkeypatch.setattr(store, "weekly_plan", fake_weekly_plan)


def reply(day, zone, action, detail="", hour=18):
    ts = (DAY0 + timedelta(days=day)).isoformat() + f"T{hour:02d}:00:00"
    return {"timestamp": ts, "worker_id": "W1", "zone": zone, "action": action, "detail": detail}


# ---------- fix 1: a week's plan is frozen ----------

def test_plan_is_made_once_and_not_recomputed(farm, tmp_path):
    w1, created1 = store.make_week(farm, today=DAY0, plans_dir=tmp_path)
    ET0["next"] = 30.0                     # the weather changes the next day...
    w2, created2 = store.make_week(farm, today=DAY0 + timedelta(days=1), plans_dir=tmp_path)
    ET0["next"] = 22.0
    assert created1 and not created2
    assert w2["zones"]["Z1"]["card_min"] == w1["zones"]["Z1"]["card_min"]   # ...but the plan does not


def test_nothing_sendable_before_a_decision(farm, tmp_path):
    store.make_week(farm, today=DAY0, plans_dir=tmp_path)
    assert store.latest_sendable(farm.farm_id, tmp_path) is None


# ---------- fix 2: next week starts from what the worker was told ----------

def test_next_week_starts_from_approved_minutes(farm, tmp_path):
    w1, _ = store.make_week(farm, today=DAY0, plans_dir=tmp_path)
    store.decide(farm.farm_id, approve=True, plans_dir=tmp_path)
    w2, created = store.make_week(farm, today=DAY0 + timedelta(days=7), plans_dir=tmp_path)
    assert created and w2["week"] == 2
    assert w2["zones"]["Z1"]["minutes_this_week"] == w1["zones"]["Z1"]["card_min"] * 7
    assert w2["zones"]["Z1"]["card_min_this_week"] == w1["zones"]["Z1"]["card_min"]


def test_kept_week_shows_old_minutes_and_next_week_starts_from_them(farm, tmp_path):
    w1, _ = store.make_week(farm, today=DAY0, plans_dir=tmp_path)
    store.decide(farm.farm_id, approve=False, plans_dir=tmp_path)
    kept = store.latest_sendable(farm.farm_id, tmp_path)
    assert store.sent_view(kept, "Z1")["card_min"] == 180          # unchanged for the worker
    w2, _ = store.make_week(farm, today=DAY0 + timedelta(days=7), plans_dir=tmp_path)
    assert w2["zones"]["Z1"]["minutes_this_week"] == 1260


def test_unanswered_proposal_is_kept_automatically(farm, tmp_path):
    store.make_week(farm, today=DAY0, plans_dir=tmp_path)
    store.make_week(farm, today=DAY0 + timedelta(days=7), plans_dir=tmp_path)
    weeks = store.load_weeks(farm.farm_id, tmp_path)
    assert weeks[0]["status"] == "kept" and weeks[0]["auto_kept"]
    assert weeks[1]["zones"]["Z1"]["minutes_this_week"] == 1260


def test_decide_needs_a_proposal(farm, tmp_path):
    with pytest.raises(ValueError):
        store.decide(farm.farm_id, approve=True, plans_dir=tmp_path)


# ---------- fix 4: the ledger uses what the worker reported ----------

def test_ledger_counts_replies_not_the_plan(farm, tmp_path):
    w1, _ = store.make_week(farm, today=DAY0, plans_dir=tmp_path)
    store.decide(farm.farm_id, approve=True, plans_dir=tmp_path)
    week = store.latest_sendable(farm.farm_id, tmp_path)
    card = week["zones"]["Z1"]["card_min"]
    replies = [reply(d, "Z1", "done") for d in range(5)]
    replies += [reply(5, "Z1", "minutes", "100"), reply(6, "Z1", "problem", "pump")]
    replies += [reply(0, "Z1", "minutes", "50", hour=8)]          # earlier reply the same day: replaced
    led = week_ledger(farm, week, replies, today=DAY0 + timedelta(days=7))
    z1 = led["zones"]["Z1"]
    assert (z1["expected"], z1["confirmed"], z1["unconfirmed"]) == (7, 6, 0)
    assert z1["problems"] == {"pump": 1}
    assert z1["minutes_confirmed"] == 5 * card + 100
    assert z1["water_m3"] == pytest.approx((5 * card + 100) * 80 * 60 / 60 / 1000)


def test_ledger_counts_missing_replies_at_card_minutes(farm, tmp_path):
    store.make_week(farm, today=DAY0, plans_dir=tmp_path)
    store.decide(farm.farm_id, approve=True, plans_dir=tmp_path)
    week = store.latest_sendable(farm.farm_id, tmp_path)
    card = week["zones"]["Z1"]["card_min"]
    led = week_ledger(farm, week, [reply(0, "Z1", "done")], today=DAY0 + timedelta(days=4))
    z1 = led["zones"]["Z1"]
    assert (z1["expected"], z1["confirmed"], z1["unconfirmed"]) == (4, 1, 3)   # part week: 4 days so far
    assert z1["minutes_estimated"] == 4 * card and z1["minutes_confirmed"] == card


# ---------- fix 3: report wording and the further-saving line ----------

def test_report_has_no_under_watering_alarm_between_half_and_full_target(farm, tmp_path):
    w1, _ = store.make_week(farm, today=DAY0, plans_dir=tmp_path)
    text = report_for_latest(farm, "en", plans_dir=tmp_path, replies=[])
    z2 = w1["zones"]["Z2"]
    if 0.5 * z2["target_min"] <= z2["next_min"] < z2["target_min"]:
        assert "Z2 is under half" not in text
    assert "below the recommended amount" not in text


def test_report_flags_stress_check_below_half_target(farm, tmp_path):
    w1, _ = store.make_week(farm, today=DAY0, plans_dir=tmp_path)
    zone = farm.zones[0].zone
    p = dict(w1["zones"]["Z1"], next_min=0.4 * w1["zones"]["Z1"]["target_min"])
    assert "under half the FAO reference" in owner_report([(zone, p)], lang="en")


def test_report_shows_further_saving_when_above_local_estimate(farm, tmp_path):
    w1, _ = store.make_week(farm, today=DAY0, plans_dir=tmp_path)
    zone = farm.zones[0].zone
    text = owner_report([(zone, w1["zones"]["Z1"])], lang="en")
    assert "Possible further saving" in text


def test_report_uses_ledger_after_first_week(farm, tmp_path):
    store.make_week(farm, today=DAY0, plans_dir=tmp_path)
    store.decide(farm.farm_id, approve=True, plans_dir=tmp_path)
    store.make_week(farm, today=DAY0 + timedelta(days=7), plans_dir=tmp_path)
    replies = [reply(d, "Z1", "done") for d in range(7)] + [reply(1, "Z2", "problem", "power")]
    text = report_for_latest(farm, "en", plans_dir=tmp_path, replies=replies)
    assert "Water used in the last 7 days" in text and "confirmed by the worker" in text
    assert "The worker confirmed 7 of 9 expected waterings" in text
    assert "no power (1)" in text
    ar = report_for_latest(farm, "ar", plans_dir=tmp_path, replies=replies)
    assert "انقطاع الكهرباء" in ar
