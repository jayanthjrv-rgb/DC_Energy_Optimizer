# Hyperscale DC Spatiotemporal Energy Optimizer

**Nash Equilibrium Simulator for distributed data centre energy management**

A Streamlit application modelling a 3-player non-cooperative game between hyperscale data centres in New York, Texas, and California. Each DC minimises its operational cost through workload migration, battery arbitrage, and cooling flexibility — coupled via an endogenous congestion-dependent electricity price signal.

---

## Model Overview

### Energy Decomposition
```
P_total(t) = P_IT(t) + P_cool(t) + P_aux(t)
```
| Component | Share | Flexibility |
|-----------|-------|-------------|
| IT Load   | ~65%  | Migratable across DCs |
| Cooling   | ~30%  | Pre-cooling, COP-dependent |
| Auxiliary |  ~5%  | Fixed |

### Electricity Pricing
```
λ(t) = λ₀ + α · Σᵢ P_grid,i(t) + γ · TOD(t)
```
- **λ₀**: base price (configurable)  
- **α**: congestion sensitivity (key game coupling parameter)  
- **TOD**: time-of-day multiplier (region-specific peak hours)

### Individual Cost Functional
```
J_i = Σ_t [ λ(t)·P_grid,i(t) + c_mig·W_shift,i(t) + c_heat·T_i(t) ]
```

### Nash Equilibrium
Computed via 4-iteration best-response dynamics. Convergence guaranteed for α < 1/n (contraction mapping property).

### Thermal Model
```
T_room,t+1 = a·T_room,t + b·P_cool,t
COP(t) = 3.5 - 0.04·(T_ambient - 15)   ∈ [1.5, 5.0]
```

### Battery Dynamics
```
SOC_{t+1} = SOC_t + η_c·P^c_{i,t} - (1/η_d)·P^d_{i,t}
η_c = 0.95,  η_d = 0.92
```

---

## Project Structure

```
dc_optimizer/
├── app.py                  # Streamlit main application
├── requirements.txt
├── README.md
└── models/
    ├── __init__.py
    ├── constants.py        # All physical parameters & lookup tables
    ├── demand.py           # Time-zone-aware workload profiles
    ├── pricing.py          # Endogenous price model
    ├── thermal.py          # COP & room temperature dynamics
    ├── battery.py          # SOC simulation & peak shaving
    └── game.py             # Nash equilibrium & cost decomposition
```

---

## Quick Start

### Local

```bash
git clone https://github.com/<your-username>/dc-energy-optimizer.git
cd dc-energy-optimizer
pip install -r requirements.txt
streamlit run app.py
```

### Streamlit Community Cloud

1. Push this repo to GitHub (public or private)
2. Go to [share.streamlit.io](https://share.streamlit.io) → **New app**
3. Set **Main file path** to `app.py`
4. Click **Deploy**

> No secrets or API keys required — the app is fully self-contained.

---

## Controls Reference

| Control | Effect |
|---------|--------|
| NY / TX / CA Base Load | Sets P_base for each DC workload profile |
| Battery Capacity | Scales SOC dynamics and peak-shaving capacity |
| Cooling Flexibility | Fraction of cooling shiftable in time (5–25%) |
| Migration Penalty c_mig | Higher = less cross-DC migration at Nash eq. |
| Base Price λ₀ | Floor electricity price |
| Congestion α | Steepness of price–load coupling (key parameter) |
| Heat Penalty c_heat | Weight of thermal cost in J_i |
| UTC Hour | Snapshot hour for the DC status cards and map |

---

## Key Thesis Insights

- **Spatiotemporal arbitrage**: NY peaks 17–19h local, TX at 12–14h, CA at 17–18h local. The UTC hour slider lets you observe migration arrows flip direction as regional peaks rotate.
- **Price of Anarchy**: `game.compute_social_optimum()` computes centralised vs decentralised total cost, quantifying PoA.
- **α sensitivity**: Increasing α sharpens strategic interaction — observe how workload redistribution strengthens with congestion sensitivity.
- **Battery capacity**: Large battery flattens the price curve, reducing equilibrium migration incentives.

---

## References

- Başar & Olsder (1999), *Dynamic Noncooperative Game Theory*, SIAM  
- Samadi et al. (2012), Advanced Demand Side Management, *IEEE Trans. Smart Grid*  
- Wierman et al. (2014), Opportunities and challenges for data center demand response, *IGCC*  
- Le Van Ly et al. (2021), Optimal operation of data centers in electricity markets, *Applied Energy*
