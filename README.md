# Retail sales, in SQL

Sixty SKUs, 73 days of a distributor's own anonymised exports, loaded into a small star schema, and asked the questions a buyer actually asks: what moved, when does the week peak, what needs reordering, and where is the catalogue concentrated.

![The dashboard](docs/dashboard.png)

The dashboard is one self-contained HTML file with the SQL printed under every chart. A number nobody can trace back to a query is a number nobody should trust.

## Data

Four files in `data/`, exported from the same business the forecasting project uses:

| File | Rows | What it is |
| --- | --- | --- |
| `daily_units.csv` | 4,380 | units sold per SKU per day, 2026-10-01 → 2026-12-12 |
| `purchase_units.csv` | 315 | units received per SKU per day |
| `items.csv` | 60 | SKU, category, unit, reorder level, on-hand, lifetime totals |

No prices, customer names, supplier names or invoice numbers: this is units only, which is what makes it safe to publish.

## The schema

```
dim_date ──┐            ┌── dim_item
date_key   │            │   item_key, sku, category, unit,
year/month │            │   reorder_level, on_hand
weekday    │            │
           ├─ fact_sales (date_key, item_key, units)
           └─ fact_purchases (date_key, item_key, units)
```

`fact_sales` is built from a date spine, so a day with no sale is a real zero rather than a missing row. That matters: average daily units and days-of-cover are both wrong if the zeros are missing, and the original exports only list days that sold.

Three views sit on top: `v_daily_item` (facts with dimensions), `v_item_stats` (velocity, spread, safety stock, reorder point, days of cover, stock status) and `v_abc` (cumulative share and A/B/C class). The queries and the dashboard both read the views, so they cannot disagree about what "low stock" means.

## The queries

| File | Question it answers | SQL it shows off |
| --- | --- | --- |
| `01_monthly_units.sql` | units per month, and the month-over-month change | `LAG` window over an aggregate |
| `02_weekday_pattern.sql` | which days carry the week | share of total in the same query |
| `03_reorder_risk.sql` | what to reorder, worst cover first | CTE + a computed threshold, sorted with nulls last |
| `04_abc_classification.sql` | how concentrated the catalogue is | `ROW_NUMBER` and a running `SUM` over it |
| `05_top_items.sql` | the top twelve and their running share | `RANK` plus a windowed cumulative total |
| `06_purchase_coverage.sql` | did purchases cover sales, by month and category | `LEFT JOIN` on a pre-aggregated subquery |

The reorder point is the textbook one: average daily demand over the lead time, plus a safety buffer of 1.65 standard deviations scaled by the square root of the lead time. Lead time is assumed at 7 days and the multiplier is 1.65 (95% service level); both are constants at the top of the view, so changing them changes every number that depends on them in one place.

## What the data says

- **20,672 units over 73 days.** October and November run 9,152 and 8,275; December shows 3,246 because the export stops on the 12th, not because demand fell.
- **Friday is nearly dead (133 units) and Saturday is the peak (4,578).** A delivery schedule that treats the week as flat is stocking the wrong days.
- **31 SKUs (52% of the catalogue) carry 79.6% of the units.** Class B adds 15% and class C, 11 SKUs, adds 5.4%. Purchasing attention belongs in the first 31.
- **35 of the 47 SKUs with a stock figure sit below their reorder point**, and **13 SKUs have no stock figure at all** (`on_hand` is zero because the export does not report it). The second number is the interesting one: the business cannot answer "what do I reorder" for a fifth of its catalogue, which is exactly the gap the forecasting project fills with a demand model.
- Only **5 of 60 SKUs** have a reorder level set. The column exists and is empty, so any process that reads it is reading zeros.

## Run it

```bash
python scripts/build_db.py      # builds retail.db from data/*.csv
python scripts/report.py        # runs every query, writes reports/*.csv and docs/index.html
open docs/index.html
```

Ad-hoc queries against the same warehouse:

```bash
sqlite3 retail.db "SELECT * FROM v_item_stats WHERE stock_status = 'reorder now' ORDER BY days_of_cover LIMIT 10;"
```

`reports/` holds one CSV per query, regenerated on every run, so the numbers in the dashboard are also the numbers you can hand to someone in Excel.

## Why SQLite, and what about Power BI

SQLite is the right size for this: one file, no server, and the SQL is standard enough that it moves to Postgres or a warehouse unchanged (the only dialect-specific parts are `printf` for the month label and the `SQRT` identity used in place of `stddev`).

Power BI would be the natural next step for a team that already lives in it, and the queries are written to drop straight into a Power BI model. It is not included here because Power BI Desktop is Windows-only and the service needs a licence, so shipping a `.pbix` I could not open would be worse than shipping the SQL that generates the same page.

## Limitations

- **No prices.** The export has units only, so this is a volume analysis, not a revenue one. ABC on units ranks items differently from ABC on margin.
- **73 days.** Two full months plus twelve days. Any seasonal claim beyond "Friday is quiet" is not supported by this window.
- **The reorder point is a textbook formula**, not a validated policy: lead time is assumed, not measured, and the service level is a constant.
- **`on_hand` is unreliable.** Thirteen SKUs report zero because the field is not maintained, not because the shelf is empty, and the dashboard says so instead of reporting thirteen emergencies.

## How to explain this in an interview

- "I took the distributor's exports, loaded them into a star schema in SQLite, and wrote six queries that answer the buyer's questions: velocity, weekday pattern, reorder risk, concentration, top items, and whether purchases covered sales."
- "The grain matters more than the tooling. The exports only list days that sold, so a naive average overstates daily demand. I build the fact table from a date spine so a zero-sale day is a row with zero, and then every average and every days-of-cover figure is right."
- "The reorder point is demand over the lead time plus a safety buffer, and it lives in one view. The dashboard, the CSV exports and any ad-hoc query all read the same view, so they cannot drift."
- "The finding I would lead with is not the ranking: it is that 13 of 60 SKUs have no stock figure and 55 have no reorder level. The business is buying from memory, and that is the problem the numbers expose."

## بالعربي

**تحليل مبيعات بالـSQL على بيانات توزيع حقيقية (مجهولة الهوية):** 60 صنف و73 يوم، محمّلة في قاعدة SQLite بمخطط نجمي (جدولا أبعاد وجدولا حقائق)، وست استعلامات تجيب على أسئلة المشتريات: المبيعات الشهرية، نمط أيام الأسبوع، الأصناف اللي محتاجة طلب، تركيز الكتالوج (ABC)، أفضل الأصناف، وهل المشتريات غطّت المبيعات.

أهم النتائج:

- 20,672 وحدة في 73 يوم. الجمعة شبه ميتة (133 وحدة) والسبت الأعلى (4,578).
- 31 صنف (52% من الكتالوج) بيمثلوا 79.6% من الحركة.
- 13 صنف من 60 مالهمش رصيد مخزون مسجّل، و55 صنف مستوى إعادة الطلب بتاعهم صفر. يعني الشراء بيتعمل بالخبرة مش بالنظام، وده بالظبط الفراغ اللي المشروع التاني (توقع المبيعات) بيحاول يغطيه.

الاستعلامات كلها في مجلد `sql/`، والـREADME فيه شرح كل واحد، والداشبورد صفحة HTML واحدة مستقلة فيها الاستعلام اللي ورا كل رقم.

## License

MIT, see [LICENSE](LICENSE).
