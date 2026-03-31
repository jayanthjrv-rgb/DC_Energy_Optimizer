"""
Game-theoretic optimization framework.

Each data centre i minimises its individual cost functional:

    J_i = Σ_t [ λ(t) · P_grid,i(t)  +  c_mig · W_shift,i(t)  +  c_heat · T_i(t) ]

The coupling arises through the shared electricity price:

    λ(t) = λ₀ + α · Σ_j P_grid,j(t) + γ · TOD_i(t)

Nash equilibrium is computed via iterative best-response dynamics:

    P*_grid,i = argmin_{P_grid,i} J_i  given  P*_grid,j  for j ≠ i

Four iterations are sufficient for practical convergence in this
quasi-linear price model (contraction mapping property holds for α < 1/n).

References
----------
Başar & Olsder (1999), Dynamic Noncooperative Game Theory, SIAM.
Samadi et al. (2012), Advanced Demand Side Management for the Future
  Smart Grid Using Mechanism Design, IEEE Trans. Smart Grid.
"""

from .demand  import generate_demand
from .pricing import compute_price
from .thermal import compute_room_temp
from .constants import DCS, NASH_ITERS, MIG_MAX_FRAC


def nash_equilibrium(
    W: dict,
    params: dict,
    hour_utc: int,
) -> dict:
    """
    Compute approximate Nash equilibrium loads at a given UTC hour
    using iterative best-response dynamics.

    Parameters
    ----------
    W        : dict {dc: base_mw} — baseline workloads
    params   : simulation parameter dict (alpha, base_price, mig_pen, ...)
    hour_utc : UTC hour

    Returns
    -------
    dict {dc: nash_load_mw} — equilibrium workload allocation
    """
    alpha      = params["alpha"]
    base_price = params["base_price"]
    mig_pen    = params["mig_pen"]

    # Initialise at demand-generated loads
    loads = {dc: generate_demand(dc, W[dc], hour_utc) for dc in DCS}

    for _ in range(NASH_ITERS):
        for dc in DCS:
            total_grid = sum(loads.values())
            price_dc   = compute_price(total_grid, dc, hour_utc, alpha, base_price)

            migration_threshold = base_price * 1.2

            if price_dc > migration_threshold:
                # Best-response: migrate portion of load to cheapest alternative
                demand_dc = generate_demand(dc, W[dc], hour_utc)
                excess    = price_dc - migration_threshold

                # Shift size proportional to price excess, penalised by c_mig
                shift = min(
                    MIG_MAX_FRAC * demand_dc,            # capacity constraint
                    excess / mig_pen * 5.0               # cost-optimal shift
                )
                shift = max(0.0, shift)

                # Find cheapest alternative DC (best-response target)
                others = [d for d in DCS if d != dc]
                candidates = []
                for tgt in others:
                    # Price at target after receiving shift
                    trial_total = total_grid + shift
                    p_tgt = compute_price(trial_total, tgt, hour_utc, alpha, base_price)
                    candidates.append((tgt, p_tgt))
                candidates.sort(key=lambda x: x[1])
                target = candidates[0][0]

                # Apply migration (clamped to ±40% of base workload)
                max_load = W[dc] * (1.0 + MIG_MAX_FRAC)
                min_load = W[dc] * (1.0 - MIG_MAX_FRAC)

                new_src = max(min_load, loads[dc] - shift)
                new_tgt = min(W[target] * (1.0 + MIG_MAX_FRAC), loads[target] + shift)

                loads[dc]     = new_src
                loads[target] = new_tgt

    return {dc: round(loads[dc], 2) for dc in DCS}


def cost_decomposition(dc: str, result: dict, params: dict) -> dict:
    """
    Decompose total cost J_i for a data centre over 24 hours.

    J_i = energy_cost + migration_cost + heat_penalty

    Parameters
    ----------
    dc     : DC identifier
    result : full simulation result dict (from app.run_simulation)
    params : simulation parameter dict

    Returns
    -------
    dict with keys: energy_cost, mig_cost, heat_cost, total, is_br
    """
    mig_pen    = params["mig_pen"]
    heat_pen   = params["heat_pen"]
    W_base     = params["W"][dc]

    energy_cost = 0.0
    mig_cost    = 0.0
    heat_cost   = 0.0

    for h in range(24):
        price = result[dc]["price"][h]
        total = result[dc]["total"][h]
        wl    = result[dc]["workload"][h]
        temp  = result[dc]["temp"][h]

        energy_cost += price * total / 1000.0   # k$
        shift        = max(0.0, W_base - wl) * 0.5
        mig_cost    += mig_pen * shift / 1000.0
        heat_cost   += heat_pen * temp / 1000.0

    total_cost = energy_cost + mig_cost + heat_cost

    # Mark as best-response if this DC has the lowest cost
    all_costs = [
        sum(result[d]["price"][h] * result[d]["total"][h] / 1000
            for h in range(24))
        for d in DCS
    ]
    is_br = (energy_cost == min(all_costs))

    return {
        "energy_cost": round(energy_cost, 2),
        "mig_cost":    round(mig_cost,    2),
        "heat_cost":   round(heat_cost,   2),
        "total":       round(total_cost,  2),
        "is_br":       is_br,
    }


def compute_social_optimum(W: dict, params: dict, hour_utc: int) -> dict:
    """
    Compute the social optimum (centralised controller minimises Σ J_i).
    Compare with Nash to quantify Price of Anarchy.

    Parameters
    ----------
    W        : base workload dict
    params   : simulation params
    hour_utc : UTC hour

    Returns
    -------
    dict with 'loads', 'total_cost', 'price_of_anarchy'
    """
    alpha      = params["alpha"]
    base_price = params["base_price"]

    # Social optimum: equalise marginal costs across DCs
    # Approximated by minimising total price × load via equal distribution
    total_demand = sum(generate_demand(dc, W[dc], hour_utc) for dc in DCS)
    so_loads     = {dc: total_demand / 3.0 for dc in DCS}   # equal split proxy

    # Nash loads for comparison
    nash_loads = nash_equilibrium(W, params, hour_utc)

    # Total costs
    def total_cost(loads):
        tg = sum(loads.values())
        return sum(
            compute_price(tg, dc, hour_utc, alpha, base_price) * loads[dc]
            for dc in DCS
        )

    c_so   = total_cost(so_loads)
    c_nash = total_cost(nash_loads)
    poa    = c_nash / c_so if c_so > 0 else 1.0

    return {
        "so_loads":         so_loads,
        "nash_loads":       nash_loads,
        "so_cost":          round(c_so,   2),
        "nash_cost":        round(c_nash, 2),
        "price_of_anarchy": round(poa,    4),
    }
