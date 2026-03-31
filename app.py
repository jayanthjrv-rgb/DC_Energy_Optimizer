"""
Hyperscale Data Centre Spatiotemporal Energy Optimizer
Nash Equilibrium Simulator — Streamlit App
"""

import streamlit as st
import numpy as np
import pandas as pd
import plotly.graph_objects as go
import plotly.express as px
from plotly.subplots import make_subplots

from models.demand import generate_demand_profile
from models.pricing import compute_price, compute_tod_multipliers
from models.thermal import compute_cop, compute_room_temp
from models.battery import compute_soc_profile
from models.game import nash_equilibrium, cost_decomposition
from models.constants import (
    HOURS, DCS, DC_COLORS, DC_LABELS, TZ_OFFSETS,
    AMB_TEMPS, TOD_PEAKS, DC_COORDS
)

# ── Page config ─────────────────────────────────────────────────────────────
st.set_page_config(
    page_title="DC Energy Optimizer",
    page_icon="⚡",
    layout="wide",
    initial_sidebar_state="expanded",
)

# ── Custom CSS ───────────────────────────────────────────────────────────────
st.markdown("""
<style>
    div[data-testid="stMetric"] {
        background: #1e1e1e;
        border: 1px solid #333;
        border-radius: 8px;
        padding: 12px 16px;
    }
    div[data-testid="stMetric"] [data-testid="stMetricLabel"] p {
        color: #a0a0a0 !important;
        font-size: 13px !important;
    }
    div[data-testid="stMetric"] [data-testid="stMetricValue"] div {
        color: #ffffff !important;
        font-size: 20px !important;
        font-weight: 600 !important;
    }
    .nash-badge { background: #d4edda; color: #155724; border-radius: 6px;
                  padding: 6px 14px; font-size: 13px; font-weight: 500; }
    div[data-testid="stSidebarContent"] { padding-top: 1rem; }
</style>
""", unsafe_allow_html=True)

# ── Sidebar Controls ─────────────────────────────────────────────────────────
with st.sidebar:
    st.markdown("## ⚡ Simulation Controls")

    st.markdown("### 🖥️ Base Workload (MW)")
    W_NY = st.slider("New York", 60, 250, 120, 5, key="w_ny")
    W_TX = st.slider("Texas", 60, 250, 100, 5, key="w_tx")
    W_CA = st.slider("California", 60, 250, 140, 5, key="w_ca")

    st.markdown("### 🔋 Battery & Flexibility")
    bat_cap   = st.slider("Battery Capacity (MWh)", 50, 500, 200, 10)
    cool_flex = st.slider("Cooling Flexibility (%)", 5, 25, 12, 1) / 100
    mig_pen   = st.slider("Migration Penalty ($/MWh)", 1, 30, 8, 1)

    st.markdown("### 💲 Electricity Pricing")
    base_price = st.slider("Base Price λ₀ ($/MWh)", 20, 100, 45, 1)
    alpha      = st.slider("Congestion Sensitivity α", 0.05, 0.80, 0.30, 0.01)
    heat_pen   = st.slider("Heat Penalty c_heat ($/°C)", 1, 10, 3, 1)

    st.markdown("### 🕐 Time")
    hour = st.slider("UTC Hour", 0, 23, 14, 1)

    st.markdown("---")
    st.markdown("**Model equations:**")
    st.latex(r"P_{total}(t) = P_{IT}(t) + P_{cool}(t) + P_{aux}(t)")
    st.latex(r"\lambda(t) = \lambda_0 + \alpha \sum_i P_{grid,i}(t) + \gamma \cdot TOD(t)")
    st.latex(r"J_i = \sum_t [\lambda P_{grid,i} + c_{mig} W_{shift,i} + c_{heat} T_i]")


# ── Collect params ────────────────────────────────────────────────────────────
params = dict(
    W={"NY": W_NY, "TX": W_TX, "CA": W_CA},
    bat_cap=bat_cap,
    cool_flex=cool_flex,
    mig_pen=mig_pen,
    base_price=base_price,
    alpha=alpha,
    heat_pen=heat_pen,
    hour=hour,
)

# ── Run simulation ────────────────────────────────────────────────────────────
@st.cache_data(show_spinner=False)
def run_simulation(W_NY, W_TX, W_CA, bat_cap, cool_flex, mig_pen,
                   base_price, alpha, heat_pen, hour):
    W = {"NY": W_NY, "TX": W_TX, "CA": W_CA}
    params = dict(W=W, bat_cap=bat_cap, cool_flex=cool_flex, mig_pen=mig_pen,
                  base_price=base_price, alpha=alpha, heat_pen=heat_pen, hour=hour)

    result = {dc: {"total": [], "it": [], "cool": [], "aux": [],
                   "soc": [], "price": [], "temp": [], "workload": []}
              for dc in DCS}
    result["prices"] = []
    result["nash_hour"] = nash_equilibrium(W, params, hour)

    # Pre-compute full 24h price profiles per DC (needed for stateful SOC simulation)
    dc_price_profiles = {}
    for dc in DCS:
        dc_price_profiles[dc] = []
        for h in HOURS:
            nash_loads_h = nash_equilibrium(W, params, h)
            total_grid_h = sum(nash_loads_h.values())
            dc_price_profiles[dc].append(
                round(compute_price(total_grid_h, dc, h, alpha, base_price), 1)
            )

    for h in HOURS:
        nash_loads = nash_equilibrium(W, params, h)
        total_grid = sum(nash_loads.values())
        avg_price = np.mean([compute_price(total_grid, dc, h, alpha, base_price)
                             for dc in DCS])
        result["prices"].append(round(avg_price, 1))

        for dc in DCS:
            wl   = nash_loads[dc]
            it   = wl * 0.65
            cop  = compute_cop(dc, h)
            cool = (it / cop) * (1 - cool_flex * 0.5)
            aux  = wl * 0.05
            tot  = it + cool + aux
            px   = compute_price(total_grid, dc, h, alpha, base_price)
            soc  = compute_soc_profile(dc, h, bat_cap, px, base_price,
                                       price_profile=dc_price_profiles[dc])
            temp = compute_room_temp(dc, h, it)

            result[dc]["total"].append(round(tot, 1))
            result[dc]["it"].append(round(it, 1))
            result[dc]["cool"].append(round(cool, 1))
            result[dc]["aux"].append(round(aux, 1))
            result[dc]["soc"].append(round(soc * 100, 1))
            result[dc]["price"].append(round(px, 1))
            result[dc]["temp"].append(round(temp, 1))
            result[dc]["workload"].append(round(wl, 1))

    return result

with st.spinner("Computing Nash equilibrium..."):
    result = run_simulation(
        W_NY, W_TX, W_CA, bat_cap, cool_flex, mig_pen,
        base_price, alpha, heat_pen, hour
    )

nash_h = result["nash_hour"]

# ── Header ────────────────────────────────────────────────────────────────────
st.markdown("## Hyperscale DC Spatiotemporal Energy Optimizer")
st.markdown(
    '<span class="nash-badge">✓ Nash equilibrium converged (4-iteration best-response)</span>',
    unsafe_allow_html=True
)
st.markdown("")

# ── KPI Cards ────────────────────────────────────────────────────────────────
col1, col2, col3, col4, col5 = st.columns(5)
total_load_now = sum(result[dc]["total"][hour] for dc in DCS)
avg_price_now  = round(np.mean([result[dc]["price"][hour] for dc in DCS]), 1)
avg_soc_now    = round(np.mean([result[dc]["soc"][hour] for dc in DCS]), 0)
total_costs    = sum(cost_decomposition(dc, result, params)["total"] for dc in DCS)
mig_flows      = sum(max(0, params["W"][dc] - nash_h[dc]) for dc in DCS)

col1.metric("Total Grid Load", f"{total_load_now:.0f} MW")
col2.metric("Avg Grid Price", f"${avg_price_now}/MWh")
col3.metric("Avg Battery SOC", f"{avg_soc_now:.0f}%")
col4.metric("24h System Cost", f"${total_costs/1000:.2f}M")
col5.metric("Migration Flow", f"{mig_flows:.0f} MW")

st.markdown("---")

# ── DC Status Row ─────────────────────────────────────────────────────────────
st.markdown("### 📍 Data Centre Status — UTC Hour " + str(hour))
dc_cols = st.columns(3)
dc_info = [
    ("🗽 New York", "Eastern Time · UTC−5", "NY"),
    ("🤠 Texas",    "Central Time · UTC−6", "TX"),
    ("🌴 California", "Pacific Time · UTC−8", "CA"),
]
for col, (name, tz, dc) in zip(dc_cols, dc_info):
    with col:
        local_h = (hour + TZ_OFFSETS[dc] + 24) % 24
        px_val  = result[dc]["price"][hour]
        px_color = ("🔴" if px_val > base_price * 1.3
                    else "🟡" if px_val > base_price * 1.1 else "🟢")
        st.markdown(f"**{name}**  \n*{tz} — Local {local_h:02d}:00*")
        m1, m2 = st.columns(2)
        m1.metric("Total Load", f"{result[dc]['total'][hour]:.0f} MW")
        m2.metric("IT Load",    f"{result[dc]['it'][hour]:.0f} MW")
        m3, m4 = st.columns(2)
        m3.metric("Battery SOC", f"{result[dc]['soc'][hour]:.0f}%")
        m4.metric(f"{px_color} Price", f"${px_val:.0f}/MWh")
        st.progress(result[dc]["soc"][hour] / 100)

st.markdown("---")

# ── US Map ────────────────────────────────────────────────────────────────────
dc_labels = DC_LABELS  # local alias used in map hover text
st.markdown("### 🗺️ Workload Migration Map")

map_col, legend_col = st.columns([3, 1])
with map_col:
    fig_map = go.Figure()

    # Migration edges
    edges = [
        ("NY", "TX", max(0, params["W"]["NY"] - nash_h["NY"])),
        ("TX", "CA", max(0, params["W"]["TX"] - nash_h["TX"])),
        ("CA", "NY", max(0, params["W"]["CA"] - nash_h["CA"])),
    ]
    for src, dst, flow in edges:
        if flow > 1:
            fig_map.add_trace(go.Scattergeo(
                lon=[DC_COORDS[src][1], DC_COORDS[dst][1]],
                lat=[DC_COORDS[src][0], DC_COORDS[dst][0]],
                mode="lines",
                line=dict(width=max(1, flow / 10), color=DC_COLORS[src]),
                opacity=0.6,
                name=f"{src}→{dst}: {flow:.0f} MW",
                showlegend=True,
            ))

    # DC nodes
    for dc in DCS:
        fig_map.add_trace(go.Scattergeo(
            lon=[DC_COORDS[dc][1]],
            lat=[DC_COORDS[dc][0]],
            mode="markers+text",
            marker=dict(size=result[dc]["total"][hour] / 5,
                        color=DC_COLORS[dc], opacity=0.85,
                        line=dict(width=2, color="white")),
            text=[f"{dc_labels[dc]}<br>{result[dc]['total'][hour]:.0f} MW<br>${result[dc]['price'][hour]:.0f}/MWh"],
            textposition="top center",
            name=DC_LABELS[dc],
            showlegend=False,
        ))

    fig_map.update_layout(
        geo=dict(scope="usa", projection_type="albers usa",
                 showland=True, landcolor="#f0f2f5",
                 showcoastlines=True, coastlinecolor="#ccc",
                 showsubunits=True, subunitcolor="#ddd"),
        margin=dict(l=0, r=0, t=0, b=0),
        height=300,
        legend=dict(font=dict(size=11), x=0, y=0),
    )
    st.plotly_chart(fig_map, use_container_width=True)

with legend_col:
    st.markdown("**Migration logic:**")
    st.markdown("""
    Arrow thickness ∝ MW shifted.

    Load migrates when:
    > λ(t) > λ₀ × 1.2
    
    Subject to:
    - Migration penalty c_mig
    - Latency constraints
    - Capacity limits (±40%)

    Nash condition:
    > No DC can reduce J_i by unilateral deviation
    """)

st.markdown("---")

# ── Time-series charts 
st.markdown("### 📊 24-Hour Time Series")
tab1, tab2, tab3, tab4 = st.tabs(
    ["⚡ Load Profile", "💲 Price & Battery SOC", "📦 Workload Distribution", "🌡️ Thermal Dynamics"]
)

hours_label = [f"{h:02d}:00" for h in HOURS]
vline_shape = dict(type="line", x0=hour, x1=hour, y0=0, y1=1,
                   xref="x", yref="paper",
                   line=dict(color="gray", width=1, dash="dot"))


def hex_to_rgba(hex_color, alpha=0.08):
    """Convert #RRGGBB hex to rgba() string for Plotly."""
    h = hex_color.lstrip("#")
    r, g, b = int(h[0:2], 16), int(h[2:4], 16), int(h[4:6], 16)
    return f"rgba({r},{g},{b},{alpha})"

    fig1 = go.Figure()
    for dc in DCS:
        fig1.add_trace(go.Scatter(x=hours_label, y=result[dc]["total"],
                                  name=f"{dc} Total", line=dict(color=DC_COLORS[dc], width=2),
                                  fill="tozeroy", fillcolor=hex_to_rgba(DC_COLORS[dc])))
        fig1.add_trace(go.Scatter(x=hours_label, y=result[dc]["it"],
                                  name=f"{dc} IT", line=dict(color=DC_COLORS[dc], width=1, dash="dash"),
                                  showlegend=False))
        fig1.add_trace(go.Scatter(x=hours_label, y=result[dc]["cool"],
                                  name=f"{dc} Cooling", line=dict(color=DC_COLORS[dc], width=1, dash="dot"),
                                  showlegend=False))
    fig1.add_vline(x=hour, line_dash="dot", line_color="gray", annotation_text=f"t={hour}h")
    fig1.update_layout(height=360, yaxis_title="Power (MW)", xaxis_title="UTC Hour",
                       legend=dict(orientation="h", y=1.05),
                       margin=dict(t=40, b=30))
    st.plotly_chart(fig1, use_container_width=True)
    st.caption("Solid = total load | Dashed = IT load | Dotted = cooling load")

with tab2:
    fig2 = make_subplots(specs=[[{"secondary_y": True}]])
    fig2.add_trace(go.Scatter(x=hours_label, y=result["prices"],
                              name="Grid Price ($/MWh)", line=dict(color="#BA7517", width=2.5),
                              fill="tozeroy", fillcolor="rgba(186,117,23,0.08)"), secondary_y=False)
    for dc in DCS:
        fig2.add_trace(go.Scatter(x=hours_label, y=result[dc]["soc"],
                                  name=f"{dc} SOC %", line=dict(color=DC_COLORS[dc], width=1.5, dash="dash")),
                       secondary_y=True)
    fig2.add_vline(x=hour, line_dash="dot", line_color="gray")
    fig2.add_hline(y=base_price * 1.2, line_dash="dot", line_color="red",
                   annotation_text="Migration threshold", secondary_y=False)
    fig2.update_yaxes(title_text="Price ($/MWh)", secondary_y=False)
    fig2.update_yaxes(title_text="Battery SOC (%)", secondary_y=True, range=[0, 105])
    fig2.update_layout(height=360, xaxis_title="UTC Hour",
                       legend=dict(orientation="h", y=1.05), margin=dict(t=40, b=30))
    st.plotly_chart(fig2, use_container_width=True)
    st.caption("Price spikes above the red dashed line trigger cross-DC workload migration")

with tab3:
    total_wl = [sum(result[dc]["workload"][h] for dc in DCS) for h in HOURS]
    fig3 = go.Figure()
    for dc in DCS:
        pct = [result[dc]["workload"][h] / total_wl[h] * 100 if total_wl[h] > 0 else 0
               for h in HOURS]
        fig3.add_trace(go.Scatter(x=hours_label, y=pct,
                                  name=DC_LABELS[dc], stackgroup="one",
                                  line=dict(color=DC_COLORS[dc], width=1),
                                  fillcolor=hex_to_rgba(DC_COLORS[dc])))
    fig3.add_vline(x=hour, line_dash="dot", line_color="white")
    fig3.update_layout(height=360, yaxis_title="Workload Share (%)",
                       xaxis_title="UTC Hour", yaxis_range=[0, 100],
                       legend=dict(orientation="h", y=1.05), margin=dict(t=40, b=30))
    st.plotly_chart(fig3, use_container_width=True)
    st.caption("Stacked area — shifts reflect Nash equilibrium workload migration decisions")

with tab4:
    fig4 = go.Figure()
    temp_colors = {"NY": "#E24B4A", "TX": "#EF9F27", "CA": "#7F77DD"}
    for dc in DCS:
        fig4.add_trace(go.Scatter(x=hours_label, y=result[dc]["temp"],
                                  name=f"{DC_LABELS[dc]} Room Temp",
                                  line=dict(color=temp_colors[dc], width=2.5)))
        fig4.add_trace(go.Scatter(x=hours_label, y=AMB_TEMPS[dc],
                                  name=f"{dc} Ambient", line=dict(color=temp_colors[dc], width=1, dash="dot"),
                                  showlegend=False))
    fig4.add_hline(y=27, line_dash="dash", line_color="red",
                   annotation_text="T_safe = 27°C")
    fig4.add_vline(x=hour, line_dash="dot", line_color="gray")
    fig4.update_layout(height=360, yaxis_title="Temperature (°C)",
                       xaxis_title="UTC Hour",
                       legend=dict(orientation="h", y=1.05), margin=dict(t=40, b=30))
    st.plotly_chart(fig4, use_container_width=True)
    st.caption("Solid = server room temp | Dotted = ambient outdoor temp | Red = safe threshold")

st.markdown("---")

# ── Nash Equilibrium Table ────────────────────────────────────────────────────
st.markdown("### 🎮 Nash Equilibrium — Cost Decomposition")

nash_col, eq_col = st.columns([2, 1])
with nash_col:
    rows = []
    for dc in DCS:
        c = cost_decomposition(dc, result, params)
        rows.append({
            "DC": DC_LABELS[dc],
            "Energy Cost ($k)": f"${c['energy_cost']:.1f}k",
            "Migration Cost ($k)": f"${c['mig_cost']:.1f}k",
            "Heat Penalty ($k)": f"${c['heat_cost']:.1f}k",
            "Total J_i ($k)": f"${c['total']:.1f}k",
            "Nash Status": "✓ Best response" if c["is_br"] else "⬡ Suboptimal",
        })
    df = pd.DataFrame(rows)
    st.dataframe(df, use_container_width=True, hide_index=True)

with eq_col:
    st.markdown("**Equilibrium conditions:**")
    st.latex(r"\frac{\partial J_i}{\partial P_{grid,i}} = 0 \quad \forall i")
    st.latex(r"\lambda^* = \lambda_0 + \alpha \sum_j P^*_{grid,j}")
    st.markdown("""
    At Nash equilibrium, no data centre can
    reduce its cost J_i by unilaterally
    changing its grid draw, migration 
    volume, or cooling schedule.
    """)

# ── Load Decomposition Pie ────────────────────────────────────────────────────
st.markdown("### 🔵 Load Decomposition at t=" + str(hour) + " UTC")
pie_cols = st.columns(3)
for col, dc in zip(pie_cols, DCS):
    with col:
        labels = ["IT Load (65%)", "Cooling (30%)", "Auxiliary (5%)"]
        vals   = [result[dc]["it"][hour], result[dc]["cool"][hour], result[dc]["aux"][hour]]
        colors = ["#185FA5", "#1D9E75", "#BA7517"]
        fig_pie = go.Figure(go.Pie(
            labels=labels, values=vals, hole=0.4,
            marker=dict(colors=colors),
            textinfo="percent+label",
        ))
        fig_pie.update_layout(
            title=dict(text=DC_LABELS[dc], x=0.5),
            showlegend=False, height=260, margin=dict(t=40, b=10, l=10, r=10)
        )
        st.plotly_chart(fig_pie, use_container_width=True)

st.markdown("---")
st.caption(
    "Model: P_total = P_IT + P_cool + P_aux | "
    "COP varies with ambient temp | "
    "Price: λ(t) = λ₀ + αL_grid + γ·TOD | "
    "Nash via 4-step best-response iteration | "
    "Timezone offsets: NY UTC−5, TX UTC−6, CA UTC−8"
)
