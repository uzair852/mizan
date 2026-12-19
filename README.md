# Mizan (ميزان): the farm's water balance

**A weekly, water-aware watering schedule for date palm farms in Al Dhafra, UAE.**
Tatweer Hackathon Edition 2 · Track 1: Environment

Each week Mizan tells the worker who runs the pump how many minutes to water each zone, as one picture card and a short voice note in his own language. It tells the owner, in Arabic, how much water the farm used, how much salt that water carried into the soil, and how much nitrogen the well water already delivered. Nothing needs to be installed on the farm.

<p align="center"><img src="docs/card_example.png" width="300" alt="Example worker card: zone 1, 155 minutes every day, down from 180 because of a cooler week"></p>

- **Pitch deck:** [docs/Mizan_Pitch_Deck_Final.pptx](docs/Mizan_Pitch_Deck_Final.pptx)

## Demo

**Video:** [Mizan working core demo](https://drive.google.com/file/d/13Ayedrv6COTeJxPRAclpzX4WFKkr7RU6/view). It shows the weekly plan, the Arabic and English owner report, owner approval, the worker card and Urdu voice note, and the worker's replies.

The worker's replies are saved under anonymous IDs: one confirmed watering, one different-minutes report (50) and one problem (no power).

<p align="center"><img src="docs/replies_log_example.png" width="420" alt="Replies log: Z1 done, Z2 minutes 50, Z2 problem power, all under anonymous worker ID W1"></p>

## The problem

- Agriculture uses most of Abu Dhabi's groundwater, and most of that goes to date palms. An Environment Agency – Abu Dhabi study found farms applying about three times the water their palms needed.
- Al Dhafra's wells are often brackish and high in nitrate. Every extra cubic metre pumped leaves salt in the root zone, and owners buy nitrogen fertiliser their water already supplies.
- Watering is set by habit, not by the weather or the water. The worker who turns the pump on gets no farm-specific instruction in his language, and the owner never sees salt or nitrogen as a weekly number.

## How it works

```
 farm profile (once)          weather (weekly)
 zones, palms, spacing,       ET0: last 7 days actual,
 drip or basin, flow,         next 7 days forecast
 water EC / nitrate                 │
        └──────────────┬────────────┘
                       ▼
               Mizan engine (7 formulas)
                       │
        ┌──────────────┼───────────────────┐
        ▼              ▼                   ▼
  owner report    worker card +       saved plan
  (Arabic):       voice note          (frozen for
  water, salt,    (sent only after     the week)
  nitrogen,       the owner approves)
  next week's          │
  proposal             ▼
                 worker replies: DONE, actual minutes, or a reason
                       │
                       ▼
                 ledger for next week's report (what really happened)
```

1. **Once a week**, `run_week.py` pulls weather, works out next week's minutes for every zone, saves the plan, and writes the owner report.
2. **The owner approves** (or keeps last week's minutes). No change reaches the worker without approval.
3. **The worker gets the card and voice note** and replies each day: DONE, the minutes he actually ran, or a problem (pump, power, owner's instruction, other).
4. **Next week's report** uses what the worker reported, not what was planned.

## Quick start

Python 3.10 or later.

```bash
pip install -r requirements.txt
python -m pytest -q                                   # 35 tests, no internet needed

python run_week.py farms/demo_liwa.json               # plan next week + owner report (needs internet for weather)
python run_week.py farms/demo_liwa.json --approve     # owner approved
python run_week.py farms/demo_liwa.json --cards --lang hi,ur   # cards + voice notes in output/
```

Telegram bot for the pilot:

```bash
export MIZAN_BOT_TOKEN=...        # from BotFather
export MIZAN_ADMIN_ID=...         # your chat ID (send /whoami to the bot)
export MIZAN_FARM=farms/demo_liwa.json
python -m delivery.bot
```

| Bot command | Who | What it does |
|---|---|---|
| `/start` | worker | choose Hindi or Urdu; receive the current week's card and voice note |
| `/newweek` | admin | make next week's plan (once a week) and get the owner report |
| `/approve`, `/keep` | admin | record the owner's answer |
| `/sendall` | admin | send the decided week to every registered worker |
| `/report` | admin | the owner report, Arabic then English |

A new farm needs only a new JSON profile in `farms/` (see `farms/demo_liwa.json`); the loader checks every field and reports all problems at once.

## The formulas (v1.2)

Units are fixed in code: emitter flow Q in L/h, basin outlet flow in L/min, ET0 in mm/week, spacing in m, salinity in dS/m.

| # | What | Formula |
|---|---|---|
| 1 | Blended salinity | EC_mix = EC_sampled × f (f = share of well water; 1 if sampled after blending) |
| 2 | Flushing share | daily drip/bubbler: EC_mix ÷ 64 · basin: EC_mix ÷ (5 × 6.8 − EC_mix) · capped at 0.30 |
| 3 | Target | L/palm = ET0_next × 0.95 × (row × in-row spacing) ÷ (1 − LR); drip minutes = L × palms ÷ (emitters × Q) × 60; basin minutes = L × palms ÷ outlet flow |
| 4 | Next week | scale this week's minutes by ET0_next ÷ ET0_this; above target: step down at most 10 % below the weather-scaled value and never below 85 % of this week; never above the weather-scaled value; a farm already at or above target is never raised |
| 5 | Water | minutes × emitters × Q ÷ 60 ÷ 1000 (drip), minutes × outlet flow ÷ 1000 (basin) |
| 6 | Salt | water × TDS_sampled × f; TDS = lab value, else 0.64 × EC below 5 dS/m, 0.80 × EC from 5 dS/m |
| 7 | Nitrogen | water × NO3_sampled × k ÷ 1000 × f; k = 0.226 for NO3, 1.0 for NO3-N |

**Safety by design**

- The target uses the FAO-56 crop coefficient for date palms (0.95) and the full ground area per palm. Local research shows palms use less than this, so the target errs high and Mizan never steps a farm below textbook need.
- Cuts are gradual (at most 10–15 % a week) and every change needs the owner's approval.
- The report shows a *possible further saving* down to half the FAO figure, as an estimate for the owner's agronomist, never as an instruction.
- Salinity above 7 dS/m triggers a warning; nitrate above the WHO drinking-water guideline (50 mg/L) triggers a "do not drink untreated" note.

**Sources:** FAO Irrigation and Drainage Paper 29 Rev. 1 (date palm salt tolerance); FAO-56 Table 12 (date palm Kc 0.90 / 0.95 / 0.95); Colorado State University Extension (EC to TDS factors); WHO drinking-water guideline for nitrate; weather from [Open-Meteo](https://open-meteo.com) (free for non-commercial use).
Over-irrigation: EAD and Plant & Food Research (New Zealand) sap-flow study, reported in The National, 25 Feb 2022, ["Software could help to save up to 80 per cent of water used on UAE farms"](https://www.thenationalnews.com/uae/environment/2022/02/25/software-could-help-to-save-up-to-80-per-cent-of-water-used-on-uae-farms).
Palm water use below FAO-56: Al Muaini, A. et al., "Water use of date palms in the saline desert soils of the United Arab Emirates", Acta Horticulturae 1178, pp. 67–74 ([ISHS](https://ishs.org/ishs-article/1178_12/)).
## Repository layout

```
core/mizan_core.py     the seven formulas (unit-tested)
core/weather.py        weekly ET0 from Open-Meteo, cached, with fallback to the last saved copy
core/farm.py           farm profile loading and input checks
core/plan.py           live weather + formulas for one zone
core/store.py          weekly plans saved once, approve / keep, next week starts from what was sent
core/ledger.py         water, salt and nitrogen from the worker's replies
delivery/card.py       worker card (PNG)
delivery/voice.py      voice note (Hindi, Urdu; more to come)
delivery/bot.py        Telegram bot for the pilot
reports/owner_ar.py    owner report, Arabic and English
run_week.py            the weekly command
farms/                 farm profiles (IDs only)
tests/                 unit and integration tests
```

## Privacy

- Farm and worker IDs only (for example `DEMO01`, `W1`). No names, phone numbers or exact locations are stored in the repository.
- Weather uses approximate town centres, not farm coordinates.
- Raw pilot logs (`data/`) are kept out of git; only anonymised summaries are published.

## Status

| Part | Status |
|---|---|
| Formulas, weather, farm profiles, plan store, ledger | done, tested |
| Worker card, voice notes (Hindi, Urdu), Arabic owner report | done; wording checked by native speakers before use |
| Telegram bot with approval flow | done |
| Three-year weather back-test and judge page | in progress |
| Phone-on-the-pump run-time logger (optional) | planned |
| Meter-photo check | planned |

## Changes since Milestone 3

- **Updated worker cards (`docs/card_example.png`):** Replaced the old "reply DONE" footer with "After watering, press the DONE button" and enlarged watering-day badges for non-daily basin zones (e.g., `2 DAYS A WEEK` on Zone Z2).
- **New "low pressure" problem option:** Added low water pressure (`پانی کا پریشر کم`) to the worker problem-reporting menu, directly reflecting feedback from our Liwa tester session.
- **3-year Liwa weather back-test (`backtest.py`, `plot_backtest.py`, `docs/backtest_chart.png`):** Replayed 155 simulated weeks of real Open-Meteo Liwa ET0 (Dec 2023 – Nov 2026) through formula v1.2 on the 65-palm simulated farm (`farms/demo_liwa.json`).
  - vs. fixed peak-summer habit: **41.3% water saved** (8,010 m³/yr), **38.4 t/yr salt avoided**, **162.9 kg/yr well nitrogen avoided**.
  - vs. 1.5× over-pumping habit: **59.6% water saved** (17,350 m³/yr), **83.3 t/yr salt avoided**, **352.8 kg/yr well nitrogen avoided**.
- **Updated final demo video:** Re-recorded to show the new Z1/Z2 cards, `2 DAYS A WEEK` badge, Urdu voice note, and the `low pressure` problem option.

## Existing solutions

Irrigation calculators already exist, including ADAFSA's Ghars platform and EAD's crop water calculator. Mizan's difference is what happens after the calculation: a weekly schedule for one specific farm pushed to the worker in his language, a reply loop that records what really happened, and a salt and nitrogen balance in kilograms for the owner. It could run on top of existing platforms.

## AI tools used

- Claude (Anthropic): reviewing the formulas and sources, drafting code and tests, drafting documentation.

## Licence

MIT. See [LICENSE](LICENSE).
