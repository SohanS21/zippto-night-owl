"""Generate the public analysis report and one-page CFO memo from results."""
import json
import re
import textwrap
from xml.sax.saxutils import escape
from reportlab.lib import colors
from reportlab.lib.pagesizes import A4
from reportlab.lib.styles import ParagraphStyle
from reportlab.pdfgen import canvas
from reportlab.platypus import Paragraph, Table, TableStyle
from pipeline import ROOT

R=ROOT/"results"
data=json.loads((R/"analysis.json").read_text(encoding="utf-8"))
bonus=json.loads((R/"bonus.json").read_text(encoding="utf-8"))
ans=data["answers"]; q=data["quality"]; exp=data["experiment"]
W,H=A4
INK=colors.HexColor("#172b3a")
TEAL=colors.HexColor("#087e83")
MUTED=colors.HexColor("#506676")
LIGHT=colors.HexColor("#eaf2f4")
RED=colors.HexColor("#b34338")
WHITE=colors.white
M=44
WIDTH=W-2*M

def plain(s):
    return str(s).replace("₹","INR ").replace("–","-").replace("—","-").replace("→",">").replace("’","'").replace("·"," / ")

def para(c,s,x,y,width=WIDTH,size=10,leading=15,color=INK,bold=False):
    style=ParagraphStyle("p",fontName="Helvetica-Bold" if bold else "Helvetica",
        fontSize=size,leading=leading,textColor=color,spaceAfter=0)
    p=Paragraph(escape(plain(s)),style)
    _,h=p.wrap(width,900)
    p.drawOn(c,x,y-h)
    return y-h

def header(c,kicker,title):
    c.setFillColor(TEAL); c.rect(0,H-8,W,8,fill=1,stroke=0)
    c.setFont("Helvetica-Bold",9); c.setFillColor(TEAL); c.drawString(M,H-35,kicker.upper())
    c.setFillColor(INK); c.setFont("Helvetica-Bold",23); c.drawString(M,H-66,title)
    return H-88

def end(c):
    c.setStrokeColor(LIGHT); c.line(M,37,W-M,37)
    c.setFont("Helvetica",8); c.setFillColor(MUTED)
    c.drawString(M,24,"ZIP PTO  /  NIGHT OWL  /  DATA ANALYTICS")
    c.drawRightString(W-M,24,str(c.getPageNumber()))
    c.showPage()

def table(c,items,y,widths,fontsize=9):
    style=ParagraphStyle("cell",fontName="Helvetica",fontSize=fontsize,leading=fontsize+3,textColor=INK)
    head=ParagraphStyle("head",parent=style,fontName="Helvetica-Bold",textColor=WHITE)
    cells=[[Paragraph(escape(plain(v)),head if i==0 else style) for v in row] for i,row in enumerate(items)]
    t=Table(cells,colWidths=widths,hAlign="LEFT")
    t.setStyle(TableStyle([("BACKGROUND",(0,0),(-1,0),TEAL),
        ("ROWBACKGROUNDS",(0,1),(-1,-1),[WHITE,LIGHT]),
        ("VALIGN",(0,0),(-1,-1),"TOP"),("LEFTPADDING",(0,0),(-1,-1),7),
        ("RIGHTPADDING",(0,0),(-1,-1),7),("TOPPADDING",(0,0),(-1,-1),5),
        ("BOTTOMPADDING",(0,0),(-1,-1),5)]))
    _,h=t.wrap(WIDTH,900)
    t.drawOn(c,M,y-h)
    return y-h

def section(c,title,y):
    return para(c,title,M,y,size=13,leading=18,color=TEAL,bold=True)-5

def value(n,dec=2):
    return f"{n:,.{dec}f}"

def answer_lines():
    return [
      ("1","Delivered orders, all weeks",f'{ans["Q1"][0]["delivered_orders"]:,}'),
      ("2","Net GMV by city, ranked","; ".join(f'{r["city"]} {value(r["net_gmv_inr"])}' for r in ans["Q2"])+" INR"),
      ("3","Night share",f'{ans["Q3"][0]["night_share_pct"]:.2f}%'),
      ("4","AOV","; ".join(f'{r["period"]} INR {value(r["aov_inr"])}' for r in ans["Q4"])),
      ("5","On-time","; ".join(f'{r["period"]} {r["on_time_pct"]:.2f}%' for r in ans["Q5"])),
      ("6","CM per order","; ".join(f'{r["period"]} INR {value(r["cm_per_order_inr"])}' for r in ans["Q6"])),
      ("7","Worst night city",f'{ans["Q7"][0]["city"]}, INR {value(ans["Q7"][0]["night_cm_per_order_inr"])} / order'),
      ("8","Night repeat",f'{ans["Q8"][0]["repeat_pct"]:.2f}% ({ans["Q8"][0]["repeat_users"]:,} / {ans["Q8"][0]["night_users"]:,} users)'),
      ("9","Refund rate","; ".join(f'{r["period"]} {r["refund_pct"]:.2f}%' for r in ans["Q9"])),
      ("10","Duplicate rows removed",f'{ans["Q10"][0]["duplicate_rows_removed"]:,}'),
      ("11","Raw UTC rows",f'{ans["Q11"][0]["raw_utc_rows"]:,}'),
      ("12","Experiment night orders / assigned user","; ".join(f'{r["experiment_group"]} {r["orders_per_user"]:.4f}' for r in ans["Q12"])+f'; lift {ans["Q12"][0]["lift_pct"]:.2f}%')]

def report():
    c=canvas.Canvas(str(R/"zippto_analysis_report.pdf"),pagesize=A4)
    c.setTitle("Zippto Night Owl | Analysis report")
    y=header(c,"Decision brief / 01","Night Owl economics")
    y=para(c,"Night delivery generates demand, but its current contribution margin is negative. Restrict the rollout and test targeted changes before expanding free delivery.",M,y,size=14,leading=21,bold=True)-20
    y=section(c,"Eight weeks since launch",y)
    con=__import__("pipeline").connect()
    econ=[dict(r) for r in con.execute("""SELECT period,COUNT(*) n,SUM(gmv) gmv,SUM(discount) discount,
      SUM(refund_gmv) refunds,SUM(delivery_fee) fees,SUM(net_revenue) revenue,SUM(rider_cost) rider,
      SUM(packaging_cost) packaging,SUM(store_cost) store,SUM(contribution_margin) cm
      FROM order_fact WHERE since_launch=1 GROUP BY period ORDER BY period""")]
    con.close()
    y=table(c,[["Measure","Day","Night"],
      ["Delivered orders",*[f'{r["n"]:,}' for r in econ]],
      ["GMV (INR)",*[value(r["gmv"],0) for r in econ]],
      ["Discounts (INR)",*[value(r["discount"],0) for r in econ]],
      ["Refunds (INR)",*[value(r["refunds"],0) for r in econ]],
      ["Delivery fees (INR)",*[value(r["fees"],0) for r in econ]],
      ["Net revenue (INR)",*[value(r["revenue"],0) for r in econ]],
      ["Rider costs (INR)",*[value(r["rider"],0) for r in econ]],
      ["Packaging (INR)",*[value(r["packaging"],0) for r in econ]],
      ["Night store costs (INR)",*[value(r["store"],0) for r in econ]],
      ["Contribution margin (INR)",*[value(r["cm"],0) for r in econ]],
      ["CM / order (INR)",*[value(r["cm"]/r["n"]) for r in econ]]],y,[205,145,WIDTH-350])-19
    y=section(c,"How to read the economics",y)
    y=para(c,"Net revenue = 22% x (GMV - refunds - discounts) + delivery fees. Contribution = net revenue - rider - packaging - night store costs. The cost ledger charges every enabled store for every launch night, including nights with zero orders.",M,y)-12
    y=para(c,"Refunds are attributed to the original delivered order. No fee reversals are recorded, so fees and discounts remain as recorded. Margin excludes corporate overhead and any unlisted costs.",M,y,color=MUTED)
    end(c)

    y=header(c,"Methods / 02","Data quality")
    y=table(c,[["Stage","Rows","Treatment"],
      ["Raw",f'{q["raw_rows"]:,}',"Preserve source rows"],
      ["Deduplicated",f'{q["distinct_order_ids"]:,}',"Keep one row per order ID; prefer app"],
      ["Remove tests",f'{q["distinct_order_ids"]-q["dedup_test"]:,}',"Exclude 900 test rows"],
      ["Remove cancellations",f'{q["distinct_order_ids"]-q["dedup_test"]-8661:,}',"Exclude 8,661 non-test cancellations"],
      ["Link refunds",f'{q["clean_delivered"]:,}',"Link 10,005 negative rows to original orders"],
      ["Final delivered",f'{q["clean_delivered"]:,}',"One row per delivered order"]],y,[130,83,WIDTH-213])-15
    for title,body in [
      ("Duplicates","3,702 rows removed. Exact-row deduplication would remove only 1,133. Normalized timestamps and core values agree across duplicate pairs."),
      ("Time zones","102,224 raw UTC timestamps end in Z. Convert to IST by adding 5 hours 30 minutes. The other 238,025 raw timestamps are already IST. No invalid timestamps or source-zone mismatches."),
      ("City labels","13 raw labels map to four canonical store cities. 102,359 raw labels differ from the store city, and 95,205 cleaned delivered labels require correction. Store IDs provide the canonical mapping."),
      ("Refunds and tests","All 10,005 deduplicated refund rows match a delivered parent via the -R suffix. Refunds inherit the parent city and time. Raw test rows: 917. Deduplicated tests: 900, including 870 delivered and 30 cancelled."),
      ("Cost coverage","896 store-nights across 16 enabled stores and 56 dates cost INR 2,060,800. Zero store-nights had no orders in this extract. Allocated costs reconcile to the ledger.")]:
        y=section(c,title,y); y=para(c,body,M,y,size=9.5,leading=14)-12
    end(c)

    y=header(c,"Answers / 03","The 12 business questions")
    y=para(c,"Each Q number maps to its executable SQL in the query appendix. Q1 covers all 16 weeks. Q2-Q9 and Q12 use orders since 28 September 2026, 00:00 IST. Q10-Q11 use raw rows.",M,y,size=9,leading=13)-10
    y=table(c,[["Query","Question","Answer"]]+[[f"Q{i}",label,a] for i,label,a in answer_lines()],
        y,[49,149,WIDTH-198],fontsize=8.5)
    end(c)

    y=header(c,"Experiment / 04","Free delivery readout")
    y=para(c,f'Assigned users: {exp["assigned"]["free_delivery"]:,} free delivery and {exp["assigned"]["control"]:,} control. Sample-ratio chi-square p={exp["srm_p"]:.3f}; city balance p={exp["city_balance_p"]:.3f}. Pre-launch orders per user difference {exp["pre_orders_per_user"]["difference"]:.3f}, p={exp["pre_orders_per_user"]["p"]:.3f}.',M,y,size=9.5,leading=14)-12
    metrics=[("Night conversion","conversion",100," pp"),("Orders / assigned","orders_per_assigned",1,""),
      ("Night AOV","aov",1," INR"),("Night CM / assigned","margin_per_assigned",1," INR")]
    rows=[["Metric","Free","Control","Difference / 95% CI","p"]]
    for label,k,scale,unit in metrics:
        r=exp[k]
        rows.append([label,f'{r["treatment"]*scale:.2f}',f'{r["control"]*scale:.2f}',
          f'{r["difference"]*scale:.2f} [{r["ci95"][0]*scale:.2f}, {r["ci95"][1]*scale:.2f}]{unit}',f'{r["p"]:.2g}'])
    y=table(c,rows,y,[112,57,57,178,WIDTH-404],fontsize=8.5)-16
    y=section(c,"Weekly orders per assigned user",y)
    chart_h=125; chart_w=WIDTH-55; x0=M+38; y0=y-chart_h
    c.setStrokeColor(MUTED); c.line(x0,y0,x0+chart_w,y0); c.line(x0,y0,x0,y)
    for v in [0.06,0.08,0.10,0.12]:
        yy=y0+(v-.06)/.06*chart_h
        c.setStrokeColor(LIGHT); c.line(x0,yy,x0+chart_w,yy)
        c.setFillColor(MUTED); c.setFont("Helvetica",8); c.drawRightString(x0-4,yy-3,f"{v:.2f}")
    for key,col in [("treatment",TEAL),("control",RED)]:
        points=[(x0+i*chart_w/7,y0+(r[key]-.06)/.06*chart_h) for i,r in enumerate(exp["weekly"])]
        c.setStrokeColor(col); c.setLineWidth(2)
        for a,b in zip(points,points[1:]): c.line(*a,*b)
    for i in range(8):
        c.setFillColor(MUTED); c.drawCentredString(x0+i*chart_w/7,y0-12,str(i+1))
    y=y0-24
    y=para(c,"Teal = free delivery; red = control. Week 1 difference is 0.029 orders per user; week 8 is approximately zero. The late-minus-early treatment effect is "+f'{exp["late_minus_early_effect"]["difference"]:.3f} orders per user per week (95% CI {exp["late_minus_early_effect"]["ci95"][0]:.3f} to {exp["late_minus_early_effect"]["ci95"][1]:.3f}).',M,y,size=9.5,leading=14)-9
    y=para(c,"Intent-to-treat uses every assigned user, including zero-order users. Welch intervals use user-level outcomes. AOV uses a user-cluster delta method for the ratio of totals. Weekly intervals are exploratory and unadjusted for multiple testing. Margin is night CM per assigned user.",M,y,size=9,leading=13,color=MUTED)
    end(c)

    y=header(c,"Interpretation / 05","Risks and additional checks")
    for title,body in [
      ("Habit evidence","Free delivery increases orders per assigned user, while the conversion difference is small and its 95% interval includes zero. Among night buyers, frequency is higher in treatment. This conditional comparison is descriptive because buying is affected by treatment."),
      ("Novelty","The treatment gap shrinks from weeks 1-2 to weeks 7-8. The user-level early/late interaction is negative. Eight weeks cannot establish long-term retention or what happens after the waiver ends."),
      ("Day ordering","Night users averaged "+f'{bonus["day_orders_per_user"]["treatment"]:.3f} day orders versus {bonus["day_orders_per_user"]["control"]:.3f} for other assigned users. Difference {bonus["day_orders_per_user"]["difference"]:.3f}, p={bonus["day_orders_per_user"]["p"]:.3f}. This comparison is observational and cannot establish causation.'),
      ("Four-week forecast",f'Next four weeks: {bonus["forecast_weeks_9_to_12"][0]:,.0f} night orders per week using the last observed week. Rolling one-week backtest MAE is {bonus["backtest_mae"]["last_week"]:.1f} orders versus {bonus["backtest_mae"]["trailing_four_mean"]:.1f} for a trailing four-week mean. Only four holdouts are available.'),
      ("AI judgment","AI assisted with SQL drafting, quality checks and report structure. Reconciliation tests verified counts, time zones, refund linkage and costs. The initial exact-duplicate hypothesis was wrong. It found 1,133 duplicate rows, while order-ID deduplication removed 3,702. Cross-system copies differ in representation."),
      ("Source and reproducibility","Source: supplied Zippto Night Owl v1.1 ZIP, cost sheet and rider-hour table. Run pipeline.py, analysis.py, bonus.py and make_report.py from the repository. SQL is in sql/build.sql and sql/answers.sql. Source checksum is pinned in pipeline.py.")]:
        y=section(c,title,y); y=para(c,body,M,y,size=10,leading=15)-15
    end(c)
    sql=(ROOT/"sql"/"answers.sql").read_text(encoding="utf-8")
    parts=re.split(r"(?m)^-- Q(\d+)\s*$",sql)
    y=header(c,"Appendix / SQL","Executable answer queries")
    for i in range(1,len(parts),2):
        if y<125:
            end(c); y=header(c,"Appendix / SQL","Executable answer queries")
        y=section(c,"Q"+parts[i],y)
        for line in parts[i+1].strip().splitlines():
            for chunk in textwrap.wrap(line,width=98,replace_whitespace=False,drop_whitespace=False) or [""]:
                if y<52:
                    end(c); y=header(c,"Appendix / SQL","Executable answer queries")
                c.setFillColor(INK); c.setFont("Courier",8); c.drawString(M,y-9,chunk); y-=11
        y-=12
    end(c); c.save()

def memo():
    c=canvas.Canvas(str(R/"cfo_memo.pdf"),pagesize=A4)
    c.setTitle("Zippto Night Owl | CFO memo")
    y=header(c,"CFO memo / 28 Sep - 22 Nov 2026","Decision on night delivery")
    y=para(c,"Decision",M,y,size=13,leading=18,color=TEAL,bold=True)-5
    y=para(c,"Do not expand blanket free delivery. Keep a limited pilot, prioritise Bengaluru, and test a paid minimum-basket or targeted waiver before reopening expansion.",M,y,size=14,leading=21,bold=True)-24
    for title,body in [
      ("1 / Night economics are negative","Night CM is INR -24.36 per order versus INR 94.88 by day. The eight-week night loss is approximately INR 714,893 after INR 2,060,800 of store costs."),
      ("2 / Losses differ by city","Hyderabad is worst at INR -54.67 per night order, followed by Gurugram at INR -53.49. Bengaluru is closest to break-even at INR -4.69."),
      ("3 / The waiver buys volume at a cost","Free delivery raises night orders per assigned user by 14.86%. Night CM per assigned user falls by INR 19.43, with 95% CI INR -20.81 to -18.05. The weekly order gap approaches zero by week 8.")]:
        y=section(c,title,y); y=para(c,body,M,y,size=11,leading=16)-18
    y=section(c,"Risks and next decision",y)
    y=para(c,"Store costs may be partly avoidable or committed. The experiment estimates the effect of the waiver, and the data cannot isolate the effect of launching night delivery itself. A short pilot may miss longer-term habit formation. Run a targeted test with margin per assigned user and repeat after the waiver ends as decision metrics.",M,y,size=11,leading=16)-15
    para(c,"Source: Zippto Night Owl v1.1; cleaned delivered orders and assignment-level analysis. Figures in INR.",M,y,size=9,leading=13,color=MUTED)
    end(c); c.save()

def markdown_answers():
    lines=["# Business answers","","Each query runs against the cleaned SQLite database. See [answers.sql](../sql/answers.sql) for the exact SQL.","",
           "| Query | Question | Answer |","|---|---|---|"]
    lines += [f"| [Q{i}](../sql/answers.sql) | {label} | {a} |" for i,label,a in answer_lines()]
    (R/"answers.md").write_text("\n".join(lines)+"\n",encoding="utf-8")

if __name__=="__main__":
    report(); memo(); markdown_answers()
    print("Reports generated in",R)
