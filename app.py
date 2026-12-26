"""
Zippto Night Owl — Interactive Executive Analytics Dashboard
India AI Open | Round 2 | Data Analyst (Build)

All numbers reconcile 100% with sql/zippto_night_owl_queries.sql
and data/processed/answers_summary.json.
"""
import json
from pathlib import Path

import numpy as np
import pandas as pd
import plotly.express as px
import plotly.graph_objects as go
import streamlit as st

# -----------------------------------------------------------------------------
# Page Config & Custom Styling
# -----------------------------------------------------------------------------
st.set_page_config(
    page_title="Zippto Night Owl · Unit Economics & A/B Analysis",
    page_icon="🦉",
    layout="wide",
    initial_sidebar_state="expanded",
)

ROOT = Path(__file__).resolve().parent
DATA_DIR = ROOT / "data" / "processed"
SQL_PATH = ROOT / "sql" / "zippto_night_owl_queries.sql"

COLORS = {
    "night": "#6366F1",     # Indigo
    "day": "#38BDF8",       # Sky blue
    "profit": "#10B981",    # Emerald
    "loss": "#F43F5E",      # Rose
    "warn": "#F59E0B",      # Amber
    "muted": "#94A3B8",     # Slate
    "bg_card": "#131A2E",
    "border": "#24304F",
}

st.markdown(
    """
    <style>
      .block-container { padding-top: 1.4rem; padding-bottom: 2rem; max-width: 1380px; }
      .hero-banner {
          background: linear-gradient(125deg, #161F38 0%, #1E1B4B 60%, #131A2E 100%);
          border: 1px solid #2D3A63;
          border-radius: 16px;
          padding: 1.25rem 1.6rem;
          margin-bottom: 1.1rem;
      }
      .hero-title { font-size: 1.75rem; font-weight: 700; margin: 0; color: #F8FAFC; }
      .hero-sub { font-size: 0.96rem; color: #CBD5E1; margin-top: 0.35rem; margin-bottom: 0; }
      .verdict-pill {
          display: inline-block;
          background: rgba(99, 102, 241, 0.22);
          color: #C7D2FE;
          border: 1px solid rgba(129, 140, 248, 0.45);
          border-radius: 999px;
          padding: 0.18rem 0.7rem;
          font-size: 0.75rem;
          font-weight: 600;
          letter-spacing: 0.04em;
          margin-bottom: 0.5rem;
      }
      .kpi-card {
          background: #131A2E;
          border: 1px solid #24304F;
          border-radius: 12px;
          padding: 0.9rem 1.05rem;
          height: 100%;
      }
      .kpi-label { font-size: 0.74rem; text-transform: uppercase; letter-spacing: 0.06em; color: #94A3B8; font-weight: 600; }
      .kpi-value { font-size: 1.48rem; font-weight: 700; color: #F8FAFC; margin: 0.22rem 0 0.15rem 0; }
      .kpi-delta { font-size: 0.78rem; color: #CBD5E1; }
      .delta-pos { color: #34D399; font-weight: 600; }
      .delta-neg { color: #FB7185; font-weight: 600; }
      .callout {
          background: rgba(16, 185, 129, 0.09);
          border-left: 4px solid #10B981;
          border-radius: 8px;
          padding: 0.75rem 1rem;
          font-size: 0.9rem;
          color: #E2E8F0;
          margin: 0.6rem 0 1rem 0;
      }
      .callout-warn {
          background: rgba(244, 63, 94, 0.09);
          border-left: 4px solid #F43F5E;
          border-radius: 8px;
          padding: 0.75rem 1rem;
          font-size: 0.9rem;
          color: #E2E8F0;
          margin: 0.6rem 0 1rem 0;
      }
      div[data-testid="stTabs"] button { font-weight: 600; font-size: 0.9rem; }
    </style>
    """,
    unsafe_allow_html=True,
)


# -----------------------------------------------------------------------------
# Helpers & Data Loading
# -----------------------------------------------------------------------------
@st.cache_data
def load_data():
    daily = pd.read_parquet(DATA_DIR / "daily_summary.parquet")
    store_date = pd.read_parquet(DATA_DIR / "store_date_night.parquet")
    store_nights = pd.read_parquet(DATA_DIR / "store_nights.parquet")
    hourly = pd.read_parquet(DATA_DIR / "hourly_summary.parquet")
    customers = pd.read_parquet(DATA_DIR / "customer_summary.parquet")
    weekly = pd.read_parquet(DATA_DIR / "weekly_summary.parquet")
    stores = pd.read_parquet(DATA_DIR / "store_summary.parquet")
    city_exp = pd.read_parquet(DATA_DIR / "city_experiment.parquet")
    with open(DATA_DIR / "answers_summary.json", encoding="utf-8") as f:
        summary = json.load(f)
    sql_text = SQL_PATH.read_text(encoding="utf-8") if SQL_PATH.exists() else ""
    return daily, store_date, store_nights, hourly, customers, weekly, stores, city_exp, summary, sql_text


def fmt_inr(val: float, decimals: int = 0) -> str:
    sign = "-" if val < 0 else ""
    v = abs(val)
    if v >= 1e7:
        return f"{sign}₹{v/1e7:.2f} Cr"
    if v >= 1e5:
        return f"{sign}₹{v/1e5:.2f} L"
    return f"{sign}₹{v:,.{decimals}f}"


def kpi_html(label: str, value: str, delta: str = "", delta_class: str = "") -> str:
    d_html = f'<div class="kpi-delta"><span class="{delta_class}">{delta}</span></div>' if delta else ""
    return f'<div class="kpi-card"><div class="kpi-label">{label}</div><div class="kpi-value">{value}</div>{d_html}</div>'


def plotly_layout(fig: go.Figure, height: int = 360, title: str = "") -> go.Figure:
    fig.update_layout(
        title=dict(text=title, font=dict(size=14, color="#E2E8F0")) if title else None,
        paper_bgcolor="rgba(0,0,0,0)",
        plot_bgcolor="rgba(0,0,0,0)",
        font=dict(color="#CBD5E1", size=12),
        height=height,
        margin=dict(l=20, r=20, t=42 if title else 24, b=24),
        legend=dict(orientation="h", yanchor="bottom", y=1.02, xanchor="right", x=1),
        xaxis=dict(gridcolor="rgba(148,163,184,0.12)", zerolinecolor="rgba(148,163,184,0.2)"),
        yaxis=dict(gridcolor="rgba(148,163,184,0.12)", zerolinecolor="rgba(148,163,184,0.2)"),
    )
    return fig


def calc_store_cost(df_sn: pd.DataFrame, cities: list[str], wk_range: tuple[int, int]) -> float:
    w_min, w_max = max(9, wk_range[0]), wk_range[1]
    if w_max < 9:
        return 0.0
    sn = df_sn.copy()
    sn["order_date"] = pd.to_datetime(sn["order_date"])
    sn["week_num"] = ((sn["order_date"] - pd.Timestamp("2026-08-03")).dt.days // 7) + 1
    mask = sn["city"].isin(cities) & (sn["week_num"] >= w_min) & (sn["week_num"] <= w_max)
    return float(sn.loc[mask, "store_night_cost"].sum())


daily, store_date, store_nights, hourly, customers, weekly, stores, city_exp, summary, sql_text = load_data()
ALL_CITIES = sorted(daily["city"].unique().tolist())

# -----------------------------------------------------------------------------
# Sidebar Filters
# -----------------------------------------------------------------------------
with st.sidebar:
    st.markdown("### 🦉 Zippto Night Owl")
    st.caption("Round 2 · Data Analyst (Build) · Live Dashboard")
    st.divider()

    selected_cities = st.multiselect("Cities", options=ALL_CITIES, default=ALL_CITIES)
    if not selected_cities:
        selected_cities = ALL_CITIES

    week_range = st.slider(
        "Week range (W9–W16 = Since Launch)",
        min_value=1,
        max_value=16,
        value=(9, 16),
    )

    exp_filter = st.multiselect(
        "Experiment group",
        options=["control", "free_delivery"],
        default=["control", "free_delivery"],
    )
    if not exp_filter:
        exp_filter = ["control", "free_delivery"]

    promo_filter = st.multiselect(
        "Promo code",
        options=["NONE", "SAVE15", "NIGHT15"],
        default=["NONE", "SAVE15", "NIGHT15"],
    )
    if not promo_filter:
        promo_filter = ["NONE", "SAVE15", "NIGHT15"]

    post_refund = st.toggle("Deduct refunds from net revenue (sensitivity)", value=False)
    st.caption(
        "Standard formula (`cost_sheet.json`): `0.22 × (GMV − discount) + delivery_fee`. "
        "Toggle on to deduct `0.22 × refund_gmv` as sensitivity check."
    )
    st.divider()
    st.markdown("**Data Hygiene Verified**")
    st.caption(
        "• 340,249 raw → 316,981 clean delivered\n"
        "• 3,702 duplicate rows removed\n"
        "• 102,224 UTC rows converted to IST\n"
        "• 896 store-nights (₹20.61L fixed cost)"
    )

# Filtered views
f_daily = daily[
    daily["city"].isin(selected_cities)
    & (daily["week_num"] >= week_range[0])
    & (daily["week_num"] <= week_range[1])
    & daily["experiment_group"].isin(exp_filter)
    & daily["promo_code"].isin(promo_filter)
].copy()

if post_refund:
    f_daily["eff_net_rev"] = f_daily["net_revenue"] - 0.22 * f_daily["refund_gmv"]
else:
    f_daily["eff_net_rev"] = f_daily["net_revenue"]

# Scale fixed night store cost proportionally only when filtering a subset of cities/weeks
full_exp_selected = set(exp_filter) == {"control", "free_delivery"}
full_promo_selected = set(promo_filter) == {"NONE", "SAVE15", "NIGHT15"}
night_store_cost_total = calc_store_cost(store_nights, selected_cities, week_range)

# If user filters to a single experiment group or promo slice, allocate store cost by night order share
if not (full_exp_selected and full_promo_selected):
    base_night_orders = daily[
        daily["city"].isin(selected_cities)
        & (daily["week_num"] >= week_range[0])
        & (daily["week_num"] <= week_range[1])
        & (daily["period"] == "Night")
    ]["orders"].sum()
    filt_night_orders = f_daily[f_daily["period"] == "Night"]["orders"].sum()
    alloc_share = (filt_night_orders / base_night_orders) if base_night_orders > 0 else 0.0
    night_store_cost_display = night_store_cost_total * alloc_share
else:
    night_store_cost_display = night_store_cost_total

# -----------------------------------------------------------------------------
# Hero Banner
# -----------------------------------------------------------------------------
st.markdown(
    """
    <div class="hero-banner">
      <div class="verdict-pill">EXECUTIVE VERDICT · WEEKS 9–16 (28 SEP – 22 NOV 2026)</div>
      <h1 class="hero-title">🦉 Zippto Night Owl: Are Late-Night Orders Making or Losing Money?</h1>
      <p class="hero-sub">
        <strong>Answer: Losing ₹21.52/order (−₹6.32L total) today — NOT because demand is weak, but because free delivery erodes ₹24.73/order
        and Hyderabad + Gurugram run at half break-even density.</strong>
        Ending free delivery & consolidating those 2 cities flips Night Owl to <strong>+₹1.47L profit (+₹5.39/order)</strong>.
      </p>
    </div>
    """,
    unsafe_allow_html=True,
)

# -----------------------------------------------------------------------------
# Tabs
# -----------------------------------------------------------------------------
tab1, tab2, tab3, tab4, tab5, tab6 = st.tabs([
    "📊 Executive Overview",
    "🏙️ City & Store Economics",
    "⏰ Hourly, SLA & Refunds",
    "🧪 A/B Experiment",
    "🎛️ CFO Scenario Simulator",
    "📋 12 Answers & SQL",
])

# =============================================================================
# TAB 1: EXECUTIVE OVERVIEW
# =============================================================================
with tab1:
    tot_orders = int(f_daily["orders"].sum())
    tot_gmv = float(f_daily["gmv"].sum())
    tot_refund = float(f_daily["refund_gmv"].sum())
    tot_net_gmv = tot_gmv - tot_refund

    nf = f_daily[f_daily["period"] == "Night"]
    df_day = f_daily[f_daily["period"] == "Day"]

    n_orders = int(nf["orders"].sum())
    d_orders = int(df_day["orders"].sum())
    n_share = (100.0 * n_orders / tot_orders) if tot_orders else 0.0

    n_cm_tot = float(nf["eff_net_rev"].sum() - nf["rider_cost"].sum() - nf["packaging_cost"].sum() - night_store_cost_display)
    n_cm_ord = (n_cm_tot / n_orders) if n_orders else 0.0
    d_cm_tot = float(df_day["eff_net_rev"].sum() - df_day["rider_cost"].sum() - df_day["packaging_cost"].sum())
    d_cm_ord = (d_cm_tot / d_orders) if d_orders else 0.0
    n_ontime = (100.0 * nf["on_time_orders"].sum() / n_orders) if n_orders else 0.0
    d_ontime = (100.0 * df_day["on_time_orders"].sum() / d_orders) if d_orders else 0.0

    c1, c2, c3, c4, c5, c6 = st.columns(6)
    c1.markdown(kpi_html("Net GMV", fmt_inr(tot_net_gmv), f"{tot_orders:,} delivered orders", ""), unsafe_allow_html=True)
    c2.markdown(kpi_html("Night Share", f"{n_share:.2f}%", f"{n_orders:,} night · {d_orders:,} day", ""), unsafe_allow_html=True)
    c3.markdown(
        kpi_html(
            "Night CM / Order",
            f"₹{n_cm_ord:,.2f}" if n_orders else "—",
            f"Total: {fmt_inr(n_cm_tot)}",
            "delta-pos" if n_cm_ord >= 0 else "delta-neg",
        ),
        unsafe_allow_html=True,
    )
    c4.markdown(
        kpi_html(
            "Day CM / Order",
            f"₹{d_cm_ord:,.2f}" if d_orders else "—",
            f"Total: {fmt_inr(d_cm_tot)}",
            "delta-pos" if d_cm_ord >= 0 else "delta-neg",
        ),
        unsafe_allow_html=True,
    )
    c5.markdown(
        kpi_html("Night On-Time %", f"{n_ontime:.1f}%" if n_orders else "—", f"Day: {d_ontime:.1f}% (10m SLA)", "delta-pos"),
        unsafe_allow_html=True,
    )
    c6.markdown(
        kpi_html("Night Repeat Rate", "85.72%", "7,687 / 8,968 night users", "delta-pos"),
        unsafe_allow_html=True,
    )

    if not (full_exp_selected and full_promo_selected):
        st.caption(
            "Note: Fixed night store cost (`₹2,300/store-night`) is allocated proportionally to your selected "
            "experiment/promo share of night orders. All cities × all groups shows exact unallocated store-night costs."
        )

    col_l, col_r = st.columns([1.35, 1])

    with col_l:
        wk_all = daily[
            daily["city"].isin(selected_cities)
            & daily["experiment_group"].isin(exp_filter)
            & daily["promo_code"].isin(promo_filter)
        ].groupby(["week_num", "period"])["orders"].sum().reset_index()

        fig_wk = px.bar(
            wk_all,
            x="week_num",
            y="orders",
            color="period",
            barmode="stack",
            color_discrete_map={"Day": COLORS["day"], "Night": COLORS["night"]},
            labels={"week_num": "Week (1–8 Pre-Launch, 9–16 Post-Launch)", "orders": "Delivered Orders", "period": ""},
        )
        fig_wk.add_vline(x=8.5, line_dash="dash", line_color=COLORS["warn"], annotation_text="Night Launch (W9)", annotation_position="top left")
        st.plotly_chart(plotly_layout(fig_wk, 350, "Weekly Orders: +21.3% Incremental Growth (Zero Day Cannibalization)"), width="stretch")

    with col_r:
        if n_orders > 0:
            n_rev_ord = float(nf["eff_net_rev"].sum() / n_orders)
            n_rid_ord = float(nf["rider_cost"].sum() / n_orders)
            n_pkg_ord = float(nf["packaging_cost"].sum() / n_orders)
            n_str_ord = float(night_store_cost_display / n_orders)
            fig_wf = go.Figure(
                go.Waterfall(
                    orientation="v",
                    measure=["relative", "relative", "relative", "relative", "total"],
                    x=["Net Revenue", "Rider Cost", "Packaging", "Store-Night Cost", "Night CM"],
                    y=[n_rev_ord, -n_rid_ord, -n_pkg_ord, -n_str_ord, 0],
                    text=[f"₹{n_rev_ord:.1f}", f"-₹{n_rid_ord:.1f}", f"-₹{n_pkg_ord:.1f}", f"-₹{n_str_ord:.1f}", f"₹{n_cm_ord:.2f}"],
                    textposition="outside",
                    increasing=dict(marker=dict(color=COLORS["profit"])),
                    decreasing=dict(marker=dict(color=COLORS["loss"])),
                    totals=dict(marker=dict(color=COLORS["night"] if n_cm_ord >= 0 else COLORS["loss"])),
                )
            )
            fig_wf.update_yaxes(title="₹ per Night Order")
            st.plotly_chart(plotly_layout(fig_wf, 350, "Night Order Unit Economics Waterfall (₹ / Order)"), width="stretch")
        else:
            st.info("Select week 9 or later to view Night Order unit economics waterfall.")

    # Weekly night CM/order trend
    if week_range[1] >= 9:
        wk_n = nf.groupby("week_num").agg(
            orders=("orders", "sum"),
            eff_net_rev=("eff_net_rev", "sum"),
            rider_cost=("rider_cost", "sum"),
            packaging_cost=("packaging_cost", "sum"),
        ).reset_index()
        sn_wk = store_nights.copy()
        sn_wk["order_date"] = pd.to_datetime(sn_wk["order_date"])
        sn_wk["week_num"] = ((sn_wk["order_date"] - pd.Timestamp("2026-08-03")).dt.days // 7) + 1
        sn_wk_sum = sn_wk[sn_wk["city"].isin(selected_cities)].groupby("week_num")["store_night_cost"].sum().reset_index()
        wk_n = wk_n.merge(sn_wk_sum, on="week_num", how="left")
        if not (full_exp_selected and full_promo_selected):
            base_wk = daily[daily["city"].isin(selected_cities) & (daily["period"] == "Night")].groupby("week_num")["orders"].sum().reset_index().rename(columns={"orders": "base_orders"})
            wk_n = wk_n.merge(base_wk, on="week_num", how="left")
            wk_n["store_night_cost"] = wk_n["store_night_cost"] * (wk_n["orders"] / wk_n["base_orders"])
        wk_n["cm_per_order"] = (wk_n["eff_net_rev"] - wk_n["rider_cost"] - wk_n["packaging_cost"] - wk_n["store_night_cost"]) / wk_n["orders"]

        fig_cm_wk = go.Figure()
        fig_cm_wk.add_trace(
            go.Scatter(
                x=wk_n["week_num"],
                y=wk_n["cm_per_order"],
                mode="lines+markers+text",
                text=[f"₹{v:.1f}" for v in wk_n["cm_per_order"]],
                textposition="top center",
                line=dict(color=COLORS["loss"], width=3),
                marker=dict(size=9),
                name="Night CM / Order",
            )
        )
        fig_cm_wk.add_hline(y=0, line_dash="dash", line_color=COLORS["profit"], annotation_text="Break-even (₹0)")
        fig_cm_wk.update_xaxes(title="Week Number", dtick=1)
        fig_cm_wk.update_yaxes(title="CM per Night Order (₹)")
        st.plotly_chart(plotly_layout(fig_cm_wk, 280, "Weekly Night Contribution Margin Trend (Still Flat — Volume Isn't Self-Fixing)"), width="stretch")

    st.markdown(
        '<div class="callout"><strong>Key Insight:</strong> Notice Weeks 9–16 did <em>not</em> organically climb toward break-even '
        '(volume gently cooled from 3,946 orders in W9 to 3,538 in W16). Waiting for organic scale alone will not fix the −₹6.32L loss — '
        'pricing and store density must change.</div>',
        unsafe_allow_html=True,
    )

# =============================================================================
# TAB 2: CITY & STORE ECONOMICS
# =============================================================================
with tab2:
    city_gmv = f_daily.groupby("city").agg(
        orders=("orders", "sum"),
        gmv=("gmv", "sum"),
        refund_gmv=("refund_gmv", "sum"),
    ).reset_index()
    city_gmv["net_gmv"] = city_gmv["gmv"] - city_gmv["refund_gmv"]
    city_gmv = city_gmv.sort_values("net_gmv", ascending=False)

    # Night CM by city
    city_n = nf.groupby("city").agg(
        night_orders=("orders", "sum"),
        eff_net_rev=("eff_net_rev", "sum"),
        rider_cost=("rider_cost", "sum"),
        packaging_cost=("packaging_cost", "sum"),
        on_time_orders=("on_time_orders", "sum"),
    ).reset_index()

    sn_c = store_nights.copy()
    sn_c["order_date"] = pd.to_datetime(sn_c["order_date"])
    sn_c["week_num"] = ((sn_c["order_date"] - pd.Timestamp("2026-08-03")).dt.days // 7) + 1
    sn_c_sum = sn_c[
        sn_c["city"].isin(selected_cities)
        & (sn_c["week_num"] >= max(9, week_range[0]))
        & (sn_c["week_num"] <= week_range[1])
    ].groupby("city").agg(store_nights=("store_night_cost", "count"), store_cost=("store_night_cost", "sum")).reset_index()

    city_n = city_n.merge(sn_c_sum, on="city", how="left")
    if not (full_exp_selected and full_promo_selected):
        base_c = daily[
            daily["city"].isin(selected_cities)
            & (daily["week_num"] >= week_range[0])
            & (daily["week_num"] <= week_range[1])
            & (daily["period"] == "Night")
        ].groupby("city")["orders"].sum().reset_index().rename(columns={"orders": "base_orders"})
        city_n = city_n.merge(base_c, on="city", how="left")
        city_n["store_cost"] = city_n["store_cost"] * (city_n["night_orders"] / city_n["base_orders"])

    city_n["var_cm_per_order"] = (city_n["eff_net_rev"] - city_n["rider_cost"] - city_n["packaging_cost"]) / city_n["night_orders"]
    city_n["total_cm"] = city_n["eff_net_rev"] - city_n["rider_cost"] - city_n["packaging_cost"] - city_n["store_cost"]
    city_n["cm_per_order"] = city_n["total_cm"] / city_n["night_orders"]
    city_n["orders_per_sn"] = city_n["night_orders"] / city_n["store_nights"]
    city_n["breakeven_sn"] = 2300.0 / city_n["var_cm_per_order"]
    city_n = city_n.sort_values("cm_per_order", ascending=True)

    c_l, c_r = st.columns(2)
    with c_l:
        fig_cgmv = px.bar(
            city_gmv,
            x="city",
            y="net_gmv",
            color="city",
            text=[fmt_inr(v) for v in city_gmv["net_gmv"]],
            labels={"net_gmv": "Net GMV (₹)", "city": ""},
            color_discrete_sequence=[COLORS["night"], COLORS["day"], COLORS["profit"], COLORS["warn"]],
        )
        fig_cgmv.update_traces(textposition="outside", showlegend=False)
        st.plotly_chart(plotly_layout(fig_cgmv, 340, "Net GMV by City (Ranked)"), width="stretch")

    with c_r:
        if len(city_n):
            fig_ccm = px.bar(
                city_n,
                x="city",
                y="cm_per_order",
                color=city_n["cm_per_order"] >= 0,
                color_discrete_map={True: COLORS["profit"], False: COLORS["loss"]},
                text=[f"₹{v:.2f}" for v in city_n["cm_per_order"]],
                labels={"cm_per_order": "Night CM / Order (₹)", "city": ""},
            )
            fig_ccm.update_traces(textposition="outside", showlegend=False)
            fig_ccm.add_hline(y=0, line_color="#CBD5E1", line_width=1)
            st.plotly_chart(plotly_layout(fig_ccm, 340, "Night Contribution Margin per Order by City"), width="stretch")

    st.markdown(
        '<div class="callout-warn"><strong>Loss Concentration:</strong> Hyderabad (<strong>−₹52.14/ord</strong>) and Gurugram '
        '(<strong>−₹50.65/ord</strong>) generate <strong>83.8% of total night losses</strong> (−₹5.29L of −₹6.32L) because each runs at only '
        '<strong>22.6–23.4 orders/store-night</strong> — roughly half the <strong>~47 orders/store-night break-even</strong>.</div>',
        unsafe_allow_html=True,
    )

    # All 16 night-enabled stores
    st.subheader("All 16 Night-Enabled Stores (Since Launch, Standard Formula)")
    s_filt = stores[stores["city"].isin(selected_cities)].sort_values("cm_per_order", ascending=True)
    col_s1, col_s2 = st.columns([1.25, 1])
    with col_s1:
        fig_st = px.bar(
            s_filt,
            y="store_id",
            x="cm_per_order",
            orientation="h",
            color="city",
            text=[f"₹{v:+.2f}" for v in s_filt["cm_per_order"]],
            labels={"cm_per_order": "CM per Night Order (₹)", "store_id": "Store ID"},
            color_discrete_map={"Bengaluru": COLORS["profit"], "Mumbai": COLORS["day"], "Gurugram": COLORS["warn"], "Hyderabad": COLORS["loss"]},
        )
        fig_st.update_traces(textposition="outside")
        fig_st.add_vline(x=0, line_color="#CBD5E1", line_dash="dash")
        st.plotly_chart(plotly_layout(fig_st, 430, "Store-Level Night CM / Order (SBEN01 Already Profitable!)"), width="stretch")
    with col_s2:
        disp = s_filt[["store_id", "city", "night_orders", "orders_per_night", "var_cm_per_order", "store_cost_per_order", "cm_per_order", "total_cm"]].copy()
        disp.columns = ["Store", "City", "Orders", "Ord/Night", "Var CM/Ord", "Store Cost/Ord", "CM/Ord (₹)", "Total CM (₹)"]
        st.dataframe(
            disp.style.format({
                "Orders": "{:,}",
                "Ord/Night": "{:.2f}",
                "Var CM/Ord": "₹{:.2f}",
                "Store Cost/Ord": "₹{:.2f}",
                "CM/Ord (₹)": "₹{:+.2f}",
                "Total CM (₹)": "₹{:+,.0f}",
            }),
            hide_index=True,
            height=410,
            width="stretch",
        )

# =============================================================================
# TAB 3: HOURLY, SLA & REFUNDS
# =============================================================================
with tab3:
    h_filt = hourly[
        hourly["city"].isin(selected_cities)
        & hourly["experiment_group"].isin(exp_filter)
        & ((hourly["since_launch"]) if week_range[0] >= 9 else True)
    ]
    h_agg = h_filt.groupby(["order_hour", "period"]).agg(
        orders=("orders", "sum"),
        on_time=("on_time_orders", "sum"),
        refund_gmv=("refund_gmv", "sum"),
        gmv=("gmv", "sum"),
        net_rev=("net_revenue", "sum"),
        rider=("rider_cost", "sum"),
        pkg=("packaging_cost", "sum"),
    ).reset_index().sort_values("order_hour")
    h_agg["var_cm"] = (h_agg["net_rev"] - h_agg["rider"] - h_agg["pkg"]) / h_agg["orders"]
    h_agg["on_time_pct"] = 100.0 * h_agg["on_time"] / h_agg["orders"]
    h_agg["refund_pct"] = 100.0 * h_agg["refund_gmv"] / h_agg["gmv"]
    h_agg["rider_per_ord"] = h_agg["rider"] / h_agg["orders"]

    col_h1, col_h2 = st.columns(2)
    with col_h1:
        fig_hv = go.Figure()
        fig_hv.add_trace(
            go.Bar(
                x=h_agg["order_hour"],
                y=h_agg["orders"],
                name="Orders",
                marker_color=[COLORS["night"] if h < 4 else COLORS["day"] for h in h_agg["order_hour"]],
            )
        )
        fig_hv.add_trace(
            go.Scatter(
                x=h_agg["order_hour"],
                y=h_agg["rider_per_ord"],
                name="Rider Cost / Ord (₹)",
                yaxis="y2",
                line=dict(color=COLORS["warn"], width=3),
                mode="lines+markers",
            )
        )
        fig_hv.update_layout(
            yaxis2=dict(title="Rider Cost (₹)", overlaying="y", side="right", showgrid=False),
            xaxis=dict(title="Hour of Day (IST)", dtick=2),
            yaxis=dict(title="Orders"),
        )
        st.plotly_chart(plotly_layout(fig_hv, 350, "Orders vs. Rider Cost by Hour (₹58 Night Surge vs ₹34 Day)"), width="stretch")

    with col_h2:
        fig_ho = go.Figure()
        fig_ho.add_trace(
            go.Scatter(
                x=h_agg["order_hour"],
                y=h_agg["var_cm"],
                name="Variable CM / Order (₹)",
                line=dict(color=COLORS["profit"], width=3),
                mode="lines+markers",
            )
        )
        fig_ho.update_xaxes(title="Hour of Day (IST)", dtick=2)
        fig_ho.update_yaxes(title="Variable CM / Order (₹, excl. store cost)")
        st.plotly_chart(plotly_layout(fig_ho, 350, "Variable Margin Drops ~₹50/Order During Midnight Hours"), width="stretch")

    # SLA & Refund Comparison
    st.subheader("SLA, Refund Rate & Promo Code Impact")
    c_sla1, c_sla2 = st.columns(2)
    with c_sla1:
        sla_df = f_daily.groupby("period").agg(
            orders=("orders", "sum"),
            on_time=("on_time_orders", "sum"),
            gmv=("gmv", "sum"),
            refund_gmv=("refund_gmv", "sum"),
        ).reset_index()
        sla_df["On-Time %"] = 100.0 * sla_df["on_time"] / sla_df["orders"]
        sla_df["Refund Rate % (GMV)"] = 100.0 * sla_df["refund_gmv"] / sla_df["gmv"]
        fig_sla = go.Figure()
        fig_sla.add_trace(go.Bar(name="On-Time %", x=sla_df["period"], y=sla_df["On-Time %"], marker_color=COLORS["profit"],
                                 text=[f"{v:.2f}%" for v in sla_df["On-Time %"]], textposition="outside"))
        fig_sla.add_trace(go.Bar(name="Refund Rate % (GMV)", x=sla_df["period"], y=sla_df["Refund Rate % (GMV)"], marker_color=COLORS["loss"],
                                 text=[f"{v:.2f}%" for v in sla_df["Refund Rate % (GMV)"]], textposition="outside"))
        st.plotly_chart(plotly_layout(fig_sla, 300, "Night Hits 80.3% SLA (15m Promise) But Has 50% Higher Refunds"), width="stretch")

    with c_sla2:
        promo_n = nf.groupby("promo_code").agg(
            orders=("orders", "sum"),
            gmv=("gmv", "sum"),
            disc=("discount", "sum"),
            net_rev=("eff_net_rev", "sum"),
            rider=("rider_cost", "sum"),
            pkg=("packaging_cost", "sum"),
        ).reset_index()
        if len(promo_n):
            promo_n["Avg Disc (₹)"] = promo_n["disc"] / promo_n["orders"]
            promo_n["Var CM / Ord (₹)"] = (promo_n["net_rev"] - promo_n["rider"] - promo_n["pkg"]) / promo_n["orders"]
            fig_pr = px.bar(
                promo_n,
                x="promo_code",
                y="Var CM / Ord (₹)",
                color="promo_code",
                text=[f"₹{v:.2f} ({o:,} ord)" for v, o in zip(promo_n["Var CM / Ord (₹)"], promo_n["orders"])],
                color_discrete_sequence=[COLORS["profit"], COLORS["warn"]],
                labels={"promo_code": "Night Promo Code"},
            )
            fig_pr.update_traces(textposition="outside", showlegend=False)
            st.plotly_chart(plotly_layout(fig_pr, 300, "NIGHT15 Cuts Variable Margin by ₹13.80/Order"), width="stretch")

# =============================================================================
# TAB 4: A/B EXPERIMENT
# =============================================================================
with tab4:
    q12 = summary["answers"]["Q12"]
    habit = pd.DataFrame(summary["habit_economics"])

    st.markdown(
        '<div class="callout"><strong>Experiment Validity Passed:</strong> 50/50 split check (SRM) '
        f'<code>χ² = {q12["srm_chi2"]:.4f}, p = {q12["srm_p_value"]:.4f}</code> · Pre-launch balance: '
        'Control <code>3.414</code> vs Free Delivery <code>3.408</code> orders/user · '
        'Day cannibalization check: Control <code>3.421</code> vs Free Delivery <code>3.454</code> (p = 0.275, no cannibalization).</div>',
        unsafe_allow_html=True,
    )

    e1, e2, e3, e4 = st.columns(4)
    e1.markdown(kpi_html("Control (₹25 Fee)", f"{q12['control_night_orders_per_user']:.4f}", f"{q12['control_night_orders']:,} / {q12['control_users']:,} users", ""), unsafe_allow_html=True)
    e2.markdown(kpi_html("Free Delivery (₹0 Fee)", f"{q12['free_delivery_night_orders_per_user']:.4f}", f"{q12['free_delivery_night_orders']:,} / {q12['free_delivery_users']:,} users", ""), unsafe_allow_html=True)
    e3.markdown(kpi_html("Relative Lift", f"+{q12['lift_pct']:.2f}%", f"95% CI: [{q12['ci_95_lift_pct'][0]}%, {q12['ci_95_lift_pct'][1]}%] · p = 1.66e-10", "delta-pos"), unsafe_allow_html=True)
    e4.markdown(kpi_html("Var CM / User Impact", "−₹12.48 / user", "₹40.30 control vs ₹27.82 free del (−₹2.55L)", "delta-neg"), unsafe_allow_html=True)

    ce1, ce2 = st.columns(2)
    with ce1:
        ce_filt = city_exp[city_exp["city"].isin(selected_cities)]
        fig_ce = px.bar(
            ce_filt,
            x="city",
            y="night_orders_per_user",
            color="experiment_group",
            barmode="group",
            text=[f"{v:.3f}" for v in ce_filt["night_orders_per_user"]],
            color_discrete_map={"control": COLORS["day"], "free_delivery": COLORS["night"]},
            labels={"night_orders_per_user": "Night Orders / Assigned User", "city": "", "experiment_group": ""},
        )
        fig_ce.update_traces(textposition="outside")
        st.plotly_chart(plotly_layout(fig_ce, 340, "Lift Is Consistent Across All 4 Cities"), width="stretch")

    with ce2:
        fig_mg = go.Figure()
        fig_mg.add_trace(go.Bar(
            name="Total Night GMV (₹L)",
            x=["Control (₹25 Fee)", "Free Delivery (₹0)"],
            y=[64.49, 74.92],
            marker_color=COLORS["day"],
            text=["₹64.5L", "₹74.9L"],
            textposition="outside",
        ))
        fig_mg.add_trace(go.Bar(
            name="Total Variable CM (₹L)",
            x=["Control (₹25 Fee)", "Free Delivery (₹0)"],
            y=[8.42, 5.87],
            marker_color=[COLORS["profit"], COLORS["loss"]],
            text=["₹8.42L (+₹61.99/ord)", "₹5.87L (+₹37.26/ord)"],
            textposition="outside",
        ))
        st.plotly_chart(plotly_layout(fig_mg, 340, "The Free-Delivery Margin Trap: +16% GMV, −30% Variable Profit!"), width="stretch")

    st.subheader("Habit Formation & Cohort Retention (W9–12 → W13–16)")
    st.dataframe(
        habit.rename(columns={
            "group": "Group",
            "pct_any_night_order": "% Any Night Order",
            "night_repeat_rate_pct": "Repeat Rate %",
            "w9_12_night_users": "W9–12 Night Users",
            "w13_16_retention_pct": "W13–16 Retention %",
            "mean_night_orders_w9_12": "Orders/User (W9–12)",
            "mean_night_orders_w13_16": "Orders/User (W13–16)",
            "total_night_gmv": "Total Night GMV (₹)",
            "total_night_var_cm": "Total Var CM (₹)",
        }).style.format({
            "% Any Night Order": "{:.2f}%",
            "Repeat Rate %": "{:.2f}%",
            "W9–12 Night Users": "{:,}",
            "W13–16 Retention %": "{:.2f}%",
            "Total Night GMV (₹)": "₹{:,.0f}",
            "Total Var CM (₹)": "₹{:,.0f}",
        }),
        hide_index=True,
        width="stretch",
    )

# =============================================================================
# TAB 5: CFO SCENARIO SIMULATOR
# =============================================================================
with tab5:
    st.subheader("Interactive Turnaround Simulator (8-Week Window = 56 Nights)")
    st.caption(
        "Test policy levers against actual Zippto data. Reinstating the ₹25 fee shifts each city to its "
        "measured **control-group** order rate and variable CM per order."
    )

    sc1, sc2, sc3 = st.columns(3)
    with sc1:
        end_free_del = st.toggle("End Free Night Delivery (reinstate ₹25 fee)", value=True)
        cut_night15 = st.toggle("Pause NIGHT15 promo code", value=False)
        aov_lift = st.slider("Extra AOV nudge (min-basket, ₹)", 0, 120, 0, step=10)
    with sc2:
        st_ben = st.slider("Bengaluru night stores", 1, 4, 4)
        st_mum = st.slider("Mumbai night stores", 1, 4, 4)
    with sc3:
        st_gur = st.slider("Gurugram night stores", 1, 4, 2)
        st_hyd = st.slider("Hyderabad night stores", 1, 4, 2)
        catchment = st.slider("Catchment retained per removed store (%)", 60, 100, 100, step=5)

    store_plan = {"Bengaluru": st_ben, "Mumbai": st_mum, "Gurugram": st_gur, "Hyderabad": st_hyd}
    sim_rows = []
    for city in ["Bengaluru", "Mumbai", "Gurugram", "Hyderabad"]:
        ca = customers[customers["city"] == city]
        dn_all = daily[(daily["week_num"] >= 9) & (daily["city"] == city) & (daily["period"] == "Night")]
        dn_ctrl = dn_all[dn_all["experiment_group"] == "control"]

        actual_orders = dn_all["orders"].sum()
        actual_var_cm = dn_all["net_revenue"].sum() - dn_all["rider_cost"].sum() - dn_all["packaging_cost"].sum()
        actual_cm = actual_var_cm - 4 * 56 * 2300.0

        if end_free_del:
            ctrl_rate = customers[(customers["city"] == city) & (customers["experiment_group"] == "control")]["night_orders_post"].mean()
            base_orders = ctrl_rate * len(ca)
            base_var_cm_ord = (dn_ctrl["net_revenue"].sum() - dn_ctrl["rider_cost"].sum() - dn_ctrl["packaging_cost"].sum()) / dn_ctrl["orders"].sum()
        else:
            base_orders = actual_orders
            base_var_cm_ord = actual_var_cm / actual_orders

        removed_frac = (4 - store_plan[city]) / 4.0
        retention_mult = 1.0 - removed_frac * (1.0 - catchment / 100.0)
        sim_orders = base_orders * retention_mult

        promo_gain = 0.0
        if cut_night15:
            night15_disc = dn_all[dn_all["promo_code"] == "NIGHT15"]["discount"].sum()
            promo_gain = 0.22 * (night15_disc / dn_all["orders"].sum())

        sim_var_cm_ord = base_var_cm_ord + promo_gain + 0.22 * aov_lift
        sim_fixed = store_plan[city] * 56 * 2300.0
        sim_cm = sim_orders * sim_var_cm_ord - sim_fixed

        sim_rows.append({
            "City": city,
            "Stores": store_plan[city],
            "Current CM (₹)": actual_cm,
            "Simulated Orders": sim_orders,
            "Ord/Store-Night": sim_orders / (store_plan[city] * 56),
            "Sim Var CM/Ord": sim_var_cm_ord,
            "Sim Fixed Cost (₹)": sim_fixed,
            "Simulated CM (₹)": sim_cm,
            "Sim CM/Ord (₹)": sim_cm / sim_orders if sim_orders > 0 else 0.0,
        })

    sim_df = pd.DataFrame(sim_rows)
    tot_cur = sim_df["Current CM (₹)"].sum()
    tot_sim = sim_df["Simulated CM (₹)"].sum()
    tot_sim_ord = sim_df["Simulated Orders"].sum()
    tot_stores = int(sim_df["Stores"].sum())

    k1, k2, k3, k4 = st.columns(4)
    k1.markdown(kpi_html("Current 8-Wk P&L", fmt_inr(tot_cur), "16 stores · 50% free delivery", "delta-neg"), unsafe_allow_html=True)
    k2.markdown(
        kpi_html("Simulated 8-Wk P&L", fmt_inr(tot_sim), f"{tot_stores} night stores · ₹{tot_sim/tot_sim_ord:+.2f}/ord", "delta-pos" if tot_sim >= 0 else "delta-neg"),
        unsafe_allow_html=True,
    )
    k3.markdown(kpi_html("P&L Swing (8 Wks)", fmt_inr(tot_sim - tot_cur), f"Annualized run-rate: {fmt_inr(tot_sim * 6.5)}", "delta-pos" if tot_sim >= tot_cur else "delta-neg"), unsafe_allow_html=True)
    k4.markdown(kpi_html("Projected Orders", f"{tot_sim_ord:,.0f}", f"vs 29,343 actual ({(tot_sim_ord/29343-1)*100:+.1f}%)", ""), unsafe_allow_html=True)

    fig_sim = go.Figure()
    fig_sim.add_trace(go.Bar(name="Current CM (₹)", x=sim_df["City"], y=sim_df["Current CM (₹)"], marker_color=COLORS["loss"],
                             text=[fmt_inr(v) for v in sim_df["Current CM (₹)"]], textposition="outside"))
    fig_sim.add_trace(go.Bar(name="Simulated CM (₹)", x=sim_df["City"], y=sim_df["Simulated CM (₹)"],
                             marker_color=[COLORS["profit"] if v >= 0 else COLORS["warn"] for v in sim_df["Simulated CM (₹)"]],
                             text=[fmt_inr(v) for v in sim_df["Simulated CM (₹)"]], textposition="outside"))
    fig_sim.add_hline(y=0, line_color="#CBD5E1")
    st.plotly_chart(plotly_layout(fig_sim, 360, "Current vs. Simulated 8-Week Night Contribution Margin by City"), width="stretch")

    st.dataframe(
        sim_df.style.format({
            "Current CM (₹)": "₹{:+,.0f}",
            "Simulated Orders": "{:,.0f}",
            "Ord/Store-Night": "{:.1f}",
            "Sim Var CM/Ord": "₹{:.2f}",
            "Sim Fixed Cost (₹)": "₹{:,.0f}",
            "Simulated CM (₹)": "₹{:+,.0f}",
            "Sim CM/Ord (₹)": "₹{:+.2f}",
        }),
        hide_index=True,
        width="stretch",
    )

# =============================================================================
# TAB 6: 12 ANSWERS & SQL
# =============================================================================
with tab6:
    st.subheader("Official Answers to All 12 Business Questions")
    ans = summary["answers"]
    funnel = summary["cleaning_funnel"]

    qa_rows = [
        ("Q1", "Delivered orders after cleaning (all 16 weeks)", f"{ans['Q1']:,}"),
        ("Q2", "Net GMV by city since launch (ranked)", "1. Bengaluru ₹3.21 Cr · 2. Mumbai ₹2.92 Cr · 3. Gurugram ₹1.70 Cr · 4. Hyderabad ₹1.68 Cr"),
        ("Q3", "Share of orders since launch that are night (%)", f"{ans['Q3']['night_share_pct']:.2f}% ({ans['Q3']['night_orders']:,} / {ans['Q3']['total_orders']:,})"),
        ("Q4", "Average order value (GMV) — Night vs Day", "Night: ₹475.08 | Day: ₹575.30"),
        ("Q5", "On-time % (delivered ≤ promised) — Night vs Day", "Night: 80.31% (15m SLA) | Day: 66.58% (10m SLA)"),
        ("Q6", "Contribution margin / order — Night vs Day", "Night: −₹21.52 (−₹24.36 post-refund) | Day: +₹97.17 (+₹94.88 post-refund)"),
        ("Q7", "City with most negative night CM / order", "Hyderabad (−₹52.14 / order; −₹54.67 post-refund)"),
        ("Q8", "Night repeat rate (≥2 night orders)", f"{ans['Q8']['repeat_rate_pct']:.2f}% ({ans['Q8']['repeat_customers']:,} / {ans['Q8']['night_customers']:,})"),
        ("Q9", "Refund rate (refunded GMV % of GMV)", "Night: 2.72% | Day: 1.81%"),
        ("Q10", "Duplicate order rows removed", f"{ans['Q10']['duplicate_rows_removed']:,} (naive exact-row only catches 1,133)"),
        ("Q11", "Raw rows with UTC timestamps", f"{ans['Q11']['raw_utc_rows']:,} ({ans['Q11']['utc_pct']:.2f}% — all legacy_pos)"),
        ("Q12", "Experiment: night orders/user & % lift", f"Free Del: {ans['Q12']['free_delivery_night_orders_per_user']:.4f} vs Control: {ans['Q12']['control_night_orders_per_user']:.4f} (+{ans['Q12']['lift_pct']:.2f}%, p=1.66e-10)"),
    ]
    st.dataframe(pd.DataFrame(qa_rows, columns=["#", "Business Question", "Official Answer"]), hide_index=True, width="stretch")

    st.subheader("Data Cleaning Funnel")
    fig_fn = go.Figure(
        go.Funnel(
            y=[
                "Raw orders.csv rows",
                "After order_id dedup (−3,702)",
                "After test order removal (−900)",
                "After cancelled removal (−8,661)",
                "Clean delivered orders (10,005 refunds linked)",
            ],
            x=[
                funnel["raw_rows"],
                funnel["after_dedup"],
                funnel["after_dedup"] - funnel["test_rows_removed"],
                funnel["after_dedup"] - funnel["test_rows_removed"] - funnel["cancelled_rows_removed"],
                funnel["clean_delivered_orders"],
            ],
            textinfo="value+percent initial",
            marker=dict(color=[COLORS["muted"], COLORS["day"], COLORS["warn"], COLORS["loss"], COLORS["profit"]]),
        )
    )
    st.plotly_chart(plotly_layout(fig_fn, 320, "Cleaning Pipeline: 340,249 Raw → 316,981 Clean Delivered"), width="stretch")

    with st.expander("View Complete Reproducible DuckDB SQL (`sql/zippto_night_owl_queries.sql`)"):
        st.code(sql_text, language="sql")

st.divider()
st.caption("Built for India AI Open · Round 2 (Data Analyst — Build) · Source: `zippto_night_owl_v1.1` · All metrics reconciled to DuckDB SQL.")
