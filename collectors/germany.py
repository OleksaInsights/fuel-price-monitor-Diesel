"""
germany.py - diesel prices for BERLIN.

SOURCE  : MTS-K (Markttransparenzstelle für Kraftstoffe, German federal price office),
          delivered by the free Tankerkönig API: https://creativecommons.tankerkoenig.de/
LICENCE : CC BY 4.0 - cite "Tankerkönig / MTS-K". Tankerkönig's terms do NOT allow
          passing on the raw data sets -> keep this repository PRIVATE and put only
          aggregated German results into the course ZIP.
UPDATES : stations must report every price change within 5 minutes.
KEY     : needs your personal API key, stored in GitHub as the secret
          TANKERKOENIG_API_KEY. The key is never written in this file.

HOW IT WORKS
  1. ONE request per run: all stations within 25 km of Berlin's centre
     (25 km is the maximum the API allows).
  2. We keep only stations in Berlin itself (place = Berlin or Berlin postcode).
  3. Diesel = field "diesel". Brand = field "brand".
  4. If the API says ok:false (e.g. wrong key), we stop immediately and do not
     retry - Tankerkönig asks users not to keep sending requests in that case.
"""

import os

import requests

from .common import USER_AGENT, make_row, to_number

URL = "https://creativecommons.tankerkoenig.de/json/list.php"
BERLIN_CENTRE = (52.5200, 13.4050)


class SkipCountry(Exception):
    """Raised when a country is deliberately skipped (e.g. key not set yet)."""


def is_berlin(station):
    place = (station.get("place") or "").lower()
    try:
        postcode = int(str(station.get("postCode") or "0").strip())
    except ValueError:
        postcode = 0
    return "berlin" in place or 10115 <= postcode <= 14199


def collect(run_time):
    api_key = os.environ.get("TANKERKOENIG_API_KEY", "").strip()
    if not api_key:
        raise SkipCountry("TANKERKOENIG_API_KEY not set yet - Germany skipped")

    params = {"lat": BERLIN_CENTRE[0], "lng": BERLIN_CENTRE[1], "rad": 25,
              "sort": "dist", "type": "all", "apikey": api_key}
    answer = requests.get(URL, params=params, headers={"User-Agent": USER_AGENT}, timeout=60)
    answer.raise_for_status()
    data = answer.json()
    if not data.get("ok"):
        # Never print the key in an error message.
        message = str(data.get("message", "API returned ok:false")).replace(api_key, "***")
        raise RuntimeError(f"Tankerkönig refused the request: {message}")

    rows = []
    for s in data.get("stations", []):
        if not is_berlin(s):
            continue
        price = to_number(s.get("diesel"))
        if price is None:
            continue
        address = f"{(s.get('street') or '').strip()} {(s.get('houseNumber') or '').strip()}".strip()
        rows.append(make_row(
            run_time, "DE", "Berlin", "Tankerkönig / MTS-K",
            station_id=s.get("id"),
            station_name=(s.get("name") or "").strip(),
            brand=(s.get("brand") or "").strip(),
            address=address,
            postcode=s.get("postCode"),
            latitude=s.get("lat"),
            longitude=s.get("lng"),
            price_eur=price,
            is_open=s.get("isOpen"),
        ))
    return rows
