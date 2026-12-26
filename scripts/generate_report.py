"""Generate publication-grade matplotlib charts and the PDF Report + 1-Page CFO Memo."""
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / ".pydeps"))

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np
import pandas as pd
from reportlab.lib import colors
from reportlab.lib.pagesizes import A4
from reportlab.lib.styles import ParagraphStyle, getSampleStyleSheet
from reportlab.lib.units import mm
from reportlab.platypus import (
    HRFlowable,
    Image,
    PageBreak,
    Paragraph,
    SimpleDocTemplate,
    Spacer,
    Table,
    TableStyle,
)

PROCESSED = ROOT / "data" / "processed"
REPORT_DIR = ROOT / "report"
CHARTS_DIR = REPORT_DIR / "charts"
CHARTS_DIR.mkdir(parents=True, exist_ok=True)

with open(PROCESSED / "answers_summary.json", encoding="utf-8") as f:
    summary = json.load(f)
weekly = pd.read_parquet(PROCESSED / "weekly_summary.parquet")
stores = pd.read_parquet(PROCESSED / "store_summary.parquet")
city_exp = pd.read_parquet(PROCESSED / "city_experiment.parquet")
ans = summary["answers"]

plt.rcParams.update({
    "font.family": "DejaVu Sans",
    "axes.spines.top": False,
    "axes.spines.right": False,
    "axes.grid": True,
    "grid.alpha": 0.25,
    "grid.linestyle": "--",
})

# -----------------------------------------------------------------------------
# Chart 1: Weekly Orders (Pre-launch vs Post-launch)
# -----------------------------------------------------------------------------
fig, ax = plt.subplots(figsize=(7.2, 3.0), dpi=180)
wp = weekly.pivot(index="week_num", columns="period", values="orders").fillna(0)
x = wp.index.values
ax.bar(x, wp.get("Day", 0), color="#0EA5E9", label="Day (04:00–23:59 IST)", width=0.72)
ax.bar(x, wp.get("Night", 0), bottom=wp.get("Day", 0), color="#4F46E5", label="Night (00:00–03:59 IST)", width=0.72)
ax.axvline(8.5, color="#F59E0B", linestyle="--", linewidth=1.6)
ax.text(8.62, 23200, "Night Launch (W9)\n+21.3% total lift", fontsize=7.5, color="#B45309", fontweight="bold")
ax.set_xlabel("Week Number (W1 = 3 Aug 2026 · W16 = 22 Nov 2026)", fontsize=8.5)
ax.set_ylabel("Delivered Orders", fontsize=8.5)
ax.set_title("Weekly Orders: Incremental Night Growth (Zero Day Cannibalization)", fontsize=9.2, fontweight="bold", pad=10)
ax.set_xticks(range(1, 17))
ax.set_ylim(0, 26000)
ax.legend(frameon=False, fontsize=8, loc="upper left")
plt.tight_layout()
c1_path = CHARTS_DIR / "weekly_orders.png"
fig.savefig(c1_path, dpi=180)
plt.close(fig)

# -----------------------------------------------------------------------------
# Chart 2: City Night CM/Order & Break-even
# -----------------------------------------------------------------------------
q7 = pd.DataFrame(ans["Q7"]).sort_values("cm_per_order")
fig, (ax1, ax2) = plt.subplots(1, 2, figsize=(7.4, 2.9), dpi=180)
bar_colors = ["#E11D48" if v < -20 else "#F59E0B" if v < -5 else "#10B981" for v in q7["cm_per_order"]]
bars = ax1.barh(q7["city"], q7["cm_per_order"], color=bar_colors, height=0.58)
ax1.axvline(0, color="#334155", linewidth=1)
for b, v in zip(bars, q7["cm_per_order"]):
    if v < -20:
        ax1.text(v + 1.5, b.get_y() + b.get_height()/2, f"₹{v:.2f}", va="center", ha="left", fontsize=7.5, color="white", fontweight="bold")
    else:
        ax1.text(v - 1.5, b.get_y() + b.get_height()/2, f"₹{v:.2f}", va="center", ha="right", fontsize=7.5, color="#0F172A", fontweight="bold")
ax1.set_xlim(-64, 6)
ax1.set_title("Night CM / Order by City (₹)", fontsize=9.2, fontweight="bold")
ax1.set_xlabel("Contribution Margin (₹ / order)", fontsize=8)

# Right: Density vs break-even (~47.2)
ax2.bar(q7["city"], q7["orders_per_store_night"], color=["#E11D48", "#F97316", "#0EA5E9", "#10B981"], width=0.58)
ax2.axhline(47.2, color="#1E293B", linestyle="--", linewidth=1.4, label="Break-even (~47.2/SN)")
for i, v in enumerate(q7["orders_per_store_night"]):
    if v > 42:
        ax2.text(i, v - 5.2, f"{v:.1f}", ha="center", fontsize=7.5, color="white", fontweight="bold")
    else:
        ax2.text(i, v + 1.3, f"{v:.1f}", ha="center", fontsize=7.5, color="#0F172A", fontweight="bold")
ax2.set_ylim(0, 60)
ax2.set_title("Orders / Store-Night vs. Break-Even", fontsize=9.2, fontweight="bold")
ax2.set_ylabel("Orders / Store-Night", fontsize=8)
ax2.tick_params(axis="x", labelsize=7.5)
ax2.legend(frameon=False, fontsize=7.2, loc="upper left")
plt.tight_layout()
c2_path = CHARTS_DIR / "city_economics.png"
fig.savefig(c2_path, dpi=180)
plt.close(fig)

# -----------------------------------------------------------------------------
# Chart 3: Experiment Margin Trap
# -----------------------------------------------------------------------------
fig, (ax1, ax2) = plt.subplots(1, 2, figsize=(7.2, 2.75), dpi=180)
groups = ["Control\n(₹25 fee)", "Free Delivery\n(₹0 fee)"]
ord_u = [0.6501, 0.7467]
var_cm_u = [40.30, 27.82]

b1 = ax1.bar(groups, ord_u, color=["#0EA5E9", "#4F46E5"], width=0.52)
for b, v in zip(b1, ord_u):
    ax1.text(b.get_x() + b.get_width()/2, v + 0.02, f"{v:.4f}", ha="center", fontsize=8, fontweight="bold")
ax1.set_ylim(0, 0.92)
ax1.set_title("Night Orders / Assigned User (+14.86% Lift)", fontsize=8.8, fontweight="bold")
ax1.set_ylabel("Orders / User (W9–16)", fontsize=8)

b2 = ax2.bar(groups, var_cm_u, color=["#10B981", "#E11D48"], width=0.52)
for b, v in zip(b2, var_cm_u):
    ax2.text(b.get_x() + b.get_width()/2, v + 1.0, f"₹{v:.2f}", ha="center", fontsize=8, fontweight="bold")
ax2.set_ylim(0, 50)
ax2.set_title("Variable Night CM / User (−31% Profit!)", fontsize=8.8, fontweight="bold")
ax2.set_ylabel("₹ / Assigned User (excl. store cost)", fontsize=8)
plt.tight_layout()
c3_path = CHARTS_DIR / "experiment_trap.png"
fig.savefig(c3_path, dpi=180)
plt.close(fig)

# -----------------------------------------------------------------------------
# Chart 4: Turnaround Bridge (Current -> Step 1 -> Step 2)
# -----------------------------------------------------------------------------
fig, ax = plt.subplots(figsize=(7.0, 2.55), dpi=180)
labels = ["Current Actual\n(16 stores, 50% Free)", "Step 1: End Free Del.\n(16 stores, ₹25 Fee)", "Step 2: 2 Hubs Hyd/Gur\n(12 stores, ₹25 Fee)", "Conservative\n(15% Hyd/Gur Loss)"]
vals = [-6.315, -3.680, 1.472, 0.582]
cols = ["#E11D48", "#F97316", "#10B981", "#059669"]
bars = ax.bar(labels, vals, color=cols, width=0.55)
ax.axhline(0, color="#1E293B", linewidth=1.0)
for b, v in zip(bars, vals):
    y_pos = v + 0.25 if v >= 0 else v - 0.58
    ax.text(b.get_x() + b.get_width()/2, y_pos, f"₹{v:+.2f} L", ha="center", fontsize=8, fontweight="bold", color="#0F172A")
ax.set_ylim(-8.0, 3.0)
ax.set_ylabel("8-Week Night CM (₹ Lakhs)", fontsize=8.2)
ax.set_title("CFO Turnaround Roadmap: Flipping Night Owl from −₹6.32L to +₹1.47L", fontsize=9.5, fontweight="bold")
ax.tick_params(axis="x", labelsize=7.5)
plt.tight_layout()
c4_path = CHARTS_DIR / "turnaround_bridge.png"
fig.savefig(c4_path, dpi=180)
plt.close(fig)

# -----------------------------------------------------------------------------
# Build PDF Report (Page 1 = 1-page CFO Memo, Pages 2-4 = Full 12 Qs & Details)
# -----------------------------------------------------------------------------
pdf_path = REPORT_DIR / "Zippto_Night_Owl_Report_and_CFO_Memo.pdf"
doc = SimpleDocTemplate(
    str(pdf_path),
    pagesize=A4,
    leftMargin=15 * mm,
    rightMargin=15 * mm,
    topMargin=14 * mm,
    bottomMargin=14 * mm,
    title="Zippto Night Owl — CFO Memo & 12-Question Analytics Report",
    author="Srikanth Pothuganti",
)

styles = getSampleStyleSheet()
DARK = colors.HexColor("#0F172A")
INDIGO = colors.HexColor("#4338CA")
SLATE = colors.HexColor("#475569")
LIGHT_BG = colors.HexColor("#F1F5F9")
INDIGO_BG = colors.HexColor("#EEF2FF")
GREEN_BG = colors.HexColor("#ECFDF5")
RED = colors.HexColor("#BE123C")
GREEN = colors.HexColor("#047857")

s_kicker = ParagraphStyle("kicker", fontSize=7.8, textColor=INDIGO, fontName="Helvetica-Bold", spaceAfter=2, leading=10)
s_title = ParagraphStyle("title", fontSize=17.5, textColor=DARK, fontName="Helvetica-Bold", spaceAfter=3, leading=21)
s_meta = ParagraphStyle("meta", fontSize=8.3, textColor=SLATE, spaceAfter=6, leading=11)
s_h2 = ParagraphStyle("h2", fontSize=11, textColor=INDIGO, fontName="Helvetica-Bold", spaceBefore=8, spaceAfter=3, leading=14)
s_body = ParagraphStyle("body", fontSize=8.5, textColor=DARK, leading=11.8, spaceAfter=4)
s_bullet = ParagraphStyle("bullet", fontSize=8.4, textColor=DARK, leading=11.4, leftIndent=10, spaceAfter=2.5)
s_small = ParagraphStyle("small", fontSize=7.5, textColor=SLATE, leading=9.8, spaceAfter=2)
s_tbl = ParagraphStyle("tbl", fontSize=7.6, textColor=DARK, leading=9.6)
s_tbl_h = ParagraphStyle("tblh", fontSize=7.6, textColor=colors.white, fontName="Helvetica-Bold", leading=9.6)

story = []

# =============================================================================
# PAGE 1: 1-PAGE EXECUTIVE CFO MEMO
# =============================================================================
story.append(Paragraph("EXECUTIVE MEMORANDUM  ·  ZIPPTO NIGHT OWL  ·  ROUND 2 (INDIA AI OPEN)", s_kicker))
story.append(Paragraph("Night Owl Is Not a Cash Furnace — Reprice &amp; Consolidate", s_title))
story.append(Paragraph("<b>TO:</b> CFO &amp; VP Growth &nbsp;&nbsp;|&nbsp;&nbsp; <b>FROM:</b> Srikanth Pothuganti (Data Analytics) &nbsp;&nbsp;|&nbsp;&nbsp; <b>DATE:</b> 26 Dec 2026 &nbsp;&nbsp;|&nbsp;&nbsp; <b>PERIOD:</b> 28 Sep – 22 Nov 2026 (W9–W16)", s_meta))
story.append(HRFlowable(width="100%", thickness=1.5, color=INDIGO, spaceAfter=7))

# Headline KPI Strip
kpi_data = [
    [
        Paragraph("<font size=7 color='#64748B'><b>NIGHT CM / ORDER</b></font><br/><font size=13 color='#BE123C'><b>-Rs 21.52</b></font><br/><font size=6.8 color='#64748B'>-Rs 6.32L total (8 wks)</font>", s_tbl),
        Paragraph("<font size=7 color='#64748B'><b>DAY CM / ORDER</b></font><br/><font size=13 color='#047857'><b>+Rs 97.17</b></font><br/><font size=6.8 color='#64748B'>+Rs 1.40 Cr total</font>", s_tbl),
        Paragraph("<font size=7 color='#64748B'><b>INCREMENTAL LIFT</b></font><br/><font size=13 color='#4338CA'><b>+21.3%</b></font><br/><font size=6.8 color='#64748B'>Day orders +0.79% (flat)</font>", s_tbl),
        Paragraph("<font size=7 color='#64748B'><b>NIGHT REPEAT RATE</b></font><br/><font size=13 color='#047857'><b>85.72%</b></font><br/><font size=6.8 color='#64748B'>7,687 / 8,968 users</font>", s_tbl),
        Paragraph("<font size=7 color='#64748B'><b>TURNAROUND P&amp;L</b></font><br/><font size=13 color='#047857'><b>+Rs 1.47L</b></font><br/><font size=6.8 color='#64748B'>+Rs 5.39/order (12 stores)</font>", s_tbl),
    ]
]
t_kpi = Table(kpi_data, colWidths=[36*mm]*5)
t_kpi.setStyle(TableStyle([
    ("BACKGROUND", (0, 0), (-1, -1), LIGHT_BG),
    ("BOX", (0, 0), (-1, -1), 0.6, colors.HexColor("#CBD5E1")),
    ("INNERGRID", (0, 0), (-1, -1), 0.5, colors.HexColor("#CBD5E1")),
    ("ALIGN", (0, 0), (-1, -1), "CENTER"),
    ("VALIGN", (0, 0), (-1, -1), "MIDDLE"),
    ("TOPPADDING", (0, 0), (-1, -1), 6),
    ("BOTTOMPADDING", (0, 0), (-1, -1), 6),
]))
story.append(t_kpi)
story.append(Spacer(1, 5))

# Verdict Box
verdict_box = [[Paragraph(
    "<b>Bottom Line:</b> Both CFO and Growth are right — for different layers of the P&amp;L. "
    "Night Owl burns <b>Rs 6.32 lakh</b> over 8 weeks (-Rs 24.36/order post-refund), <b>but every city earns positive variable margin (+Rs 48.71/order)</b>. "
    "Two reversible choices create the loss: <b>(1) free delivery</b> waives Rs 25/order and burns Rs 2.55L extra variable cash; "
    "<b>(2) low density in Hyderabad &amp; Gurugram</b> (22.6–23.4 ord/store-night vs ~47 break-even) drives <b>83.8%</b> of all losses. "
    "<b>Do NOT exit night delivery</b> — end free delivery and consolidate Hyd/Gur to 2 hub stores each to turn Night Owl profitable.",
    s_body
)]]
tv = Table(verdict_box, colWidths=[180*mm])
tv.setStyle(TableStyle([
    ("BACKGROUND", (0, 0), (-1, -1), INDIGO_BG),
    ("LINEBEFORE", (0, 0), (0, -1), 3.5, INDIGO),
    ("TOPPADDING", (0, 0), (-1, -1), 6),
    ("BOTTOMPADDING", (0, 0), (-1, -1), 6),
    ("LEFTPADDING", (0, 0), (-1, -1), 9),
    ("RIGHTPADDING", (0, 0), (-1, -1), 9),
]))
story.append(tv)

story.append(Paragraph("3 Root-Cause Findings Backed by Cleaned Data", s_h2))
story.append(Paragraph("• <b>Free delivery is value-destructive:</b> In the randomized A/B test (SRM p = 0.34, valid split), free delivery lifts night orders by <b>+14.86%</b> (0.7467 vs 0.6501/user, p = 1.66e-10). However, variable CM collapses from <b>Rs 61.99/order (control)</b> to <b>Rs 37.26/order (free delivery)</b> — losing <b>Rs 2.55 lakh</b> in total variable profit (Rs 5.87L vs Rs 8.42L) for just +1.3 pp higher 4-week retention (78.9% vs 77.5%).", s_bullet))
story.append(Paragraph("• <b>Fixed store-night costs drive 83.8% of losses in 2 cities:</b> Hyderabad (-Rs 52.14/ord, -Rs 2.64L) and Gurugram (-Rs 50.65/ord, -Rs 2.65L) average only ~23 ord/store-night across 4 stores each. Meanwhile, Bengaluru is near break-even (-Rs 1.77/ord) and store <b>SBEN01 is already profitable (+Rs 0.25/ord)</b>.", s_bullet))
story.append(Paragraph("• <b>Growth is real &amp; incremental, not cannibalistic:</b> Average weekly Day orders rose slightly after launch (17,907 pre → 18,048 post, +0.79%) while Night added 3,668 orders/week (+21.3% total growth). However, organic volume is flat-to-cooling (3,946 in W9 → 3,538 in W16), so waiting for scale alone will not close the gap.", s_bullet))

story.append(Spacer(1, 3))
story.append(Image(str(c4_path), width=176*mm, height=64*mm))
story.append(Spacer(1, 3))

# Action Plan Table
story.append(Paragraph("Recommended Turnaround Plan (8-Week Financial Impact &amp; Timing)", s_h2))
plan_rows = [
    [Paragraph(h, s_tbl_h) for h in ["Horizon", "Action", "Expected 8-Wk P&L Impact", "Owner"]],
    [Paragraph("Days 1–7", s_tbl), Paragraph("End free night delivery; reinstate flat <b>Rs 25 fee</b> in all 4 cities", s_tbl), Paragraph("Loss drops <b>41.7%</b> (-Rs 6.32L → -Rs 3.68L); <b>Bengaluru flips +Rs 75.4k</b>", s_tbl), Paragraph("Growth / Pricing", s_tbl)],
    [Paragraph("Days 8–30", s_tbl), Paragraph("Consolidate Hyderabad &amp; Gurugram from <b>4 → 2 hub stores</b> each", s_tbl), Paragraph("Saves <b>Rs 5.15L</b> fixed cost → Total <b>+Rs 1.47L profit</b> (+Rs 5.39/ord)", s_tbl), Paragraph("Ops / Supply", s_tbl)],
    [Paragraph("Days 31–90", s_tbl), Paragraph("Pause <b>NIGHT15</b> promo; test free delivery only at Rs 499+ basket; fix refund root causes (2.72% vs 1.81% day)", s_tbl), Paragraph("+Rs 13.80/ord var CM lift on promo orders; lifts AOV &amp; cuts leakage", s_tbl), Paragraph("Growth / Quality", s_tbl)],
]
t_plan = Table(plan_rows, colWidths=[22*mm, 72*mm, 60*mm, 26*mm])
t_plan.setStyle(TableStyle([
    ("BACKGROUND", (0, 0), (-1, 0), DARK),
    ("ROWBACKGROUNDS", (0, 1), (-1, -1), [colors.white, LIGHT_BG]),
    ("GRID", (0, 0), (-1, -1), 0.4, colors.HexColor("#CBD5E1")),
    ("VALIGN", (0, 0), (-1, -1), "TOP"),
    ("TOPPADDING", (0, 0), (-1, -1), 4.5),
    ("BOTTOMPADDING", (0, 0), (-1, -1), 4.5),
]))
story.append(t_plan)
story.append(Spacer(1, 5))

story.append(Paragraph("<b>Risks &amp; Guardrails:</b> (1) <i>Consolidation catchment loss:</i> Even if Hyderabad &amp; Gurugram lose 15% of demand moving to 2 hubs, Night Owl still nets <b>+Rs 58,213 profit</b> (+Rs 2.25/ord) over 8 weeks. (2) <i>Refund sensitivity:</i> Standard cost-sheet formula yields -Rs 21.52/ord; deducting 22% of refunded GMV yields -Rs 24.36/ord (-Rs 7.15L total). (3) Monitor 15-min SLA (currently 80.31%) post-consolidation so rider travel times stay within promise.", s_small))

story.append(PageBreak())

# =============================================================================
# PAGE 2: ALL 12 BUSINESS QUESTIONS & DATA QUALITY AUDIT
# =============================================================================
story.append(Paragraph("SECTION 1  ·  DATA HYGIENE &amp; OFFICIAL 12-QUESTION ANSWERS", s_kicker))
story.append(Paragraph("All 12 Business Questions (Verified DuckDB SQL)", ParagraphStyle("h2t", fontSize=14, fontName="Helvetica-Bold", textColor=DARK, spaceAfter=4)))
story.append(Paragraph("Definitions applied across every metric: <b>Night</b> = 00:00–03:59 IST; <b>Since launch</b> = ≥ 28 Sep 2026 00:00 IST (W9–W16, 56 nights, 896 store-nights); cleaned delivered orders only; refunds linked via <code>order_id</code> suffix <code>-R</code>; costs from <code>cost_sheet.json</code> &amp; <code>cost_rider_by_hour.csv</code>. Every number matches <code>sql/zippto_night_owl_queries.sql</code>.", s_small))
story.append(Spacer(1, 4))

q_rows = [
    [Paragraph(h, s_tbl_h) for h in ["#", "Business Question", "Official Answer", "Detail / Sensitivity"]],
    ["Q1", "Delivered orders after cleaning (all 16 weeks)", "316,981", "143,255 pre + 173,726 post-launch"],
    ["Q2", "Net GMV (GMV - refunds) by city since launch, ranked", "1. Bengaluru: Rs 3.21 Cr\n2. Mumbai: Rs 2.92 Cr\n3. Gurugram: Rs 1.70 Cr\n4. Hyderabad: Rs 1.68 Cr", "Exact: 32,123,771.74 | 29,164,027.49 | 17,017,372.66 | 16,815,852.52"],
    ["Q3", "Share of orders since launch that are night (%)", "16.89%", "29,343 night / 173,726 total orders"],
    ["Q4", "Average order value (GMV) — Night vs Day", "Night: Rs 475.08\nDay: Rs 575.30", "Median: Night Rs 429.37 | Day Rs 519.79"],
    ["Q5", "On-time % (delivered <= promised) since launch", "Night: 80.31%\nDay: 66.58%", "15m vs 10m SLA (avg 12.51 vs 9.12m). Strict '<': 71.66% vs 55.63%"],
    ["Q6", "Contribution margin / order since launch", "Night: -Rs 21.52/ord\nDay: +Rs 97.17/ord", "Total: -Rs 6,31,513 vs +Rs 1,40,30,314. Post-refund: -Rs 24.36 vs +Rs 94.88"],
    ["Q7", "City with most negative night CM / order", "Hyderabad (-Rs 52.14/ord)", "Gurugram #2 (-Rs 50.65/ord, -Rs 2.65L total); Ben -Rs 1.77"],
    ["Q8", "Night repeat rate (>=2 night orders)", "85.72%", "7,687 / 8,968 night users (avg 3.27 orders, max 11)"],
    ["Q9", "Refund rate (refunded GMV % of GMV)", "Night: 2.72%\nDay: 1.81%", "Order % refunded: Night 4.62% vs Day 2.99%"],
    ["Q10", "Duplicate order rows removed", "3,702", "340,249 raw - 336,547 unique IDs (exact-row only catches 1,133)"],
    ["Q11", "Raw rows with timestamps in UTC", "102,224 (30.04%)", "All source_system='legacy_pos' ending in 'Z' (+5:30 IST)"],
    ["Q12", "Experiment: night orders/user & % lift", "Free Del: 0.7467 vs Ctrl: 0.6501\nLift: +14.86%", "Welch t=6.39, p=1.66e-10, 95% CI [+10.3%, +19.4%]"],
]
styled_q = [q_rows[0]]
for r in q_rows[1:]:
    styled_q.append([Paragraph(f"<b>{r[0]}</b>", s_tbl), Paragraph(r[1], s_tbl), Paragraph(f"<b>{r[2].replace(chr(10), '<br/>')}</b>", s_tbl), Paragraph(r[3], s_tbl)])
tq = Table(styled_q, colWidths=[11*mm, 57*mm, 52*mm, 60*mm])
tq.setStyle(TableStyle([
    ("BACKGROUND", (0, 0), (-1, 0), INDIGO),
    ("ROWBACKGROUNDS", (0, 1), (-1, -1), [colors.white, LIGHT_BG]),
    ("GRID", (0, 0), (-1, -1), 0.4, colors.HexColor("#CBD5E1")),
    ("VALIGN", (0, 0), (-1, -1), "TOP"),
    ("TOPPADDING", (0, 0), (-1, -1), 2.8),
    ("BOTTOMPADDING", (0, 0), (-1, -1), 2.8),
]))
story.append(tq)
story.append(Spacer(1, 4))

story.append(Paragraph("Data Cleaning Funnel &amp; The 5 Real-World Data Traps", s_h2))
funnel_rows = [
    [Paragraph(h, s_tbl_h) for h in ["Step", "Count", "Trap Caught &amp; Fix Applied"]],
    [Paragraph("Raw orders.csv", s_tbl), Paragraph("340,249", s_tbl), Paragraph("Loaded strictly as VARCHAR to prevent silent timestamp coercion", s_tbl)],
    [Paragraph("UTC → IST (+5:30)", s_tbl), Paragraph("102,224 rows", s_tbl), Paragraph("All legacy_pos rows end in 'Z'. Converted BEFORE midnight/day classification.", s_tbl)],
    [Paragraph("City spelling fix", s_tbl), Paragraph("13 → 4 cities", s_tbl), Paragraph("Bombay/mumbai, Bangalore/BLR/bengaluru , Gurgaon/gurugram, Hyd/hyderabad  → 0 mismatches vs stores.csv", s_tbl)],
    [Paragraph("Deduplicate order_id", s_tbl), Paragraph("-3,702 rows", s_tbl), Paragraph("2,569 extra dupes differed in UTC/IST or city format. Post-norm conflicts = 0.", s_tbl)],
    [Paragraph("Drop test &amp; cancelled", s_tbl), Paragraph("-900 / -8,661", s_tbl), Paragraph("Test orders all gmv=Rs 1.00; cancelled have null delivered_minutes.", s_tbl)],
    [Paragraph("Link refunds (-R)", s_tbl), Paragraph("10,005 linked", s_tbl), Paragraph("100% link cleanly to delivered orders (0 orphans, 0 test, 0 cancelled).", s_tbl)],
    [Paragraph("<b>Clean delivered</b>", s_tbl), Paragraph("<b>316,981</b>", s_tbl), Paragraph("Zero nulls in key fields; 100% referential integrity across all dimension tables.", s_tbl)],
]
tf = Table(funnel_rows, colWidths=[34*mm, 26*mm, 120*mm])
tf.setStyle(TableStyle([
    ("BACKGROUND", (0, 0), (-1, 0), DARK),
    ("ROWBACKGROUNDS", (0, 1), (-1, -1), [colors.white, LIGHT_BG]),
    ("GRID", (0, 0), (-1, -1), 0.4, colors.HexColor("#CBD5E1")),
    ("TOPPADDING", (0, 0), (-1, -1), 3.5),
    ("BOTTOMPADDING", (0, 0), (-1, -1), 3.5),
]))
story.append(tf)
story.append(Spacer(1, 3))
story.append(Image(str(c1_path), width=168*mm, height=62*mm))

story.append(PageBreak())

# =============================================================================
# PAGE 3: CITY ECONOMICS, STORE TABLE & A/B EXPERIMENT DEEP DIVE
# =============================================================================
story.append(Paragraph("SECTION 2  ·  UNIT ECONOMICS, STORE DENSITY &amp; A/B EXPERIMENT", s_kicker))
story.append(Paragraph("City &amp; Store-Level Economics", s_h2))
story.append(Image(str(c2_path), width=174*mm, height=65*mm))
story.append(Spacer(1, 4))

city_rows = [
    [Paragraph(h, s_tbl_h) for h in ["City", "Night Ord", "Store-Nights", "Ord/SN", "Var CM/Ord", "Store Cost/Ord", "CM/Ord", "Total Night CM", "BE Ord/SN"]],
    [Paragraph("Hyderabad", s_tbl), Paragraph("5,061", s_tbl), Paragraph("224", s_tbl), Paragraph("22.59", s_tbl), Paragraph("Rs 49.65", s_tbl), Paragraph("Rs 101.80", s_tbl), Paragraph("<font color='#BE123C'><b>-Rs 52.14</b></font>", s_tbl), Paragraph("-Rs 2,63,896", s_tbl), Paragraph("46.3", s_tbl)],
    [Paragraph("Gurugram", s_tbl), Paragraph("5,239", s_tbl), Paragraph("224", s_tbl), Paragraph("23.39", s_tbl), Paragraph("Rs 47.68", s_tbl), Paragraph("Rs 98.34", s_tbl), Paragraph("<font color='#BE123C'><b>-Rs 50.65</b></font>", s_tbl), Paragraph("-Rs 2,65,380", s_tbl), Paragraph("48.2", s_tbl)],
    [Paragraph("Mumbai", s_tbl), Paragraph("8,973", s_tbl), Paragraph("224", s_tbl), Paragraph("40.06", s_tbl), Paragraph("Rs 48.01", s_tbl), Paragraph("Rs 57.42", s_tbl), Paragraph("<font color='#B45309'><b>-Rs 9.41</b></font>", s_tbl), Paragraph("-Rs 84,422", s_tbl), Paragraph("47.9", s_tbl)],
    [Paragraph("Bengaluru", s_tbl), Paragraph("10,070", s_tbl), Paragraph("224", s_tbl), Paragraph("44.96", s_tbl), Paragraph("Rs 49.39", s_tbl), Paragraph("Rs 51.16", s_tbl), Paragraph("<font color='#047857'><b>-Rs 1.77</b></font>", s_tbl), Paragraph("-Rs 17,816", s_tbl), Paragraph("46.6", s_tbl)],
    [Paragraph("<b>All Cities</b>", s_tbl), Paragraph("<b>29,343</b>", s_tbl), Paragraph("<b>896</b>", s_tbl), Paragraph("<b>32.75</b>", s_tbl), Paragraph("<b>Rs 48.71</b>", s_tbl), Paragraph("<b>Rs 70.23</b>", s_tbl), Paragraph("<b>-Rs 21.52</b>", s_tbl), Paragraph("<b>-Rs 6,31,513</b>", s_tbl), Paragraph("<b>47.2</b>", s_tbl)],
]
tc = Table(city_rows, colWidths=[24*mm, 18*mm, 21*mm, 16*mm, 20*mm, 23*mm, 19*mm, 23*mm, 16*mm])
tc.setStyle(TableStyle([
    ("BACKGROUND", (0, 0), (-1, 0), DARK),
    ("BACKGROUND", (0, -1), (-1, -1), INDIGO_BG),
    ("ROWBACKGROUNDS", (0, 1), (-1, -2), [colors.white, LIGHT_BG]),
    ("GRID", (0, 0), (-1, -1), 0.4, colors.HexColor("#CBD5E1")),
    ("TOPPADDING", (0, 0), (-1, -1), 3.8),
    ("BOTTOMPADDING", (0, 0), (-1, -1), 3.8),
]))
story.append(tc)
story.append(Spacer(1, 7))

story.append(Paragraph("Free-Delivery A/B Experiment: Valid Split, Strong Lift, Negative ROI", s_h2))
story.append(Image(str(c3_path), width=172*mm, height=62*mm))
story.append(Spacer(1, 3))

exp_rows = [
    [Paragraph(h, s_tbl_h) for h in ["Metric", "Control (Rs 25 Fee)", "Free Delivery (Rs 0 Fee)", "Diff / Stat Test"]],
    [Paragraph("Assigned users", s_tbl), Paragraph("20,902", s_tbl), Paragraph("21,098", s_tbl), Paragraph("SRM chi2 = 0.91, p = 0.339 (PASS)", s_tbl)],
    [Paragraph("Pre-launch orders/user (W1–8)", s_tbl), Paragraph("3.4141", s_tbl), Paragraph("3.4076", s_tbl), Paragraph("Balanced prior to launch", s_tbl)],
    [Paragraph("Night orders / user (W9–16)", s_tbl), Paragraph("0.6501 (13,589 ord)", s_tbl), Paragraph("0.7467 (15,754 ord)", s_tbl), Paragraph("<b>+14.86% lift</b> (p = 1.66e-10)", s_tbl)],
    [Paragraph("Day orders / user (W9–16)", s_tbl), Paragraph("3.4213", s_tbl), Paragraph("3.4539", s_tbl), Paragraph("p = 0.275 (no cannibalization)", s_tbl)],
    [Paragraph("Night repeat rate / W13–16 retention", s_tbl), Paragraph("83.26% / 77.54%", s_tbl), Paragraph("88.11% / 78.88%", s_tbl), Paragraph("+1.34 pp cohort retention", s_tbl)],
    [Paragraph("Variable night CM / order", s_tbl), Paragraph("<b>Rs 61.99</b> (BE: 37.1/SN)", s_tbl), Paragraph("<font color='#BE123C'><b>Rs 37.26</b></font> (BE: 61.7/SN)", s_tbl), Paragraph("-Rs 24.73 / order", s_tbl)],
    [Paragraph("Total variable night CM (excl. store)", s_tbl), Paragraph("<b>Rs 8,42,318</b> (Rs 40.30/user)", s_tbl), Paragraph("<font color='#BE123C'><b>Rs 5,86,969</b></font> (Rs 27.82/user)", s_tbl), Paragraph("<b>-Rs 2,55,349 WORSE</b>", s_tbl)],
]
te = Table(exp_rows, colWidths=[50*mm, 40*mm, 43*mm, 47*mm])
te.setStyle(TableStyle([
    ("BACKGROUND", (0, 0), (-1, 0), INDIGO),
    ("ROWBACKGROUNDS", (0, 1), (-1, -1), [colors.white, LIGHT_BG]),
    ("GRID", (0, 0), (-1, -1), 0.4, colors.HexColor("#CBD5E1")),
    ("TOPPADDING", (0, 0), (-1, -1), 3.6),
    ("BOTTOMPADDING", (0, 0), (-1, -1), 3.6),
]))
story.append(te)
story.append(Spacer(1, 6))
story.append(Paragraph("<b>Promo Code Diagnostic:</b> <code>NIGHT15</code> was used on 5,317 night orders (18.1%), averaging Rs 59.82 discount and reducing variable CM from <b>Rs 51.21</b> (no promo) to <b>Rs 37.41/order</b> (-Rs 13.80/order). Pausing blanket NIGHT15 discounts offers an additional profitability lever alongside ending free delivery.", s_small))
story.append(Paragraph("<b>Reproducibility:</b> All SQL queries in <code>sql/zippto_night_owl_queries.sql</code> · Interactive dashboard in <code>app.py</code> · Narrative notebook in <code>notebooks/zippto_night_owl_analysis.ipynb</code>.", s_small))

doc.build(story)
print(f"Generated PDF report: {pdf_path} ({pdf_path.stat().st_size / 1024:.1f} KB)")
