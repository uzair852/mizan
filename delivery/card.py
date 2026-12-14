"""Worker card: one PNG per zone per week.

Numbers and pictures carry the message; the voice note carries the language.
The card shows: zone, week, minutes per watering (big), watering days, the change from
last week, and a picture for why it changed.
"""
import math
from datetime import date, timedelta
from pathlib import Path

from PIL import Image, ImageDraw, ImageFont

W, H = 1080, 1350
BG = (250, 247, 240)
WHITE = (255, 255, 255)
INK = (30, 41, 59)
MUTED = (100, 116, 139)
LINE = (226, 232, 240)
GREEN = (22, 128, 61)
BLUE = (37, 99, 235)
ORANGE = (234, 88, 12)
TEAL = (13, 148, 136)
OUT_DIR = Path(__file__).resolve().parent.parent / "output" / "cards"

REASONS = {
    "cooler": ("Cooler week", "Less water needed"),
    "hotter": ("Hotter week", "A little more water"),
    "saving": ("Saving water", "Same palms, less water"),
    "same": ("No change", "Same as last week"),
}


def _font(size: int, bold: bool = False):
    names = ["arialbd.ttf", "DejaVuSans-Bold.ttf"] if bold else ["arial.ttf", "DejaVuSans.ttf"]
    for name in names:
        try:
            return ImageFont.truetype(name, size)
        except OSError:
            pass
    return ImageFont.load_default(size=size)


def _center(d, y, text, font, fill):
    d.text(((W - d.textlength(text, font=font)) / 2, y), text, font=font, fill=fill)


def _sun(d, cx, cy, r, color):
    for i in range(8):
        a = i * math.pi / 4
        d.line([(cx + math.cos(a) * (r + 10), cy + math.sin(a) * (r + 10)),
                (cx + math.cos(a) * (r + 30), cy + math.sin(a) * (r + 30))], fill=color, width=8)
    d.ellipse([cx - r, cy - r, cx + r, cy + r], fill=color)


def _drop(d, cx, cy, r, color):
    d.ellipse([cx - r, cy - r, cx + r, cy + r], fill=color)
    d.polygon([(cx - r * 0.87, cy - r * 0.5), (cx, cy - r * 2.1), (cx + r * 0.87, cy - r * 0.5)], fill=color)


def _vertical_arrow(d, cx, cy, up, color, s=34):
    if up:
        d.rectangle([cx - s * 0.3, cy - s * 0.2, cx + s * 0.3, cy + s], fill=color)
        d.polygon([(cx, cy - s * 1.1), (cx - s * 0.8, cy - s * 0.1), (cx + s * 0.8, cy - s * 0.1)], fill=color)
    else:
        d.rectangle([cx - s * 0.3, cy - s, cx + s * 0.3, cy + s * 0.2], fill=color)
        d.polygon([(cx, cy + s * 1.1), (cx - s * 0.8, cy + s * 0.1), (cx + s * 0.8, cy + s * 0.1)], fill=color)


def _right_arrow(d, x, y, length, color):
    d.line([(x, y), (x + length - 20, y)], fill=color, width=12)
    d.polygon([(x + length, y), (x + length - 34, y - 26), (x + length - 34, y + 26)], fill=color)


def change_reason(p: dict) -> str:
    """Why the card changed: cooler, hotter, saving (step-down) or same."""
    now, nxt = p["card_min_this_week"], p["card_min"]
    if nxt < now:
        return "cooler" if p["et0_next_mm"] < 0.97 * p["et0_this_mm"] else "saving"
    if nxt > now:
        return "hotter"
    return "same"


def make_card(zone, p: dict, week_start: date = None) -> Path:
    """Draw the worker card for one zone and save it as a PNG. Returns the file path."""
    week_start = week_start or date.today()
    week_end = week_start + timedelta(days=6)
    now, nxt = p["card_min_this_week"], p["card_min"]
    reason = change_reason(p)

    img = Image.new("RGB", (W, H), BG)
    d = ImageDraw.Draw(img)

    # Header band
    d.rectangle([0, 0, W, 150], fill=TEAL)
    d.text((60, 45), "MIZAN", font=_font(60, True), fill=WHITE)
    zone_text = f"ZONE {zone.name}"
    f_zone = _font(60, True)
    d.text((W - 60 - d.textlength(zone_text, font=f_zone), 45), zone_text, font=f_zone, fill=WHITE)

    # Week
    _center(d, 185, f"{week_start:%d %b} - {week_end:%d %b}", _font(46), MUTED)

    # Big minutes
    _center(d, 260, str(nxt), _font(300, True), INK)
    _center(d, 590, "minutes", _font(64), MUTED)

    # Watering days: filled circles for waterings per week
    r, gap, y = 38, 120, 740
    x0 = (W - gap * 6) / 2
    for i in range(7):
        cx = x0 + i * gap
        box = [cx - r, y - r, cx + r, y + r]
        if i < zone.waterings_per_week:
            d.ellipse(box, fill=TEAL)
        else:
            d.ellipse(box, outline=LINE, width=6)

    # Watering-day label under the dots: large, and highlighted when the zone is not watered daily
    n = zone.waterings_per_week
    if n == 7:
        _center(d, 795, "EVERY DAY", _font(54, True), TEAL)
    else:
        label = f"{n} DAYS A WEEK" if n > 1 else "1 DAY A WEEK"
        f_lab = _font(64, True)
        lw = d.textlength(label, font=f_lab)
        d.rounded_rectangle([(W - lw) / 2 - 30, 788, (W + lw) / 2 + 30, 870], radius=20, fill=ORANGE)
        _center(d, 795, label, f_lab, WHITE)

    # Change from last week: old (struck through) -> new
    f_mid = _font(96, True)
    old_t, new_t = str(now), str(nxt)
    old_w, new_w = d.textlength(old_t, font=f_mid), d.textlength(new_t, font=f_mid)
    arrow_len, pad = 130, 40
    x = (W - (old_w + pad + arrow_len + pad + new_w)) / 2
    ty = 895
    d.text((x, ty), old_t, font=f_mid, fill=MUTED)
    if nxt != now:
        d.line([(x - 8, ty + 55), (x + old_w + 8, ty + 55)], fill=MUTED, width=8)
    _right_arrow(d, x + old_w + pad, ty + 55, arrow_len, MUTED)
    new_color = GREEN if nxt < now else ORANGE if nxt > now else INK
    d.text((x + old_w + pad + arrow_len + pad, ty), new_t, font=f_mid, fill=new_color)

    # Reason panel
    d.rounded_rectangle([80, 1020, W - 80, 1230], radius=40, fill=WHITE, outline=LINE, width=4)
    icx, icy = 210, 1125
    if reason in ("cooler", "hotter"):
        _sun(d, icx, icy, 34, ORANGE if reason == "hotter" else (147, 197, 253))
        _vertical_arrow(d, icx + 95, icy, up=(reason == "hotter"), color=ORANGE if reason == "hotter" else BLUE)
    else:
        _drop(d, icx, icy + 15, 40, TEAL)
        if reason == "saving":
            _vertical_arrow(d, icx + 95, icy, up=False, color=GREEN)
        else:
            d.rectangle([icx + 70, icy - 22, icx + 130, icy - 8], fill=INK)
            d.rectangle([icx + 70, icy + 8, icx + 130, icy + 22], fill=INK)
    title, sub = REASONS[reason]
    d.text((380, 1070), title, font=_font(58, True), fill=INK)
    d.text((380, 1145), sub, font=_font(42), fill=MUTED)

    # Footer
    _center(d, 1270, "After watering, press the DONE button", _font(36), MUTED)

    OUT_DIR.mkdir(parents=True, exist_ok=True)
    path = OUT_DIR / f"card_{zone.name}_{p.get('site', 'farm')}_{week_start.isoformat()}.png"
    img.save(path)
    return path


if __name__ == "__main__":
    from core.mizan_core import Zone, Water
    from core.plan import weekly_plan

    zone = Zone("Z1", palms=40, row_spacing_m=8, palm_spacing_m=8, method="drip",
                emitters=80, q_lph=60, waterings_per_week=7)
    water = Water(ec_sampled=6.0, nitrate_mgl=90, nitrate_as="NO3", well_share=1.0)
    for site in ("madinat_zayed", "liwa"):
        plan = weekly_plan(zone, water, minutes_this_week=180 * 7, site=site)
        print(f"{site}: {make_card(zone, plan)}")