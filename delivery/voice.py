"""Worker voice note: the week's number and why it changed, in the worker's language.

Uses gTTS (Google text-to-speech, needs internet). Every script must be checked by a native
speaker before a worker hears it. Hindi and Urdu first; add more languages to SCRIPTS.
"""
from datetime import date
from pathlib import Path

from gtts import gTTS

from delivery.card import change_reason

OUT_DIR = Path(__file__).resolve().parent.parent / "output" / "voice"

SCRIPTS = {
    "hi": {
        "base": "ज़ोन {zone}। इस हफ़्ते हर दिन {new} मिनट पानी दें।",
        "cooler": "मौसम ठंडा है, इसलिए पिछले हफ़्ते के {old} मिनट से कम।",
        "hotter": "मौसम गरम है, इसलिए पिछले हफ़्ते के {old} मिनट से थोड़ा ज़्यादा।",
        "saving": "पानी बचाने के लिए, पिछले हफ़्ते के {old} मिनट से थोड़ा कम। पेड़ों को पूरा पानी मिलेगा।",
        "same": "पिछले हफ़्ते जितना ही।",
        "end": "पानी देने के बाद बटन दबाएँ। शुक्रिया।",
    },
    "ur": {
        "base": "زون {zone}۔ اس ہفتے ہر روز {new} منٹ پانی دیں۔",
        "cooler": "پچھلے ہفتے {old} منٹ تھے۔ موسم ٹھنڈا ہے، اس لیے اب کم۔",
        "hotter": "پچھلے ہفتے {old} منٹ تھے۔ موسم گرم ہے، اس لیے اب تھوڑا زیادہ۔",
        "saving": "پچھلے ہفتے {old} منٹ تھے۔ پانی بچانے کے لیے اب تھوڑا کم۔ درختوں کو پورا پانی ملے گا۔",
        "same": "پچھلے ہفتے جتنا ہی۔",
        "end": "پانی دینے کے بعد بٹن دبائیں۔ شکریہ۔",
    },
}

# Languages whose scripts read numbers better in their own digits.
URDU_DIGITS = str.maketrans("0123456789", "۰۱۲۳۴۵۶۷۸۹")


def zone_label(name: str) -> str:
    """'Z1' -> '1', so the voice says 'zone 1' rather than spelling out 'Z1'."""
    return name.lstrip("Zz") or name


def voice_text(zone, p: dict, lang: str) -> str:
    s = SCRIPTS[lang]
    reason = change_reason(p)
    parts = [
        s["base"].format(zone=zone_label(zone.name), new=p["card_min"]),
        s[reason].format(old=p["card_min_this_week"]),
        s["end"],
    ]
    text = " ".join(parts)
    if lang == "ur":
        text = text.translate(URDU_DIGITS)
    return text


def make_voice(zone, p: dict, lang: str, week_start: date = None) -> Path:
    """Save the voice note as an MP3. Returns the file path."""
    week_start = week_start or date.today()
    OUT_DIR.mkdir(parents=True, exist_ok=True)
    path = OUT_DIR / f"voice_{zone.name}_{p.get('site', 'farm')}_{lang}_{week_start.isoformat()}.mp3"
    gTTS(text=voice_text(zone, p, lang), lang=lang, slow=False).save(str(path))
    return path


if __name__ == "__main__":
    from core.mizan_core import Zone, Water
    from core.plan import weekly_plan

    zone = Zone("Z1", palms=40, row_spacing_m=8, palm_spacing_m=8, method="drip",
                emitters=80, q_lph=60, waterings_per_week=7)
    water = Water(ec_sampled=6.0, nitrate_mgl=90, nitrate_as="NO3", well_share=1.0)
    plan = weekly_plan(zone, water, minutes_this_week=180 * 7, site="liwa")
    for lang in SCRIPTS:
        print(voice_text(zone, plan, lang))
        print(f"  -> {make_voice(zone, plan, lang)}")