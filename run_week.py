"""The weekly command. Run from the repo root.

  python run_week.py farms/demo_liwa.json              make next week's plan (once a week) and the owner report
  python run_week.py farms/demo_liwa.json --approve    owner approved: the worker gets the new minutes
  python run_week.py farms/demo_liwa.json --keep       owner said no change: the worker keeps last week's minutes
  python run_week.py farms/demo_liwa.json --cards      write cards and voice notes for the current week
                                                       (to send by hand on WhatsApp); --lang hi,ur
  python run_week.py farms/demo_liwa.json --force      make a new plan even if one was made in the last 6 days
                                                       (use on purpose only, e.g. at the end of a short pilot week)

Plans are saved in data/plans/<farm_id>.json; outputs go to output/.
"""
import argparse
from datetime import date

from core.farm import load_farm
from core.plan import print_plan
from core.store import decide, latest_sendable, make_week, sent_view
from reports.owner_ar import report_for_latest, save_report


def main() -> None:
    ap = argparse.ArgumentParser(description="Mizan weekly run")
    ap.add_argument("farm", nargs="?", default="farms/demo_liwa.json")
    g = ap.add_mutually_exclusive_group()
    g.add_argument("--approve", action="store_true")
    g.add_argument("--keep", action="store_true")
    g.add_argument("--cards", action="store_true")
    ap.add_argument("--force", action="store_true")
    ap.add_argument("--lang", default="hi", help="voice languages for --cards, e.g. hi,ur")
    args = ap.parse_args()
    farm = load_farm(args.farm)

    if args.approve or args.keep:
        week = decide(farm.farm_id, approve=args.approve)
        print(f"Week {week['week']} for {farm.farm_id}: {week['status']}. Send it with --cards or the bot's /sendall.")
        return

    if args.cards:
        from delivery.card import make_card
        from delivery.voice import make_voice

        week = latest_sendable(farm.farm_id)
        if week is None:
            raise SystemExit("No approved or kept week yet. Approve the proposal first (--approve or --keep).")
        start = date.fromisoformat(week["week_start"])
        for fz in farm.zones:
            if fz.zone.name not in week["zones"]:
                continue
            p = sent_view(week, fz.zone.name)
            print(f"{fz.zone.name}: {p['card_min']} min -> card {make_card(fz.zone, p, start)}")
            for lang in args.lang.split(","):
                try:
                    print(f"   voice ({lang}): {make_voice(fz.zone, p, lang, start)}")
                except Exception as err:          # gTTS needs internet; cards are still written
                    print(f"   voice ({lang}) failed: {err}")
        return

    week, created = make_week(farm, force=args.force)
    print(("New plan saved" if created else "This week's plan already exists (unchanged)")
          + f": week {week['week']}, made {week['week_start']}, status {week['status']}\n")
    for fz in farm.zones:
        if fz.zone.name in week["zones"]:
            print_plan(fz.zone, week["zones"][fz.zone.name])
            print()
    ar, en = report_for_latest(farm, "ar"), report_for_latest(farm, "en")
    print(en)
    print(f"\nReport (Arabic + English): {save_report(ar, en, farm.farm_id, week['week'])}")
    if week["status"] == "proposed":
        print("Next: send the Arabic report to the owner, then run with --approve or --keep.")


if __name__ == "__main__":
    main()
