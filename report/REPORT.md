# Zippto Night Owl — Executive CFO Memo & Full Analytical Report

**India AI Open · Round 2 · Data Analyst (Build)**  
**Author:** Srikanth Pothuganti  
**Dataset:** `zippto_night_owl_v1.1` (16 weeks: 3 Aug – 22 Nov 2026 IST; Night launched 28 Sep 2026)  

---

## PAGE 1 — ONE-PAGE CFO MEMORANDUM

**TO:** Chief Financial Officer & VP Growth, Zippto  
**FROM:** Data Analytics  
**DATE:** 26 December 2026  
**SUBJECT:** Night Owl Profitability Verdict — *Reprice & Consolidate, Do Not Shut Down*

### The Verdict
Both sides are partially right. **CFO is right on current P&L:** Night Owl lost **−₹6.32 lakh (−₹21.52/order)** over its first 8 weeks (Weeks 9–16, or **−₹24.36/order** after refunds). **Growth is right on demand & habit:** Night orders are **+21.3% incremental** to total orders (Day orders stayed flat at +0.79%), with an **85.7% repeat rate** and **77.5%–78.9%** 4-week cohort retention.

**Recommendation: Do NOT exit late-night delivery.** Every single city earns **positive variable contribution margin (~+₹48.71/order)** before fixed store-night costs (`₹2,300/store-night`). The loss is driven by two fixable policy choices:
1. **Free delivery destroys ₹24.73/order in variable margin** (control earns **₹61.99/order** vs free delivery **₹37.26/order**). Although free delivery lifts night orders by **+14.86%** (*p* = 1.66×10⁻¹⁰), it burns **₹2.55 lakh more variable cash** for just +1.3 pp higher cohort retention.
2. **Low-density markets dilute fixed store costs.** **83.8%** of total losses (**−₹5.29L** of **−₹6.32L**) come from **Hyderabad (−₹52.14/order)** and **Gurugram (−₹50.65/order)**, each running at **22.6–23.4 orders/store-night** — half the **~47 orders/store-night** break-even. Bengaluru is nearly break-even (**−₹1.77/order**), and store `SBEN01` is already profitable (**+₹0.25/order**).

### Two-Step Turnaround Plan (8-Week Impact, Same Cohort)

| Scenario | Night Orders | Night Stores | Fixed Cost (₹) | Night CM (₹) | CM / Order (₹) |
|---|---:|---:|---:|---:|---:|
| **Current Actual** (50% free delivery) | 29,343 | 16 | ₹20,60,800 | **−₹6,31,513** | **−₹21.52** |
| **Step 1:** End free delivery (reinstate ₹25 fee) | ~27,309 | 16 | ₹20,60,800 | −₹3,68,029 | −₹13.48 |
| **Step 2:** Consolidate Hyd & Gur (4 → 2 hubs each) | ~27,309 | 12 | ₹15,45,600 | **+₹1,47,171** | **+₹5.39** |
| *Sensitivity:* Step 2 w/ **15% catchment loss** in Hyd/Gur | ~25,879 | 12 | ₹15,45,600 | **+₹58,213** | **+₹2.25** |

### Recommended 30–60–90 Day Actions
- **Days 1–7 (Immediate Stop-Bleed):** End free night delivery across all 4 cities (reinstate ₹25 fee). Bengaluru flips profitable immediately (**+₹75.4k/8 wks**); Mumbai approaches break-even (**−₹6.1k**).
- **Days 8–30 (Density Fix):** Consolidate Hyderabad (`SHYD00–03`) and Gurugram (`SGUR00–03`) from 4 stores → 2 centrally located dark-store hubs per city, saving **₹5.15 lakh** per 8-week cycle (~₹33.5L annualized).
- **Days 31–90 (Margin Lift & Quality):** Pause `NIGHT15` blanket promo (cuts variable CM by **₹13.80/order**); test a ₹499 minimum basket for free delivery instead; audit night refund root causes (**2.72% vs 1.81% day GMV**, +50% higher — likely stockouts or order accuracy).

### Key Risks & Honesty Notes
- **Post-refund basis:** Standard `cost_sheet.json` formula gives **−₹21.52/order**; deducting `22% × refund_gmv` worsens CM to **−₹24.36/order** (−₹7.15L total). Our turnaround still flips profitable under both bases after tightening `NIGHT15`.
- **Flat organic trend:** Weekly night orders cooled slightly from 3,946 (W9) to 3,538 (W16), proving waiting for organic scale alone will *not* solve profitability.
- **Consolidation catchment risk:** Reducing stores in Hyderabad/Gurugram could increase rider travel distance or slightly lower conversion; a 15% catchment loss still nets **+₹58k profit**.

---

## DATA QUALITY & CLEANING AUDIT

All raw data (`orders.csv`: **340,249** rows) was loaded strictly as `VARCHAR` in DuckDB SQL, audited, normalized, and cleaned before any metric was computed:

| Cleaning Step | Rows | Notes |
|---|---:|---|
| Raw `orders.csv` rows | **340,249** | 16 weeks (`2026-08-03` to `2026-11-23 IST`) |
| UTC timestamp rows converted (`+05:30`) | *102,224* | `30.04%` of raw rows (`source_system = 'legacy_pos'`, ISO `...Z`) |
| City spelling variants normalized | *13 → 4* | `Bombay`, `mumbai`, `Bangalore`, `bengaluru `, `BLR`, `Gurgaon`, `gurugram`, `hyderabad `, `Hyd` → 0 mismatches vs `stores.csv` |
| Duplicate `order_id` rows removed | **−3,702** | Naive exact-row dedup catches only `1,133`; `2,569` cross-system dupes collapse identically after normalization (`0` conflicts) |
| Test orders removed (`is_test = true`, `gmv = ₹1`) | **−900** | 886−16 delivered + 31−1 cancelled |
| Cancelled orders removed (`status = 'CANCELLED'`) | **−8,661** | Null `delivered_minutes` |
| Refund rows linked (`status = 'REFUNDED'`, `-R` suffix) | *10,005* | Negative GMV rows; **100% link cleanly** to valid delivered orders (`0` orphans) |
| **Clean delivered orders (all 16 weeks)** | **316,981** | 0 null timestamps, 0 null GMV, 0 null `delivered_minutes`, 100% referential integrity |

---

## OFFICIAL ANSWERS TO ALL 12 BUSINESS QUESTIONS

Every figure below is produced by [`sql/zippto_night_owl_queries.sql`](../sql/zippto_night_owl_queries.sql).

| # | Question | Official Answer | Key Detail / Sensitivity |
|---:|---|---|---|
| **1** | Delivered orders after cleaning (16 weeks) | **316,981** | 143,255 pre-launch (W1–8) + 173,726 post-launch (W9–16) |
| **2** | Net GMV by city since launch (ranked) | **#1 Bengaluru:** ₹3,21,23,771.74<br>**#2 Mumbai:** ₹2,91,64,027.49<br>**#3 Gurugram:** ₹1,70,17,372.66<br>**#4 Hyderabad:** ₹1,68,15,852.52 | Total net GMV = ₹9,51,21,024.41 (Gross ₹9,70,03,805.44 − Refunds ₹18,82,781.03) |
| **3** | Night share of orders since launch (%) | **16.89%** (`16.8904%`) | `29,343` Night / `173,726` total (`144,383` Day) |
| **4** | Average order value (GMV) — Night vs Day | **Night: ₹475.08** · **Day: ₹575.30** | Median: Night ₹429.37 vs Day ₹519.79 (−17.4% smaller night baskets) |
| **5** | On-time % (`delivered ≤ promised`) | **Night: 80.31%** · **Day: 66.58%** | Night avg 12.51 vs 15 min SLA; Day 9.12 vs 10 min SLA. Strict `<`: Night 71.66%, Day 55.63% |
| **6** | Contribution margin per order since launch | **Night: −₹21.52/order** (`−₹6,31,513.43`)<br>**Day: +₹97.17/order** (`+₹1,40,30,313.76`) | Night rev ₹113.71 − rider ₹58 − pkg ₹7 − store ₹70.23 (`896` store-nights × ₹2,300 = ₹20,60,800). Post-refund: Night **−₹24.36**, Day **+₹94.88** |
| **7** | City with most negative night CM / order | **Hyderabad (`−₹52.14/order`)** | Gurugram `−₹50.65` (−₹2.65L total, slightly larger total loss), Mumbai `−₹9.41`, Bengaluru `−₹1.77` |
| **8** | Night repeat rate (≥ 2 night orders) | **85.72%** (`85.7159%`) | `7,687 / 8,968` night customers; avg `3.272` night orders, max `11` |
| **9** | Refund rate (refunded GMV % of GMV) | **Night: 2.72%** · **Day: 1.81%** | Night ₹3,78,998 / ₹1,39,40,154 (`4.62%` of orders); Day ₹15,03,783 / ₹8,30,63,651 (`2.99%` of orders) |
| **10** | Duplicate order rows removed | **3,702** | `340,249` raw − `336,547` unique `order_id`s (3,461 clean del + 123 ref + 101 canc + 17 test) |
| **11** | Raw rows with UTC timestamps | **102,224** (`30.04%`) | All `source_system = 'legacy_pos'` ending in `'Z'` (`101,914` distinct `order_id`s) |
| **12** | Experiment: night orders/user & % lift | **Free Delivery: 0.7467** vs **Control: 0.6501**<br>**Lift: +14.86%** (`+0.0966` orders/user) | Welch *t* = `6.3914`, *p* = `1.66e-10`, 95% CI `[+10.30%, +19.41%]`; SRM χ² = `0.9147`, *p* = `0.3389` |

---

## DEEP-DIVE: CITY & UNIT ECONOMICS

| City | Night Orders | Store-Nights | Ord / Store-Night | Var CM / Ord | Store Cost / Ord | Net CM / Ord | Total Night CM | Break-even Ord/SN |
|---|---:|---:|---:|---:|---:|---:|---:|---:|
| **Hyderabad** | 5,061 | 224 | 22.59 | ₹49.65 | ₹101.80 | **−₹52.14** | −₹2,63,896 | 46.3 |
| **Gurugram** | 5,239 | 224 | 23.39 | ₹47.68 | ₹98.34 | **−₹50.65** | −₹2,65,380 | 48.2 |
| **Mumbai** | 8,973 | 224 | 40.06 | ₹48.01 | ₹57.42 | **−₹9.41** | −₹84,422 | 47.9 |
| **Bengaluru** | 10,070 | 224 | 44.96 | ₹49.39 | ₹51.16 | **−₹1.77** | −₹17,816 | 46.6 |
| **All Cities** | **29,343** | **896** | **32.75** | **₹48.71** | **₹70.23** | **−₹21.52** | **−₹6,31,513** | **47.2** |

**Experiment Unit Economics (Why Free Delivery Loses Money):**
- **Control (₹25 fee):** 13,589 orders · AOV ₹474.54 · Var CM **₹61.99/order** → breaks even at **37.1 ord/store-night** · Total var CM = **₹8,42,318** (₹40.30/user)
- **Free Delivery (₹0 fee):** 15,754 orders · AOV ₹475.54 · Var CM **₹37.26/order** → breaks even at **61.7 ord/store-night** · Total var CM = **₹5,86,969** (₹27.82/user)
- **Net takeaway:** Waiving ₹25 drove +2,165 extra orders (+14.9% lift) but **lost ₹2,55,349** in variable contribution margin.
