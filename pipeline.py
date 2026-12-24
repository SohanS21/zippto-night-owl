"""Build the SQLite analytical database from the supplied ZIP. Python 3.10+."""
from pathlib import Path
import csv
import io
import json
import sqlite3
import zipfile
import hashlib
import urllib.request

ROOT = Path(__file__).resolve().parent
DEFAULT_DB = ROOT / "work" / "night_owl.sqlite"
ARCHIVE = ROOT / "data" / "zippto_night_owl_v1.1.zip"
SOURCE_URL = "https://d2ufls9ug2ki79.cloudfront.net/uploaded/1797833337810-zippto_night_owl_v1.1.zip"
SHA256 = "51695f151f550dbf3268389acac242c2fae7973002977125c353b34df342946e"

RAW = """order_id TEXT,customer_id TEXT,store_id TEXT,rider_id TEXT,city TEXT,
created_at TEXT,source_system TEXT,status TEXT,gmv REAL,discount REAL,delivery_fee REAL,
promo_code TEXT,promised_minutes REAL,delivered_minutes REAL,is_test TEXT"""

def ensure_archive():
    ARCHIVE.parent.mkdir(parents=True, exist_ok=True)
    if not ARCHIVE.exists():
        with urllib.request.urlopen(SOURCE_URL, timeout=90) as response:
            data = response.read()
        if hashlib.sha256(data).hexdigest() != SHA256:
            raise ValueError("Downloaded dataset checksum does not match v1.1")
        ARCHIVE.write_bytes(data)
    if hashlib.sha256(ARCHIVE.read_bytes()).hexdigest() != SHA256:
        raise ValueError("Local dataset checksum does not match v1.1")
    return ARCHIVE

def build(db_path=DEFAULT_DB):
    db_path = Path(db_path)
    db_path.parent.mkdir(parents=True, exist_ok=True)
    temporary = db_path.with_suffix(".building")
    temporary.unlink(missing_ok=True)
    con = sqlite3.connect(temporary)
    try:
        with zipfile.ZipFile(ensure_archive()) as z:
            def records(name):
                return list(csv.DictReader(io.TextIOWrapper(z.open(name), encoding="utf-8-sig", newline="")))
            con.execute(f"CREATE TABLE raw_orders ({RAW})")
            cols = [c.strip().split()[0] for c in RAW.replace("\n", "").split(",")]
            def number(v):
                return float(v) if v else None
            numeric = {"gmv", "discount", "delivery_fee", "promised_minutes", "delivered_minutes"}
            with io.TextIOWrapper(z.open("orders.csv"), encoding="utf-8-sig", newline="") as f:
                reader = csv.DictReader(f)
                con.executemany("INSERT INTO raw_orders VALUES (" + ",".join("?" for _ in cols) + ")",
                    ([number(r[c]) if c in numeric else r[c] for c in cols] for r in reader))
            con.execute("CREATE TABLE stores (store_id TEXT PRIMARY KEY, city TEXT, night_enabled TEXT)")
            con.executemany("INSERT INTO stores VALUES (:store_id,:city,:night_enabled)", records("stores.csv"))
            con.execute("CREATE TABLE assignments (customer_id TEXT PRIMARY KEY, experiment_group TEXT, assigned_at TEXT)")
            con.executemany("INSERT INTO assignments VALUES (:customer_id,:experiment_group,:assigned_at)", records("experiment_assignment.csv"))
            con.execute("CREATE TABLE rider_costs (hour INTEGER PRIMARY KEY, rider_cost_per_order REAL)")
            con.executemany("INSERT INTO rider_costs VALUES (:hour,:rider_cost_per_order)", records("cost_rider_by_hour.csv"))
            con.execute("CREATE TABLE settings (key TEXT PRIMARY KEY, value REAL)")
            settings = json.loads(z.read("cost_sheet.json"))
            con.executemany("INSERT INTO settings VALUES (?,?)", [(k,v) for k,v in settings.items() if isinstance(v,(float,int))])
            # Retain dimensions for audit checks without imposing unverified joins.
            con.execute("CREATE TABLE customers (customer_id TEXT PRIMARY KEY, city TEXT, signup_date TEXT)")
            con.executemany("INSERT INTO customers VALUES (:customer_id,:city,:signup_date)", records("customers.csv"))
            con.execute("CREATE TABLE riders (rider_id TEXT PRIMARY KEY, city TEXT)")
            con.executemany("INSERT INTO riders VALUES (:rider_id,:city)", records("riders.csv"))
        con.execute("CREATE INDEX raw_id ON raw_orders(order_id)")
        con.execute("CREATE INDEX raw_status ON raw_orders(status)")
        con.executescript((ROOT / "sql" / "build.sql").read_text(encoding="utf-8"))
        con.commit()
    except Exception:
        con.close()
        temporary.unlink(missing_ok=True)
        raise
    con.close()
    temporary.replace(db_path)
    return db_path

def connect(db_path=DEFAULT_DB):
    db_path = Path(db_path)
    if not db_path.exists():
        build(db_path)
    con = sqlite3.connect(db_path)
    con.row_factory = sqlite3.Row
    return con

if __name__ == "__main__":
    print(build())
