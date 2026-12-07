"""Weekly ledger from what the worker actually reported, not from the plan.

Reads data/replies.csv (written by the bot: timestamp, worker_id, zone, action, detail) and, for one
week, works out per zone:
  confirmed     waterings the worker confirmed (DONE, or a number of minutes)
  problems      days he reported a problem instead, with the reason
  unconfirmed   expected waterings with no reply (counted at the card's minutes, and shown as such)
and from those minutes: water (m3), salt (kg) and nitrogen (kg).

If he replies more than once for a zone on the same day, the last reply counts.
"""
import csv
from collections import Counter
from datetime import date, datetime, timedelta
from pathlib import Path

from core.mizan_core import nitrogen_kg, salt_kg, water_m3
from core.store import sent_minutes_per_watering

REPLIES_FILE = Path(__file__).resolve().parent.parent / "data" / "replies.csv"


def read_replies(path=None) -> list:
    p = Path(path or REPLIES_FILE)
    if not p.exists():
        return []
    with p.open(newline="", encoding="utf-8") as f:
        return list(csv.DictReader(f))


def week_ledger(farm, week: dict, replies: list, today: date = None) -> dict:
    """Ledger for one week record. 'today' ends the count early for a week still running."""
    start = date.fromisoformat(week["week_start"])
    end = min(today or date.today(), start + timedelta(days=7))      # exclusive
    days = max((end - start).days, 0)

    zones, totals = {}, Counter()
    for fz in farm.zones:
        zone = fz.zone
        if zone.name not in week["zones"]:
            continue
        rows = [r for r in replies if r["zone"] == zone.name
                and start <= datetime.fromisoformat(r["timestamp"]).date() < end]
        rows.sort(key=lambda r: r["timestamp"])
        last_per_day = {}
        for r in rows:
            last_per_day[datetime.fromisoformat(r["timestamp"]).date()] = r

        planned = sent_minutes_per_watering(week, zone.name)
        confirmed, problems, minutes_confirmed = 0, Counter(), 0.0
        for r in last_per_day.values():
            if r["action"] == "done":
                confirmed += 1
                minutes_confirmed += planned
            elif r["action"] == "minutes":
                confirmed += 1
                minutes_confirmed += float(r["detail"])
            elif r["action"] == "problem":
                problems[r["detail"] or "other"] += 1

        expected = round(zone.waterings_per_week * days / 7)
        unconfirmed = max(expected - confirmed - sum(problems.values()), 0)
        minutes_estimated = minutes_confirmed + unconfirmed * planned
        w_conf = water_m3(zone, minutes_confirmed)
        w_est = water_m3(zone, minutes_estimated)
        z = dict(expected=expected, confirmed=confirmed, unconfirmed=unconfirmed, problems=dict(problems),
                 planned_per_watering=planned, minutes_confirmed=minutes_confirmed,
                 minutes_estimated=minutes_estimated, water_confirmed_m3=w_conf, water_m3=w_est,
                 salt_kg=salt_kg(w_est, farm.water), n_kg=nitrogen_kg(w_est, farm.water))
        zones[zone.name] = z
        for k in ("expected", "confirmed", "unconfirmed", "water_confirmed_m3", "water_m3", "salt_kg", "n_kg"):
            totals[k] += z[k]
        totals.update({f"problem_{k}": v for k, v in problems.items()})

    problems_total = {k[len("problem_"):]: v for k, v in totals.items() if k.startswith("problem_")}
    return dict(week=week["week"], days=days, zones=zones, problems=problems_total,
                **{k: totals[k] for k in ("expected", "confirmed", "unconfirmed",
                                          "water_confirmed_m3", "water_m3", "salt_kg", "n_kg")})
