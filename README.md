# Zippto Night Owl

An analysis of the first eight weeks of midnight grocery delivery across four cities. The project combines reproducible SQLite queries, an experiment readout, a Streamlit dashboard and a CFO decision memo.

## Decision

Night delivery averaged **INR -24.36 contribution per order**, versus **INR 94.88** by day. Free delivery increased night orders per assigned user by **14.86%**, while reducing night contribution per assigned user by **INR 19.43**. The order uplift declined over the eight weeks. Keep a limited pilot and test targeted changes before expanding the waiver.

## Deliverables

- [Live Streamlit dashboard](https://zippto-night-owl-sohans21.streamlit.app/)
- [Analysis report](results/zippto_analysis_report.pdf) with the 12 answers and SQL appendix
- [One-page CFO memo](results/cfo_memo.pdf)
- [Answer table](results/answers.md) and [executable queries](sql/answers.sql)
- [City and hour-band economics](results/unit_economics.csv)
- [Quality and experiment results](results/analysis.json)
- [Streamlit app](app.py)

## Run locally

Use Python 3.12. From the repository root, run:

```bash
python -m venv .venv
# Windows PowerShell
.venv\Scripts\Activate.ps1
# macOS/Linux instead: source .venv/bin/activate
python -m pip install -r requirements.txt
python pipeline.py
python analysis.py
python bonus.py
python make_report.py
python -m unittest discover -s tests -v
python -m streamlit run app.py
```

The pipeline downloads the supplied v1.1 ZIP from the brief's public URL and verifies its SHA-256. If the source URL is unavailable, place the original ZIP at `data/zippto_night_owl_v1.1.zip`. The raw archive and generated database are excluded from Git. The database is built in `work/night_owl.sqlite` on first use. Delete that generated database and rerun the pipeline after changing the SQL.

## Deploy the dashboard

The app is deployed on Streamlit Community Cloud from the main branch and `app.py` using Python 3.12. The app builds the database on first startup.

The operating tab filters by city, hour band, launch week and experiment group. For a quick check, select Hyderabad, 00–03 Night, week 1 and free_delivery. The dashboard should show 392 orders, INR 471.07 AOV and INR -59.75 CM per order. Select a city and date for order-level drill-down and CSV export. Repeat rate is the share of customers with at least two orders in the current selection. The experiment tab always shows the full randomized population.

## Definitions and cleaning

- Night is 00:00 inclusive to 04:00 exclusive in IST. Since launch begins 28 September 2026 at 00:00 IST. Launch weeks start on Mondays.
- Deduplicate on order ID, preferring the app record. Cross-system records agree after time-zone conversion and on core financial fields. Exact-row deduplication alone misses 2,569 duplicate IDs.
- Convert Z timestamps from UTC to IST. Use the store dimension for canonical city labels. Exclude tests and cancellations. Attach negative refund rows to their delivered parent by removing the `-R` suffix. Classify refunds using the original order time.
- Gross AOV uses original GMV. Net GMV subtracts linked refunds. Net revenue is 22% of (GMV minus refunds minus discounts), plus the recorded delivery fee. The source records no fee reversal, so fees and discounts remain as recorded.
- Subtract the hourly rider cost, packaging and store-night cost. Charge every enabled store every night since launch. Allocate costs to that store's night orders. If a store has no orders, allocate its cost across the city's night orders for that date. Any city-date with no night orders remains in the separate `unallocated_store_cost` ledger and is included in aggregate Q6 and Q7. This extract has no such dates or idle store-nights.
- For the experiment, the unit is the assigned customer. Include zero-order users for conversion, frequency and margin per assigned user. AOV is a ratio of totals with user-cluster delta-method uncertainty. Other effects use Welch intervals. Weekly comparisons are exploratory. The early/late comparison uses each user's mean weekly orders in weeks 7-8 minus weeks 1-2.

## Results and limitations

The waiver experiment measures free delivery versus the control fee. It cannot identify the causal effect of launching night service, or long-term retention after the waiver ends. Fixed store costs may be committed or avoidable. The report includes a simple four-week forecast and a descriptive comparison of daytime ordering among night users. The latter is subject to selection bias.

## AI judgment

AI helped draft SQL, test checks and report structure. Counts, time-zone normalization, refund links and costs were verified against the source and reconciled with tests. An initial exact-row duplicate hypothesis was wrong. It found 1,133 rows, while order-ID deduplication removed 3,702 because cross-system copies have different representations.

## Source

[Zippto Night Owl v1.1 dataset](https://d2ufls9ug2ki79.cloudfront.net/uploaded/1797833337810-zippto_night_owl_v1.1.zip). The source includes the cost sheet, order rows, dimensions, assignments and business questions. All monetary amounts are INR.
