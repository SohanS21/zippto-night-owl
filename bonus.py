"""Exploratory day usage and a rolling-origin four-week night forecast."""
import json
import numpy as np
import pandas as pd
from pipeline import connect, ROOT
from analysis import mean_effect

def run():
    con=connect()
    users=pd.read_sql_query("SELECT customer_id FROM assignments",con).set_index("customer_id")
    f=pd.read_sql_query("""SELECT customer_id,period,launch_week FROM order_fact
                         WHERE since_launch=1""",con)
    day=f[f.period.eq("Day")].groupby("customer_id").size()
    night=f[f.period.eq("Night")].groupby("customer_id").size()
    users["day"]=users.index.to_series().map(day).fillna(0)
    users["night"]=users.index.to_series().map(night).fillna(0)
    a=users[users.night.gt(0)].day
    b=users[users.night.eq(0)].day
    weekly=f[f.period.eq("Night")].groupby("launch_week").size().reindex(range(1,9),fill_value=0).to_numpy()
    # Compare one-week-ahead predictions at weeks 5–8 using only earlier observations.
    errors={}
    for method in ("last_week","trailing_four_mean"):
        pred=[weekly[i-1] if method=="last_week" else weekly[i-4:i].mean() for i in range(4,8)]
        errors[method]=float(np.abs(weekly[4:]-pred).mean())
    method=min(errors,key=errors.get)
    forecast=[float(weekly[-1]) if method=="last_week" else float(weekly[-4:].mean())]*4
    out={"night_users":len(a),"other_assigned_users":len(b),"day_orders_per_user":mean_effect(a,b),
         "weekly_night_orders":weekly.tolist(),"backtest_mae":errors,"selected_method":method,
         "forecast_weeks_9_to_12":forecast,
         "caveat":"Night-user comparison is observational. Forecast has only eight training weeks and four backtest errors."}
    (ROOT/"results"/"bonus.json").write_text(json.dumps(out,indent=2),encoding="utf-8")
    con.close()
    return out

if __name__=="__main__":
    print(json.dumps(run(),indent=2))
