"""Streamlit dashboard. Run with: streamlit run app.py"""
import json
import pandas as pd
import plotly.express as px
import streamlit as st
from pipeline import ROOT, connect

st.set_page_config(page_title="Zippto | Night Owl",page_icon="🌙",layout="wide")
st.markdown("""
<style>
 .block-container {padding-top:2rem;max-width:1450px}
 [data-testid="stMetric"] {background:#f2f6f8;border:1px solid #dae4e9;border-radius:12px;padding:14px}
 .eyebrow {color:#087e83;font-size:.8rem;font-weight:700;letter-spacing:.16em}
</style>
<div class="eyebrow">ZIP PTO &nbsp; / &nbsp; OPERATIONS ANALYTICS</div>
""",unsafe_allow_html=True)
st.title("Night Owl economics")
st.caption("28 Sep – 22 Nov 2026 · IST · Delivered orders · INR")

@st.cache_data(show_spinner="Preparing the analytical dataset…")
def load_fact():
    con=connect()
    try:
        return pd.read_sql_query("""SELECT order_id,customer_id,store_id,city,order_date,hour,
          hour_band,period,launch_week,experiment_group,gmv,discount,refund_gmv,delivery_fee,
          net_revenue,rider_cost,packaging_cost,store_cost,contribution_margin,on_time
          FROM order_fact WHERE since_launch=1""",con)
    finally: con.close()

@st.cache_data
def experiment_data():
    return json.loads((ROOT/"results"/"analysis.json").read_text(encoding="utf-8"))["experiment"]

def summary(f):
    n=len(f)
    return {"Orders":n,"GMV":f.gmv.sum(),"AOV":f.gmv.mean(),
            "CM/order":f.contribution_margin.mean(),
            "Repeat":100*f.groupby("customer_id").size().ge(2).mean(),
            "On time":100*f.on_time.mean()}

f=load_fact()
st.sidebar.header("Filters")
cities=st.sidebar.multiselect("City",sorted(f.city.unique()),default=[])
bands=st.sidebar.multiselect("Hour band",sorted(f.hour_band.unique()),default=[])
weeks=st.sidebar.multiselect("Launch week",list(range(1,9)),default=[])
groups=st.sidebar.multiselect("Experiment group",sorted(f.experiment_group.unique()),default=[])
st.sidebar.caption("An empty selection includes all values.")
for col,vals in [("city",cities),("hour_band",bands),("launch_week",weeks),("experiment_group",groups)]:
    if vals: f=f[f[col].isin(vals)]
if f.empty:
    st.info("No orders match these filters.")
    st.stop()

overview,experiment=st.tabs(["Operating dashboard","Experiment readout"])
with overview:
    s=summary(f)
    cols=st.columns(6)
    labels=[("Orders",f'{s["Orders"]:,}'),("GMV",f'₹{s["GMV"]/1e6:,.2f}m'),
      ("AOV",f'₹{s["AOV"]:,.2f}'),("CM / order",f'₹{s["CM/order"]:,.2f}'),
      ("Repeat",f'{s["Repeat"]:.1f}%'),("On time",f'{s["On time"]:.1f}%')]
    for col,(label,value) in zip(cols,labels): col.metric(label,value)
    st.caption("Repeat = share of customers with 2+ orders in the current selection. GMV and AOV are before refunds. CM includes allocated store costs.")
    left,right=st.columns(2)
    with left:
        city=f.groupby("city",as_index=False).agg(cm=("contribution_margin","mean"),orders=("order_id","size"))
        fig=px.bar(city,x="city",y="cm",color="cm",color_continuous_scale="Teal",title="Contribution margin per order by city",
                   labels={"city":"City","cm":"INR / order"},hover_data=["orders"])
        st.plotly_chart(fig,width="stretch")
    with right:
        trend=f.groupby(["launch_week","period"],as_index=False).agg(orders=("order_id","size"))
        fig=px.line(trend,x="launch_week",y="orders",color="period",markers=True,
                    title="Orders by launch week",labels={"launch_week":"Launch week","orders":"Orders"})
        st.plotly_chart(fig,width="stretch")
    st.subheader("Hour-band economics")
    bands_table=f.groupby("hour_band",as_index=False).agg(orders=("order_id","size"),
        gmv=("gmv","sum"),net_revenue=("net_revenue","sum"),rider_cost=("rider_cost","sum"),
        packaging=("packaging_cost","sum"),store_cost=("store_cost","sum"),
        margin=("contribution_margin","sum"),cm_per_order=("contribution_margin","mean"))
    st.dataframe(bands_table,hide_index=True,width="stretch")
    st.subheader("Drill down")
    options=sorted(f.city.unique())
    city_detail=st.selectbox("Inspect city",options)
    detail=f[f.city.eq(city_detail)]
    dates=sorted(detail.order_date.unique(),reverse=True)
    date=st.selectbox("Inspect date",["All dates"]+dates)
    if date!="All dates": detail=detail[detail.order_date.eq(date)]
    st.dataframe(detail.sort_values(["order_date","hour"],ascending=False).head(500),
                 hide_index=True,width="stretch")
    st.download_button("Download selected orders",detail.to_csv(index=False).encode("utf-8"),
                       "zippto_selection.csv","text/csv")
with experiment:
    e=experiment_data()
    st.subheader("Free delivery versus control")
    st.caption("All assigned users are included in conversion, frequency and margin per user. AOV is a ratio of totals.")
    metrics=[]
    for key,label,scale in [("conversion","Night conversion (pp)",100),("orders_per_assigned","Night orders / user",1),
                             ("aov","Night AOV (INR)",1),("margin_per_assigned","Night CM / user (INR)",1)]:
        r=e[key]
        metrics.append({"Metric":label,"Free delivery":r["treatment"]*scale,"Control":r["control"]*scale,
          "Difference":r["difference"]*scale,"95% CI low":r["ci95"][0]*scale,
          "95% CI high":r["ci95"][1]*scale,"p":format(r["p"], ".3g")})
    st.dataframe(pd.DataFrame(metrics).round(4),hide_index=True,width="stretch")
    st.write(f'Sample ratio check p = {e["srm_p"]:.3f}. City balance p = {e["city_balance_p"]:.3f}.')
    w=pd.DataFrame(e["weekly"])
    fig=px.line(w,x="week",y=["treatment","control"],markers=True,title="Night orders per assigned user by week",
                labels={"week":"Launch week","value":"Orders / assigned user","variable":"Group"})
    st.plotly_chart(fig,width="stretch")
    st.caption("Weekly lines use the full experiment population. Confidence intervals and novelty tests are in the report.")
