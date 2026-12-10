"""Build the IEEE-style final report as a .docx (double-column IEEE conference layout).

Every number in this file comes from docs/FINAL_RESULTS.md (which copies
artifacts/fullspan-2023/report.json) or from the cited repository files.

Run: python reports/final/make_figures.py && python reports/final/build_report.py
Writes reports/final/NYC_Taxi_Intelligence_Final_Report.docx (needs python-docx).
"""

import re
from pathlib import Path

from docx import Document
from docx.enum.section import WD_SECTION
from docx.enum.table import WD_TABLE_ALIGNMENT
from docx.enum.text import WD_ALIGN_PARAGRAPH
from docx.oxml import OxmlElement
from docx.oxml.ns import qn
from docx.shared import Inches, Pt

HERE = Path(__file__).resolve().parent
FIG = HERE / "figures"
OUT = HERE / "NYC_Taxi_Intelligence_Final_Report.docx"
REPO = "https://github.com/Timothytran109/DATA226-Taxi-Fare-Prediction-Final"
FONT = "Times New Roman"
COL = 3.45  # usable column width in inches (IEEE: 0.625" side margins, 0.25" gap)

doc = Document()


def page_setup(section):
    section.page_width, section.page_height = Inches(8.5), Inches(11)
    section.left_margin = section.right_margin = Inches(0.625)
    section.top_margin = Inches(0.75)
    section.bottom_margin = Inches(1.0)


def set_columns(section, num):
    sect_pr = section._sectPr
    for old in sect_pr.findall(qn("w:cols")):
        sect_pr.remove(old)
    cols = OxmlElement("w:cols")
    cols.set(qn("w:num"), str(num))
    cols.set(qn("w:space"), "360")  # 0.25 inch
    sect_pr.append(cols)


def new_section(num_cols):
    s = doc.add_section(WD_SECTION.CONTINUOUS)
    page_setup(s)
    set_columns(s, num_cols)
    return s


page_setup(doc.sections[0])
set_columns(doc.sections[0], 1)

normal = doc.styles["Normal"]
normal.font.name = FONT
normal.font.size = Pt(10)
normal.element.rPr.rFonts.set(qn("w:eastAsia"), FONT)
normal.paragraph_format.space_after = Pt(0)
normal.paragraph_format.line_spacing = 1.0

ROMAN = ["I", "II", "III", "IV", "V", "VI", "VII", "VIII", "IX", "X", "XI", "XII", "XIII", "XIV", "XV", "XVI"]
counters = {"h1": 0, "h2": 0, "table": 0, "fig": 0}


def runs(p, text, size=None):
    """Add text with **bold**, *italic* and `code` markup."""
    for part in re.split(r"(\*\*[^*]+\*\*|\*[^*]+\*|`[^`]+`)", text):
        if not part:
            continue
        if part.startswith("**"):
            r = p.add_run(part[2:-2]); r.bold = True
        elif part.startswith("*"):
            r = p.add_run(part[1:-1]); r.italic = True
        elif part.startswith("`"):
            r = p.add_run(part[1:-1]); r.font.name = "Courier New"
            r.font.size = Pt((size or 10) - 1.5)
            continue
        else:
            r = p.add_run(part)
        if size:
            r.font.size = Pt(size)
    return p


def para(text, indent=True, after=2, align=WD_ALIGN_PARAGRAPH.JUSTIFY, size=None):
    p = doc.add_paragraph()
    p.alignment = align
    if indent:
        p.paragraph_format.first_line_indent = Inches(0.15)
    p.paragraph_format.space_after = Pt(after)
    return runs(p, text, size)


def bullet(text):
    p = doc.add_paragraph()
    p.alignment = WD_ALIGN_PARAGRAPH.JUSTIFY
    p.paragraph_format.left_indent = Inches(0.2)
    p.paragraph_format.first_line_indent = Inches(-0.12)
    p.paragraph_format.space_after = Pt(1)
    runs(p, "•  " + text)
    return p


def h1(text, numbered=True):
    if numbered:
        counters["h1"] += 1
        counters["h2"] = 0
        text = f"{ROMAN[counters['h1'] - 1]}. {text}"
    p = doc.add_paragraph()
    p.alignment = WD_ALIGN_PARAGRAPH.CENTER
    p.paragraph_format.space_before = Pt(8)
    p.paragraph_format.space_after = Pt(4)
    p.paragraph_format.keep_with_next = True
    r = p.add_run(text)
    r.font.small_caps = True


def h2(text):
    counters["h2"] += 1
    p = doc.add_paragraph()
    p.paragraph_format.space_before = Pt(4)
    p.paragraph_format.space_after = Pt(2)
    p.paragraph_format.keep_with_next = True
    r = p.add_run(f"{chr(64 + counters['h2'])}. {text}")
    r.italic = True


def shade(cell, hex_fill):
    tc_pr = cell._tc.get_or_add_tcPr()
    shd = OxmlElement("w:shd")
    shd.set(qn("w:val"), "clear")
    shd.set(qn("w:color"), "auto")
    shd.set(qn("w:fill"), hex_fill)
    tc_pr.append(shd)


def cell_margins(table, twips=50):
    tbl_pr = table._tbl.tblPr
    mar = OxmlElement("w:tblCellMar")
    for side in ("left", "right"):
        el = OxmlElement(f"w:{side}")
        el.set(qn("w:w"), str(twips))
        el.set(qn("w:type"), "dxa")
        mar.append(el)
    tbl_pr.append(mar)


def table(title, header, rows, widths, size=7.5, note=None, align=None):
    counters["table"] += 1
    cap = doc.add_paragraph()
    cap.alignment = WD_ALIGN_PARAGRAPH.CENTER
    cap.paragraph_format.space_before = Pt(5)
    cap.paragraph_format.keep_with_next = True
    cap.add_run(f"TABLE {ROMAN[counters['table'] - 1]}").font.size = Pt(8)
    cap2 = doc.add_paragraph()
    cap2.alignment = WD_ALIGN_PARAGRAPH.CENTER
    cap2.paragraph_format.space_after = Pt(2)
    cap2.paragraph_format.keep_with_next = True
    r = cap2.add_run(title)
    r.font.small_caps = True
    r.font.size = Pt(8)
    t = doc.add_table(rows=1, cols=len(header))
    t.style = "Table Grid"
    t.alignment = WD_TABLE_ALIGNMENT.CENTER
    cell_margins(t)
    align = align or ["l"] * len(header)
    for i, text in enumerate(header):
        c = t.rows[0].cells[i]
        c.text = ""
        runs(c.paragraphs[0], f"**{text}**", size)
        shade(c, "E8F1F2")
    for row in rows:
        cells = t.add_row().cells
        for i, text in enumerate(row):
            cells[i].text = ""
            p = cells[i].paragraphs[0]
            runs(p, str(text), size)
            if align[i] == "r":
                p.alignment = WD_ALIGN_PARAGRAPH.RIGHT
            elif align[i] == "c":
                p.alignment = WD_ALIGN_PARAGRAPH.CENTER
    t.autofit = False
    grid = t._tbl.tblGrid
    for i, w in enumerate(widths):
        t.columns[i].width = Inches(w)
        grid.findall(qn("w:gridCol"))[i].set(qn("w:w"), str(int(w * 1440)))
    for row in t.rows:
        for i, w in enumerate(widths):
            row.cells[i].width = Inches(w)
    last = len(t.rows) - 1
    for idx, row in enumerate(t.rows):
        tr_pr = row._tr.get_or_add_trPr()
        cant = OxmlElement("w:cantSplit")
        tr_pr.append(cant)
        if idx < last or note:
            for c in row.cells:
                for cp in c.paragraphs:
                    cp.paragraph_format.keep_with_next = True
    if note:
        n = doc.add_paragraph()
        n.paragraph_format.space_before = Pt(1)
        runs(n, note, 7)
    doc.add_paragraph().paragraph_format.space_after = Pt(0)
    return t


def figure(path, width, caption):
    counters["fig"] += 1
    p = doc.add_paragraph()
    p.alignment = WD_ALIGN_PARAGRAPH.CENTER
    p.paragraph_format.space_before = Pt(4)
    p.paragraph_format.keep_with_next = True
    p.add_run().add_picture(str(path), width=Inches(width))
    c = doc.add_paragraph()
    c.alignment = WD_ALIGN_PARAGRAPH.JUSTIFY
    c.paragraph_format.space_after = Pt(6)
    runs(c, f"Fig. {counters['fig']}.  {caption}", 8)


def equation(text):
    p = doc.add_paragraph()
    p.alignment = WD_ALIGN_PARAGRAPH.CENTER
    p.paragraph_format.space_before = Pt(2)
    p.paragraph_format.space_after = Pt(2)
    p.add_run(text).italic = True


# --------------------------------------------------------------------------- #
# Title block (full width)
# --------------------------------------------------------------------------- #
p = doc.add_paragraph()
p.alignment = WD_ALIGN_PARAGRAPH.CENTER
p.paragraph_format.space_after = Pt(8)
p.add_run("NYC Taxi Intelligence: When Do Trained Models Beat Simple Baselines for Taxi Demand and Fare "
          "Prediction?").font.size = Pt(22)
for text, size, italic, after in (
    ("Timothy Tran and Kaushik Hariharan", 11, False, 0),
    ("DATA 226, Group 6, Fall 2026", 10, True, 0),
    (f"Code repository: {REPO}", 9, False, 10),
):
    p = doc.add_paragraph()
    p.alignment = WD_ALIGN_PARAGRAPH.CENTER
    p.paragraph_format.space_after = Pt(after)
    r = p.add_run(text)
    r.font.size = Pt(size)
    r.italic = italic

new_section(2)

# --------------------------------------------------------------------------- #
# Abstract (first column)
# --------------------------------------------------------------------------- #
p = doc.add_paragraph()
p.alignment = WD_ALIGN_PARAGRAPH.JUSTIFY
p.paragraph_format.space_after = Pt(4)
r = p.add_run("Abstract. ")
r.bold = True
r.italic = True
r.font.size = Pt(9)
runs(p, (
    "**We built an end-to-end big data system on 14 months of NYC Taxi and Limousine Commission (TLC) Yellow Taxi "
    "trip records (44.3 million trips, 6.37 GB decoded in memory) to predict next-hour pickups in each of 263 taxi "
    "zones and the fare of a trip from its pickup and drop-off zones. Apache Spark cleans the data, builds a complete "
    "zone-hour grid and trains Spark MLlib models on all of 2023. We validate on January 2024 and report final "
    "scores on February 2024, a month the models never saw. MLflow tracks the runs, FastAPI serves the models and a "
    "Streamlit dashboard presents them. Our research question was when a trained model actually beats a simple "
    "baseline. For demand, linear regression beat the \"same hour last week\" baseline by 4.9% in mean absolute error "
    "(MAE) on the test month, down from 18.3% on validation. The best model also depended on zone volume: "
    "gradient-boosted trees won in quiet zones but lost badly in the 18 busiest zones, which carry 59.1% of pickups. "
    "For fares, each route's 2023 median fare was 53% more accurate than linear regression ($2.95 vs. $6.33 MAE). "
    "Simple baselines are hard to beat, and only a time-ordered test against them shows what a model really adds.**"
), 9)
p = doc.add_paragraph()
p.alignment = WD_ALIGN_PARAGRAPH.JUSTIFY
p.paragraph_format.space_after = Pt(4)
r = p.add_run("Index Terms. ")
r.bold = True
r.italic = True
r.font.size = Pt(9)
runs(p, "**Apache Spark, MLlib, taxi demand forecasting, fare estimation, forecasting baselines, MLflow, FastAPI.**", 9)

# --------------------------------------------------------------------------- #
h1("Introduction")
para("New York City publishes a record of every yellow taxi trip: when and where it started, where it ended and what "
     "it cost. That is about three million trips a month. With this much history, two practical questions look easy. "
     "Where will taxis be needed in the next hour? And what will a ride cost, when the only things known before the "
     "trip are the pickup zone, the drop-off zone and the time?")
para("**Problem statement.** Given recent pickup counts and the calendar, predict the number of pickups in each of "
     "New York's 263 geographic taxi zones for the next hour. Given a pickup and a drop-off zone, estimate the metered "
     "fare. Both predictions must come from a large public dataset processed with distributed tools, be evaluated on "
     "data from the future, and be served through an API and a lightweight user interface (UI). One caution applies "
     "throughout: recorded pickups measure observed trips, not true demand. A rider who never found a taxi does not "
     "appear in the data.")
para("While building the models we noticed that the more interesting question was not \"how accurate is the model\" "
     "but \"is it better than something trivial.\" An average error of 3.5 pickups sounds fine until you learn that "
     "copying last week's count gets 3.7. Therefore we framed the project around one research question: *when does a "
     "trained model beat a simple baseline for NYC taxi demand and fares, and does the answer depend on how busy a "
     "zone is?* We split it into four parts: the overall demand gain, the gain by zone volume, the fare gain, and "
     "whether a validation gain holds on the test month.")

# --------------------------------------------------------------------------- #
h1("Related Work")
para("Moreira-Matias et al. [8] predicted short-term taxi demand at taxi stands from streaming data by combining "
     "time-varying Poisson and autoregressive integrated moving average (ARIMA) models. Later work moved to deep "
     "learning; for example, Yao et al. [9] combined convolutional and recurrent layers in a multi-view "
     "spatial-temporal network. These papers mostly compare a new model with other learned models. Our focus is more "
     "practical: how much a standard model adds over rules an operator could use without machine learning (ML). "
     "Hyndman and Athanasopoulos [7] describe the seasonal naive forecast, the value from the same point in the "
     "previous season, as a benchmark a method should beat before it is worth using. Our \"same hour last week\" "
     "baseline is exactly that, with a weekly season.")
para("For fares, the best-known public analysis is the 2018 Kaggle NYC Taxi Fare Prediction competition [10], which "
     "used GPS coordinates. Our TLC records give zone IDs instead, and we left out `trip_distance` "
     "because it is only known after the trip. We did not do a systematic literature review, so we do "
     "not claim strict novelty. What we think is different is the combination: a full year of training data, a "
     "time-ordered split, explicit baselines for both tasks, an error breakdown by zone volume, and leakage checks "
     "verified against the data.")

# --------------------------------------------------------------------------- #
h1("Requirements")
para("The course requires data collection and processing, ML model building, deployment, a lightweight frontend and "
     "reproducibility. Table I maps these to functional requirements and to how we met them.")
table("Functional requirements",
      ["ID", "Requirement", "How the system meets it"],
      [["FR1", "Large public dataset with provenance", "14 TLC Parquet files; source manifests and SHA-256 receipts"],
       ["FR2", "Spark cleaning with an audit trail", "Every row kept as accepted or quarantined with a reason code"],
       ["FR3", "Features with no future information", "Backward-only lags; profile and encoders fit on 2023 only"],
       ["FR4", "ML models vs. baselines, time-ordered split", "MLlib linear regression and GBT vs. naive rules"],
       ["FR5", "Prediction API", "FastAPI: forecast, live recompute, fare routes"],
       ["FR6", "Lightweight UI", "Streamlit dashboard, four tabs"],
       ["FR7", "Experiment tracking", "MLflow runs with parameters, metrics, models"]],
      [0.35, 1.35, 1.75])
para("The non-functional requirements were reproducibility (a pinned Docker image and hash-checked lock files, with "
     "reruns giving the same counts and metrics), correctness (unit tests run in continuous integration), "
     "traceability (every reported number traces to the saved `report.json` or a recorded check), and modest hardware "
     "(Spark local mode with two cores and a 3 GB driver heap).")

# --------------------------------------------------------------------------- #
h1("Dataset")
para("We use the NYC TLC Yellow Taxi trip records [1], one Parquet file per month, plus the TLC taxi zone lookup. The "
     "final data covers January 2023 to February 2024 (Table II). From each trip we read `tpep_pickup_datetime`, "
     "`PULocationID`, `DOLocationID` and `fare_amount`. Per the TLC data dictionary [2], `fare_amount` is the "
     "time-and-distance fare from the meter, without tips, tolls, taxes or surcharges.")
para("Size depends on the measure. The 14 files are 0.74 GB of compressed Parquet on disk and 1.19 GB of "
     "uncompressed column chunks. Decoded into memory as Arrow tables, closest to what Spark processes, they are "
     "6.37 GB. The guidelines suggest about 10 GB as a guide, not a hard rule, so we are below it. However, the decoded "
     "data is about twice the 3 GB Spark driver heap we trained with, so Spark's partitioned processing is what makes "
     "the job fit. We chose 14 months to get a full training year plus two unseen months while training in about six "
     "minutes. The pipeline reads any run of contiguous months, but we have not tested a larger run.")
table("Dataset size by period",
      ["Period", "Role", "Raw rows", "Accepted"],
      [["2023 (12 months)", "Train", "38,310,226", "37,922,304"],
       ["Jan. 2024", "Validation", "2,964,624", "2,952,588"],
       ["Feb. 2024", "Test", "3,007,526", "2,996,418"],
       ["**Total**", "", "**44,282,376**", "**43,871,310**"]],
      [1.0, 0.75, 0.85, 0.85], align=["l", "l", "r", "r"])

# --------------------------------------------------------------------------- #
h1("System Architecture")
para("Fig. 1 shows the system. Data flows from the raw TLC files through Spark cleaning and feature building, into "
     "MLlib training, and out through saved artifacts to the API and dashboard.")
new_section(1)
figure(FIG / "system_architecture.png", 6.3,
       "System architecture and data flow. Light boxes are data and processing, beige boxes are modeling and tracking, "
       "dark boxes are serving. The dashed box is future work, not part of the delivered system.")
new_section(2)
para("**Ingestion.** A manifest per month lists the official download URL. Each download gets a receipt with its size "
     "and SHA-256 hash, and raw files are never modified. The zone lookup is checked for unique, non-null IDs before any "
     "join.")
para("**Spark cleaning.** Spark reads each month separately, because January 2023 stores zone IDs as 64-bit integers "
     "and later files use 32-bit. It casts four columns to a common schema and applies the rules in Section VI-B. "
     "Cleaning never deletes a row: a failing row gets a rejection code and stays in the table, so raw, accepted and "
     "quarantined counts always reconcile. Output is Parquet partitioned by source month.")
para("**Features, training and serving.** Accepted trips feed a fare dataset and a complete zone-by-hour demand grid. "
     "One Spark job (`fullspan_train.py`) trains every model on 2023, scores January and February 2024, and saves "
     "the fitted pipelines, route medians, predictions and a `report.json` with every count and metric. A separate "
     "script logs these to MLflow without retraining. FastAPI loads the saved artifacts and never trains, and the "
     "Streamlit dashboard talks only to the API.")

# --------------------------------------------------------------------------- #
h1("Specifications")
h2("Technology Stack")
table("Software components",
      ["Component", "Technology", "Version"],
      [["Processing and ML", "PySpark and Spark MLlib [3], [4]", "3.5.6"],
       ["Runtime", "Python; Java 17 (Temurin) for Spark", "3.12"],
       ["Tracking", "MLflow [5]", "3.18.0"],
       ["API", "FastAPI [11]; Uvicorn", "0.165.0; 0.55.0"],
       ["UI", "Streamlit [12]", "1.68.0"],
       ["Environment", "Docker, Compose [13]; hash-checked locks", "n/a"],
       ["CI", "GitHub Actions (unit tests)", "n/a"],
       ["Prototype only", "Kafka, Spark Structured Streaming", "7.8.0"]],
      [0.95, 1.75, 0.75])

h2("Cleaning and Validation Rules")
para("A trip is eligible only if it passes four pickup rules, checked in order; the first failure sets the code "
     "(Table IV). A zone is geographic if its borough is Bronx, Brooklyn, EWR, Manhattan, Queens or Staten Island. "
     "We do not remove duplicates: TLC data has no trip ID, and two real trips can look identical.")
table("Pickup rules and quarantine counts",
      ["Rejection code", "Rule", "Rows"],
      [["PICKUP_TIMESTAMP_MISSING", "Pickup time is null", "0"],
       ["PICKUP_OUTSIDE_MONTH", "Pickup outside the file's month", "763"],
       ["PICKUP_ZONE_MISSING", "Pickup zone is null", "0"],
       ["PICKUP_ZONE_NON_GEOGRAPHIC", "Not a geographic zone", "410,303"],
       ["**Total quarantined**", "", "**411,066**"]],
      [1.8, 1.15, 0.5], size=7, align=["l", "l", "r"])

h2("Table Structures")
para("Tables V to IX give every table's fields, types and constraints. PK is the primary key (the grain) and FK a "
     "reference to the zone lookup. Parquet does not enforce constraints, so the pipeline code enforces them and the "
     "tests and leakage audit check them.")
table("Source tables: TLC trips and zone lookup",
      ["Field", "Type", "Constraints / notes"],
      [["**TLC trip record**", "", "Raw values not trusted"],
       ["tpep_pickup_datetime", "timestamp", "May be null or off-month"],
       ["PULocationID, DOLocationID", "int64/int32", "Zone IDs; FK; cast to int"],
       ["fare_amount", "double", "USD; may be <= 0 or null"],
       ["**taxi_zone_lookup**", "", ""],
       ["LocationID", "int", "PK; not null; unique"],
       ["Borough, Zone, service_zone", "string", "Borough decides geographic"],
       ["geographic (derived)", "boolean", "True for 263 zones"]],
      [1.35, 0.7, 1.4])
table("clean_trips (Parquet, partitioned by month)",
      ["Field", "Type", "Constraints / notes"],
      [["pickup_time", "timestamp_ntz", "Wall clock; inside month if accepted"],
       ["pu", "int", "FK; geographic if accepted"],
       ["do", "int", "FK; nullable"],
       ["fare", "double", "USD as recorded"],
       ["rejection", "string", "Null = accepted; else a Table IV code"],
       ["source_month", "string", "Partition key, YYYY-MM"]],
      [0.85, 0.85, 1.75],
      note="One row per raw trip (44,282,376); no PK (source has no trip ID).")
table("Fare rows (built from accepted trips)",
      ["Field", "Type", "Constraints / notes"],
      [["pickup_time", "timestamp_ntz", "Decides the train/val./test split"],
       ["pickup_zone_id", "int", "FK; geographic"],
       ["dropoff_zone_id", "int", "FK; must be geographic"],
       ["fare_amount", "double", "Target; finite, > 0"],
       ["pickup_day_of_week", "double", "1 to 7 (1 = Sunday)"],
       ["pickup_hour", "double", "0 to 23"],
       ["pickup_day_of_month", "double", "1 to 31"]],
      [1.15, 0.85, 1.45],
      note="Rows: 37,292,788 train; 2,895,346 validation; 2,937,684 test.")
table("Zone-hour demand grid",
      ["Field", "Type", "Constraints / notes"],
      [["zone_id", "int", "PK part; FK; geographic"],
       ["hour_idx", "long", "PK part; epoch hour"],
       ["target_hour", "timestamp_ntz", "Hour being predicted"],
       ["pickups", "double", "Target; >= 0; empty hour = 0"],
       ["lag_1h, lag_24h, lag_168h", "double", "Count k hours earlier; null rows dropped"],
       ["hour_of_day, day_of_week", "int", "0 to 23; 0 to 6 (0 = Sunday)"],
       ["zone_hour_mean", "double", ">= 0; from 2023 hours only"]],
      [1.3, 0.8, 1.35],
      note="263 zones x 10,200 hours = 2,682,600 rows; 2,259,696 train rows (from 2023-01-08).")
table("Saved outputs",
      ["Field", "Type", "Constraints / notes"],
      [["**route-medians.json**", "", "44,282 routes; 2023 only"],
       ["pickup, dropoff zone", "int", "PK (route); FK"],
       ["route_median_usd", "double", "> 0; approximate median"],
       ["overall median", "double", "$13.50 fallback"],
       ["**demand/predictions**", "", "378,720 rows (2024)"],
       ["zone_id, target_hour", "int, ts", "PK"],
       ["actual_pickups", "double", ">= 0"],
       ["weekly_baseline_pred", "double", "= lag_168h"],
       ["previous_hour_pred", "double", "= lag_1h"],
       ["linear_regression_pred, gbt_pred", "double", "Clipped at 0"]],
      [1.55, 0.6, 1.3])
para("`live-model.json` stores the linear weights and 2023 profile, so the API recomputes forecasts without Spark.")

h2("Models")
para("The weekly baseline copies the count from the same hour one week earlier and the previous-hour baseline the count "
     "from one hour earlier. The fare route median is the 2023 median fare per (pickup, drop-off) pair: a lookup rule, "
     "not a trained model, but a strong competitor (Table X).")
table("Models and hyperparameters",
      ["Model", "Inputs", "Hyperparameters"],
      [["Demand: weekly baseline", "lag_168h", "None"],
       ["Demand: previous hour", "lag_1h", "None"],
       ["Demand: linear regression (served)", "3 lags, zone_hour_mean; one-hot hour, weekday", "maxIter 50, regParam 0.01"],
       ["Demand: GBT [6]", "Same six features, raw", "40 trees, depth 6, step 0.1, maxBins 32"],
       ["Fare: route median (served)", "Pickup, drop-off zone", "Overall median fallback"],
       ["Fare: linear regression", "One-hot zones; weekday, hour, day of month", "maxIter 30, regParam 0.1"]],
      [1.2, 1.25, 1.0], size=7)

h2("Evaluation Protocol")
para("We train on all of 2023, validate on January 2024 to compare models, and test on February 2024 for the final "
     "scores. A random split would leak information, because neighboring hours in one zone are highly correlated. "
     "We report mean absolute error (MAE) and root mean squared error (RMSE):")
equation("MAE = (1/n) Σ |yᵢ − ŷᵢ|,    RMSE = √( (1/n) Σ (yᵢ − ŷᵢ)² )")
para("where yᵢ is the actual value, ŷᵢ the prediction and n the number of rows. MAE is the average miss in natural "
     "units; RMSE punishes large misses more. Everything that learns from data is fit on 2023 only, and every lag "
     "looks backward. We verified this on the data: all 44,282 route medians match a 2023-only recompute (only 33,234 "
     "match one that includes 2024), and every lag in the 2.68 million grid rows equals the count exactly k hours "
     "earlier.")

h2("API and Dashboard")
table("FastAPI routes (port 8010)",
      ["Route", "Input", "Output"],
      [["GET /fullspan/summary", "None", "Counts, splits, all metrics"],
       ["GET /fullspan/zones", "None", "Zone IDs and names"],
       ["GET /fullspan/demand/forecast", "zone_id, target_hour", "Saved prediction and actual"],
       ["GET /fullspan/demand/day", "zone_id, day", "Hourly actual vs. models"],
       ["GET /fullspan/demand/profile", "zone_id", "2023 hourly profile"],
       ["GET /fullspan/demand/live", "zone_id, target_hour, lags >= 0", "Recomputed forecast"],
       ["POST /fullspan/fare/estimate", "Two zone IDs (int > 0)", "Fare in USD"],
       ["GET /health, /docs", "None", "Status; API docs"]],
      [1.45, 1.05, 0.95], size=7)
para("Inputs are validated by FastAPI and Pydantic, and an unknown zone returns HTTP 422. The Streamlit dashboard has "
     "four tabs: **Demand forecast** (actual vs. predicted vs. baseline for a zone and day in February 2024), **Live "
     "prediction** (edit recent counts and recompute), **Fare estimate** and **Model scorecard**.")

h2("Reproducibility and Team Process")
para("Spark runs in a Docker image built on digest-pinned Python 3.12 and Java 17 images, with dependencies from seven "
     "hash-checked lock files. MLflow logged a fare run (49 parameters, 8 metrics) and a demand run (61 parameters, 16 "
     "metrics) with models and predictions attached. The unit suite has 22 test files (84 tests passed in the last "
     "recorded full run), and GitHub Actions runs it on every pull request. We worked through 13 pull requests [14], "
     "all merged, with written task worklogs and 14 recorded decisions instead of GitHub issues. We used AI coding "
     "assistants; a shared `AGENTS.md` requires each to record the checks it actually ran and never report a result "
     "it did not reproduce.")

# --------------------------------------------------------------------------- #
h1("Results")
h2("Data Processing")
para("Spark accepted 43,871,310 of 44,282,376 trips (99.07%). The 411,066 quarantined trips failed for only two "
     "reasons (Table IV). The quarantine rate fell from 1.36% in January 2023 to 0.37% in February 2024, because fewer "
     "trips were recorded with a non-geographic pickup zone. The whole training run took 380.4 seconds in local mode "
     "with two cores.")

h2("Demand: Overall")
table("Demand results, pickups per zone-hour",
      ["Model", "Val. MAE", "Val. RMSE", "Test MAE", "Test RMSE"],
      [["Weekly baseline", "4.177", "15.823", "3.680", "12.914"],
       ["Previous hour", "4.137", "14.187", "4.494", "15.291"],
       ["**Linear (served)**", "**3.413**", "10.967", "**3.499**", "10.991"],
       ["GBT", "3.548", "13.838", "3.768", "14.696"]],
      [1.05, 0.6, 0.6, 0.6, 0.6], align=["l", "r", "r", "r", "r"],
      note="Val.: 195,672 zone-hours (263 x 744). Test: 183,048 (263 x 696). Lower is better.")
para("Linear regression had the lowest MAE and RMSE on both months, so it is served. On test it beats the weekly "
     "baseline by 0.181 pickups per zone-hour, a 4.9% reduction: real, but small. GBT beat both baselines on "
     "validation but fell behind the weekly baseline on test. The GBT feature importances show why the baselines are "
     "strong: `lag_1h` carries 0.754 and `lag_168h` 0.113. Almost all the signal is in the recent counts the "
     "baselines already use, so a model can only add a correction on top of them.")

h2("Demand: By Zone Volume")
para("The overall MAE hides big differences between zones. Table XIII and Fig. 2 group zones by mean pickups per hour "
     "in February 2024.")
table("Demand test MAE by zone volume",
      ["Pickups/hour", "Zones", "Share", "Weekly", "Linear", "GBT"],
      [["< 1", "178", "1.1%", "0.336", "0.612", "**0.300**"],
       ["1 to 10", "34", "2.3%", "1.928", "1.753", "**1.623**"],
       ["10 to 50", "18", "11.8%", "7.916", "**6.564**", "6.788"],
       ["50 to 100", "15", "25.7%", "15.718", "13.663", "**13.506**"],
       [">= 100", "18", "59.1%", "25.793", "**23.817**", "30.974"]],
      [0.75, 0.45, 0.5, 0.6, 0.6, 0.55], align=["l", "r", "r", "r", "r", "r"])
figure(FIG / "zone_volume_mae.png", COL,
       "Test MAE of each model divided by the weekly baseline's MAE in the same zone group; below 1.00 beats the "
       "baseline. Linear regression loses in the quietest zones and GBT is 20% worse in the busiest ones.")
para("GBT wins three of the five groups, including both quiet ones, but those hold little traffic. Linear regression "
     "is worse than the baseline in the 178 quietest zones (0.612 vs. 0.336): with shared intercept and calendar "
     "weights it predicts a small positive count where the answer is usually zero. In the 18 busiest zones, with "
     "59.1% of pickups, GBT is 20% worse than the baseline, and because errors there are largest, those zones decide "
     "the overall ranking.")
para("The GBT result is not a bug; feature order, training rows and parameters all checked out. Spark's default "
     "`maxBins` of 32 allows only about 30 split points per feature. The highest learned split on `lag_1h` is 166.5, "
     "while its 99th percentile in training is 262 and its maximum 1,106, so the trees cannot tell 200 recent pickups "
     "from 800. GBT never predicted above 525.4 on test although the actual maximum was 846, and in the 1,249 "
     "zone-hours above 300 pickups it under-predicted by 101.7 on average, vs. 36.7 for linear regression. We did "
     "not tune it after seeing the test month.")

h2("Fare")
table("Fare results, USD per trip",
      ["Model", "Val. MAE", "Val. RMSE", "Test MAE", "Test RMSE"],
      [["**Route median**", "**2.922**", "6.526", "**2.952**", "8.652"],
       ["Linear regr.", "6.372", "9.822", "6.333", "11.266"]],
      [1.05, 0.6, 0.6, 0.6, 0.6], align=["l", "r", "r", "r", "r"],
      note="Val.: 2,895,346 trips. Test: 2,937,684 trips. 2023 overall median: $13.50.")
para("The lookup rule won clearly: $2.95 average miss vs. $6.33 for linear regression, 53% lower. Our explanation, "
     "not tested directly, is that the linear model adds one pickup-zone weight and one drop-off-zone weight, so it "
     "cannot represent a specific route. Midtown to JFK and Midtown to the next block share a pickup weight. The "
     "route median stores one number for each of the 44,282 routes, so it captures that interaction directly. The "
     "test RMSE ($8.65) is almost three times the MAE, so a few trips have very large errors, likely from traffic "
     "delays and flat-fare trips that two zone IDs cannot reveal.")

h2("Validation vs. Test")
para("Both months picked the same winners. However, the demand gain shrank from 18.3% on validation to 4.9% on test. "
     "The model barely changed (3.413 to 3.499); the baseline improved from 4.177 to 3.680. A likely reason, which we "
     "have not isolated, is that early January follows the holidays, so \"last week\" is a poor guide there. The lesson "
     "is that one validation month can make a model look much better than it is. The serving code was also written "
     "after test results existed, but choosing by validation MAE alone gives the same models, so the test numbers "
     "are not inflated by that choice.")

h2("Deployment and Reproducibility")
para("The live route recomputes the linear forecast from exported weights. Over all 378,720 January and February "
     "zone-hours it matches Spark within 2.27 × 10⁻¹³, and the export refuses to write if any difference exceeds "
     "10⁻⁶. In the demo, raising one zone's previous-hour count from 622 to 800 moves the forecast from 571 to 653. "
     "A clean Docker rerun from the same raw files took 458.6 s and reproduced every count exactly; the largest "
     "difference across the 24 MAE and RMSE values was 3.55 × 10⁻¹⁵.")

# --------------------------------------------------------------------------- #
h1("Discussion and Limitations")
para("We expected trained models, especially boosted trees, to beat simple rules by a wide margin. Instead the best "
     "demand model is a linear regression that slightly corrects last week's count, and the best fare estimator is a "
     "lookup table. We think that is a useful result: it shows where the signal is (recent and weekly counts; the "
     "specific route), and it tells an operator that a cheap rule already captures most of the value. Limitations:")
bullet("**Observed pickups are not demand.** Riders who found no taxi, or used ride-hailing, are invisible.")
bullet("**One test month.** Results moved a lot between months; a rolling evaluation would be more reliable.")
bullet("**Size and scale.** 6.37 GB decoded is below the suggested 10 GB, and we ran only in Spark local mode.")
bullet("**Untuned GBT** and **metered fare only** (no tips, tolls or surcharges).")
bullet("**Local MLflow store.** Teammates must re-log the runs to see them.")

# --------------------------------------------------------------------------- #
h1("Future Work")
para("First, fix the GBT limit with a higher `maxBins`, log-scaled counts or a separate busy-zone model; Table XIII "
     "suggests a hybrid (GBT for quiet zones, linear for busy ones) is worth testing on a new month. Second, add "
     "holiday, weather and event features. Third, evaluate a route and hour-of-day fare median, which beat the plain "
     "route median in an earlier February 2024 experiment ($2.908 vs. $3.057). On the systems side, we have a working "
     "January 2024 prototype that replays trips through Kafka and Spark Structured Streaming into a frozen model; "
     "connecting it to the final models and dashboard is future work, as are scheduled retraining and a larger, "
     "multi-year run on a real cluster.")

# --------------------------------------------------------------------------- #
h1("Conclusion")
para("We built a reproducible big data pipeline on 44.3 million NYC taxi trips: auditable Spark cleaning, MLlib "
     "training on a strict time-ordered split, MLflow tracking, a FastAPI service and a Streamlit dashboard, in Docker "
     "and tested in CI. Does a trained model beat a simple baseline? For demand, a little and not everywhere: linear "
     "regression beats last week's count by 4.9% on the unseen month, boosted trees win only in quiet zones, and most "
     "of the 18.3% validation gain did not survive. For fares, not yet: the route median beats linear regression by "
     "53%. A fair baseline and an honest chronological test are what make a model's accuracy meaningful.")

h1("Team Contributions", numbered=False)
table("Contributions",
      ["Member", "Main contributions"],
      [["Timothy Tran", "Ingestion and manifests; Spark cleaning, validation and features; Docker and pipeline "
                        "infrastructure; CI"],
       ["Kaushik Hariharan", "Demand modeling; 14-month training run; MLflow; FastAPI serving and live prediction"],
       ["Shared", "Fare features, models and evaluation; Streamlit dashboard; presentation and report"]],
      [0.9, 2.55])

h1("References", numbered=False)
refs = [
    "NYC Taxi and Limousine Commission, \"TLC trip record data.\" [Online]. Available: "
    "https://www.nyc.gov/site/tlc/about/tlc-trip-record-data.page (accessed Dec. 1, 2026).",
    "NYC Taxi and Limousine Commission, \"Data dictionary: Yellow taxi trip records.\" [Online]. Available: "
    "https://www.nyc.gov/site/tlc/about/tlc-trip-record-data.page",
    "M. Zaharia et al., \"Apache Spark: A unified engine for big data processing,\" *Commun. ACM*, vol. 59, no. 11, "
    "pp. 56–65, Nov. 2016.",
    "X. Meng et al., \"MLlib: Machine learning in Apache Spark,\" *J. Mach. Learn. Res.*, vol. 17, no. 34, pp. 1–7, 2016.",
    "M. Zaharia et al., \"Accelerating the machine learning lifecycle with MLflow,\" *IEEE Data Eng. Bull.*, vol. 41, "
    "no. 4, pp. 39–45, 2018.",
    "J. H. Friedman, \"Greedy function approximation: A gradient boosting machine,\" *Ann. Statist.*, vol. 29, no. 5, "
    "pp. 1189–1232, 2001.",
    "R. J. Hyndman and G. Athanasopoulos, *Forecasting: Principles and Practice*, 3rd ed. Melbourne, Australia: "
    "OTexts, 2021. [Online]. Available: https://otexts.com/fpp3/",
    "L. Moreira-Matias et al., \"Predicting taxi-passenger demand using streaming data,\" *IEEE Trans. Intell. Transp. "
    "Syst.*, vol. 14, no. 3, pp. 1393–1402, Sep. 2013, doi: 10.1109/TITS.2013.2262376.",
    "H. Yao et al., \"Deep multi-view spatial-temporal network for taxi demand prediction,\" in *Proc. AAAI Conf. "
    "Artif. Intell.*, vol. 32, no. 1, 2018, pp. 2588–2595.",
    "Kaggle, \"New York City Taxi Fare Prediction,\" 2018. [Online]. Available: "
    "https://www.kaggle.com/c/new-york-city-taxi-fare-prediction",
    "FastAPI documentation. [Online]. Available: https://fastapi.tiangolo.com",
    "Streamlit documentation. [Online]. Available: https://docs.streamlit.io",
    "Docker documentation. [Online]. Available: https://docs.docker.com",
    f"T. Tran and K. Hariharan, \"NYC Taxi Intelligence,\" GitHub repository, 2026. [Online]. Available: {REPO}",
]
for i, ref in enumerate(refs, 1):
    p = doc.add_paragraph()
    p.alignment = WD_ALIGN_PARAGRAPH.LEFT
    p.paragraph_format.left_indent = Inches(0.3)
    p.paragraph_format.first_line_indent = Inches(-0.3)
    p.paragraph_format.space_after = Pt(1)
    p.paragraph_format.tab_stops.add_tab_stop(Inches(0.3))
    runs(p, f"[{i}]\t{ref}", 7.5)

doc.save(OUT)
print("wrote", OUT)
