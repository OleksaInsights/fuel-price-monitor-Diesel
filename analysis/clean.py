"""
clean.py - builds the CLEANED data from the raw collected data.

Runs automatically after every collection (every 3 hours). The raw files in
data/<COUNTRY>/ are never changed; the clean files are rebuilt from scratch each time.

Output (folder data/clean/):
  diesel_clean.csv   one row per station per snapshot, cleaned and enriched
  daily_summary.csv  one row per capital per day (small, for Excel)
  cleaning_log.csv   what the cleaning did (rows removed / flagged) - testing evidence

Cleaning steps
  1. Read all raw files; keep only scheduled snapshots (from 7 Dec 2026, 00:00 UTC);
     the manual test runs of 6 Dec are excluded.
  2. Remove duplicates (same station twice in the same snapshot).
  3. Remove impossible prices (below 0.80 or above 3.50 EUR/L).
  4. FLAG unusual prices (kept, but marked): further than max(0.30 EUR, 4 x MAD)
     from the median of the same capital in the same snapshot.
  5. Brands: official brand field (Madrid, Lisboa, Berlin); for Paris (no brand in the
     official data) the nearest OpenStreetMap station within 150 m; for Vienna the
     station name, or OpenStreetMap if the name is not a brand.
     Then one clean name per company + category (major / discount / supermarket / independent).
  6. Local time of each capital (Lisboa is 1 hour behind the others), weekday,
     weekend yes/no, 3-hour time slot and part of day.
  7. Price change of each station compared with its previous snapshot.
"""

import math
from pathlib import Path

import numpy as np
import pandas as pd

from brands import clean_brand

ROOT = Path(__file__).resolve().parent.parent
RAW = ROOT / "data"
OUT = ROOT / "data" / "clean"
OSM_FILE = ROOT / "data" / "reference" / "osm_fuel_stations.csv"

COUNTRIES = ["FR", "ES", "PT", "DE", "AT"]
TIMEZONES = {"FR": "Europe/Paris", "ES": "Europe/Madrid", "PT": "Europe/Lisbon",
             "DE": "Europe/Berlin", "AT": "Europe/Vienna"}
SCHEDULE_START = pd.Timestamp("2026-12-07T00:00:00Z")
PRICE_MIN, PRICE_MAX = 0.80, 3.50
UNUSUAL_MIN_DISTANCE = 0.30          # EUR
OSM_MATCH_METRES = 150
WEEKDAYS = ["Monday", "Tuesday", "Wednesday", "Thursday", "Friday", "Saturday", "Sunday"]


def day_part(hour):
    if 6 <= hour < 12:
        return "morning (06-12)"
    if 12 <= hour < 18:
        return "afternoon (12-18)"
    if 18 <= hour < 22:
        return "evening (18-22)"
    return "night (22-06)"


def nearest_osm_brand(stations, osm):
    """For each station (lat/lon), the brand of the nearest OpenStreetMap station within 150 m."""
    result = {}
    if osm.empty:
        return result
    olat = np.radians(osm["@lat"].to_numpy())
    olon = np.radians(osm["@lon"].to_numpy())
    for key, lat, lon in stations:
        if pd.isna(lat) or pd.isna(lon):
            continue
        la, lo = math.radians(lat), math.radians(lon)
        a = np.sin((olat - la) / 2) ** 2 + math.cos(la) * np.cos(olat) * np.sin((olon - lo) / 2) ** 2
        dist = 6371000 * 2 * np.arcsin(np.sqrt(a))
        i = int(np.argmin(dist))
        if dist[i] <= OSM_MATCH_METRES:
            result[key] = (osm["brand"].iloc[i], float(dist[i]))
    return result


def main():
    OUT.mkdir(parents=True, exist_ok=True)
    log = []

    # ---- 1. read ----
    frames = [pd.read_csv(f, dtype={"station_id": str, "postcode": str, "brand": str,
                                    "station_name": str})
              for c in COUNTRIES for f in sorted((RAW / c).glob("*.csv"))]
    df = pd.concat(frames, ignore_index=True)
    df["snapshot_utc"] = pd.to_datetime(df["run_time_utc"], utc=True)
    log.append(("rows read", "all", len(df)))
    before = len(df)
    df = df[df["snapshot_utc"] >= SCHEDULE_START]
    log.append(("removed: test runs before 7 Dec 2026", "all", before - len(df)))

    # ---- 2. duplicates ----
    before = len(df)
    df = df.drop_duplicates(subset=["snapshot_utc", "country", "station_id"])
    log.append(("removed: duplicate station in same snapshot", "all", before - len(df)))

    # ---- 3. impossible prices ----
    df["price_eur"] = pd.to_numeric(df["price_eur"], errors="coerce")
    for c in COUNTRIES:
        bad = df[(df["country"] == c) & ~df["price_eur"].between(PRICE_MIN, PRICE_MAX)]
        log.append((f"removed: impossible price (<{PRICE_MIN} or >{PRICE_MAX} EUR)", c, len(bad)))
    df = df[df["price_eur"].between(PRICE_MIN, PRICE_MAX)].copy()

    # ---- 4. unusual prices (flag only) ----
    grp = df.groupby(["country", "snapshot_utc"])["price_eur"]
    median = grp.transform("median")
    mad = grp.transform(lambda s: (s - s.median()).abs().median())
    limit = np.maximum(UNUSUAL_MIN_DISTANCE, 4 * 1.4826 * mad)
    df["unusual_price"] = (df["price_eur"] - median).abs() > limit
    for c in COUNTRIES:
        log.append(("flagged: unusual price (kept)", c, int(df.loc[df["country"] == c, "unusual_price"].sum())))

    # ---- 5. brands ----
    osm = pd.read_csv(OSM_FILE, encoding="utf-8-sig") if OSM_FILE.exists() else pd.DataFrame()
    if not osm.empty:
        osm = osm[osm["brand"].notna() & (osm["brand"].str.strip() != "")]
    stations = df.drop_duplicates(subset=["country", "station_id"])
    need_osm = stations[stations["country"].isin(["FR", "AT"])]
    osm_brand = nearest_osm_brand(
        [((r.country, r.station_id), r.latitude, r.longitude) for r in need_osm.itertuples()], osm)

    brand_info = {}
    for r in stations.itertuples():
        key = (r.country, r.station_id)
        brand = category = None
        source = "unknown"
        if r.country in ("ES", "PT", "DE"):
            brand, category = clean_brand(r.brand if isinstance(r.brand, str) else "", r.country)
            if brand is None and isinstance(r.station_name, str):
                brand, category = clean_brand(r.station_name, r.country)
            source = "official" if brand else "unknown"
        elif r.country == "AT":
            brand, category = clean_brand(r.station_name if isinstance(r.station_name, str) else "", "AT")
            source = "station name"
            if (brand is None or category == "independent") and key in osm_brand:
                b2, c2 = clean_brand(osm_brand[key][0], "AT")
                if b2:
                    brand, category, source = b2, c2, "OpenStreetMap"
        elif r.country == "FR" and key in osm_brand:
            brand, category = clean_brand(osm_brand[key][0], "FR")
            source = "OpenStreetMap"
        if not brand:
            brand, category, source = "Unknown", "unknown", "unknown"
        brand_info[key] = (brand, category, source)

    keys = list(zip(df["country"], df["station_id"]))
    df["brand_raw"] = df["brand"].fillna("")
    df["brand"] = [brand_info[k][0] for k in keys]
    df["brand_category"] = [brand_info[k][1] for k in keys]
    df["brand_source"] = [brand_info[k][2] for k in keys]
    for c in COUNTRIES:
        st = [v for k, v in brand_info.items() if k[0] == c]
        known = sum(1 for v in st if v[0] != "Unknown")
        log.append(("stations with a known brand", c, f"{known} of {len(st)}"))

    # ---- 6. time ----
    df["snapshot_slot_utc"] = df["snapshot_utc"].dt.floor("3h")
    local = [t.tz_convert(TIMEZONES[c]) for t, c in zip(df["snapshot_slot_utc"], df["country"])]
    df["local_slot"] = [t.strftime("%H:00") for t in local]
    df["local_date"] = [t.strftime("%Y-%m-%d") for t in local]
    df["weekday"] = [WEEKDAYS[t.weekday()] for t in local]
    df["is_weekend"] = [t.weekday() >= 5 for t in local]
    df["day_part"] = [day_part(t.hour) for t in local]

    # ---- 7. price changes ----
    df = df.sort_values(["country", "station_id", "snapshot_utc"])
    df["price_change_eur"] = df.groupby(["country", "station_id"])["price_eur"].diff().round(3)
    df["price_changed"] = df["price_change_eur"].fillna(0).ne(0)

    columns = ["snapshot_utc", "snapshot_slot_utc", "local_date", "local_slot", "weekday",
               "is_weekend", "day_part", "country", "city", "station_id", "station_name",
               "brand_raw", "brand", "brand_category", "brand_source", "address", "postcode",
               "latitude", "longitude", "price_eur", "price_change_eur", "price_changed",
               "unusual_price", "is_open"]
    df = df.sort_values(["snapshot_utc", "country", "price_eur"])[columns]
    df.to_csv(OUT / "diesel_clean.csv", index=False)

    # ---- daily summary ----
    normal = df[~df["unusual_price"]]
    daily = normal.groupby(["country", "city", "local_date"]).agg(
        snapshots=("snapshot_slot_utc", "nunique"),
        stations=("station_id", "nunique"),
        avg_price_eur=("price_eur", "mean"),
        median_price_eur=("price_eur", "median"),
        min_price_eur=("price_eur", "min"),
        max_price_eur=("price_eur", "max"),
        price_changes=("price_changed", "sum"),
    ).reset_index()
    for col in ["avg_price_eur", "median_price_eur"]:
        daily[col] = daily[col].round(3)
    daily["changes_per_station"] = (daily["price_changes"] / daily["stations"]).round(2)
    daily.to_csv(OUT / "daily_summary.csv", index=False)

    log.append(("rows in clean file", "all", len(df)))
    pd.DataFrame(log, columns=["step", "country", "rows"]).to_csv(OUT / "cleaning_log.csv", index=False)
    print(pd.DataFrame(log, columns=["step", "country", "rows"]).to_string(index=False))


if __name__ == "__main__":
    main()
