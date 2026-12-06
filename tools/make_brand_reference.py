"""
make_brand_reference.py - run ONCE (not every hour).

WHY: France's official data has no brand names, and Austria's only has station
names. OpenStreetMap (the free, open world map) records the brand of most fuel
stations. This script downloads all fuel stations OpenStreetMap knows in the five
capitals, with their brand and location, and saves them to
    data/reference/osm_fuel_stations.csv
During the analysis we match each official station to the nearest OpenStreetMap
station (within ~150 m) to get its brand.

SOURCE  : OpenStreetMap via the Overpass API (https://overpass-api.de/)
LICENCE : ODbL - cite "© OpenStreetMap contributors"
"""

import csv
import time
from pathlib import Path

import requests

# The main OpenStreetMap server and two public backup copies (mirrors).
# Overpass is free and often busy, so we try each one, a few times.
OVERPASS_SERVERS = [
    "https://overpass-api.de/api/interpreter",
    "https://overpass.kumi.systems/api/interpreter",
    "https://overpass.private.coffee/api/interpreter",
]
USER_AGENT = "fuel-price-monitor-Diesel/1.0 (student project; github.com/OleksaInsights)"
OUT = Path(__file__).resolve().parent.parent / "data" / "reference" / "osm_fuel_stations.csv"

# (south, west, north, east) boxes around each capital
CAPITALS = {
    "FR": ("Paris", (48.815, 2.224, 48.902, 2.470)),
    "ES": ("Madrid", (40.310, -3.890, 40.640, -3.520)),
    "PT": ("Lisboa", (38.690, -9.230, 38.800, -9.090)),
    "DE": ("Berlin", (52.340, 13.090, 52.680, 13.760)),
    "AT": ("Wien", (48.120, 16.180, 48.330, 16.580)),
}


def ask_overpass(query):
    """Try each server up to 2 times, waiting longer after each failure."""
    problems = []
    for attempt in range(2):
        for server in OVERPASS_SERVERS:
            try:
                answer = requests.post(server, data={"data": query},
                                       headers={"User-Agent": USER_AGENT}, timeout=150)
                answer.raise_for_status()
                return answer.json().get("elements", [])
            except Exception as problem:
                problems.append(f"{server}: {problem}")
                print(f"  busy or failed: {server} ({problem}) - trying next")
                time.sleep(20 * (attempt + 1))
    raise RuntimeError("All OpenStreetMap servers failed:\n" + "\n".join(problems))


def main():
    OUT.parent.mkdir(parents=True, exist_ok=True)
    rows = []
    for code, (city, (s, w, n, e)) in CAPITALS.items():
        query = f'[out:json][timeout:120];nwr["amenity"="fuel"]({s},{w},{n},{e});out center tags;'
        for el in ask_overpass(query):
            tags = el.get("tags", {})
            lat = el.get("lat") or (el.get("center") or {}).get("lat")
            lon = el.get("lon") or (el.get("center") or {}).get("lon")
            rows.append({"country": code, "city": city, "osm_id": f"{el['type']}/{el['id']}",
                         "brand": tags.get("brand", ""), "name": tags.get("name", ""),
                         "operator": tags.get("operator", ""), "latitude": lat, "longitude": lon})
        print(f"{city}: {sum(1 for r in rows if r['country'] == code)} stations in OpenStreetMap")
        time.sleep(5)                                   # Overpass is a shared free service

    with OUT.open("w", newline="", encoding="utf-8") as f:
        writer = csv.DictWriter(f, fieldnames=list(rows[0]))
        writer.writeheader()
        writer.writerows(rows)
    print(f"Saved {len(rows)} rows to {OUT}")


if __name__ == "__main__":
    main()
