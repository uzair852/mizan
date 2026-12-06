"""Mizan core engine: weekly irrigation minutes plus a water, salt and nitrogen ledger.

Formula set v1.2 (6 Dec 2026). Change from v1.1: a farm already at or above its target is never told
to water more than this week, even in a hotter week (it may hold or step down only).
Units are fixed: emitter flow Q in L/h, basin outlet flow in L/min,
ET0 in mm per week, spacing in metres, salinity EC in dS/m, concentrations in mg/L.
"""
from dataclasses import dataclass
from typing import Optional

KC_DATE_PALM = 0.95       # FAO-56 Table 12, date palms, mid and end season (conservative for the pilot)
ECE_ZERO_YIELD = 32.0     # FAO-29 date palm: soil ECe at 0 % yield (used by the high-frequency rule)
ECE_90_YIELD = 6.8        # FAO-29 date palm: soil ECe at 90 % yield (used by the basin rule)
LR_CAP = 0.30             # design cap on the flushing share
EC_WARN = 7.0             # dS/m: warn the owner above this blended salinity
STEP_SCALED = 0.90        # at most a 10 % cut below the weather-scaled minutes per week
STEP_PREV = 0.85          # and never below 85 % of last week's minutes (unless the weather itself drops more)
N_PER_NO3 = 14.007 / 62.004   # 0.226 kg N per kg nitrate ion
WHO_NO3_LIMIT = 50.0     # mg/L as nitrate ion: WHO drinking-water guideline value


@dataclass
class Zone:
    name: str
    palms: int
    row_spacing_m: float
    palm_spacing_m: float
    method: str                    # "drip" (daily drip or bubbler) or "basin" (flooded basins)
    emitters: int = 0              # total emitters in the zone (drip only)
    q_lph: float = 0.0             # mean emitter flow, L/h (drip only)
    outlet_lpm: float = 0.0        # outlet flow, L/min (basin only)
    waterings_per_week: int = 7

    @property
    def area_per_palm(self) -> float:
        """Ground area per palm (row spacing x in-row spacing), not shaded crown area."""
        return self.row_spacing_m * self.palm_spacing_m


@dataclass
class Water:
    ec_sampled: Optional[float] = None    # dS/m, exactly as sampled
    tds_lab_mgl: Optional[float] = None   # lab TDS, mg/L, as sampled (preferred when present)
    nitrate_mgl: float = 0.0              # as sampled
    nitrate_as: str = "NO3"               # "NO3" (nitrate ion) or "NO3-N" (nitrate-nitrogen)
    well_share: float = 1.0               # f; set 1.0 when the sample was taken after blending


def q_from_bottle(ml: float, seconds: float) -> float:
    """Emitter flow in L/h from a bottle test."""
    return ml / seconds * 3.6


def ec_from_tds(tds_mgl: float) -> float:
    return tds_mgl / 640 if tds_mgl <= 3200 else tds_mgl / 800


def tds_kg_m3(w: Water) -> float:
    """TDS of the water as sampled, kg/m3. Lab value first, otherwise the piecewise EC conversion."""
    if w.tds_lab_mgl is not None:
        return w.tds_lab_mgl / 1000
    ec = w.ec_sampled
    return ec * (0.64 if ec < 5 else 0.80)


def ec_mix(w: Water) -> float:
    ec = w.ec_sampled if w.ec_sampled is not None else ec_from_tds(w.tds_lab_mgl)
    return ec * w.well_share


def flushing_share(method: str, ecw: float):
    """Return (flushing share after cap, list of warnings)."""
    if method == "drip":
        lr = ecw / (2 * ECE_ZERO_YIELD)
    else:
        lr = ecw / (5 * ECE_90_YIELD - ecw) if ecw < 5 * ECE_90_YIELD else 1.0
    warnings = []
    if ecw > EC_WARN:
        warnings.append("salinity_high")
    if lr > LR_CAP:
        warnings.append("flushing_capped")
        lr = LR_CAP
    return lr, warnings


def target_litres_per_palm(et0_next_mm: float, area_m2: float, lr: float, kc: float = KC_DATE_PALM) -> float:
    return et0_next_mm * kc * area_m2 / (1 - lr)


def minutes_for_litres(zone: Zone, litres_per_palm: float) -> float:
    """Weekly zone minutes that deliver litres_per_palm to every palm in the zone."""
    total = litres_per_palm * zone.palms
    if zone.method == "drip":
        return total / (zone.emitters * zone.q_lph) * 60
    return total / zone.outlet_lpm


def next_minutes(m_now: float, et0_this: float, et0_next: float, target: float):
    """Return (next week's zone minutes, flag).

    Never above the weather-scaled minutes. A farm already at or above its target is never told to
    water more than this week (v1.2), so a hotter week means hold, not increase.
    """
    scaled = m_now * et0_next / et0_this
    if scaled > target:
        nxt = max(target, STEP_SCALED * scaled, STEP_PREV * m_now)
        nxt = min(nxt, scaled)
        if m_now >= target:
            nxt = min(nxt, m_now)
        return nxt, None
    return scaled, ("below_target" if scaled < 0.99 * target else None)   # at target within 1 %: no flag


def water_m3(zone: Zone, minutes: float) -> float:
    if zone.method == "drip":
        return minutes * zone.emitters * zone.q_lph / 60 / 1000
    return minutes * zone.outlet_lpm / 1000


def salt_kg(water: float, w: Water) -> float:
    return water * tds_kg_m3(w) * w.well_share


def nitrogen_kg(water: float, w: Water) -> float:
    k = N_PER_NO3 if w.nitrate_as == "NO3" else 1.0
    return water * w.nitrate_mgl * k / 1000 * w.well_share


def card_minutes(zone: Zone, weekly_minutes: float, step: int = 5) -> int:
    """Minutes per watering shown on the worker card, rounded to the nearest 5."""
    per = weekly_minutes / zone.waterings_per_week
    return int(step * round(per / step))


def plan_week(zone: Zone, w: Water, m_now: float, et0_this: float, et0_next: float) -> dict:
    ecw = ec_mix(w)
    lr, warn = flushing_share(zone.method, ecw)
    l_palm = target_litres_per_palm(et0_next, zone.area_per_palm, lr)
    tgt = minutes_for_litres(zone, l_palm)
    nxt, flag = next_minutes(m_now, et0_this, et0_next, tgt)
    used = water_m3(zone, m_now)
    return dict(ec_mix=ecw, flushing_share=lr, extra_water=lr / (1 - lr), warnings=warn,
                target_l_palm=l_palm, target_min=tgt, next_min=nxt, flag=flag,
                card_min=card_minutes(zone, nxt), water_m3=used, salt_kg=salt_kg(used, w),
                n_kg=nitrogen_kg(used, w), drinking_warning=drinking_warning(w))


def drinking_warning(w: Water) -> bool:
    """True when the well water, as sampled, is above the WHO drinking-water guideline for nitrate."""
    no3 = w.nitrate_mgl if w.nitrate_as == "NO3" else w.nitrate_mgl / N_PER_NO3
    return no3 > WHO_NO3_LIMIT