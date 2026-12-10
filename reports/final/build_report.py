"""Build the IEEE-style final report as a .docx (single-column IEEE layout).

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
from docx.shared import Inches, Pt, RGBColor

HERE = Path(__file__).resolve().parent
FIG = HERE / "figures"
OUT = HERE / "NYC_Taxi_Intelligence_Final_Report.docx"
REPO = "https://github.com/Timothytran109/DATA226-Taxi-Fare-Prediction-Final"
FONT = "Times New Roman"

doc = Document()
sec = doc.sections[0]
sec.page_width, sec.page_height = Inches(8.5), Inches(11)
for side in ("left_margin", "right_margin", "top_margin", "bottom_margin"):
    setattr(sec, side, Inches(0.9))

normal = doc.styles["Normal"]
normal.font.name = FONT
normal.font.size = Pt(10)
normal.element.rPr.rFonts.set(qn("w:eastAsia"), FONT)
normal.paragraph_format.space_after = Pt(0)
normal.paragraph_format.line_spacing = 1.1

ROMAN = ["I", "II", "III", "IV", "V", "VI", "VII", "VIII", "IX", "X", "XI", "XII", "XIII", "XIV", "XV", "XVI", "XVII"]
counters = {"h1": 0, "h2": 0, "table": 0, "fig": 0}


def runs(p, text, size=None, color=None):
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
            r.font.size = Pt((size or 10) - 1)
            continue
        else:
            r = p.add_run(part)
        if size:
            r.font.size = Pt(size)
        if color:
            r.font.color.rgb = color
    return p


def para(text, indent=True, after=4, align=WD_ALIGN_PARAGRAPH.JUSTIFY, size=None):
    p = doc.add_paragraph()
    p.alignment = align
    if indent:
        p.paragraph_format.first_line_indent = Inches(0.2)
    p.paragraph_format.space_after = Pt(after)
    return runs(p, text, size)


def bullet(text, label=None):
    p = doc.add_paragraph()
    p.alignment = WD_ALIGN_PARAGRAPH.JUSTIFY
    p.paragraph_format.left_indent = Inches(0.35)
    p.paragraph_format.first_line_indent = Inches(-0.2)
    p.paragraph_format.space_after = Pt(2)
    runs(p, f"{label or '•'}\t" + text)
    p.paragraph_format.tab_stops.add_tab_stop(Inches(0.35))
    return p


def small_caps(run):
    run.font.small_caps = True


def h1(text):
    counters["h1"] += 1
    counters["h2"] = 0
    p = doc.add_paragraph()
    p.alignment = WD_ALIGN_PARAGRAPH.CENTER
    p.paragraph_format.space_before = Pt(10)
    p.paragraph_format.space_after = Pt(5)
    p.paragraph_format.keep_with_next = True
    r = p.add_run(f"{ROMAN[counters['h1'] - 1]}. {text}")
    small_caps(r)
    r.font.size = Pt(10)


def h1_plain(text):
    p = doc.add_paragraph()
    p.alignment = WD_ALIGN_PARAGRAPH.CENTER
    p.paragraph_format.space_before = Pt(10)
    p.paragraph_format.space_after = Pt(5)
    p.paragraph_format.keep_with_next = True
    r = p.add_run(text)
    small_caps(r)


def h2(text):
    counters["h2"] += 1
    p = doc.add_paragraph()
    p.paragraph_format.space_before = Pt(6)
    p.paragraph_format.space_after = Pt(3)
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


def table(title, header, rows, widths, size=8.5, note=None, align=None):
    counters["table"] += 1
    cap = doc.add_paragraph()
    cap.alignment = WD_ALIGN_PARAGRAPH.CENTER
    cap.paragraph_format.space_before = Pt(6)
    cap.paragraph_format.keep_with_next = True
    cap.add_run(f"TABLE {ROMAN[counters['table'] - 1]}").font.size = Pt(8)
    cap2 = doc.add_paragraph()
    cap2.alignment = WD_ALIGN_PARAGRAPH.CENTER
    cap2.paragraph_format.space_after = Pt(3)
    cap2.paragraph_format.keep_with_next = True
    r = cap2.add_run(title)
    small_caps(r)
    r.font.size = Pt(8)
    t = doc.add_table(rows=1, cols=len(header))
    t.style = "Table Grid"
    t.alignment = WD_TABLE_ALIGNMENT.CENTER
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
    if note:
        n = doc.add_paragraph()
        n.paragraph_format.space_before = Pt(2)
        runs(n, note, 8)
    doc.add_paragraph().paragraph_format.space_after = Pt(2)
    return t


def figure(path, width, caption):
    counters["fig"] += 1
    p = doc.add_paragraph()
    p.alignment = WD_ALIGN_PARAGRAPH.CENTER
    p.paragraph_format.space_before = Pt(6)
    p.paragraph_format.keep_with_next = True
    p.add_run().add_picture(str(path), width=Inches(width))
    c = doc.add_paragraph()
    c.alignment = WD_ALIGN_PARAGRAPH.JUSTIFY
    c.paragraph_format.space_after = Pt(8)
    runs(c, f"Fig. {counters['fig']}.  {caption}", 8)


def equation(text):
    p = doc.add_paragraph()
    p.alignment = WD_ALIGN_PARAGRAPH.CENTER
    p.paragraph_format.space_after = Pt(4)
    r = p.add_run(text)
    r.italic = True


# --------------------------------------------------------------------------- #
# Title block
# --------------------------------------------------------------------------- #
p = doc.add_paragraph()
p.alignment = WD_ALIGN_PARAGRAPH.CENTER
p.paragraph_format.space_after = Pt(10)
r = p.add_run("NYC Taxi Intelligence: When Do Trained Models Beat Simple Baselines for Taxi Demand and Fare Prediction?")
r.font.size = Pt(22)

p = doc.add_paragraph()
p.alignment = WD_ALIGN_PARAGRAPH.CENTER
r = p.add_run("Timothy Tran and Kaushik Hariharan")
r.font.size = Pt(11)
p = doc.add_paragraph()
p.alignment = WD_ALIGN_PARAGRAPH.CENTER
r = p.add_run("DATA 226, Group 6, Fall 2026")
r.italic = True
r.font.size = Pt(10)
p = doc.add_paragraph()
p.alignment = WD_ALIGN_PARAGRAPH.CENTER
p.paragraph_format.space_after = Pt(12)
r = p.add_run(f"Code repository: {REPO}")
r.font.size = Pt(9)

p = doc.add_paragraph()
p.alignment = WD_ALIGN_PARAGRAPH.JUSTIFY
p.paragraph_format.space_after = Pt(6)
r = p.add_run("Abstract. ")
r.bold = True
r.italic = True
r.font.size = Pt(9)
runs(p, (
    "**We built an end-to-end big data system on 14 months of New York City Taxi and Limousine Commission (TLC) "
    "Yellow Taxi trip records (44.3 million trips, 6.37 GB decoded in memory) to answer two questions: how many "
    "pickups each of 263 taxi zones will get in the next hour, and what a trip will cost given where it starts and "
    "ends. Apache Spark cleans the data, builds a complete zone-hour demand grid and trains Spark MLlib models on all "
    "of 2023. We validate on January 2024 and report final scores on February 2024, a month the models never saw. "
    "MLflow records both training runs, FastAPI serves the chosen models and a Streamlit dashboard presents them. Our "
    "research question was when a trained model actually beats a simple baseline. For demand, linear regression beat "
    "the \"same hour last week\" baseline by 4.9% in mean absolute error (MAE) on the test month, down from 18.3% on "
    "validation. The best model also depended on how busy a zone is: gradient-boosted trees won in quiet zones but lost "
    "badly in the 18 busiest zones, which carry 59.1% of all pickups. For fares, a lookup of each route's 2023 median "
    "fare was 53% more accurate than linear regression ($2.95 vs. $6.33 MAE per trip). Our main finding is that simple "
    "baselines are hard to beat, and only a time-ordered evaluation against those baselines shows how much a model "
    "really adds.**"
), 9)

p = doc.add_paragraph()
p.alignment = WD_ALIGN_PARAGRAPH.JUSTIFY
p.paragraph_format.space_after = Pt(8)
r = p.add_run("Index Terms. ")
r.bold = True
r.italic = True
r.font.size = Pt(9)
runs(p, "**Apache Spark, MLlib, taxi demand forecasting, fare estimation, forecasting baselines, MLflow, FastAPI, "
     "NYC TLC trip records.**", 9)

# --------------------------------------------------------------------------- #
h1("Introduction")
para("New York City publishes a record of every yellow taxi trip: when and where it started, where it ended and what "
     "it cost. That is about three million trips a month. With this much history, two practical questions look easy "
     "to answer. First, where will taxis be needed in the next hour? A dispatcher or driver who knows that Midtown "
     "will see 600 pickups next hour and a quiet zone in Queens will see two can position cars better. Second, what "
     "will a ride cost? A rider wants a price before getting in the car, when the only things known are the pickup "
     "zone, the drop-off zone and the time.")
para("**Problem statement.** Given recent pickup counts and the calendar, predict the number of taxi pickups in each "
     "of New York's 263 geographic taxi zones for the next hour. Given a pickup zone and a drop-off zone, estimate the "
     "metered fare of the trip. Both predictions must be built from a meaningfully large public dataset with "
     "distributed processing, evaluated honestly on data from the future, and served to a user through an API and a "
     "lightweight user interface (UI). One caution applies to the whole project: recorded pickups measure observed "
     "trips, not true demand. If no taxi was available, the rider who wanted one never shows up in the data.")
para("While building the models we noticed that the more interesting question was not \"how accurate is the model\" "
     "but \"is the model better than something trivial.\" A forecast of 3.5 pickups average error sounds fine until "
     "you learn that copying last week's count gets 3.7. Therefore we framed the project around one research question:")
para("*When does a trained model beat a simple baseline for NYC taxi demand and fares, and does the answer depend on "
     "how busy a zone is?*", indent=False, align=WD_ALIGN_PARAGRAPH.CENTER, after=6)
para("We split it into four parts. Does a trained demand model beat \"same hour last week\" overall? Does the best "
     "model change between busy and quiet zones? Does a trained fare model beat a lookup of the route's typical fare? "
     "And does a gain we see on validation hold on the test month? The rest of the paper is organized as follows. "
     "Section II covers related work, Sections III and IV give the requirements and the dataset, Section V describes "
     "the system, Section VI gives the detailed specifications and table structures, Section VII reports results, "
     "Section VIII discusses limitations, and Sections IX and X cover future work and conclusions.")

# --------------------------------------------------------------------------- #
h1("Related Work and Positioning")
para("Taxi demand prediction has a long research history. Moreira-Matias et al. [8] predicted short-term passenger "
     "demand at taxi stands from streaming data by combining time-varying Poisson and autoregressive integrated moving "
     "average (ARIMA) models. Later work moved to deep learning. For example, Yao et al. [9] proposed a multi-view "
     "spatial-temporal network that combines convolutional and recurrent layers with a semantic view of similar "
     "regions. These papers mostly compare a new model against other learned models. Our focus is narrower and more "
     "practical: how much a standard model adds over the naive rules an operator could use without any machine "
     "learning (ML).")
para("The forecasting literature treats such rules as required benchmarks. Hyndman and Athanasopoulos [7] describe the "
     "seasonal naive method, which predicts the value from the same point in the previous season, as a benchmark that "
     "a proposed method should beat before it is worth using. Our \"same hour last week\" baseline is exactly a "
     "seasonal naive forecast with a weekly season.")
para("For fares, the best-known public analysis of NYC taxi data is the 2018 Kaggle New York City Taxi Fare Prediction "
     "competition [10], which scored root mean squared error (RMSE) on trips with GPS pickup and drop-off "
     "coordinates. The TLC records we use give pickup and drop-off as taxi zone IDs, not coordinates, so the "
     "distance-based features that dominate the Kaggle solutions are not available to us before a trip starts. We "
     "also deliberately did not use the recorded `trip_distance`, because it is only known after the trip ends.")
para("We did not do a systematic literature review, so we do not claim strict novelty. What we think is different "
     "about our analysis is the combination: a time-ordered split over a full year of training data, explicit "
     "baselines for both tasks, an error breakdown by zone volume, and leakage checks that we verified against the "
     "data rather than only argued from the code.")

# --------------------------------------------------------------------------- #
h1("Requirements")
para("The course guidelines set five required components: data collection and processing, ML model building, model "
     "deployment, a lightweight frontend, and reproducibility. We turned these into the functional requirements in "
     "Table I and added non-functional requirements of our own.")
table("Functional requirements and how the system meets them",
      ["ID", "Requirement", "How the system meets it"],
      [["FR1", "Collect a large public dataset with provenance", "14 TLC monthly Parquet files; versioned source manifests and SHA-256 download receipts"],
       ["FR2", "Clean and validate the data with Spark, keeping an audit trail", "Spark eligibility rules; every row kept as accepted or quarantined with a reason code"],
       ["FR3", "Build features for both tasks without future information", "Backward-only lags; zone-hour profile and fare encoders fit on 2023 only"],
       ["FR4", "Train ML models and compare them with baselines on a time-ordered split", "Spark MLlib linear regression and gradient-boosted trees vs. two demand baselines and a route-median fare rule"],
       ["FR5", "Deploy predictions through an API", "FastAPI service with forecast, live recompute and fare routes"],
       ["FR6", "Provide a lightweight UI", "Streamlit dashboard with four tabs"],
       ["FR7", "Track experiments and artifacts", "MLflow runs with parameters, metrics, models and report.json"]],
      [0.45, 2.6, 3.65])
para("The non-functional requirements were:")
bullet("**Reproducibility.** The pipeline runs in a Docker image with hash-pinned dependency lock files, and a rerun "
       "from the same raw files must give the same counts and metrics.")
bullet("**Correctness.** Unit tests cover ingestion, validation, features, models and the API, and a GitHub Actions "
       "workflow runs them on every pull request.")
bullet("**Traceability.** Every reported number must trace to a saved artifact (`report.json`) or to a recorded check. "
       "We do not report a number we did not reproduce.")
bullet("**Modest hardware.** The full training job must run on a laptop-class machine: Spark local mode with two cores "
       "and a 3 GB driver heap.")

# --------------------------------------------------------------------------- #
h1("Dataset")
para("We use the NYC TLC Yellow Taxi trip records [1], published as one Parquet file per month, together with the TLC "
     "taxi zone lookup table. The final dataset covers the 14 months from January 2023 to February 2024. From each "
     "trip we read four source columns: `tpep_pickup_datetime`, `PULocationID`, `DOLocationID` and `fare_amount`. "
     "According to the TLC data dictionary [2], `fare_amount` is the time-and-distance fare calculated by the meter. "
     "It does not include tips, tolls, taxes or surcharges, so our fare estimate is the metered fare, not the total "
     "a rider pays.")
table("Dataset size by period",
      ["Period", "Role", "Raw rows", "Accepted rows"],
      [["Jan. to Dec. 2023", "Train", "38,310,226", "37,922,304"],
       ["Jan. 2024", "Validation", "2,964,624", "2,952,588"],
       ["Feb. 2024", "Test", "3,007,526", "2,996,418"],
       ["**Total**", "", "**44,282,376**", "**43,871,310**"]],
      [1.6, 1.2, 1.4, 1.4], align=["l", "l", "r", "r"])
para("Size depends on how it is measured, so we report three measures of the same 14 files. On disk they are 0.74 GB "
     "of compressed Parquet. The uncompressed Parquet column chunks recorded in the file footers total 1.19 GB. "
     "Decoded into memory as Arrow tables, which is closest to what Spark actually processes, they are 6.37 GB "
     "(6,371,884,792 bytes). The guidelines suggest roughly 10 GB uncompressed as a guide rather than a hard rule. "
     "Our dataset is below that number by the decoded measure and well below it by the others. However, the 6.37 GB of "
     "decoded data is already about twice the 3 GB Spark driver heap the training run used, so Spark's partitioned "
     "processing is what lets the job fit, and the zone-hour grid alone is 2.7 million rows. We chose 14 months because it gives a full year of training data plus "
     "two unseen months while still training in about six minutes on a laptop. The pipeline reads any contiguous run "
     "of monthly files, so extending it to more years is a configuration change, but we have not tested a larger run.")

# --------------------------------------------------------------------------- #
h1("System Architecture")
para("Fig. 1 shows the whole system. Data moves left to right and top to bottom: from the raw TLC files, through Spark "
     "cleaning and feature building, into MLlib training, and out through saved artifacts to the API and dashboard.")
figure(FIG / "system_architecture.png", 6.6,
       "System architecture and data flow. Light boxes are data and processing steps, beige boxes are modeling and "
       "tracking, dark boxes are serving. The dashed box is future work that is not part of the delivered system.")
para("**Ingestion.** A manifest for each month lists the official TLC download URL. The ingestion step downloads each "
     "file, records its size and SHA-256 hash in a receipt, and never modifies the raw file. The zone lookup table is "
     "downloaded the same way and validated for unique, non-null zone IDs before any join.")
para("**Spark cleaning.** Spark reads each month separately, because the January 2023 file stores zone IDs as 64-bit "
     "integers while later files use 32-bit integers. It casts the four source columns to a common schema and applies "
     "the eligibility rules in Section VI-B. The key design choice is that cleaning never deletes a row. A row that "
     "fails a rule gets a rejection code and stays in the same table. Therefore raw, accepted and quarantined counts "
     "always reconcile, and anyone can audit what was removed and why. The result is written once as Parquet, "
     "partitioned by source month.")
para("**Feature building.** Two derived datasets come from the accepted trips. The fare dataset keeps trips with a "
     "geographic drop-off zone and a finite positive fare. The demand dataset is a complete grid of every geographic "
     "zone and every hour, with lagged pickup counts as features.")
para("**Training and evaluation.** One Spark job (`fullspan_train.py`) trains all models on 2023, scores January and "
     "February 2024, and writes the fitted pipelines, route medians, held-out predictions and a `report.json` file "
     "with every count and metric. A separate script logs that report and the models to MLflow without retraining.")
para("**Serving.** The FastAPI service loads the saved artifacts at startup. It never trains anything. The Streamlit "
     "dashboard only talks to the API, so the UI and the models are cleanly separated.")

# --------------------------------------------------------------------------- #
h1("Specifications")
h2("Technology Stack")
table("Software components and versions",
      ["Component", "Technology", "Version"],
      [["Distributed processing and ML", "Apache Spark (PySpark) and Spark MLlib [3], [4]", "3.5.6"],
       ["Language and runtime", "Python; Java (Eclipse Temurin JRE) for Spark", "3.12; 17"],
       ["Parquet inspection", "PyArrow", "19.0.1"],
       ["Experiment tracking", "MLflow [5]", "3.18.0"],
       ["API", "FastAPI [11] with Uvicorn", "0.165.0; 0.55.0"],
       ["Dashboard", "Streamlit [12]", "1.68.0"],
       ["Environment", "Docker image and Docker Compose [13]; hash-checked lock files", "n/a"],
       ["Continuous integration", "GitHub Actions running the unit test suite", "n/a"],
       ["Streaming prototype (not final)", "Kafka (Confluent 7.8.0) and Spark Structured Streaming", "7.8.0"]],
      [1.9, 3.5, 1.3])
para("The Compose service limits the pipeline container to 2 CPUs and 3 GB of memory and runs Spark in local mode "
     "(`local[2]`). The final training run used a 3 GB driver heap.")

h2("Cleaning and Validation Rules")
para("A trip is eligible for the demand and fare tasks only if it passes four pickup rules, checked in order. The first "
     "rule that fails sets the rejection code. A pickup zone counts as geographic if its borough in the zone lookup is "
     "Bronx, Brooklyn, EWR, Manhattan, Queens or Staten Island. Zones labeled Unknown, N/A or Outside of NYC are not "
     "geographic. Table IV lists the rules and how often each fired.")
table("Pickup eligibility rules and quarantine counts (14 months)",
      ["Order", "Rejection code", "Rule", "Rows"],
      [["1", "PICKUP_TIMESTAMP_MISSING", "Pickup time is null", "0"],
       ["2", "PICKUP_OUTSIDE_MONTH", "Pickup time is outside the file's own month", "763"],
       ["3", "PICKUP_ZONE_MISSING", "Pickup zone ID is null", "0"],
       ["4", "PICKUP_ZONE_NON_GEOGRAPHIC", "Pickup zone is not one of the 263 geographic zones", "410,303"],
       ["", "**Total quarantined**", "", "**411,066**"]],
      [0.5, 2.2, 3.0, 0.9], align=["c", "l", "l", "r"])
para("We do not remove duplicates. The TLC data has no trip ID, and two different trips can share the same pickup "
     "time, zones and fare. Deleting identical-looking rows would silently drop real trips, so the team agreed not to "
     "deduplicate without evidence.")

h2("Table Structures")
para("Tables V to X give the field-level structure of every table the system reads or writes. \"PK\" marks the "
     "primary key (the grain of the table), and \"FK\" marks a reference to the zone lookup. Spark Parquet does not "
     "enforce constraints, so the constraints listed are enforced by the pipeline code and checked by the tests and the "
     "leakage audit.")
table("Source: TLC Yellow Taxi trip record (fields used)",
      ["Field", "Type", "Constraints / notes"],
      [["tpep_pickup_datetime", "timestamp", "Meter start time; may be null or outside the file's month in raw data"],
       ["PULocationID", "int64 (Jan. 2023) / int32", "Pickup taxi zone; FK to zone lookup; cast to int"],
       ["DOLocationID", "int64 (Jan. 2023) / int32", "Drop-off taxi zone; FK to zone lookup; cast to int"],
       ["fare_amount", "double", "Metered time-and-distance fare in USD; can be zero, negative or null in raw data"]],
      [1.6, 1.7, 3.4])
table("taxi_zone_lookup (reference)",
      ["Field", "Type", "Constraints / notes"],
      [["LocationID", "int", "PK; not null; unique (checked before every join)"],
       ["Borough", "string", "Not null; decides whether the zone is geographic"],
       ["Zone", "string", "Zone name, e.g., Midtown Center"],
       ["service_zone", "string", "TLC service area"],
       ["geographic (derived)", "boolean", "True for the six boroughs listed in Section VI-B; 263 zones are geographic"]],
      [1.6, 1.0, 4.1])
table("clean_trips (Parquet, partitioned by source_month)",
      ["Field", "Type", "Constraints / notes"],
      [["pickup_time", "timestamp_ntz", "Local wall-clock time, no time zone; must fall inside source_month when accepted"],
       ["pu", "int", "Pickup zone; FK; must be geographic when accepted"],
       ["do", "int", "Drop-off zone; FK; nullable"],
       ["fare", "double", "Metered fare in USD as recorded; not filtered here"],
       ["rejection", "string", "Null means accepted; otherwise one of the four codes in Table IV"],
       ["source_month", "string", "Partition key, format YYYY-MM; 14 values"]],
      [1.3, 1.2, 4.2],
      note="Grain: one row per raw TLC trip (44,282,376 rows). No primary key, because the source has no trip ID. "
           "Size on disk: 390,466,634 bytes.")
table("Fare training rows (Spark DataFrame, built from accepted trips)",
      ["Field", "Type", "Constraints / notes"],
      [["pickup_time", "timestamp_ntz", "Decides the split: train 2023, validate Jan. 2024, test Feb. 2024"],
       ["pickup_zone_id", "int", "FK; geographic"],
       ["dropoff_zone_id", "int", "FK; must be geographic"],
       ["fare_amount", "double", "Target; not null, not NaN, finite, > 0"],
       ["pickup_zone_category, dropoff_zone_category", "string", "Zone IDs as strings for StringIndexer and one-hot encoding"],
       ["pickup_day_of_week", "double", "1 to 7 (Spark dayofweek, 1 = Sunday)"],
       ["pickup_hour", "double", "0 to 23"],
       ["pickup_day_of_month", "double", "1 to 31"]],
      [2.3, 1.0, 3.4],
      note="Rows: 37,292,788 train; 2,895,346 validation; 2,937,684 test.")
table("Zone-hour demand grid (Spark DataFrame)",
      ["Field", "Type", "Constraints / notes"],
      [["zone_id", "int", "PK part; FK; one of 263 geographic zones"],
       ["hour_idx", "long", "PK part; hours since 1970-01-01 00:00 (wall clock)"],
       ["target_hour", "timestamp_ntz", "Start of the hour being predicted"],
       ["pickups", "double", "Target; >= 0; an hour with no pickups is a true zero, not missing"],
       ["lag_1h, lag_24h, lag_168h", "double", "Pickups 1, 24 and 168 hours earlier in the same zone; rows with null lag_168h are dropped"],
       ["hour_of_day", "int", "0 to 23"],
       ["day_of_week", "int", "0 to 6 (0 = Sunday)"],
       ["zone_hour_mean", "double", ">= 0; mean pickups for this zone and hour of day, computed from 2023 hours only"]],
      [1.7, 1.1, 3.9],
      note="Full grid: 263 zones x 10,200 hours = 2,682,600 rows. Train rows: 2,259,696 (from 2023-01-08, after one week of lag history).")
table("Saved outputs: route medians and demand predictions",
      ["Table / field", "Type", "Constraints / notes"],
      [["**route-medians.json**", "", "44,282 routes; fit on 2023 trips only"],
       ["pickup_zone_id, dropoff_zone_id", "int", "PK (route); FK"],
       ["route_median_usd", "double", "> 0; Spark percentile_approx median (accuracy 1000)"],
       ["overall_training_median_usd", "double", "$13.50; fallback for a route not seen in 2023"],
       ["**demand/predictions** (Parquet)", "", "378,720 rows: Jan. and Feb. 2024 zone-hours"],
       ["zone_id, target_hour", "int, timestamp_ntz", "PK; FK on zone_id"],
       ["actual_pickups", "double", ">= 0; observed count"],
       ["weekly_baseline_pred", "double", "Equals lag_168h"],
       ["previous_hour_pred", "double", "Equals lag_1h"],
       ["linear_regression_pred, gbt_pred", "double", "Model outputs clipped at 0"]],
      [2.3, 1.3, 3.1])
para("Two more artifacts support serving. `report.json` stores the dataset counts, split windows, model parameters and "
     "every validation and test metric. `live-model.json` stores the linear regression's intercept and weights, the "
     "2023 zone-hour profile and the recorded counts, so the API can recompute a forecast without Spark.")

h2("Features and Models")
para("Table XI lists every model. The demand baselines need no training. The weekly baseline copies the count from the "
     "same hour one week earlier, and the previous-hour baseline copies the count from one hour earlier. The fare "
     "route median is the 2023 median fare for each (pickup zone, drop-off zone) pair. It is a lookup rule, not a "
     "trained model, but it is a fair and strong competitor.")
table("Models, inputs and hyperparameters",
      ["Task", "Model", "Inputs", "Hyperparameters"],
      [["Demand", "Weekly baseline", "lag_168h", "None"],
       ["Demand", "Previous-hour baseline", "lag_1h", "None"],
       ["Demand", "Linear regression (served)", "lag_1h, lag_24h, lag_168h, zone_hour_mean; one-hot hour of day and day of week", "maxIter 50, regParam 0.01, elasticNetParam 0"],
       ["Demand", "Gradient-boosted trees (GBT) [6]", "The same six features as raw columns", "maxIter 40, maxDepth 6, stepSize 0.1, seed 42, maxBins 32 (default)"],
       ["Fare", "Route median (served)", "Pickup and drop-off zone", "Median accuracy 1000; overall median fallback"],
       ["Fare", "Linear regression", "One-hot pickup and drop-off zone; day of week, hour, day of month", "maxIter 30, regParam 0.1, elasticNetParam 0, standardization on"]],
      [0.6, 1.6, 2.6, 1.9])

h2("Evaluation Protocol")
para("We use a strict chronological split: train on all of 2023, validate on January 2024, and test on February 2024. "
     "The validation month is for comparing models. The test month is only for the final scores. This mirrors real "
     "use, where a model trained on the past is applied to a future it has never seen. A random split would leak "
     "information, because neighboring hours in the same zone are highly correlated.")
para("We score every model with mean absolute error (MAE) and root mean squared error (RMSE):")
equation("MAE = (1/n) Σ |yᵢ − ŷᵢ|,        RMSE = √( (1/n) Σ (yᵢ − ŷᵢ)² )")
para("Here yᵢ is the actual value (pickups in a zone-hour, or the fare of a trip), ŷᵢ is the prediction and n is the "
     "number of rows. MAE is the average miss in natural units, which is easy to explain to a user. RMSE punishes "
     "large misses more, so a large gap between RMSE and MAE means a few predictions are far off.")
para("To guard against leakage, the code fits everything that learns from data (the zone-hour profile, the fare "
     "encoders, the route medians and the models) on 2023 rows only, and every lag looks backward. We then verified "
     "this against the data instead of trusting the code. For example, all 44,282 saved route medians match a "
     "2023-only recompute, while only 33,234 match a recompute that includes 2024. Over all 2.68 million grid rows, "
     "every lag equals the count exactly k hours earlier, with zero mismatches.")

h2("API Specification")
table("FastAPI routes (port 8010)",
      ["Method and path", "Input", "Output"],
      [["GET /health", "None", "Service status"],
       ["GET /fullspan/summary", "None", "Dataset counts, split windows, served models, all metrics"],
       ["GET /fullspan/zones", "None", "Zone ID, borough and name for each geographic zone"],
       ["GET /fullspan/demand/forecast", "zone_id, target_hour (Jan. or Feb. 2024)", "Saved Spark prediction and actual for one zone-hour"],
       ["GET /fullspan/demand/day", "zone_id, day (YYYY-MM-DD)", "Hourly actual, model and baseline predictions for one day"],
       ["GET /fullspan/demand/profile", "zone_id", "The zone's 2023 hour-of-day profile"],
       ["GET /fullspan/demand/live", "zone_id, target_hour; optional lag_1h, lag_24h, lag_168h >= 0", "Forecast recomputed at request time from exported weights"],
       ["POST /fullspan/fare/estimate", "pickup_zone_id, dropoff_zone_id (int > 0)", "Estimated fare in USD and whether the overall median was used"]],
      [2.1, 2.1, 2.5])
para("Inputs are validated with Pydantic and FastAPI query constraints. For example, a zone ID must be a positive "
     "integer and an unknown zone returns HTTP 422. Interactive documentation is generated at `/docs`.")

h2("Dashboard")
para("The Streamlit dashboard has four tabs. **Demand forecast** lets a user pick a zone and a day in February 2024 and "
     "compares actual, predicted and baseline pickups hour by hour. **Live prediction** lets the user change the "
     "recent counts and see the API recompute the forecast. **Fare estimate** returns the estimated fare for a chosen "
     "pickup and drop-off zone. **Model scorecard** compares all models on the validation and test months.")

h2("Reproducibility and Team Process")
para("Every Spark step runs in a pinned Docker image (Python 3.12 and Java 17 base images pinned by digest). "
     "Dependencies are installed from seven hash-checked lock files, one per environment (pipeline, API, UI, MLflow, "
     "MLlib, notebook and build). MLflow logged two runs from the saved report: a fare run with 49 parameters and 8 "
     "metrics, and a demand run with 61 parameters and 16 metrics, with the models and predictions as artifacts. The "
     "unit suite has 22 test files (84 tests passed in the last recorded full run), and a GitHub Actions workflow "
     "runs them on every pull request and push to `main`.")
para("We worked through 13 pull requests on GitHub [14], all merged into `main`. Instead of GitHub issues, the "
     "repository uses written task worklogs, 14 recorded decisions (for example D-014, which fixed the final scope) "
     "and component handoff documents. We used AI coding assistants during development. To keep that disciplined, the repository "
     "has a shared instruction file (`AGENTS.md`) that requires every assistant to record the checks it actually ran "
     "and never to report a result it did not reproduce. AI-assisted changes follow the same testing, documentation "
     "and pull request rules as other changes.")

# --------------------------------------------------------------------------- #
h1("Results")
h2("Data Processing")
para("Spark processed all 44,282,376 raw trips and accepted 43,871,310 (99.07%). The 411,066 quarantined trips "
     "(0.93%) failed for only two reasons: 410,303 had a non-geographic pickup zone and 763 had a pickup time outside "
     "the file's month. The quarantine rate fell over time, from 1.36% in January 2023 to 0.37% in February 2024, "
     "because fewer trips were recorded with a non-geographic pickup zone. The complete training run, from raw files "
     "to saved models and metrics, took 380.4 seconds in Spark local mode with two cores.")

h2("Demand: Overall")
table("Demand results, pickups per zone-hour (lower is better)",
      ["Model", "Val. MAE", "Val. RMSE", "Test MAE", "Test RMSE"],
      [["Weekly baseline (lag_168h)", "4.177", "15.823", "3.680", "12.914"],
       ["Previous-hour baseline (lag_1h)", "4.137", "14.187", "4.494", "15.291"],
       ["**Linear regression (served)**", "**3.413**", "10.967", "**3.499**", "10.991"],
       ["Gradient-boosted trees", "3.548", "13.838", "3.768", "14.696"]],
      [2.4, 1.0, 1.0, 1.0, 1.0], align=["l", "r", "r", "r", "r"],
      note="Validation: 195,672 zone-hours (263 zones x 744 hours). Test: 183,048 zone-hours (263 zones x 696 hours).")
para("Linear regression had the lowest MAE on both validation and test, so it is the served demand model. On the test "
     "month it beats the weekly baseline by 0.181 pickups per zone-hour, a 4.9% reduction in MAE. That gain is real "
     "but small. It also has the lowest RMSE, which means it makes fewer very large misses than the baselines. The "
     "GBT model beat both baselines on validation but finished behind the weekly baseline on test.")
para("The GBT feature importances explain why the baselines are so strong. The previous-hour count carries 0.754 of "
     "the importance and the weekly lag another 0.113. In other words, almost all the predictive information is in "
     "the recent counts the baselines already use. Taxi demand is strongly periodic, so a model can only add a "
     "correction on top of \"what happened recently\" and \"what happened last week.\"")

h2("Demand: By Zone Volume")
para("The overall MAE hides a large difference between zones. We grouped the 263 zones by their mean pickups per hour "
     "in February 2024. Table XIV and Fig. 2 show that the best model changes with volume.")
table("Demand test MAE by zone volume (February 2024)",
      ["Zone volume (pickups/hour)", "Zones", "Share of pickups", "Weekly", "Linear", "GBT"],
      [["< 1", "178", "1.1%", "0.336", "0.612", "**0.300**"],
       ["1 to 10", "34", "2.3%", "1.928", "1.753", "**1.623**"],
       ["10 to 50", "18", "11.8%", "7.916", "**6.564**", "6.788"],
       ["50 to 100", "15", "25.7%", "15.718", "13.663", "**13.506**"],
       [">= 100", "18", "59.1%", "25.793", "**23.817**", "30.974"]],
      [1.8, 0.7, 1.1, 0.8, 0.8, 0.8], align=["l", "r", "r", "r", "r", "r"])
figure(FIG / "zone_volume_mae.png", 5.6,
       "Demand test MAE for each model divided by the weekly baseline's MAE in the same zone group. Values below "
       "the dashed line beat the baseline. Linear regression is worse than the baseline in the quietest zones, and "
       "GBT is 20% worse in the busiest zones.")
para("Two patterns stand out. First, GBT wins in three of the five groups, including both quiet groups, but those "
     "groups hold only a small share of pickups. Linear regression is actually worse than the weekly baseline in the "
     "178 quietest zones (0.612 vs. 0.336). A linear model with a shared intercept and shared hour and weekday weights "
     "tends to predict a small positive number where the honest answer is usually zero. Second, in the 18 busiest "
     "zones, which carry 59.1% of all pickups, GBT is 20% worse than the baseline. Because MAE is averaged over "
     "zone-hours but errors are much larger in busy zones, the busiest zones decide the overall ranking.")
para("We checked whether the GBT result was a bug. The feature order, the training rows and the parameters were all "
     "correct. The cause is a capacity limit. Spark's default `maxBins` of 32 means each feature can be split at only "
     "about 30 points. The highest split the trees learned on `lag_1h` is 166.5 pickups, while the 99th percentile of "
     "`lag_1h` in training is 262 and the maximum is 1,106. Therefore the trees cannot tell 200 recent pickups from "
     "800. On the test month GBT never predicted more than 525.4 pickups even though the highest actual count was 846, "
     "and in the 1,249 zone-hours with more than 300 pickups it under-predicted by 101.7 on average, compared with "
     "36.7 for linear regression. We did not tune this, because the test month had already been scored.")

h2("Fare")
table("Fare results, USD per trip (lower is better)",
      ["Model", "Val. MAE", "Val. RMSE", "Test MAE", "Test RMSE"],
      [["**Route median, 2023 (served)**", "**2.922**", "6.526", "**2.952**", "8.652"],
       ["Linear regression", "6.372", "9.822", "6.333", "11.266"]],
      [2.4, 1.0, 1.0, 1.0, 1.0], align=["l", "r", "r", "r", "r"],
      note="Validation: 2,895,346 trips. Test: 2,937,684 trips. Overall 2023 training median: $13.50.")
para("For fares, the lookup rule won clearly. The 2023 route median misses by $2.95 per trip on average, compared with "
     "$6.33 for linear regression, a 53% lower error. Our explanation, which we have not tested directly, is that the "
     "linear model adds one weight for the pickup zone and one for the drop-off zone. It cannot represent a specific "
     "route. A trip from Midtown to JFK Airport and a trip from Midtown to the next block share the same pickup "
     "weight, and only a route-level feature or an interaction term could separate them. The route median captures "
     "that interaction directly, because it stores one number for each of the 44,282 routes seen in 2023.")
para("The test RMSE of $8.65 is almost three times the MAE. Most trips are estimated closely, but a small number have "
     "very large errors. Likely causes are trips whose route is normally short but which ran long in traffic, and "
     "flat-fare or negotiated trips. Because the estimate uses only the two zones, it cannot see either case.")

h2("Validation vs. Test")
para("Validation and test picked the same winner for both tasks. However, the size of the demand gain did not hold. "
     "On validation, linear regression beat the weekly baseline by 18.3%; on test the margin fell to 4.9%. The model "
     "itself barely changed (MAE 3.413 vs. 3.499). The baseline got much better, from 4.177 to 3.680. A likely reason "
     "is that early January follows the holiday weeks, so \"the same hour last week\" is a poor guide for the first "
     "days of the month, while February has no such break. We have not isolated this effect. Still, the lesson is "
     "clear: a validation gain over a baseline is not a promise, and a single validation month can make a model look "
     "much better than it is.")
para("We should also be transparent about model selection. The serving code was written after `report.json` already "
     "contained the test results, so the choice of served models was not made blind to the test month. However, "
     "choosing purely by validation MAE gives exactly the same two models, so the reported test numbers are not "
     "inflated by that choice.")

h2("Deployment and Reproducibility")
para("The live prediction route recomputes the linear regression forecast from exported weights instead of reading a "
     "saved value. Over all 378,720 January and February zone-hours, the recomputed forecasts match the Spark "
     "predictions with a maximum difference of 2.27 × 10⁻¹³, and the export script refuses to write the file if any "
     "difference exceeds 10⁻⁶. In the demo, changing the previous-hour count for one zone from 622 to 800 moves the "
     "forecast from 571 to 653 pickups. A clean rerun of the full training job inside Docker, from the same staged raw "
     "files, took 458.6 seconds and reproduced every dataset and split count exactly. Across the 24 validation and "
     "test MAE and RMSE values, the largest difference from the original run was 3.55 × 10⁻¹⁵.")

# --------------------------------------------------------------------------- #
h1("Discussion and Limitations")
para("The main result is not the one we expected at the start. We assumed that a trained model, and especially a "
     "boosted tree model, would beat simple rules by a wide margin. Instead the best demand model is a linear "
     "regression that adds a small correction to last week's count, and the best fare estimator is a lookup table. "
     "We think this is a useful result rather than a disappointing one. It shows where the signal actually is (recent "
     "and weekly counts for demand, the specific route for fares), and it tells an operator that a cheap rule already "
     "gets most of the value. A more complex model has to earn its extra cost against that rule.")
para("The project has several limitations that matter for how far these results can be trusted:")
bullet("**Observed pickups are not demand.** The target counts trips that happened. Riders who could not find a taxi, "
       "and trips taken with ride-hailing apps instead, are invisible.")
bullet("**One test month.** All final scores come from February 2024. The drop from 18.3% to 4.9% shows that results "
       "can move a lot from one month to the next, so a rolling evaluation over several months would be more reliable.")
bullet("**Dataset size.** The data is 6.37 GB decoded in memory, below the guideline's suggested 10 GB, and much "
       "smaller by the Parquet measures.")
bullet("**Local execution.** Everything ran in Spark local mode on one machine. The code uses standard DataFrame "
       "operations that should run on a cluster, but we did not test one.")
bullet("**Untuned GBT.** We compared GBT at default bin settings. A tuned version would likely do better in busy zones.")
bullet("**Metered fare only.** The fare estimate excludes tips, tolls, taxes and surcharges, so it is lower than what a "
       "rider pays.")
bullet("**Local MLflow store.** The MLflow tracking store lives on one machine and is not shared through Git, so a "
       "teammate must re-log the runs to see them.")

# --------------------------------------------------------------------------- #
h1("Future Work")
para("The most direct next step is to fix the GBT limitation: raise `maxBins`, predict log-scaled counts, or train a "
     "separate model for the busiest zones. Given Table XIV, a simple hybrid that uses GBT for quiet zones and linear "
     "regression for busy zones is worth testing on a new month. Demand features could also include holidays, "
     "weather and major events, which the current model cannot see. For fares, an earlier February 2024 experiment "
     "found that a route and hour-of-day median slightly beat the plain route median (MAE $2.908 vs. $3.057), so it "
     "should be evaluated on the full 14-month setup.")
para("On the systems side, we built a working prototype that replays held-out January 2024 trips through Kafka and "
     "Spark Structured Streaming and scores a frozen demand model as events arrive. It was not run on the final "
     "models, so connecting it to the 2023-trained models and to the dashboard is future work. We also designed, but "
     "dropped from the final scope, scheduled retraining with gated manual activation and rollback. Finally, adding "
     "more years of data and running on a real cluster would test whether the conclusions hold at a larger scale.")

# --------------------------------------------------------------------------- #
h1("Conclusion")
para("We built a complete, reproducible big data pipeline on 44.3 million NYC taxi trips: Spark ingestion and "
     "auditable cleaning, Spark MLlib training on a strict time-ordered split, MLflow tracking, a FastAPI service and "
     "a Streamlit dashboard, all running in Docker with pinned dependencies and tested in CI. Our research question "
     "asked when a trained model beats a simple baseline. For demand, the answer is \"a little, and not everywhere\": "
     "linear regression beats last week's count by 4.9% on the unseen test month, boosted trees win in quiet zones but "
     "lose in the busiest ones, and a validation gain of 18.3% mostly did not survive to the test month. For fares, "
     "the answer is \"not yet\": the 2023 route median beats linear regression by 53%. The broader lesson is that a "
     "fair baseline and an honest chronological test are what make a model's accuracy meaningful.")

# --------------------------------------------------------------------------- #
h1_plain("Team Contributions")
table("Contributions by team member",
      ["Member", "Main contributions"],
      [["Timothy Tran", "TLC ingestion and source manifests; Spark cleaning, validation and common features; Docker "
                        "pipeline environment and infrastructure; CI workflow; fare work (shared)"],
       ["Kaushik Hariharan", "Zone-hour demand modeling; 14-month training run; MLflow experiment tracking; FastAPI "
                             "model serving and live prediction"],
       ["Shared", "Fare feature engineering, models and evaluation; Streamlit dashboard; documentation, presentation and "
                  "this report"]],
      [1.5, 5.2])

h1_plain("References")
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
    p.paragraph_format.left_indent = Inches(0.35)
    p.paragraph_format.first_line_indent = Inches(-0.35)
    p.paragraph_format.space_after = Pt(2)
    p.paragraph_format.tab_stops.add_tab_stop(Inches(0.35))
    runs(p, f"[{i}]\t{ref}", 8)

doc.save(OUT)
print("wrote", OUT)
