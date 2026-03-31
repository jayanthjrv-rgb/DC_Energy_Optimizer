"""
Endogenous electricity pricing model.

Price is a function of:
  1. Base price λ₀
  2. Grid congestion term: α · Σ P_grid,i(t)
  3. Time-of-day multiplier: γ · TOD(t)

λ(t) = λ₀ + α · L_grid(t) + γ · TOD(t)

TOD multipliers are region-specific so that NY peaks in the evening,
TX at midday, and CA in the late afternoon — creating natural
spatiotemporal price differentials that drive workload migration.
"""

from .constants import TOD_PEAKS, HOURS


def compute_tod_multipliers(dc: str) -> list:
    """Return the 24-hour TOD multiplier list for a DC."""
    return TOD_PEAKS[dc]


def compute_price(
    total_grid_mw: float,
    dc: str,
    hour_utc: int,
    alpha: float,
    base_price: float,
    gamma: float = 15.0,
) -> float:
    """
    Compute spot electricity price ($/MWh) for a DC at a given UTC hour.

    Parameters
    ----------
    total_grid_mw : total MW drawn by all DCs from the grid
    dc            : DC identifier ('NY', 'TX', 'CA')
    hour_utc      : UTC hour [0..23]
    alpha         : congestion sensitivity coefficient
    base_price    : base price λ₀ ($/MWh)
    gamma         : TOD scaling coefficient (default 15 $/MWh)

    Returns
    -------
    Electricity price in $/MWh
    """
    tod_mult = TOD_PEAKS[dc][hour_utc]
    price = base_price + alpha * total_grid_mw + gamma * (tod_mult - 1.0)
    return max(base_price * 0.5, price)  # floor at 50% of base


def compute_price_profile(
    dc: str,
    workload_profile: list,
    alpha: float,
    base_price: float,
) -> list:
    """
    Compute full 24-hour price profile when this DC is the only player
    (single-player reference, useful for benchmarking).

    Parameters
    ----------
    dc               : DC identifier
    workload_profile : list of 24 MW values
    alpha            : congestion sensitivity
    base_price       : base price λ₀

    Returns
    -------
    List of 24 price values ($/MWh)
    """
    return [
        compute_price(workload_profile[h], dc, h, alpha, base_price)
        for h in HOURS
    ]
