"""Owner's weekly report, in Arabic (sent to the owner) and English (for the repo and judges).

Built only from saved plan and ledger numbers; nothing is typed by hand. The Arabic wording must be
checked by a native speaker before any owner receives it.

Order follows what the owner cares about (pumping is cheap for farms, so water cost is not the hook):
water and salt that went into his soil, nitrogen his well already supplied, what the worker confirmed,
next week's plan, then notes.
"""
from datetime import date
from pathlib import Path

from core.mizan_core import water_m3

OUT_DIR = Path(__file__).resolve().parent.parent / "output" / "reports"

# Local lysimeter research in Abu Dhabi found date palms use less than half of the FAO-56 estimate.
# Mizan's target uses the FAO figure (on purpose, so it never cuts below textbook need). The report
# shows the gap down to half the FAO figure as a possible further saving, for the agronomist to judge.
LOCAL_USE_FACTOR = 0.5
STRESS_CHECK_FACTOR = 0.5    # note only when next week's minutes fall below half the FAO reference

AR = {
    "title": "ميزان: التقرير الأسبوعي للمزرعة، الأسبوع {week}",
    "water_ledger": "المياه المستخدمة خلال آخر {days} أيام: {v:.0f} متر مكعب ({c:.0f} منها أكدها العامل)",
    "water_plan": "المياه المستخدمة أسبوعيا حسب الجدول الحالي (تقدير): {v:.0f} متر مكعب",
    "salt": "الأملاح التي دخلت التربة مع هذه المياه: {v:.0f} كيلوغرام",
    "nitrogen": "النيتروجين الموجود في مياه البئر: {v:.1f} كيلوغرام. للعلم فقط، استشر مهندسك الزراعي قبل تقليل السماد",
    "done": "أكد العامل {done} من {expected} مرات ري متوقعة",
    "problems": "أبلغ العامل عن: {items}",
    "reason": {"pump": "عطل في المضخة", "pressure": "ضغط الماء منخفض", "power": "انقطاع الكهرباء", "owner": "بطلب من المالك", "other": "سبب آخر"},
    "auto_kept": "لم تتم الموافقة على خطة الأسبوع الماضي، فبقيت الدقائق كما هي",
    "plan_header": "الخطة المقترحة للأسبوع القادم:",
    "less": "المنطقة {zone}: {freq}، {new} دقيقة بدلا من {old} (توفير نحو {pct}٪ من المياه)",
    "more": "المنطقة {zone}: {freq}، {new} دقيقة بدلا من {old} (زيادة نحو {pct}٪ بسبب الطقس الأحر)",
    "same": "المنطقة {zone}: {freq}، {new} دقيقة، بدون تغيير",
    "further": ("توفير إضافي محتمل (تقدير للنقاش مع مهندسك الزراعي): حتى {m3:.0f} متر مكعب من المياه "
                "و{salt:.0f} كيلوغرام أملاح أقل أسبوعيا، إذا كان استهلاك النخيل الفعلي قريبا من نتائج "
                "الأبحاث المحلية (نحو نصف تقدير الفاو)"),
    "salinity_high": "تنبيه: ملوحة مياه الري مرتفعة. يُنصح باستشارة مهندس زراعي",
    "stress_check": ("ملاحظة: الري في المنطقة {zone} أقل من نصف الكمية المرجعية للفاو. افحص النخيل بحثا عن "
                     "علامات العطش واستشر مهندسك الزراعي"),
    "drinking": "ملاحظة: نسبة النترات في مياه البئر أعلى من حد منظمة الصحة العالمية لمياه الشرب، فلا تُشرب دون معالجة",
    "approve": "للموافقة على خطة الأسبوع القادم أرسل كلمة: موافق. ولإبقاء الدقائق كما هي أرسل: بدون تغيير",
}

EN = {
    "title": "Mizan: weekly farm report, week {week}",
    "water_ledger": "Water used in the last {days} days: {v:.0f} m³ ({c:.0f} m³ confirmed by the worker)",
    "water_plan": "Water used per week on the current schedule (estimate): {v:.0f} m³",
    "salt": "Salt carried into the soil with this water: {v:.0f} kg",
    "nitrogen": "Nitrogen delivered by the well water: {v:.1f} kg. Information only; ask your agronomist before cutting fertiliser",
    "done": "The worker confirmed {done} of {expected} expected waterings",
    "problems": "The worker reported: {items}",
    "reason": {"pump": "pump problem", "pressure": "low water pressure", "power": "no power", "owner": "owner's instruction", "other": "other reason"},
    "auto_kept": "Last week's plan was not approved, so the minutes stayed the same",
    "plan_header": "Proposed for next week:",
    "less": "Zone {zone}: {freq}, {new} minutes instead of {old} (about {pct}% less water)",
    "more": "Zone {zone}: {freq}, {new} minutes instead of {old} (about {pct}% more, hotter weather)",
    "same": "Zone {zone}: {freq}, {new} minutes, no change",
    "further": ("Possible further saving (an estimate to discuss with your agronomist): up to {m3:.0f} m³ of water "
                "and {salt:.0f} kg less salt a week, if the palms' real use is close to local research "
                "(about half the FAO estimate)"),
    "salinity_high": "Warning: irrigation water salinity is high. Consider asking an agronomist",
    "stress_check": ("Note: watering in zone {zone} is under half the FAO reference amount. Check the palms "
                     "for signs of stress and ask your agronomist"),
    "drinking": "Note: well-water nitrate is above the WHO drinking-water guideline; do not drink it untreated",
    "approve": "To approve next week's plan, reply موافق (approve). To keep the minutes unchanged, reply بدون تغيير (no change)",
}


def frequency(n: int, lang: str) -> str:
    """How often the zone is watered, e.g. 'every day' or '2 times a week'."""
    if lang == "ar":
        if n == 7:
            return "يوميا"
        if n == 1:
            return "مرة واحدة في الأسبوع"
        if n == 2:
            return "مرتين في الأسبوع"
        return f"{n} مرات في الأسبوع"
    if n == 7:
        return "every day"
    if n == 1:
        return "once a week"
    return f"{n} times a week"


def further_saving(zone, p: dict):
    """(m3, salt kg) a week between next week's minutes and half the FAO target, or (0, 0)."""
    gap_min = p["next_min"] - LOCAL_USE_FACTOR * p["target_min"]
    if gap_min <= 0:
        return 0.0, 0.0
    m3 = water_m3(zone, gap_min)
    salt_per_m3 = p["salt_kg"] / p["water_m3"] if p["water_m3"] else 0.0
    return m3, m3 * salt_per_m3


def owner_report(zone_plans, week: int = 1, ledger: dict = None, lang: str = "ar",
                 auto_kept: bool = False) -> str:
    """zone_plans: list of (zone, plan dict) for next week's proposal.
    ledger: core.ledger.week_ledger() for the week just run, or None in the first week (then water,
    salt and nitrogen are estimated from the current schedule and labelled as an estimate)."""
    t = AR if lang == "ar" else EN
    lines = [t["title"].format(week=week), ""]

    if ledger and ledger["days"] > 0:
        lines.append(t["water_ledger"].format(days=ledger["days"], v=ledger["water_m3"],
                                              c=ledger["water_confirmed_m3"]))
        lines.append(t["salt"].format(v=ledger["salt_kg"]))
        lines.append(t["nitrogen"].format(v=ledger["n_kg"]))
        lines.append(t["done"].format(done=ledger["confirmed"], expected=ledger["expected"]))
        if ledger["problems"]:
            items = "، ".join if lang == "ar" else ", ".join
            lines.append(t["problems"].format(items=items(f"{t['reason'].get(k, k)} ({v})"
                                                          for k, v in ledger["problems"].items())))
    else:
        lines.append(t["water_plan"].format(v=sum(p["water_m3"] for _, p in zone_plans)))
        lines.append(t["salt"].format(v=sum(p["salt_kg"] for _, p in zone_plans)))
        lines.append(t["nitrogen"].format(v=sum(p["n_kg"] for _, p in zone_plans)))
    if auto_kept:
        lines.append(t["auto_kept"])

    lines += ["", t["plan_header"]]
    notes, save_m3, save_salt = [], 0.0, 0.0
    for zone, p in zone_plans:
        old, new = p["card_min_this_week"], p["card_min"]
        pct = round(abs(p["next_min"] - p["minutes_this_week"]) / p["minutes_this_week"] * 100)
        key = "less" if new < old else "more" if new > old else "same"
        freq = frequency(zone.waterings_per_week, lang)
        lines.append(t[key].format(zone=zone.name, new=new, old=old, pct=pct, freq=freq))

        m3, salt = further_saving(zone, p)
        save_m3, save_salt = save_m3 + m3, save_salt + salt
        if "salinity_high" in p["warnings"] and t["salinity_high"] not in notes:
            notes.append(t["salinity_high"])
        if p["next_min"] < STRESS_CHECK_FACTOR * p["target_min"]:
            notes.append(t["stress_check"].format(zone=zone.name))
        if p["drinking_warning"] and t["drinking"] not in notes:
            notes.append(t["drinking"])

    if save_m3 >= 1:
        lines += ["", t["further"].format(m3=save_m3, salt=save_salt)]
    if notes:
        lines += [""] + notes
    lines += ["", t["approve"]]
    return "\n".join(lines)


def report_for_latest(farm, lang: str = "ar", plans_dir=None, replies=None) -> str:
    """Report for the newest saved week: its proposal, plus the ledger of the week before it."""
    from core.ledger import read_replies, week_ledger
    from core.store import load_weeks

    weeks = load_weeks(farm.farm_id, plans_dir)
    if not weeks:
        raise ValueError("No saved plan yet. Run: python run_week.py <farm file>")
    latest = weeks[-1]
    zone_plans = [(fz.zone, latest["zones"][fz.zone.name]) for fz in farm.zones if fz.zone.name in latest["zones"]]
    ledger, auto_kept = None, False
    if len(weeks) > 1:
        prev = weeks[-2]
        replies = read_replies() if replies is None else replies
        ledger = week_ledger(farm, prev, replies, today=date.fromisoformat(latest["week_start"]))
        auto_kept = bool(prev.get("auto_kept"))
    return owner_report(zone_plans, week=latest["week"], ledger=ledger, lang=lang, auto_kept=auto_kept)


def save_report(text_ar: str, text_en: str, farm_id: str, week: int) -> Path:
    """Write the Arabic and English reports to one UTF-8 text file. Returns the path."""
    OUT_DIR.mkdir(parents=True, exist_ok=True)
    path = OUT_DIR / f"report_{farm_id}_week{week}_{date.today().isoformat()}.txt"
    path.write_text(text_ar + "\n\n" + "-" * 40 + "\n\n" + text_en, encoding="utf-8")
    return path


if __name__ == "__main__":
    import sys

    from core.farm import load_farm

    farm = load_farm(sys.argv[1] if len(sys.argv) > 1 else "farms/demo_liwa.json")
    print(report_for_latest(farm, "ar"))
    print()
    print(report_for_latest(farm, "en"))
