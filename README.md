# 🦉 Zippto Night Owl: Are Late-Night Orders Making or Losing Money?

**India AI Open — Round 2 | Data Analyst (Build)**  
Author: **Srikanth Pothuganti**

> **Verdict:** Late-night delivery (`00:00–03:59 IST`) is **losing ₹21.52/order (−₹6.32L over 8 weeks)** — *not* because the business model is broken, but because **free delivery erodes ₹24.73/order** and **Hyderabad + Gurugram run at half break-even density**. Ending free night delivery and consolidating those two cities from 4 → 2 night hub stores flips Night Owl from **−₹6.32L loss to +₹1.47L profit (+₹5.39/order)** while preserving **+21.3% incremental order volume** and an **85.7% repeat rate**.

---

## 📦 Repository Contents

| Path | Description |
|---|---|
| `app.py` | Interactive 6-tab **Streamlit** dashboard (filters, waterfall, store matrix, A/B lab, CFO simulator, SQL viewer) |
| `sql/zippto_night_owl_queries.sql` | Canonical, self-contained **DuckDB SQL** cleaning pipeline + all 12 business questions |
| `notebooks/zippto_night_owl_analysis.ipynb` | Narrative Jupyter notebook walking through data audit, SQL queries, statistics & strategy |
| `scripts/audit_data.py` | Raw data-quality diagnostic script (UTC, cross-system dupes, city variants, refunds, SRM) |
| `scripts/analyze_all.py` | Reproducible end-to-end pipeline generating `data/processed/*` & verifying all metrics |
| `scripts/generate_report.py` | Generates publication-ready charts + PDF report & 1-page CFO memo |
| `report/REPORT.md` | Full written report (1-page CFO memo + all 12 answers + SQL references + sensitivity analysis) |
| `report/Zippto_Night_Owl_Report_and_CFO_Memo.pdf` | Formatted PDF report with embedded charts & 1-page executive CFO memo |
| `data/processed/` | Compact pre-aggregated Parquet & JSON summaries powering instant dashboard loads |
| `requirements.txt` | Lean runtime dependencies for Streamlit Community Cloud |

---

## ✅ Official Answers to All 12 Business Questions

*Night = `00:00–03:59 IST` · Since launch = `≥ 28 Sep 2026, 00:00 IST` (Weeks 9–16 = 56 nights, 896 store-nights) · Cleaned delivered orders only.*

| # | Question | Official Answer |
|---:|---|---|
| **1** | Delivered orders after cleaning (all 16 weeks) | **316,981** |
| **2** | Net GMV (GMV − refunds) by city since launch (ranked) | **1.** Bengaluru **₹3,21,23,771.74** · **2.** Mumbai **₹2,91,64,027.49** · **3.** Gurugram **₹1,70,17,372.66** · **4.** Hyderabad **₹1,68,15,852.52** |
| **3** | Share of orders since launch that are night (%) | **16.89%** (`29,343 / 173,726`) |
| **4** | Average order value (GMV) — Night vs Day | **Night: ₹475.08** · **Day: ₹575.30** |
| **5** | On-time % (`delivered ≤ promised`) — Night vs Day | **Night: 80.31%** (avg 12.51 vs 15 min) · **Day: 66.58%** (avg 9.12 vs 10 min) |
| **6** | Contribution margin / order — Night vs Day | **Night: −₹21.52** (−₹6,31,513.43 total) · **Day: +₹97.17** (+₹1,40,30,313.76 total) *(post-refund: Night −₹24.36 · Day +₹94.88)* |
| **7** | City with most negative CM per night order | **Hyderabad** (**−₹52.14 / night order**, −₹54.67 post-refund) *(Gurugram #2 at −₹50.65)* |
| **8** | Night repeat rate (≥ 2 night orders since launch) | **85.72%** (`7,687 / 8,968` customers) |
| **9** | Refund rate (refunded GMV % of GMV) | **Night: 2.72%** (`₹3,78,998 / ₹1,39,40,154`) · **Day: 1.81%** (`₹15,03,783 / ₹8,30,63,651`) |
| **10** | Duplicate order rows removed | **3,702** (`340,249` raw − `336,547` distinct `order_id`s; naive exact-row dedup only catches 1,133) |
| **11** | Raw rows with timestamps in UTC | **102,224** (`30.04%` of raw rows — all `source_system = 'legacy_pos'`, ending in `Z`) |
| **12** | Experiment: night orders/user & % lift | **Free Delivery: 0.7467** (`15,754 / 21,098`) vs **Control: 0.6501** (`13,589 / 20,902`) → **+14.86% lift** (Welch *p* = `1.66e-10`, 95% CI `[+10.3%, +19.4%]`) |

> Every number above is reproduced directly by [`sql/zippto_night_owl_queries.sql`](sql/zippto_night_owl_queries.sql).

---

## 🛠️ Run Locally

```bash
pip install -r requirements.txt
streamlit run app.py
```

*(Note: Raw `orders.csv` is excluded from Git to keep the repo fast and lean; download `zippto_night_owl_v1.1.zip` into `data/raw/` to re-run `scripts/analyze_all.py` or `sql/zippto_night_owl_queries.sql`. Pre-aggregated parquet summaries are already committed in `data/processed/` so the dashboard runs immediately out of the box!)*

## 🚀 Deploy Live Dashboard (Streamlit Community Cloud)
1. Go to [share.streamlit.io](https://share.streamlit.io) and sign in with GitHub.
2. Select this repository, branch `main`, main file path `app.py`.
3. Click **Deploy** — opens publicly with zero login required!
