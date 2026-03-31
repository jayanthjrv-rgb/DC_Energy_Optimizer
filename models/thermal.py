"""
Thermal dynamics model for data centre cooling.

Two components:
  1. COP (Coefficient of Performance) — improves when ambient is cool
     COP(t) = 3.5 - 0.04 * (T_ambient - 15)

  2. Room temperature evolution (first-order thermal model)
     T_room,t+1 = a * T_room,t + b * P_cool,t

  3. Heat generation:
     H_i(t) = β * P_IT,i(t)

Cooling power is:
     P_cool(t) = P_IT(t) / COP(t)  ×  (1 - cool_flex * 0.5)

where cool_flex allows pre-cooling / demand-side flexibility
(shifting 5–15% of cooling load in time).
"""

from .constants import AMB_TEMPS, T_SAFE, THERMAL_A, THERMAL_B, TZ_OFFSETS, HOURS


def compute_cop(dc: str, hour_utc: int) -> float:
    """
    Compute Coefficient of Performance for cooling at a given hour.

    COP improves in cool climates/seasons:
      COP = 3.5 - 0.04 * (T_ambient - 15)
    Clamped to [1.5, 5.0].

    Parameters
    ----------
    dc       : DC identifier
    hour_utc : UTC hour [0..23]

    Returns
    -------
    COP (dimensionless)
    """
    local_h = (hour_utc + TZ_OFFSETS[dc] + 24) % 24
    t_amb   = AMB_TEMPS[dc][local_h]
    cop     = 3.5 - 0.04 * (t_amb - 15.0)
    return max(1.5, min(5.0, cop))


def compute_cooling_power(it_mw: float, dc: str, hour_utc: int,
                          cool_flex: float = 0.0) -> float:
    """
    Compute cooling power (MW) required for a given IT load.

    Parameters
    ----------
    it_mw      : IT load (MW)
    dc         : DC identifier
    hour_utc   : UTC hour
    cool_flex  : fraction of cooling that can be deferred (0..0.25)

    Returns
    -------
    Cooling power (MW)
    """
    cop = compute_cop(dc, hour_utc)
    p_cool_base = it_mw / cop
    # Apply flexibility: up to cool_flex * 50% reduction at any hour
    return p_cool_base * (1.0 - cool_flex * 0.5)


def compute_room_temp(dc: str, hour_utc: int, it_mw: float) -> float:
    """
    Estimate server-room temperature (°C) given IT load and ambient conditions.

    Steady-state approximation:
      T_room = T_ambient + (IT_load / 100) * gain

    Parameters
    ----------
    dc       : DC identifier
    hour_utc : UTC hour
    it_mw    : IT load (MW)

    Returns
    -------
    Room temperature (°C)
    """
    local_h = (hour_utc + TZ_OFFSETS[dc] + 24) % 24
    t_amb   = AMB_TEMPS[dc][local_h]
    gain    = 0.05 * 18.0           # empirical: 18°C rise at 100 MW IT
    t_room  = t_amb + (it_mw / 100.0) * gain
    return round(t_room, 2)


def simulate_thermal_dynamics(dc: str, it_profile: list,
                               cool_flex: float = 0.0) -> dict:
    """
    Simulate full 24-hour thermal dynamics using the first-order model.

    T_room,t+1 = a * T_room,t + b * P_cool,t

    Parameters
    ----------
    dc          : DC identifier
    it_profile  : list of 24 IT load values (MW)
    cool_flex   : cooling flexibility fraction

    Returns
    -------
    dict with keys:
      'room_temp'    : list of 24 room temperatures (°C)
      'cooling_mw'   : list of 24 cooling powers (MW)
      'cop'          : list of 24 COP values
      'safe_margin'  : list of 24 (T_safe - T_room) values
    """
    room_temps  = []
    cooling_mws = []
    cops        = []

    # Initial condition: start at ambient
    t_room = AMB_TEMPS[dc][0] + 5.0

    for h in HOURS:
        cop     = compute_cop(dc, h)
        p_cool  = compute_cooling_power(it_profile[h], dc, h, cool_flex)

        # First-order update
        t_room = THERMAL_A * t_room + THERMAL_B * p_cool

        # Sanity clamp
        t_amb  = AMB_TEMPS[dc][(h + TZ_OFFSETS[dc] + 24) % 24]
        t_room = max(t_amb + 2.0, min(35.0, t_room))

        room_temps.append(round(t_room, 2))
        cooling_mws.append(round(p_cool, 2))
        cops.append(round(cop, 3))

    safe_margins = [round(T_SAFE - t, 2) for t in room_temps]

    return {
        "room_temp":   room_temps,
        "cooling_mw":  cooling_mws,
        "cop":         cops,
        "safe_margin": safe_margins,
    }
