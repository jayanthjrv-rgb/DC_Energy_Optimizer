"""
Demand profile generation for each data centre.

Each DC has a local-time-aware workload that peaks during business hours
and troughs overnight — modulated by a sinusoidal business-hours envelope.
"""

import math
from .constants import TZ_OFFSETS, HOURS


def generate_demand(dc: str, base_mw: float, hour_utc: int) -> float:
    """
    Return instantaneous workload demand (MW) for a DC at a given UTC hour.

    Parameters
    ----------
    dc       : DC identifier ('NY', 'TX', 'CA')
    base_mw  : configured base workload (MW)
    hour_utc : UTC hour [0..23]

    Returns
    -------
    Demand in MW
    """
    local_h = (hour_utc + TZ_OFFSETS[dc] + 24) % 24

    if 8 <= local_h <= 18:
        # Business-hours envelope: peaks at midday (local 13:00)
        biz = 1.0 + 0.30 * math.sin((local_h - 8) * math.pi / 10)
    else:
        # Off-peak — minimum background load
        biz = 0.70 + 0.10 * math.sin(local_h * math.pi / 12)

    return base_mw * biz


def generate_demand_profile(dc: str, base_mw: float) -> list:
    """
    Return full 24-hour demand profile (MW) for a DC.

    Returns
    -------
    List of 24 MW values (one per UTC hour)
    """
    return [generate_demand(dc, base_mw, h) for h in HOURS]
