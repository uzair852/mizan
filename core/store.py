"""Weekly plan store: each week's plan is worked out once, saved, and only changed by the owner's decision.

One JSON file per farm in data/plans/ (IDs only). Each week record holds the weather used, the plan for
every zone, and a status:
  proposed  worked out, waiting for the owner
  approved  the owner approved: the worker gets the new minutes
  kept      the owner said no, or never answered: the worker keeps last week's minutes

Why this exists: the bot used to recompute the plan from that day's weather every time it sent a card,
so two workers (or the same worker on two days) could get different numbers. It also had no memory, so
every week restarted from the farm profile. Now the plan is frozen when it is made, and next week starts
from the minutes the worker was actually told to run.
"""
import json
from datetime import date, datetime
from pathlib import Path

from core.plan import weekly_plan

PLANS_DIR = Path(__file__).resolve().parent.parent / "data" / "plans"
MIN_DAYS_BETWEEN_WEEKS = 6     # a new plan is made at most once a week unless forced
SENDABLE = ("approved", "kept")


def _path(farm_id: str, plans_dir=None) -> Path:
    return Path(plans_dir or PLANS_DIR) / f"{farm_id}.json"


def load_weeks(farm_id: str, plans_dir=None) -> list:
    p = _path(farm_id, plans_dir)
    if not p.exists():
        return []
    return json.loads(p.read_text(encoding="utf-8"))["weeks"]


def save_weeks(farm_id: str, weeks: list, plans_dir=None) -> None:
    p = _path(farm_id, plans_dir)
    p.parent.mkdir(parents=True, exist_ok=True)
    p.write_text(json.dumps({"farm_id": farm_id, "weeks": weeks}, indent=2, ensure_ascii=False),
                 encoding="utf-8")


def sent_minutes_per_watering(week: dict, zone_name: str) -> int:
    """Minutes per watering the worker was told to run in this week."""
    z = week["zones"][zone_name]
    return z["card_min"] if week["status"] == "approved" else z["card_min_this_week"]


def sent_view(week: dict, zone_name: str) -> dict:
    """The plan as the worker sees it: the proposal if approved, otherwise last week's minutes unchanged."""
    p = dict(week["zones"][zone_name])
    if week["status"] != "approved":
        p["card_min"] = p["card_min_this_week"]
        p["next_min"] = p["minutes_this_week"]
    return p


def latest_week(farm_id: str, plans_dir=None):
    weeks = load_weeks(farm_id, plans_dir)
    return weeks[-1] if weeks else None


def latest_sendable(farm_id: str, plans_dir=None):
    """Newest week the worker may receive (approved or kept), or None."""
    return next((w for w in reversed(load_weeks(farm_id, plans_dir)) if w["status"] in SENDABLE), None)


def starting_minutes(farm, weeks: list) -> dict:
    """Weekly minutes per zone the worker is running now: the last card sent, else the farm profile."""
    last = next((w for w in reversed(weeks) if w["status"] in SENDABLE), None)
    out = {}
    for fz in farm.zones:
        name = fz.zone.name
        if last and name in last["zones"]:
            out[name] = sent_minutes_per_watering(last, name) * fz.zone.waterings_per_week
        else:
            out[name] = fz.minutes_this_week
    return out


def make_week(farm, today: date = None, force: bool = False, plans_dir=None):
    """Work out next week's plan once and save it as 'proposed'. Returns (week, created).

    If a plan was made less than 6 days ago, that plan is returned unchanged (created=False), so running
    this twice never changes the numbers. Use force=True only on purpose (e.g. a short pilot week).
    A previous proposal the owner never approved is marked 'kept': nothing changed for the worker.
    """
    today = today or date.today()
    weeks = load_weeks(farm.farm_id, plans_dir)
    if weeks:
        latest = weeks[-1]
        age = (today - date.fromisoformat(latest["week_start"])).days
        if age < MIN_DAYS_BETWEEN_WEEKS and not force:
            return latest, False
        if latest["status"] == "proposed":
            latest["status"] = "kept"
            latest["auto_kept"] = True

    start = starting_minutes(farm, weeks)
    zones, et0 = {}, None
    for fz in farm.zones:
        p = weekly_plan(fz.zone, farm.water, start[fz.zone.name], farm.site)
        zones[fz.zone.name] = p
        if et0 is None:
            et0 = {k: p[k] for k in ("et0_this_mm", "et0_next_mm", "et0_source")}

    week = {"week": len(weeks) + 1, "week_start": today.isoformat(),
            "created": datetime.now().isoformat(timespec="seconds"), "status": "proposed",
            **et0, "zones": zones}
    weeks.append(week)
    save_weeks(farm.farm_id, weeks, plans_dir)
    return week, True


def decide(farm_id: str, approve: bool, plans_dir=None) -> dict:
    """Record the owner's answer on the newest proposal: approve, or keep last week's minutes."""
    weeks = load_weeks(farm_id, plans_dir)
    if not weeks or weeks[-1]["status"] != "proposed":
        raise ValueError("There is no proposed week waiting for a decision. Run run_week.py first.")
    weeks[-1]["status"] = "approved" if approve else "kept"
    weeks[-1]["decided"] = datetime.now().isoformat(timespec="seconds")
    save_weeks(farm_id, weeks, plans_dir)
    return weeks[-1]
