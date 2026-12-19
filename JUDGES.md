# Mizan — Judges' Guide

**Tatweer Hackathon Ed. 2 · Track 1: Environment**  
- **Pitch deck:** [docs/Mizan_Pitch_Deck_Final.pptx](docs/Mizan_Pitch_Deck_Final.pptx)
- **Demo video:** [Watch the final Mizan demo video](https://drive.google.com/file/d/13Ayedrv6COTeJxPRAclpzX4WFKkr7RU6/view)
- **Worker card example:** [docs/card_example.png](docs/card_example.png)
- **3-year Liwa back-test chart:** [docs/backtest_chart.png](docs/backtest_chart.png)

## 1. How It Works (Data Flow & Architecture)

```text
Open-Meteo API (live weekly ET0)   Farm profile (farms/demo_liwa.json)
              │                                    │
              ▼                                    ▼
      core/weather.py  ──────────────►  core/plan.py + core/mizan_core.py (v1.2)
  (cached with fallback)                (FAO-56 / FAO-29: salinity, flushing,
                                         target L/palm, 10–15% cap, salt & N)
                                                   │
                                                   ▼
                                            core/store.py
                                      (saved once per week)
                                                   │
                                                   ▼
                                         reports/owner_ar.py
                                   (Arabic + English owner report)
                                                   │
                                     Owner replies /approve or /keep
                                                   │
                                                   ▼
                          delivery/card.py + delivery/voice.py + delivery/bot.py
                     (PNG card per zone + Hindi/Urdu voice note + Telegram buttons)
                                                   │
                                   Worker taps Done / Different minutes / Problem
                                                   │
                                                   ▼
                                            core/ledger.py
                                (anonymous IDs → feeds next week's report)