"""
austria.py - diesel prices for VIENNA (Wien).

SOURCE  : E-Control Spritpreisrechner (Austrian energy regulator)
          https://www.spritpreisrechner.at/  -  API: https://api.e-control.at/sprit/1.0/
LICENCE : public E-Control API (cite "E-Control Spritpreisrechner")
UPDATES : live.

IMPORTANT LIMITATION (write this in the report)
  E-Control never publishes all stations at once. For any point you ask about,
  it returns the 10 nearest stations, and only the 5 CHEAPEST of them carry a price.
  So Austrian data is biased towards cheaper stations.

HOW IT WORKS
  1. We lay a grid of 48 points over Vienna (roughly every 4 km).
  2. For each point we ask: "diesel stations near here?" (one request per point,
     with a 1-second pause between requests so we stay gentle).
  3. We combine all answers and remove duplicates (same station seen twice).
  4. We keep only stations with a Vienna postcode (1010-1239) that have a diesel price.
  5. E-Control has no brand column; the station name (e.g. "BP", "Turmöl") is kept
     and cleaned into brands during the analysis.
"""

import time

from .common import ask_for_json, make_row, to_number

URL = "https://api.e-control.at/sprit/1.0/search/gas-stations/by-address"

# Vienna's bounding box and grid spacing (~4 km)
LAT_MIN, LAT_MAX, LAT_STEP = 48.12, 48.32, 0.036
LON_MIN, LON_MAX, LON_STEP = 16.18, 16.58, 0.054


def vienna_grid():
    points = []
    lat = LAT_MIN
    while lat <= LAT_MAX + 1e-9:
        lon = LON_MIN
        while lon <= LON_MAX + 1e-9:
            points.append((round(lat, 4), round(lon, 4)))
            lon += LON_STEP
        lat += LAT_STEP
    return points


def is_vienna(postcode):
    text = str(postcode or "").strip()
    return len(text) == 4 and text.isdigit() and 1010 <= int(text) <= 1239


def collect(run_time):
    seen = {}
    failures = 0
    points = vienna_grid()
    for i, (lat, lon) in enumerate(points):
        if i:
            time.sleep(1)                             # be gentle with the server
        params = {"latitude": lat, "longitude": lon, "fuelType": "DIE",
                  "includeClosed": "true"}
        try:
            stations = ask_for_json(URL, params=params, tries=2, wait_seconds=5)
        except RuntimeError:
            failures += 1
            continue
        for s in stations or []:
            if s.get("id") is not None:
                seen[s["id"]] = s

    if failures == len(points):
        raise RuntimeError("E-Control did not answer for any grid point")

    rows = []
    for s in seen.values():
        location = s.get("location") or {}
        if not is_vienna(location.get("postalCode")):
            continue
        diesel = next((p for p in s.get("prices") or [] if p.get("fuelType") == "DIE"), None)
        price = to_number(diesel.get("amount")) if diesel else None
        if price is None:
            continue
        rows.append(make_row(
            run_time, "AT", "Wien", "E-Control",
            station_id=s.get("id"),
            station_name=(s.get("name") or "").strip(),
            brand="",                                  # cleaned from the name later
            address=(location.get("address") or "").strip(),
            postcode=location.get("postalCode"),
            latitude=location.get("latitude"),
            longitude=location.get("longitude"),
            price_eur=price,
            is_open=s.get("open"),
        ))
    return rows
