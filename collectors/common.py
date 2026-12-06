"""
common.py - shared tools used by all five country collectors.

Think of this file as the "toolbox" that every country recipe borrows from:
  - ask_for_json()  : politely asks a website's API for data (with retries)
  - to_number()     : turns price texts like "1,659 €" into the number 1.659
  - save_rows()     : appends the collected rows to the country's CSV table
  - write_log()     : writes one line into data/collection_log.csv per run
"""

import csv
import time
from datetime import datetime, timezone
from pathlib import Path

import requests

# Where all data is stored (a folder called "data" next to this project).
DATA_DIR = Path(__file__).resolve().parent.parent / "data"

# Every request tells the website who we are. This is good manners
# ("responsible collection") and lets the data owner contact us.
USER_AGENT = (
    "fuel-price-monitor-Diesel/1.0 (student project, Business Programming course; "
    "github.com/OleksaInsights)"
)

# The columns of our tables. ALL countries use exactly these columns,
# so later we can put the five capitals into one big table.
COLUMNS = [
    "run_time_utc",      # when our robot collected the row (UTC clock)
    "country",           # FR, ES, PT, DE, AT
    "city",              # Paris, Madrid, Lisboa, Berlin, Wien
    "source",            # which official source the row came from
    "station_id",        # the station's ID in that source
    "station_name",
    "brand",             # brand name if the source provides it
    "address",
    "postcode",
    "latitude",
    "longitude",
    "fuel",              # always "diesel" in this project
    "price_eur",         # price per litre in euros
    "price_updated_at",  # when the price was last changed (if the source says so)
    "is_open",           # True/False if the source says so, otherwise empty
]


def now_utc():
    """The current time on the UTC clock (Vienna time minus 1 hour in winter)."""
    return datetime.now(timezone.utc).replace(microsecond=0)


def ask_for_json(url, params=None, timeout=90, tries=3, wait_seconds=10, headers=None):
    """
    Ask a website's API for data and return it as Python data (lists/dicts).

    If the website does not answer or gives an error, we wait a little and
    try again (at most `tries` times). We never hammer a server.
    """
    all_headers = {"User-Agent": USER_AGENT, "Accept": "application/json"}
    if headers:
        all_headers.update(headers)

    last_problem = None
    for attempt in range(1, tries + 1):
        try:
            answer = requests.get(url, params=params, headers=all_headers, timeout=timeout)
            answer.raise_for_status()          # stops here if the site said "error"
            return answer.json()               # turns the answer text into Python data
        except Exception as problem:           # network error, server error, bad JSON ...
            last_problem = problem
            if attempt < tries:
                time.sleep(wait_seconds * attempt)  # wait 10 s, then 20 s ...
    raise RuntimeError(f"Could not get data from {url}: {last_problem}")


def to_number(text):
    """
    Turn a price written as text into a number.
      "1,659 €"  -> 1.659     (Portugal style)
      "1,489"    -> 1.489     (Spain style)
      1.729      -> 1.729     (already a number: France, Germany, Austria)
      "" / None  -> None      (no price)
    """
    if text is None:
        return None
    if isinstance(text, (int, float)):
        return float(text) if text > 0 else None
    cleaned = "".join(ch for ch in str(text) if ch.isdigit() or ch in ",.")
    cleaned = cleaned.replace(",", ".")
    if not cleaned:
        return None
    try:
        value = float(cleaned)
    except ValueError:
        return None
    return value if value > 0 else None


def to_coordinate(text):
    """Turn a coordinate like "-3,703790" (Spain style) into -3.70379. Keeps the minus sign."""
    if text is None or text == "":
        return None
    try:
        return float(str(text).strip().replace(",", "."))
    except ValueError:
        return None


def save_rows(country, rows, run_time):
    """
    Append rows to data/<country>/<date>.csv  (one file per country per day).
    Example: data/FR/2026-12-08.csv
    """
    if not rows:
        return None
    folder = DATA_DIR / country
    folder.mkdir(parents=True, exist_ok=True)
    path = folder / f"{run_time:%Y-%m-%d}.csv"
    is_new_file = not path.exists()
    with path.open("a", newline="", encoding="utf-8") as f:
        writer = csv.DictWriter(f, fieldnames=COLUMNS, extrasaction="ignore")
        if is_new_file:
            writer.writeheader()          # first line of a new file = column names
        writer.writerows(rows)
    return path


def write_log(run_time, country, status, n_rows, message=""):
    """
    One line per country per run in data/collection_log.csv.
    This file is your daily check AND your testing evidence for the report.
    """
    DATA_DIR.mkdir(parents=True, exist_ok=True)
    path = DATA_DIR / "collection_log.csv"
    is_new_file = not path.exists()
    with path.open("a", newline="", encoding="utf-8") as f:
        writer = csv.writer(f)
        if is_new_file:
            writer.writerow(["run_time_utc", "country", "status", "rows_collected", "message"])
        writer.writerow([run_time.isoformat(), country, status, n_rows, message[:300]])


def make_row(run_time, country, city, source, **fields):
    """Build one table row with all standard columns (missing ones stay empty)."""
    row = {column: "" for column in COLUMNS}
    row.update(run_time_utc=run_time.isoformat(), country=country, city=city,
               source=source, fuel="diesel")
    for key, value in fields.items():
        row[key] = "" if value is None else value
    return row
