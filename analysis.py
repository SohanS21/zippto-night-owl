"""Produce auditable answers, quality checks and user-level experiment statistics."""
import json
import re
from pathlib import Path
import numpy as np
import pandas as pd
from scipy import stats
from pipeline import ROOT, connect

RESULTS = ROOT / "results"

def rows(con, sql):
    return [dict(r) for r in con.execute(sql)]

def mean_effect(x, y):
    """Independent user-level Welch interval, treatment minus control."""
    x, y = np.asarray(x, float), np.asarray(y, float)
    vx, vy = x.var(ddof=1)/len(x), y.var(ddof=1)/len(y)
    se = np.sqrt(vx+vy)
    df = (vx+vy)**2 / (vx**2/(len(x)-1)+vy**2/(len(y)-1)) if se else np.inf
    diff = x.mean()-y.mean()
    critical = stats.t.ppf(.975, df)
    p = 2*stats.t.sf(abs(diff/se),df) if se else float(diff==0)
    return dict(treatment=float(x.mean()), control=float(y.mean()), difference=float(diff),
                ci95=[float(diff-critical*se),float(diff+critical*se)], p=float(p))

def ratio_effect(a, b):
    """AOV ratio of totals, with user-cluster delta-method uncertainty."""
    def estimate(g):
        n=g["n"].to_numpy(float); v=g["gmv"].to_numpy(float)
        ratio=v.sum()/n.sum()
        influence=(v-ratio*n)/n.mean()
        return ratio,influence
    ra,ia=estimate(a); rb,ib=estimate(b)
    result=mean_effect(ia,ib)
    delta=ra-rb
    half=(result["ci95"][1]-result["ci95"][0])/2
    se=np.sqrt(ia.var(ddof=1)/len(ia)+ib.var(ddof=1)/len(ib))
    df=(ia.var(ddof=1)/len(ia)+ib.var(ddof=1)/len(ib))**2 / (
        (ia.var(ddof=1)/len(ia))**2/(len(ia)-1)+(ib.var(ddof=1)/len(ib))**2/(len(ib)-1))
    return dict(treatment=float(ra),control=float(rb),difference=float(delta),
                ci95=[float(delta-half),float(delta+half)],p=float(2*stats.t.sf(abs(delta/se),df)))

def experiment(con):
    assigned=pd.read_sql_query("SELECT a.*,c.city,c.signup_date FROM assignments a JOIN customers c USING(customer_id)",con)
    orders=pd.read_sql_query("SELECT customer_id,launch_week,period,gmv,contribution_margin,since_launch FROM order_fact",con)
    pre=orders[orders.since_launch.eq(0)].groupby("customer_id").size()
    night=orders[orders.since_launch.eq(1)&orders.period.eq("Night")]
    agg=night.groupby("customer_id").agg(n=("gmv","size"),gmv=("gmv","sum"),cm=("contribution_margin","sum"))
    u=assigned.set_index("customer_id").join(agg).fillna({"n":0,"gmv":0,"cm":0})
    u["pre"]=u.index.to_series().map(pre).fillna(0)
    u["converted"]=(u.n>0).astype(float)
    t=u[u.experiment_group.eq("free_delivery")]; c=u[u.experiment_group.eq("control")]
    counts=u.experiment_group.value_counts()
    srm=stats.chisquare([len(t),len(c)],[len(u)/2,len(u)/2])
    citytab=pd.crosstab(u.city,u.experiment_group)
    chi=stats.chi2_contingency(citytab,correction=False)
    result={
      "assigned":{str(k):int(v) for k,v in counts.items()},
      "srm_chi2":float(srm.statistic),"srm_p":float(srm.pvalue),
      "city_balance_chi2":float(chi.statistic),"city_balance_p":float(chi.pvalue),
      "city_counts":json.loads(citytab.to_json()),
      "pre_orders_per_user":mean_effect(t.pre,c.pre),
      "conversion":mean_effect(t.converted,c.converted),
      "orders_per_assigned":mean_effect(t.n,c.n),
      "aov":ratio_effect(t,c),
      "margin_per_assigned":mean_effect(t.cm,c.cm),
      "conditional_frequency":mean_effect(t.loc[t.n>0,"n"],c.loc[c.n>0,"n"]),
    }
    weekly=[]
    for w in range(1,9):
        n=night[night.launch_week.eq(w)].groupby("customer_id").size()
        v=u.index.to_series().map(n).fillna(0)
        weekly.append(dict(week=w,**mean_effect(v.loc[t.index],v.loc[c.index])))
    result["weekly"]=weekly
    early=night[night.launch_week.le(2)].groupby("customer_id").size()
    late=night[night.launch_week.ge(7)].groupby("customer_id").size()
    change=(u.index.to_series().map(late).fillna(0)-u.index.to_series().map(early).fillna(0))/2
    result["late_minus_early_effect"]=mean_effect(change.loc[t.index],change.loc[c.index])
    return result

def quality(con):
    def scalar(q): return con.execute(q).fetchone()[0]
    return {
      "raw_rows":scalar("SELECT COUNT(*) FROM raw_orders"),
      "distinct_order_ids":scalar("SELECT COUNT(*) FROM dedup_orders"),
      "duplicate_rows_removed":scalar("SELECT COUNT(*) FROM raw_orders")-scalar("SELECT COUNT(*) FROM dedup_orders"),
      "exact_duplicate_rows":scalar("SELECT COUNT(*) FROM raw_orders")-scalar("""SELECT COUNT(*) FROM
         (SELECT DISTINCT order_id,customer_id,store_id,rider_id,city,created_at,source_system,status,
          gmv,discount,delivery_fee,promo_code,promised_minutes,delivered_minutes,is_test FROM raw_orders)"""),
      "raw_utc":scalar("SELECT COUNT(*) FROM raw_orders WHERE substr(created_at,-1)='Z'"),
      "raw_ist":scalar("SELECT COUNT(*) FROM raw_orders WHERE substr(created_at,-1)<>'Z'"),
      "dedup_utc":scalar("SELECT COUNT(*) FROM dedup_orders WHERE substr(created_at,-1)='Z'"),
      "raw_test":scalar("SELECT COUNT(*) FROM raw_orders WHERE is_test='True'"),
      "dedup_test":scalar("SELECT COUNT(*) FROM dedup_orders WHERE is_test='True'"),
      "dedup_cancelled":scalar("SELECT COUNT(*) FROM dedup_orders WHERE status='CANCELLED'"),
      "dedup_refund":scalar("SELECT COUNT(*) FROM dedup_orders WHERE status='REFUNDED'"),
      "dedup_delivered":scalar("SELECT COUNT(*) FROM dedup_orders WHERE status='DELIVERED'"),
      "clean_delivered":scalar("SELECT COUNT(*) FROM clean_orders"),
      "city_spellings_raw":scalar("SELECT COUNT(DISTINCT city) FROM raw_orders"),
      "canonical_cities":scalar("SELECT COUNT(DISTINCT city) FROM stores"),
      "city_changed_raw":scalar("SELECT COUNT(*) FROM raw_orders r JOIN stores s USING(store_id) WHERE r.city<>s.city"),
      "city_changed_dedup":scalar("SELECT COUNT(*) FROM dedup_orders r JOIN stores s USING(store_id) WHERE r.city<>s.city"),
      "unknown_store":scalar("SELECT COUNT(*) FROM dedup_orders r LEFT JOIN stores s USING(store_id) WHERE s.store_id IS NULL"),
      "unmatched_refunds":scalar("SELECT COUNT(*) FROM refunds f LEFT JOIN clean_orders o ON o.order_id=f.parent_id WHERE o.order_id IS NULL"),
      "store_nights":scalar("SELECT COUNT(*) FROM store_nights"),
      "zero_order_store_nights":scalar("SELECT COUNT(*) FROM store_nights WHERE night_orders=0"),
      "fixed_cost":scalar("SELECT SUM(cost) FROM store_nights"),
      "unallocated_cost":scalar("SELECT COALESCE(SUM(cost),0) FROM unallocated_store_cost"),
      "allocated_cost":scalar("SELECT SUM(store_cost) FROM order_fact"),
      "unassigned_since_launch":scalar("SELECT COUNT(*) FROM order_fact WHERE since_launch=1 AND experiment_group='Unassigned'"),
      "invalid_timestamps":scalar("SELECT COUNT(*) FROM raw_orders WHERE datetime(replace(substr(created_at,1,19),'T',' ')) IS NULL"),
      "source_timezone_mismatches":scalar("SELECT COUNT(*) FROM raw_orders WHERE (source_system='legacy_pos')<>(substr(created_at,-1)='Z')"),
      "missing_delivered_minutes":scalar("SELECT COUNT(*) FROM dedup_orders WHERE status='DELIVERED' AND delivered_minutes IS NULL"),
      "night_orders_at_disabled_stores":scalar("""SELECT COUNT(*) FROM clean_orders o JOIN stores s USING(store_id)
          WHERE since_launch=1 AND period='Night' AND night_enabled='False'"""),
      "clean_city_labels_changed":scalar("""SELECT COUNT(*) FROM dedup_orders r JOIN stores s USING(store_id)
          WHERE r.status='DELIVERED' AND r.is_test='False' AND r.city<>s.city"""),
      "duplicate_normalized_time_conflicts":scalar("""SELECT COUNT(*) FROM raw_orders a JOIN raw_orders b
          ON a.order_id=b.order_id AND a.rowid<b.rowid WHERE
          datetime(replace(substr(a.created_at,1,19),'T',' '),CASE WHEN substr(a.created_at,-1)='Z' THEN '+330 minutes' ELSE '+0 minutes' END)
          <>datetime(replace(substr(b.created_at,1,19),'T',' '),CASE WHEN substr(b.created_at,-1)='Z' THEN '+330 minutes' ELSE '+0 minutes' END)"""),
      "duplicate_value_conflicts":scalar("""SELECT COUNT(*) FROM raw_orders a JOIN raw_orders b
          ON a.order_id=b.order_id AND a.rowid<b.rowid WHERE a.customer_id<>b.customer_id
          OR a.store_id<>b.store_id OR a.status<>b.status OR a.gmv<>b.gmv OR a.discount<>b.discount
          OR a.delivery_fee<>b.delivery_fee OR a.is_test<>b.is_test"""),
      "negative_nonrefund_rows":scalar("SELECT COUNT(*) FROM dedup_orders WHERE gmv<0 AND status<>'REFUNDED'"),
      "status_raw":rows(con,"SELECT status,COUNT(*) AS rows FROM raw_orders GROUP BY status"),
      "status_dedup":rows(con,"SELECT status,is_test,COUNT(*) AS rows FROM dedup_orders GROUP BY status,is_test"),
      "city_mapping":rows(con,"SELECT r.city AS raw_city,s.city AS canonical_city,COUNT(*) AS rows FROM raw_orders r JOIN stores s USING(store_id) GROUP BY r.city,s.city ORDER BY r.city"),
    }

def run():
    RESULTS.mkdir(exist_ok=True)
    con=connect()
    sql=(ROOT/"sql"/"answers.sql").read_text(encoding="utf-8")
    parts=re.split(r"(?m)^-- Q(\d+)\s*$",sql)
    answers={f"Q{parts[i]}":rows(con,parts[i+1]) for i in range(1,len(parts),2)}
    out={"answers":answers,"quality":quality(con),"experiment":experiment(con)}
    (RESULTS/"analysis.json").write_text(json.dumps(out,indent=2,allow_nan=False),encoding="utf-8")
    pd.read_sql_query("""SELECT city,hour_band,COUNT(*) AS orders,SUM(gmv) AS gmv,
      SUM(discount) AS discounts,SUM(refund_gmv) AS refunds,SUM(delivery_fee) AS fees,
      SUM(net_revenue) AS net_revenue,SUM(rider_cost) AS rider_cost,
      SUM(packaging_cost) AS packaging_cost,SUM(store_cost) AS store_cost,
      SUM(contribution_margin) AS contribution_margin,
      AVG(contribution_margin) AS cm_per_order FROM order_fact WHERE since_launch=1
      GROUP BY city,hour_band ORDER BY city,hour_band""",con).to_csv(RESULTS/"unit_economics.csv",index=False)
    con.close()
    return out

if __name__=="__main__":
    run()
    print("Wrote results/analysis.json and results/unit_economics.csv")
