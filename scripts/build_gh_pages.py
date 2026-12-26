"""Export processed data to docs/data.json and build standalone interactive docs/index.html for GitHub Pages."""
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / ".pydeps"))

import pandas as pd

PROCESSED = ROOT / "data" / "processed"
DOCS = ROOT / "docs"
DOCS.mkdir(parents=True, exist_ok=True)

with open(PROCESSED / "answers_summary.json", encoding="utf-8") as f:
    summary = json.load(f)

daily = pd.read_parquet(PROCESSED / "daily_summary.parquet")
daily["order_date"] = pd.to_datetime(daily["order_date"]).dt.strftime("%Y-%m-%d")

hourly = pd.read_parquet(PROCESSED / "hourly_summary.parquet")
store_nights = pd.read_parquet(PROCESSED / "store_nights.parquet")
store_nights["order_date"] = pd.to_datetime(store_nights["order_date"])
store_nights["week_num"] = ((store_nights["order_date"] - pd.Timestamp("2026-08-03")).dt.days // 7) + 1
sn_wk_city = store_nights.groupby(["week_num", "city"]).agg(
    store_nights=("store_night_cost", "count"),
    store_cost=("store_night_cost", "sum"),
).reset_index()

stores = pd.read_parquet(PROCESSED / "store_summary.parquet")
city_exp = pd.read_parquet(PROCESSED / "city_experiment.parquet")
customers = pd.read_parquet(PROCESSED / "customer_summary.parquet")

# Aggregate daily by week/city/period/exp/promo for tiny, blazing-fast client-side filtering!
wk_agg = daily.groupby(["week_num", "city", "period", "experiment_group", "promo_code"], as_index=False).agg(
    orders=("orders", "sum"),
    on_time_orders=("on_time_orders", "sum"),
    refunded_orders=("refunded_orders", "sum"),
    gmv=("gmv", "sum"),
    discount=("discount", "sum"),
    delivery_fee=("delivery_fee", "sum"),
    refund_gmv=("refund_gmv", "sum"),
    net_revenue=("net_revenue", "sum"),
    rider_cost=("rider_cost", "sum"),
    packaging_cost=("packaging_cost", "sum"),
)

# Round floats cleanly to shrink JSON size
for col in ["gmv", "discount", "delivery_fee", "refund_gmv", "net_revenue", "rider_cost", "packaging_cost"]:
    wk_agg[col] = wk_agg[col].round(2)

# Per-city simulator baseline
sim_base = []
for city in ["Bengaluru", "Mumbai", "Gurugram", "Hyderabad"]:
    ca = customers[customers["city"] == city]
    cc = ca[ca["experiment_group"] == "control"]
    dn_all = wk_agg[(wk_agg["week_num"] >= 9) & (wk_agg["city"] == city) & (wk_agg["period"] == "Night")]
    dn_ctrl = dn_all[dn_all["experiment_group"] == "control"]
    n15_disc = dn_all[dn_all["promo_code"] == "NIGHT15"]["discount"].sum()
    sim_base.append({
        "city": city,
        "users": int(len(ca)),
        "actual_orders": int(dn_all["orders"].sum()),
        "actual_var_cm": round(float(dn_all["net_revenue"].sum() - dn_all["rider_cost"].sum() - dn_all["packaging_cost"].sum()), 2),
        "ctrl_rate": round(float(cc["night_orders_post"].mean()), 6),
        "ctrl_var_cm_ord": round(float((dn_ctrl["net_revenue"].sum() - dn_ctrl["rider_cost"].sum() - dn_ctrl["packaging_cost"].sum()) / dn_ctrl["orders"].sum()), 4),
        "night15_disc_per_order": round(float(n15_disc / dn_all["orders"].sum()), 4),
    })

sql_text = (ROOT / "sql" / "zippto_night_owl_queries.sql").read_text(encoding="utf-8")

payload = {
    "summary": summary,
    "wk": wk_agg.to_dict(orient="records"),
    "sn": sn_wk_city.to_dict(orient="records"),
    "hourly": hourly.round(2).to_dict(orient="records"),
    "stores": stores.round(2).to_dict(orient="records"),
    "city_exp": city_exp.round(4).to_dict(orient="records"),
    "sim_base": sim_base,
    "sql": sql_text,
}

with open(DOCS / "data.json", "w", encoding="utf-8") as f:
    json.dump(payload, f, separators=(",", ":"))

print(f"Wrote docs/data.json ({(DOCS / 'data.json').stat().st_size / 1024:.1f} KB)")

html = r"""<!DOCTYPE html>
<html lang="en">
<head>
<meta charset="UTF-8" />
<meta name="viewport" content="width=device-width, initial-scale=1.0" />
<title>Zippto Night Owl · Live Analytics Dashboard</title>
<script src="https://cdn.plot.ly/plotly-2.35.2.min.js"></script>
<style>
  :root {
    --bg: #0B1020; --card: #131A2E; --border: #24304F;
    --text: #F1F5F9; --muted: #94A3B8; --night: #6366F1;
    --day: #38BDF8; --profit: #10B981; --loss: #F43F5E; --warn: #F59E0B;
  }
  * { box-sizing: border-box; }
  body { margin: 0; font-family: -apple-system, BlinkMacSystemFont, "Segoe UI", Roboto, sans-serif; background: var(--bg); color: var(--text); }
  .wrap { max-width: 1380px; margin: 0 auto; padding: 1.2rem 1.4rem 2.5rem; }
  .hero {
    background: linear-gradient(125deg, #161F38 0%, #1E1B4B 60%, #131A2E 100%);
    border: 1px solid #2D3A63; border-radius: 16px; padding: 1.25rem 1.6rem; margin-bottom: 1rem;
  }
  .pill { display: inline-block; background: rgba(99,102,241,.22); color: #C7D2FE; border: 1px solid rgba(129,140,248,.45); border-radius: 999px; padding: .2rem .75rem; font-size: .74rem; font-weight: 700; letter-spacing: .04em; margin-bottom: .45rem; }
  h1 { margin: 0; font-size: 1.65rem; }
  .sub { margin: .4rem 0 0; color: #CBD5E1; font-size: .94rem; line-height: 1.45; }
  .links { margin-top: .7rem; display: flex; gap: .6rem; flex-wrap: wrap; }
  .links a { color: #C7D2FE; background: rgba(99,102,241,.15); border: 1px solid rgba(129,140,248,.35); padding: .28rem .7rem; border-radius: 8px; text-decoration: none; font-size: .8rem; font-weight: 600; }
  .links a:hover { background: rgba(99,102,241,.3); }
  .filters {
    display: flex; flex-wrap: wrap; gap: 1rem; align-items: center;
    background: var(--card); border: 1px solid var(--border); border-radius: 12px;
    padding: .75rem 1rem; margin-bottom: 1rem; font-size: .85rem;
  }
  .fg { display: flex; align-items: center; gap: .4rem; flex-wrap: wrap; }
  .fg label { color: var(--muted); font-weight: 600; font-size: .76rem; text-transform: uppercase; letter-spacing: .04em; }
  select, input[type="range"] { background: #0B1020; color: var(--text); border: 1px solid var(--border); border-radius: 6px; padding: .28rem .5rem; font-size: .84rem; }
  .chip { cursor: pointer; user-select: none; padding: .22rem .58rem; border-radius: 6px; border: 1px solid var(--border); background: #0B1020; color: var(--muted); font-size: .8rem; font-weight: 600; }
  .chip.on { background: rgba(99,102,241,.28); border-color: var(--night); color: #F8FAFC; }
  .tabs { display: flex; gap: .35rem; border-bottom: 1px solid var(--border); margin-bottom: 1rem; flex-wrap: wrap; }
  .tab { cursor: pointer; padding: .6rem 1rem; font-weight: 600; font-size: .88rem; color: var(--muted); border-bottom: 2px solid transparent; }
  .tab.active { color: #F8FAFC; border-bottom-color: var(--night); }
  .pane { display: none; }
  .pane.active { display: block; }
  .kpis { display: grid; grid-template-columns: repeat(auto-fit, minmax(185px, 1fr)); gap: .8rem; margin-bottom: 1rem; }
  .kpi { background: var(--card); border: 1px solid var(--border); border-radius: 12px; padding: .85rem 1rem; }
  .kl { font-size: .72rem; text-transform: uppercase; letter-spacing: .06em; color: var(--muted); font-weight: 700; }
  .kv { font-size: 1.45rem; font-weight: 700; margin: .25rem 0 .12rem; }
  .kd { font-size: .78rem; color: #CBD5E1; }
  .pos { color: #34D399; font-weight: 700; }
  .neg { color: #FB7185; font-weight: 700; }
  .grid2 { display: grid; grid-template-columns: 1.25fr 1fr; gap: 1rem; margin-bottom: 1rem; }
  .grid2eq { display: grid; grid-template-columns: 1fr 1fr; gap: 1rem; margin-bottom: 1rem; }
  @media (max-width: 900px) { .grid2, .grid2eq { grid-template-columns: 1fr; } }
  .card { background: var(--card); border: 1px solid var(--border); border-radius: 12px; padding: .85rem 1rem; margin-bottom: 1rem; }
  .callout { background: rgba(16,185,129,.09); border-left: 4px solid var(--profit); border-radius: 8px; padding: .7rem 1rem; font-size: .88rem; color: #E2E8F0; margin-bottom: 1rem; }
  .callout-warn { background: rgba(244,63,94,.09); border-left: 4px solid var(--loss); border-radius: 8px; padding: .7rem 1rem; font-size: .88rem; color: #E2E8F0; margin-bottom: 1rem; }
  table { width: 100%; border-collapse: collapse; font-size: .84rem; }
  th, td { text-align: left; padding: .52rem .65rem; border-bottom: 1px solid rgba(148,163,184,.14); }
  th { color: #CBD5E1; font-size: .75rem; text-transform: uppercase; letter-spacing: .04em; background: rgba(11,16,32,.6); }
  tr:hover td { background: rgba(99,102,241,.06); }
  .sim-grid { display: grid; grid-template-columns: repeat(auto-fit, minmax(220px, 1fr)); gap: .9rem; margin-bottom: 1rem; }
  .sim-box { background: #0B1020; border: 1px solid var(--border); border-radius: 10px; padding: .75rem .9rem; font-size: .84rem; }
  .sim-box label { display: flex; justify-content: space-between; margin-bottom: .3rem; color: #CBD5E1; font-weight: 600; }
  pre { background: #0B1020; border: 1px solid var(--border); border-radius: 10px; padding: 1rem; overflow-x: auto; font-size: .78rem; max-height: 460px; color: #E2E8F0; }
  footer { text-align: center; color: var(--muted); font-size: .78rem; margin-top: 1.5rem; }
</style>
</head>
<body>
<div class="wrap">
  <div class="hero">
    <div class="pill">INDIA AI OPEN · ROUND 2 · LIVE DASHBOARD (WEEKS 9–16: 28 SEP – 22 NOV 2026)</div>
    <h1>🦉 Zippto Night Owl: Are Late-Night Orders Making or Losing Money?</h1>
    <p class="sub"><strong>Verdict:</strong> Losing <strong>₹21.52/order (−₹6.32L total)</strong> today — <em>not</em> because demand is weak, but because free delivery erodes ₹24.73/order and Hyderabad + Gurugram run at half break-even density. Ending free delivery &amp; consolidating those 2 cities flips Night Owl to <strong>+₹1.47L profit (+₹5.39/order)</strong>.</p>
    <div class="links">
      <a href="https://github.com/srikanthpothuganti/zippto-night-owl" target="_blank">GitHub Repo</a>
      <a href="https://github.com/srikanthpothuganti/zippto-night-owl/blob/main/report/Zippto_Night_Owl_Report_and_CFO_Memo.pdf" target="_blank">PDF Report &amp; CFO Memo</a>
      <a href="https://github.com/srikanthpothuganti/zippto-night-owl/blob/main/sql/zippto_night_owl_queries.sql" target="_blank">DuckDB SQL Queries</a>
      <a href="https://github.com/srikanthpothuganti/zippto-night-owl/blob/main/notebooks/zippto_night_owl_analysis.ipynb" target="_blank">Jupyter Notebook</a>
    </div>
  </div>

  <div class="filters">
    <div class="fg"><label>Cities:</label><div id="cityChips" style="display:flex;gap:.35rem;flex-wrap:wrap;"></div></div>
    <div class="fg"><label>Weeks:</label>
      <select id="wkMin"></select> <span style="color:var(--muted)">to</span> <select id="wkMax"></select>
    </div>
    <div class="fg"><label>Experiment:</label>
      <select id="expSel">
        <option value="ALL">All Users</option>
        <option value="control">Control (₹25 fee)</option>
        <option value="free_delivery">Free Delivery (₹0)</option>
      </select>
    </div>
    <div class="fg">
      <label style="display:flex;align-items:center;gap:.35rem;cursor:pointer;">
        <input type="checkbox" id="postRefund" /> Deduct 22% refunds (sensitivity)
      </label>
    </div>
  </div>

  <div class="tabs">
    <div class="tab active" data-t="overview">📊 Executive Overview</div>
    <div class="tab" data-t="cities">🏙️ City &amp; Store Economics</div>
    <div class="tab" data-t="hourly">⏰ Hourly, SLA &amp; Refunds</div>
    <div class="tab" data-t="exp">🧪 A/B Experiment</div>
    <div class="tab" data-t="sim">🎛️ CFO Simulator</div>
    <div class="tab" data-t="sql">📋 12 Answers &amp; SQL</div>
  </div>

  <div id="overview" class="pane active">
    <div class="kpis" id="kpiRow"></div>
    <div class="grid2">
      <div class="card"><div id="chartWeekly"></div></div>
      <div class="card"><div id="chartWaterfall"></div></div>
    </div>
    <div class="card"><div id="chartWeeklyCM"></div></div>
    <div class="callout"><strong>Key Insight:</strong> Weeks 9–16 did not organically scale toward break-even (orders cooled from 3,946 in W9 to 3,538 in W16), while Day orders stayed flat (+0.79%, zero cannibalization). Pricing and store density — not waiting — must fix Night Owl.</div>
  </div>

  <div id="cities" class="pane">
    <div class="grid2eq">
      <div class="card"><div id="chartCityGMV"></div></div>
      <div class="card"><div id="chartCityCM"></div></div>
    </div>
    <div class="callout-warn"><strong>Loss Concentration:</strong> Hyderabad (<strong>−₹52.14/ord</strong>) and Gurugram (<strong>−₹50.65/ord</strong>) generate <strong>83.8% of total night losses</strong> (−₹5.29L of −₹6.32L) because each runs at <strong>22.6–23.4 ord/store-night</strong> vs ~47 break-even.</div>
    <div class="grid2">
      <div class="card"><div id="chartStores"></div></div>
      <div class="card" style="overflow-x:auto;">
        <h3 style="margin:.1rem 0 .6rem;font-size:.95rem;">All 16 Night-Enabled Stores (Since Launch)</h3>
        <table id="storeTable"></table>
      </div>
    </div>
  </div>

  <div id="hourly" class="pane">
    <div class="grid2eq">
      <div class="card"><div id="chartHourlyVol"></div></div>
      <div class="card"><div id="chartHourlyCM"></div></div>
    </div>
    <div class="grid2eq">
      <div class="card"><div id="chartSLA"></div></div>
      <div class="card"><div id="chartPromo"></div></div>
    </div>
  </div>

  <div id="exp" class="pane">
    <div class="callout"><strong>Experiment Validity Passed:</strong> SRM check <code>χ² = 0.9147, p = 0.3389</code> · Pre-launch balance: Control <code>3.414</code> vs Free Delivery <code>3.408</code> ord/user · Day orders: Control <code>3.421</code> vs Free Delivery <code>3.454</code> (p = 0.275, zero cannibalization).</div>
    <div class="kpis" id="expKpis"></div>
    <div class="grid2eq">
      <div class="card"><div id="chartCityExp"></div></div>
      <div class="card"><div id="chartMarginTrap"></div></div>
    </div>
    <div class="card" style="overflow-x:auto;">
      <h3 style="margin:.1rem 0 .6rem;font-size:.95rem;">Habit Formation &amp; Cohort Retention (W9–12 → W13–16)</h3>
      <table id="habitTable"></table>
    </div>
  </div>

  <div id="sim" class="pane">
    <div class="card">
      <h3 style="margin:.1rem 0 .7rem;font-size:1rem;">Interactive CFO Turnaround Simulator (8-Week Window = 56 Nights)</h3>
      <div class="sim-grid">
        <div class="sim-box">
          <label><input type="checkbox" id="simFee" checked /> Reinstate ₹25 night fee</label>
          <label style="margin-top:.55rem;"><input type="checkbox" id="simPromo" /> Pause NIGHT15 promo</label>
          <label style="margin-top:.55rem;"><span>Extra AOV nudge</span><span id="lblAov">₹0</span></label>
          <input type="range" id="simAov" min="0" max="120" step="10" value="0" style="width:100%;" />
        </div>
        <div class="sim-box">
          <label><span>Bengaluru stores</span><span id="lblBen">4</span></label>
          <input type="range" id="simBen" min="1" max="4" value="4" style="width:100%;" />
          <label style="margin-top:.55rem;"><span>Mumbai stores</span><span id="lblMum">4</span></label>
          <input type="range" id="simMum" min="1" max="4" value="4" style="width:100%;" />
        </div>
        <div class="sim-box">
          <label><span>Gurugram stores</span><span id="lblGur">2</span></label>
          <input type="range" id="simGur" min="1" max="4" value="2" style="width:100%;" />
          <label style="margin-top:.55rem;"><span>Hyderabad stores</span><span id="lblHyd">2</span></label>
          <input type="range" id="simHyd" min="1" max="4" value="2" style="width:100%;" />
        </div>
        <div class="sim-box">
          <label><span>Catchment retained / removed store</span><span id="lblCat">100%</span></label>
          <input type="range" id="simCat" min="60" max="100" step="5" value="100" style="width:100%;" />
          <p style="color:var(--muted);font-size:.76rem;margin:.55rem 0 0;">Try lowering to <strong>85%</strong> to stress-test hub consolidation in Hyderabad &amp; Gurugram.</p>
        </div>
      </div>
      <div class="kpis" id="simKpis"></div>
      <div id="chartSim"></div>
    </div>
  </div>

  <div id="sql" class="pane">
    <div class="card" style="overflow-x:auto;">
      <h3 style="margin:.1rem 0 .6rem;font-size:.98rem;">Official Answers to All 12 Business Questions</h3>
      <table id="qaTable"></table>
    </div>
    <div class="card"><div id="chartFunnel"></div></div>
    <div class="card">
      <h3 style="margin:.1rem 0 .6rem;font-size:.95rem;">Complete Reproducible DuckDB SQL (<code>sql/zippto_night_owl_queries.sql</code>)</h3>
      <pre id="sqlCode"></pre>
    </div>
  </div>

  <footer>Built by Srikanth Pothuganti · India AI Open Round 2 · Reconciled 100% to DuckDB SQL</footer>
</div>

<script>
const C = { night:'#6366F1', day:'#38BDF8', profit:'#10B981', loss:'#F43F5E', warn:'#F59E0B', muted:'#94A3B8' };
const ALL_CITIES = ['Bengaluru','Gurugram','Hyderabad','Mumbai'];
let DATA = null;
let selCities = new Set(ALL_CITIES);

function fmtINR(v, dec=0) {
  const s = v < 0 ? '-' : ''; const a = Math.abs(v);
  if (a >= 1e7) return `${s}₹${(a/1e7).toFixed(2)} Cr`;
  if (a >= 1e5) return `${s}₹${(a/1e5).toFixed(2)} L`;
  return `${s}₹${a.toLocaleString('en-IN',{minimumFractionDigits:dec,maximumFractionDigits:dec})}`;
}
function layout(title, h=330) {
  return {
    title: title ? { text: title, font: { size: 13.5, color: '#E2E8F0' } } : undefined,
    paper_bgcolor:'rgba(0,0,0,0)', plot_bgcolor:'rgba(0,0,0,0)',
    font:{ color:'#CBD5E1', size:11.5 }, height:h,
    margin:{ l:50, r:25, t: title?42:20, b:40 },
    legend:{ orientation:'h', y:1.12, x:1, xanchor:'right' },
    xaxis:{ gridcolor:'rgba(148,163,184,0.12)', zerolinecolor:'rgba(148,163,184,0.22)' },
    yaxis:{ gridcolor:'rgba(148,163,184,0.12)', zerolinecolor:'rgba(148,163,184,0.22)' },
  };
}
function kpiCard(l,v,d,cls='') {
  return `<div class="kpi"><div class="kl">${l}</div><div class="kv">${v}</div><div class="kd ${cls}">${d}</div></div>`;
}

function getFilters() {
  return {
    cities: selCities.size ? [...selCities] : ALL_CITIES,
    wMin: +document.getElementById('wkMin').value,
    wMax: +document.getElementById('wkMax').value,
    exp: document.getElementById('expSel').value,
    postRef: document.getElementById('postRefund').checked,
  };
}

function renderAll() {
  const f = getFilters();
  const rows = DATA.wk.filter(r =>
    f.cities.includes(r.city) && r.week_num >= f.wMin && r.week_num <= f.wMax &&
    (f.exp === 'ALL' || r.experiment_group === f.exp)
  ).map(r => ({...r, eff_rev: f.postRef ? (r.net_revenue - 0.22*r.refund_gmv) : r.net_revenue}));

  // Fixed store-night cost
  const snRows = DATA.sn.filter(s => f.cities.includes(s.city) && s.week_num >= Math.max(9,f.wMin) && s.week_num <= f.wMax);
  let storeCostTotal = snRows.reduce((a,b)=>a+b.store_cost,0);
  if (f.exp !== 'ALL') {
    const baseNight = DATA.wk.filter(r => f.cities.includes(r.city) && r.week_num >= f.wMin && r.week_num <= f.wMax && r.period==='Night').reduce((a,b)=>a+b.orders,0);
    const fNight = rows.filter(r=>r.period==='Night').reduce((a,b)=>a+b.orders,0);
    storeCostTotal *= baseNight ? (fNight/baseNight) : 0;
  }

  const nf = rows.filter(r=>r.period==='Night');
  const df = rows.filter(r=>r.period==='Day');
  const sum = (arr,k)=>arr.reduce((a,b)=>a+(b[k]||0),0);

  const totOrd = sum(rows,'orders'), nOrd = sum(nf,'orders'), dOrd = sum(df,'orders');
  const netGMV = sum(rows,'gmv') - sum(rows,'refund_gmv');
  const nCM = sum(nf,'eff_rev') - sum(nf,'rider_cost') - sum(nf,'packaging_cost') - storeCostTotal;
  const dCM = sum(df,'eff_rev') - sum(df,'rider_cost') - sum(df,'packaging_cost');
  const nCMOrd = nOrd ? nCM/nOrd : 0, dCMOrd = dOrd ? dCM/dOrd : 0;
  const nOT = nOrd ? 100*sum(nf,'on_time_orders')/nOrd : 0;
  const dOT = dOrd ? 100*sum(df,'on_time_orders')/dOrd : 0;

  document.getElementById('kpiRow').innerHTML = [
    kpiCard('Net GMV', fmtINR(netGMV), `${totOrd.toLocaleString()} delivered orders`),
    kpiCard('Night Share', `${totOrd?(100*nOrd/totOrd).toFixed(2):'0.00'}%`, `${nOrd.toLocaleString()} night · ${dOrd.toLocaleString()} day`),
    kpiCard('Night CM / Order', nOrd?`₹${nCMOrd.toFixed(2)}`:'—', `Total: ${fmtINR(nCM)}`, nCMOrd>=0?'pos':'neg'),
    kpiCard('Day CM / Order', dOrd?`₹${dCMOrd.toFixed(2)}`:'—', `Total: ${fmtINR(dCM)}`, dCMOrd>=0?'pos':'neg'),
    kpiCard('Night On-Time %', nOrd?`${nOT.toFixed(1)}%`:'—', `Day: ${dOT.toFixed(1)}% (10m SLA)`, 'pos'),
    kpiCard('Night Repeat Rate', '85.72%', '7,687 / 8,968 night users', 'pos'),
  ].join('');

  // Weekly stacked orders (all 16 weeks for filtered cities/exp)
  const wkAll = DATA.wk.filter(r => f.cities.includes(r.city) && (f.exp==='ALL'||r.experiment_group===f.exp));
  const wDay = Array.from({length:16},(_,i)=>wkAll.filter(r=>r.week_num===i+1&&r.period==='Day').reduce((a,b)=>a+b.orders,0));
  const wNight = Array.from({length:16},(_,i)=>wkAll.filter(r=>r.week_num===i+1&&r.period==='Night').reduce((a,b)=>a+b.orders,0));
  const wks = Array.from({length:16},(_,i)=>i+1);
  Plotly.newPlot('chartWeekly', [
    { x:wks, y:wDay, name:'Day', type:'bar', marker:{color:C.day} },
    { x:wks, y:wNight, name:'Night', type:'bar', marker:{color:C.night} },
  ], { ...layout('Weekly Orders: +21.3% Incremental Growth (Zero Cannibalization)', 330), barmode:'stack',
       shapes:[{type:'line',x0:8.5,x1:8.5,y0:0,y1:25000,line:{color:C.warn,width:2,dash:'dash'}}] }, {responsive:true});

  // Waterfall
  if (nOrd > 0) {
    const revO = sum(nf,'eff_rev')/nOrd, ridO = sum(nf,'rider_cost')/nOrd, pkgO = sum(nf,'packaging_cost')/nOrd, strO = storeCostTotal/nOrd;
    Plotly.newPlot('chartWaterfall', [{
      type:'waterfall', orientation:'v',
      measure:['relative','relative','relative','relative','total'],
      x:['Net Rev','Rider','Packaging','Store-Night','Night CM'],
      y:[revO, -ridO, -pkgO, -strO, 0],
      text:[`₹${revO.toFixed(1)}`,`-₹${ridO.toFixed(1)}`,`-₹${pkgO.toFixed(1)}`,`-₹${strO.toFixed(1)}`,`₹${nCMOrd.toFixed(2)}`],
      textposition:'outside',
      increasing:{marker:{color:C.profit}}, decreasing:{marker:{color:C.loss}}, totals:{marker:{color:nCMOrd>=0?C.profit:C.loss}},
    }], layout('Night Unit Economics Waterfall (₹ / Order)', 330), {responsive:true});
  } else {
    Plotly.purge('chartWaterfall');
  }

  // Weekly Night CM/order
  const cmWks=[], cmVals=[];
  for (let w=Math.max(9,f.wMin); w<=f.wMax; w++) {
    const wn = nf.filter(r=>r.week_num===w);
    const o = sum(wn,'orders'); if (!o) continue;
    let sc = DATA.sn.filter(s=>f.cities.includes(s.city)&&s.week_num===w).reduce((a,b)=>a+b.store_cost,0);
    if (f.exp!=='ALL') {
      const bo = DATA.wk.filter(r=>f.cities.includes(r.city)&&r.week_num===w&&r.period==='Night').reduce((a,b)=>a+b.orders,0);
      sc *= bo ? o/bo : 0;
    }
    cmWks.push(w);
    cmVals.push((sum(wn,'eff_rev')-sum(wn,'rider_cost')-sum(wn,'packaging_cost')-sc)/o);
  }
  Plotly.newPlot('chartWeeklyCM', [{
    x:cmWks, y:cmVals, mode:'lines+markers+text', text:cmVals.map(v=>`₹${v.toFixed(1)}`), textposition:'top center',
    line:{color:C.loss,width:3}, marker:{size:9}, name:'Night CM/Ord'
  }], { ...layout('Weekly Night CM / Order Trend (Still Flat — Volume Alone Won\'t Fix It)', 260),
        shapes:[{type:'line',x0:8.8,x1:16.2,y0:0,y1:0,line:{color:C.profit,width:1.5,dash:'dash'}}] }, {responsive:true});

  // Tab 2: City GMV & CM
  const cData = f.cities.map(c => {
    const cr = rows.filter(r=>r.city===c);
    const cn = nf.filter(r=>r.city===c);
    const no = sum(cn,'orders');
    let sc = DATA.sn.filter(s=>s.city===c&&s.week_num>=Math.max(9,f.wMin)&&s.week_num<=f.wMax).reduce((a,b)=>a+b.store_cost,0);
    if (f.exp!=='ALL') {
      const bo = DATA.wk.filter(r=>r.city===c&&r.week_num>=f.wMin&&r.week_num<=f.wMax&&r.period==='Night').reduce((a,b)=>a+b.orders,0);
      sc *= bo ? no/bo : 0;
    }
    const cm = sum(cn,'eff_rev') - sum(cn,'rider_cost') - sum(cn,'packaging_cost') - sc;
    return { city:c, net_gmv:sum(cr,'gmv')-sum(cr,'refund_gmv'), cm_ord: no?cm/no:0 };
  });
  const cgmvS = [...cData].sort((a,b)=>b.net_gmv-a.net_gmv);
  Plotly.newPlot('chartCityGMV', [{
    x:cgmvS.map(d=>d.city), y:cgmvS.map(d=>d.net_gmv), type:'bar',
    text:cgmvS.map(d=>fmtINR(d.net_gmv)), textposition:'outside',
    marker:{color:[C.night,C.day,C.profit,C.warn]}
  }], layout('Net GMV by City (Ranked)', 320), {responsive:true});

  const ccmS = [...cData].sort((a,b)=>a.cm_ord-b.cm_ord);
  Plotly.newPlot('chartCityCM', [{
    x:ccmS.map(d=>d.city), y:ccmS.map(d=>d.cm_ord), type:'bar',
    text:ccmS.map(d=>`₹${d.cm_ord.toFixed(2)}`), textposition:'outside',
    marker:{color:ccmS.map(d=>d.cm_ord>=0?C.profit:C.loss)}
  }], layout('Night CM / Order by City (₹)', 320), {responsive:true});

  // Store matrix
  const stF = DATA.stores.filter(s=>f.cities.includes(s.city)).sort((a,b)=>a.cm_per_order-b.cm_per_order);
  const cMap = {Bengaluru:C.profit, Mumbai:C.day, Gurugram:C.warn, Hyderabad:C.loss};
  Plotly.newPlot('chartStores', [{
    y:stF.map(s=>s.store_id), x:stF.map(s=>s.cm_per_order), type:'bar', orientation:'h',
    text:stF.map(s=>`₹${s.cm_per_order>=0?'+':''}${s.cm_per_order.toFixed(2)}`), textposition:'outside',
    marker:{color:stF.map(s=>cMap[s.city])}
  }], { ...layout('Store-Level Night CM / Order (SBEN01 Already Profitable!)', 430), margin:{l:70,r:55,t:42,b:35} }, {responsive:true});

  document.getElementById('storeTable').innerHTML =
    '<thead><tr><th>Store</th><th>City</th><th>Orders</th><th>Ord/Night</th><th>CM/Ord</th><th>Total CM</th></tr></thead><tbody>' +
    stF.map(s=>`<tr><td><b>${s.store_id}</b></td><td>${s.city}</td><td>${s.night_orders.toLocaleString()}</td><td>${s.orders_per_night.toFixed(2)}</td><td class="${s.cm_per_order>=0?'pos':'neg'}">₹${s.cm_per_order>=0?'+':''}${s.cm_per_order.toFixed(2)}</td><td>${fmtINR(s.total_cm)}</td></tr>`).join('') + '</tbody>';

  // Tab 3: Hourly & SLA
  const hf = DATA.hourly.filter(h => f.cities.includes(h.city) && (f.exp==='ALL'||h.experiment_group===f.exp) && (f.wMin>=9 ? h.since_launch : true));
  const hrs = Array.from({length:24},(_,hr)=>{
    const sub = hf.filter(h=>h.order_hour===hr);
    const o = sum(sub,'orders');
    return { hr, o, rider: o?sum(sub,'rider_cost')/o:0, varcm: o?(sum(sub,'net_revenue')-sum(sub,'rider_cost')-sum(sub,'packaging_cost'))/o:0 };
  });
  Plotly.newPlot('chartHourlyVol', [
    { x:hrs.map(h=>h.hr), y:hrs.map(h=>h.o), name:'Orders', type:'bar', marker:{color:hrs.map(h=>h.hr<4?C.night:C.day)} },
    { x:hrs.map(h=>h.hr), y:hrs.map(h=>h.rider), name:'Rider Cost (₹)', yaxis:'y2', mode:'lines+markers', line:{color:C.warn,width:3} }
  ], { ...layout('Orders vs. Rider Cost by Hour (₹58 Night vs ₹34 Day)', 330), yaxis2:{overlaying:'y',side:'right',title:'₹/Order',showgrid:false}, xaxis:{dtick:2,title:'Hour (IST)'} }, {responsive:true});

  Plotly.newPlot('chartHourlyCM', [{
    x:hrs.map(h=>h.hr), y:hrs.map(h=>h.varcm), mode:'lines+markers', line:{color:C.profit,width:3}, name:'Var CM/Ord'
  }], { ...layout('Variable CM / Order by Hour (excl. store cost)', 330), xaxis:{dtick:2,title:'Hour (IST)'}, yaxis:{title:'₹ / Order'} }, {responsive:true});

  const nRefR = sum(nf,'gmv')?100*sum(nf,'refund_gmv')/sum(nf,'gmv'):0;
  const dRefR = sum(df,'gmv')?100*sum(df,'refund_gmv')/sum(df,'gmv'):0;
  Plotly.newPlot('chartSLA', [
    { x:['Night','Day'], y:[nOT,dOT], name:'On-Time %', type:'bar', marker:{color:C.profit}, text:[`${nOT.toFixed(2)}%`,`${dOT.toFixed(2)}%`], textposition:'outside' },
    { x:['Night','Day'], y:[nRefR,dRefR], name:'Refund % (GMV)', type:'bar', marker:{color:C.loss}, text:[`${nRefR.toFixed(2)}%`,`${dRefR.toFixed(2)}%`], textposition:'outside' },
  ], layout('Night Hits 80.3% SLA (15m) But Has 50% Higher Refunds', 290), {responsive:true});

  const promoKeys = ['NONE','NIGHT15'].filter(p=>nf.some(r=>r.promo_code===p));
  const pCMs = promoKeys.map(p=>{
    const sub=nf.filter(r=>r.promo_code===p); const o=sum(sub,'orders');
    return o?(sum(sub,'eff_rev')-sum(sub,'rider_cost')-sum(sub,'packaging_cost'))/o:0;
  });
  Plotly.newPlot('chartPromo', [{
    x:promoKeys, y:pCMs, type:'bar', text:pCMs.map(v=>`₹${v.toFixed(2)}`), textposition:'outside',
    marker:{color:[C.profit,C.warn]}
  }], layout('NIGHT15 Cuts Variable Margin by ₹13.80 / Order', 290), {responsive:true});
}

function renderStatic() {
  const q12 = DATA.summary.answers.Q12;
  document.getElementById('expKpis').innerHTML = [
    kpiCard('Control (₹25 Fee)', q12.control_night_orders_per_user.toFixed(4), `${q12.control_night_orders.toLocaleString()} / ${q12.control_users.toLocaleString()} users`),
    kpiCard('Free Delivery (₹0)', q12.free_delivery_night_orders_per_user.toFixed(4), `${q12.free_delivery_night_orders.toLocaleString()} / ${q12.free_delivery_users.toLocaleString()} users`),
    kpiCard('Relative Lift', `+${q12.lift_pct.toFixed(2)}%`, `95% CI [+10.3%, +19.4%] · p=1.66e-10`, 'pos'),
    kpiCard('Var CM / User', '−₹12.48 / user', '₹40.30 ctrl vs ₹27.82 free del (−₹2.55L)', 'neg'),
  ].join('');

  const cCtrl = DATA.city_exp.filter(r=>r.experiment_group==='control');
  const cFree = DATA.city_exp.filter(r=>r.experiment_group==='free_delivery');
  Plotly.newPlot('chartCityExp', [
    { x:cCtrl.map(r=>r.city), y:cCtrl.map(r=>r.night_orders_per_user), name:'Control', type:'bar', marker:{color:C.day}, text:cCtrl.map(r=>r.night_orders_per_user.toFixed(3)), textposition:'outside' },
    { x:cFree.map(r=>r.city), y:cFree.map(r=>r.night_orders_per_user), name:'Free Delivery', type:'bar', marker:{color:C.night}, text:cFree.map(r=>r.night_orders_per_user.toFixed(3)), textposition:'outside' },
  ], layout('Consistent Lift Across All 4 Cities (Orders / User)', 320), {responsive:true});

  Plotly.newPlot('chartMarginTrap', [
    { x:['Control (₹25)','Free Del (₹0)'], y:[64.49, 74.92], name:'Night GMV (₹L)', type:'bar', marker:{color:C.day}, text:['₹64.5L','₹74.9L'], textposition:'outside' },
    { x:['Control (₹25)','Free Del (₹0)'], y:[8.42, 5.87], name:'Variable CM (₹L)', type:'bar', marker:{color:[C.profit,C.loss]}, text:['₹8.42L','₹5.87L'], textposition:'outside' },
  ], layout('The Margin Trap: +16% GMV, −30% Variable Profit!', 320), {responsive:true});

  document.getElementById('habitTable').innerHTML =
    '<thead><tr><th>Group</th><th>% Any Night</th><th>Repeat Rate</th><th>W9–12 Users</th><th>W13–16 Retention</th><th>Night GMV</th><th>Var CM</th></tr></thead><tbody>' +
    DATA.summary.habit_economics.map(h=>`<tr><td><b>${h.group}</b></td><td>${h.pct_any_night_order}%</td><td>${h.night_repeat_rate_pct}%</td><td>${h.w9_12_night_users.toLocaleString()}</td><td>${h.w13_16_retention_pct}%</td><td>${fmtINR(h.total_night_gmv)}</td><td>${fmtINR(h.total_night_var_cm)}</td></tr>`).join('') + '</tbody>';

  // 12 Q&A
  const a = DATA.summary.answers;
  const qa = [
    ['Q1','Delivered orders after cleaning (all 16 weeks)', a.Q1.toLocaleString()],
    ['Q2','Net GMV by city since launch (ranked)', '1. Bengaluru ₹3,21,23,771.74 · 2. Mumbai ₹2,91,64,027.49 · 3. Gurugram ₹1,70,17,372.66 · 4. Hyderabad ₹1,68,15,852.52'],
    ['Q3','Night order share since launch (%)', `${a.Q3.night_share_pct.toFixed(2)}% (${a.Q3.night_orders.toLocaleString()} / ${a.Q3.total_orders.toLocaleString()})`],
    ['Q4','Average order value (GMV) — Night vs Day', 'Night: ₹475.08 | Day: ₹575.30'],
    ['Q5','On-time % (delivered ≤ promised) — Night vs Day', 'Night: 80.31% (15m SLA) | Day: 66.58% (10m SLA)'],
    ['Q6','Contribution margin / order — Night vs Day', 'Night: −₹21.52 (−₹24.36 post-refund) | Day: +₹97.17 (+₹94.88 post-refund)'],
    ['Q7','City with most negative night CM / order', 'Hyderabad (−₹52.14 / order; Gurugram #2 at −₹50.65)'],
    ['Q8','Night repeat rate (≥2 night orders)', `${a.Q8.repeat_rate_pct.toFixed(2)}% (${a.Q8.repeat_customers.toLocaleString()} / ${a.Q8.night_customers.toLocaleString()})`],
    ['Q9','Refund rate (refunded GMV % of GMV)', 'Night: 2.72% | Day: 1.81%'],
    ['Q10','Duplicate order rows removed', `${a.Q10.duplicate_rows_removed.toLocaleString()} (naive exact-row only catches 1,133)`],
    ['Q11','Raw rows stamped in UTC', `${a.Q11.raw_utc_rows.toLocaleString()} (${a.Q11.utc_pct}% — all legacy_pos)`],
    ['Q12','Experiment: night orders/user & % lift', `Free Del: ${q12.free_delivery_night_orders_per_user.toFixed(4)} vs Control: ${q12.control_night_orders_per_user.toFixed(4)} (+${q12.lift_pct.toFixed(2)}%, p=1.66e-10)`],
  ];
  document.getElementById('qaTable').innerHTML = '<thead><tr><th>#</th><th>Business Question</th><th>Official Answer</th></tr></thead><tbody>' +
    qa.map(r=>`<tr><td><b>${r[0]}</b></td><td>${r[1]}</td><td><b>${r[2]}</b></td></tr>`).join('') + '</tbody>';

  const fn = DATA.summary.cleaning_funnel;
  Plotly.newPlot('chartFunnel', [{
    type:'funnel',
    y:['Raw orders.csv','After dedup (−3,702)','After test drop (−900)','After cancel drop (−8,661)','Clean delivered (10,005 refunds linked)'],
    x:[fn.raw_rows, fn.after_dedup, fn.after_dedup-fn.test_rows_removed, fn.after_dedup-fn.test_rows_removed-fn.cancelled_rows_removed, fn.clean_delivered_orders],
    textinfo:'value+percent initial',
    marker:{color:[C.muted,C.day,C.warn,C.loss,C.profit]},
  }], { ...layout('Data Cleaning Funnel (340,249 Raw → 316,981 Clean Delivered)', 300), margin:{l:220,r:20,t:42,b:20} }, {responsive:true});

  document.getElementById('sqlCode').textContent = DATA.sql;
}

function renderSim() {
  const endFree = document.getElementById('simFee').checked;
  const cutN15 = document.getElementById('simPromo').checked;
  const aov = +document.getElementById('simAov').value;
  const st = {
    Bengaluru: +document.getElementById('simBen').value,
    Mumbai: +document.getElementById('simMum').value,
    Gurugram: +document.getElementById('simGur').value,
    Hyderabad: +document.getElementById('simHyd').value,
  };
  const cat = +document.getElementById('simCat').value;
  document.getElementById('lblAov').textContent = `₹${aov}`;
  document.getElementById('lblBen').textContent = st.Bengaluru;
  document.getElementById('lblMum').textContent = st.Mumbai;
  document.getElementById('lblGur').textContent = st.Gurugram;
  document.getElementById('lblHyd').textContent = st.Hyderabad;
  document.getElementById('lblCat').textContent = `${cat}%`;

  const rows = DATA.sim_base.map(b => {
    const curCM = b.actual_var_cm - 4*56*2300;
    const baseOrd = endFree ? (b.ctrl_rate * b.users) : b.actual_orders;
    const baseVar = endFree ? b.ctrl_var_cm_ord : (b.actual_var_cm / b.actual_orders);
    const remFrac = (4 - st[b.city]) / 4;
    const simOrd = baseOrd * (1 - remFrac * (1 - cat/100));
    const simVar = baseVar + (cutN15 ? 0.22*b.night15_disc_per_order : 0) + 0.22*aov;
    const simCM = simOrd * simVar - st[b.city]*56*2300;
    return { city:b.city, curCM, simCM, simOrd };
  });
  const totCur = rows.reduce((a,b)=>a+b.curCM,0);
  const totSim = rows.reduce((a,b)=>a+b.simCM,0);
  const totOrd = rows.reduce((a,b)=>a+b.simOrd,0);
  const totStores = Object.values(st).reduce((a,b)=>a+b,0);

  document.getElementById('simKpis').innerHTML = [
    kpiCard('Current 8-Wk P&L', fmtINR(totCur), '16 stores · 50% free delivery', 'neg'),
    kpiCard('Simulated 8-Wk P&L', fmtINR(totSim), `${totStores} stores · ₹${(totSim/totOrd>=0?'+':'')}${(totSim/totOrd).toFixed(2)}/ord`, totSim>=0?'pos':'neg'),
    kpiCard('P&L Swing (8 Wks)', fmtINR(totSim-totCur), `Annualized: ${fmtINR(totSim*6.5)}`, totSim>=totCur?'pos':'neg'),
    kpiCard('Projected Orders', Math.round(totOrd).toLocaleString(), `vs 29,343 actual (${((totOrd/29343-1)*100).toFixed(1)}%)`),
  ].join('');

  Plotly.newPlot('chartSim', [
    { x:rows.map(r=>r.city), y:rows.map(r=>r.curCM), name:'Current CM (₹)', type:'bar', marker:{color:C.loss}, text:rows.map(r=>fmtINR(r.curCM)), textposition:'outside' },
    { x:rows.map(r=>r.city), y:rows.map(r=>r.simCM), name:'Simulated CM (₹)', type:'bar', marker:{color:rows.map(r=>r.simCM>=0?C.profit:C.warn)}, text:rows.map(r=>fmtINR(r.simCM)), textposition:'outside' },
  ], layout('Current vs. Simulated 8-Week Night Contribution Margin', 350), {responsive:true});
}

(async function init() {
  DATA = await (await fetch('data.json')).json();

  // Populate filters
  const cc = document.getElementById('cityChips');
  ALL_CITIES.forEach(c => {
    const el = document.createElement('span');
    el.className = 'chip on'; el.textContent = c;
    el.onclick = () => {
      if (selCities.has(c)) { if (selCities.size > 1) selCities.delete(c); } else selCities.add(c);
      el.classList.toggle('on', selCities.has(c));
      renderAll();
    };
    cc.appendChild(el);
  });
  const wMin = document.getElementById('wkMin'), wMax = document.getElementById('wkMax');
  for (let i=1;i<=16;i++) {
    wMin.innerHTML += `<option value="${i}" ${i===9?'selected':''}>W${i}</option>`;
    wMax.innerHTML += `<option value="${i}" ${i===16?'selected':''}>W${i}</option>`;
  }
  wMin.onchange = renderAll; wMax.onchange = renderAll;
  document.getElementById('expSel').onchange = renderAll;
  document.getElementById('postRefund').onchange = renderAll;

  ['simFee','simPromo','simAov','simBen','simMum','simGur','simHyd','simCat'].forEach(id=>{
    document.getElementById(id).oninput = renderSim;
  });

  document.querySelectorAll('.tab').forEach(t => {
    t.onclick = () => {
      document.querySelectorAll('.tab').forEach(x=>x.classList.remove('active'));
      document.querySelectorAll('.pane').forEach(x=>x.classList.remove('active'));
      t.classList.add('active');
      document.getElementById(t.dataset.t).classList.add('active');
      window.dispatchEvent(new Event('resize'));
    };
  });

  renderAll();
  renderStatic();
  renderSim();
})();
</script>
</body>
</html>
"""

with open(DOCS / "index.html", "w", encoding="utf-8") as f:
    f.write(html)
print(f"Wrote docs/index.html ({(DOCS / 'index.html').stat().st_size / 1024:.1f} KB)")
