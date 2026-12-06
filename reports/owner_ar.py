"""Owner's weekly report, in Arabic (sent to the owner) and English (for the repo and judges).

Built only from plan numbers; nothing is typed by hand. The Arabic wording must be checked by a
native speaker before any owner receives it.
"""
from datetime import date
from pathlib import Path

OUT_DIR = Path(__file__).resolve().parent.parent / "output" / "reports"

AR = {
    "title": "ميزان: التقرير الأسبوعي للمزرعة، الأسبوع {week}",
    "water": "المياه المستخدمة هذا الأسبوع: {v:.0f} متر مكعب",
    "salt": "الأملاح التي دخلت التربة مع الماء: {v:.0f} كيلوغرام",
    "nitrogen": "النيتروجين الموجود في مياه البئر: {v:.1f} كيلوغرام. للعلم فقط، استشر مهندسك الزراعي قبل تقليل السماد",
    "done": "أكد العامل الري في {done} من {days} أيام",
    "plan_header": "الخطة المقترحة للأسبوع القادم:",
    "less": "المنطقة {zone}: {freq}، {new} دقيقة بدلا من {old} (توفير نحو {pct}٪ من المياه)",
    "more": "المنطقة {zone}: {freq}، {new} دقيقة بدلا من {old} (زيادة نحو {pct}٪ بسبب الطقس الأحر)",
    "same": "المنطقة {zone}: {freq}، {new} دقيقة، بدون تغيير",
    "salinity_high": "تنبيه: ملوحة مياه الري مرتفعة. يُنصح باستشارة مهندس زراعي",
    "below_target": "ملاحظة: الري في المنطقة {zone} أقل من الكمية الموصى بها",
    "drinking": "ملاحظة: نسبة النترات في مياه البئر أعلى من حد منظمة الصحة العالمية لمياه الشرب",
    "approve": "للموافقة على خطة الأسبوع القادم أرسل كلمة: موافق",
}

EN = {
    "title": "Mizan: weekly farm report, week {week}",
    "water": "Water used this week: {v:.0f} m³",
    "salt": "Salt carried into the soil: {v:.0f} kg",
    "nitrogen": "Nitrogen delivered by the well water: {v:.1f} kg. Information only; ask your agronomist before cutting fertiliser",
    "done": "The worker confirmed watering on {done} of {days} days",
    "plan_header": "Proposed for next week:",
    "less": "Zone {zone}: {freq}, {new} minutes instead of {old} (about {pct}% less water)",
    "more": "Zone {zone}: {freq}, {new} minutes instead of {old} (about {pct}% more, hotter weather)",
    "same": "Zone {zone}: {freq}, {new} minutes, no change",
    "salinity_high": "Warning: irrigation water salinity is high. Consider asking an agronomist",
    "below_target": "Note: watering in zone {zone} is below the recommended amount",
    "drinking": "Note: well-water nitrate is above the WHO drinking-water guideline",
    "approve": "To approve next week's plan, reply with the Arabic word for 'approve' (موافق)",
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


def owner_report(zone_plans, week: int = 1, done_days=None, lang: str = "ar") -> str:
    """zone_plans: list of (zone, plan dict). done_days: optional (confirmed, total) from the worker."""
    t = AR if lang == "ar" else EN
    lines = [t["title"].format(week=week), ""]

    lines.append(t["water"].format(v=sum(p["water_m3"] for _, p in zone_plans)))
    lines.append(t["salt"].format(v=sum(p["salt_kg"] for _, p in zone_plans)))
    lines.append(t["nitrogen"].format(v=sum(p["n_kg"] for _, p in zone_plans)))
    if done_days:
        lines.append(t["done"].format(done=done_days[0], days=done_days[1]))

    lines += ["", t["plan_header"]]
    notes = []
    for zone, p in zone_plans:
        old, new = p["card_min_this_week"], p["card_min"]
        pct = round(abs(p["next_min"] - p["minutes_this_week"]) / p["minutes_this_week"] * 100)
        key = "less" if new < old else "more" if new > old else "same"
        freq = frequency(zone.waterings_per_week, lang)
        lines.append(t[key].format(zone=zone.name, new=new, old=old, pct=pct, freq=freq))
        if "salinity_high" in p["warnings"] and t["salinity_high"] not in notes:
            notes.append(t["salinity_high"])
        if p["flag"] == "below_target":
            notes.append(t["below_target"].format(zone=zone.name))
        if p["drinking_warning"] and t["drinking"] not in notes:
            notes.append(t["drinking"])

    if notes:
        lines += [""] + notes
    lines += ["", t["approve"]]
    return "\n".join(lines)


def save_report(zone_plans, farm_id: str, week: int = 1, done_days=None) -> Path:
    """Write the Arabic and English reports to one UTF-8 text file. Returns the path."""
    OUT_DIR.mkdir(parents=True, exist_ok=True)
    path = OUT_DIR / f"report_{farm_id}_week{week}_{date.today().isoformat()}.txt"
    text = (owner_report(zone_plans, week, done_days, "ar") + "\n\n" + "-" * 40 + "\n\n"
            + owner_report(zone_plans, week, done_days, "en"))
    path.write_text(text, encoding="utf-8")
    return path


if __name__ == "__main__":
    from core.farm import load_farm
    from core.plan import weekly_plan

    farm = load_farm("farms/demo_liwa.json")
    zone_plans = [(fz.zone, weekly_plan(fz.zone, farm.water, fz.minutes_this_week, farm.site))
                  for fz in farm.zones]
    print(save_report(zone_plans, farm.farm_id, week=1, done_days=(7, 7)))