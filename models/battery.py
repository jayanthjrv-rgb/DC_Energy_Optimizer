"""
Battery storage model.

State-of-charge dynamics:
    SOC_{t+1} = SOC_t + eta_c * P_charge_t  -  (1/eta_d) * P_discharge_t

Key design principle
--------------------
Charge/discharge decisions are made relative to the ACTUAL price range of the
day, not the absolute base price. This is critical because the endogenous
congestion pricing means spot prices can be 3-8x the base price — using a
fixed absolute threshold causes the battery to permanently discharge.

Strategy:
  - Charge    when price is in the bottom 25% of the day's price range
  - Discharge when price is in the top 25% of the day's price range
  - Float     otherwise

Battery capacity effect:
  - Larger capacity  => smaller SOC fraction change per MW of charge/discharge
  - Small battery depletes quickly; large battery sustains discharge longer
"""

from .constants import ETA_CHARGE, ETA_DISCHARGE, SOC_MIN, SOC_MAX, HOURS

# Cache: (bat_cap_mwh_rounded, price_profile_tuple) -> list of 24 SOC values
_soc_cache: dict = {}


def _run_soc_simulation(price_profile: list, bat_cap_mwh: float, base_price: float = 45.0) -> list:
    """
    Stateful 24-hour SOC simulation.

    Thresholds are relative to the day's own price range so strategy is always
    meaningful regardless of absolute price level (handles high congestion prices).

    Power rate = 0.2C (20% of capacity per hour), so:
        50 MWh  => 10 MW/h  => SOC moves 20% per hour
       200 MWh  => 40 MW/h  => SOC moves 20% per hour  (same fraction!)
       ...wait, that's the same. Use fixed MW instead:
    
    Fixed discharge rate = min(bat_cap * 0.2, 40 MW) so small batteries
    deplete in fewer hours than large ones.
    """
    p_min   = min(price_profile)
    p_max   = max(price_profile)
    p_range = max(p_max - p_min, 1.0)

    # Thresholds based on intra-day price spread.
    # The arbitrage value of the battery is proportional to the spread
    # (p_max - p_min). When spread is small relative to base_price, there is
    # little incentive to discharge aggressively.
    #
    # Spread ratio = (p_max - p_min) / base_price
    #   High spread ratio → discharge aggressively (big savings available)
    #   Low spread ratio  → discharge conservatively (little to gain)
    #
    # This makes base_price slider meaningful:
    #   Low base_price  → same absolute spread = HIGH ratio → aggressive discharge
    #   High base_price → same absolute spread = LOW ratio  → conservative discharge

    spread_ratio = p_range / max(base_price, 1.0)

    # Discharge fraction of range scales with spread_ratio, capped at 0.60
    discharge_fraction = min(0.60, max(0.20, spread_ratio * 0.40))

    lo_thresh = p_min + 0.25 * p_range            # always charge in bottom 25%
    hi_thresh = p_min + (1.0 - discharge_fraction) * p_range  # discharge in top fraction

    # Fixed MW rate: larger battery depletes more slowly
    p_rate_mw = 20.0

    soc = 0.70
    soc_list = []

    for h in HOURS:
        px = price_profile[h]

        if px <= lo_thresh:
            delta = ETA_CHARGE * p_rate_mw / bat_cap_mwh
            soc = min(SOC_MAX, soc + delta)
        elif px >= hi_thresh:
            delta = (1.0 / ETA_DISCHARGE) * p_rate_mw / bat_cap_mwh
            soc = max(SOC_MIN, soc - delta)
        # else float

        soc_list.append(round(soc, 4))

    return soc_list


def compute_soc_profile(
    dc: str,
    hour_utc: int,
    bat_cap_mwh: float,
    price: float,
    base_price: float,
    price_profile: list = None,
) -> float:
    """
    Return SOC fraction for a DC battery at a specific UTC hour.

    Parameters
    ----------
    dc            : DC identifier (kept for API compatibility)
    hour_utc      : UTC hour [0..23]
    bat_cap_mwh   : battery capacity in MWh — larger = slower SOC depletion
    price         : current spot price (fallback if price_profile is None)
    base_price    : base price lambda_0 (fallback if price_profile is None)
    price_profile : full 24h price list (passed from app.py simulation loop)

    Returns
    -------
    SOC as fraction in [SOC_MIN, SOC_MAX]
    """
    import math as _math

    if price_profile is None:
        profile = []
        for h in HOURS:
            factor = 1.0 + 0.40 * _math.sin((h - 4) * _math.pi / 12)
            profile.append(base_price * factor)
        profile[hour_utc] = price
    else:
        profile = list(price_profile)

    cache_key = (round(bat_cap_mwh, 0), round(base_price, 0), tuple(round(p, 0) for p in profile))

    if cache_key not in _soc_cache:
        _soc_cache[cache_key] = _run_soc_simulation(profile, bat_cap_mwh, base_price)

    return _soc_cache[cache_key][hour_utc]


def simulate_battery(
    dc: str,
    price_profile: list,
    base_price: float,
    bat_cap_mwh: float,
    it_profile: list,
) -> dict:
    """Full 24-hour battery simulation returning arrays for all quantities."""
    p_min   = min(price_profile)
    p_max   = max(price_profile)
    p_range = max(p_max - p_min, 1.0)

    spread_ratio = p_range / max(base_price, 1.0)
    discharge_fraction = min(0.60, max(0.20, spread_ratio * 0.40))
    lo_thresh = p_min + 0.25 * p_range
    hi_thresh = p_min + (1.0 - discharge_fraction) * p_range
    p_rate_mw = 20.0

    soc = 0.70
    soc_list, charge_list, discharge_list, net_grid_list = [], [], [], []

    for h in HOURS:
        px = price_profile[h]

        if px <= lo_thresh:
            p_c = min(p_rate_mw, (SOC_MAX - soc) * bat_cap_mwh)
            p_d = 0.0
            soc = min(SOC_MAX, soc + ETA_CHARGE * p_c / bat_cap_mwh)
        elif px >= hi_thresh:
            p_d = min(p_rate_mw, (soc - SOC_MIN) * bat_cap_mwh)
            p_c = 0.0
            soc = max(SOC_MIN, soc - (1.0 / ETA_DISCHARGE) * p_d / bat_cap_mwh)
        else:
            p_c = p_d = 0.0

        net = it_profile[h] + p_c - p_d
        soc_list.append(round(soc, 4))
        charge_list.append(round(p_c, 2))
        discharge_list.append(round(p_d, 2))
        net_grid_list.append(round(max(0.0, net), 2))

    base_peak = max(it_profile)
    net_peak  = max(net_grid_list)
    peak_red  = (base_peak - net_peak) / base_peak if base_peak > 0 else 0.0

    return {
        "soc":            soc_list,
        "charge_mw":      charge_list,
        "discharge_mw":   discharge_list,
        "net_grid_mw":    net_grid_list,
        "peak_reduction": round(peak_red, 4),
    }