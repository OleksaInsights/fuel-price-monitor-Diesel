"""
france.py - diesel prices for PARIS.

SOURCE  : French Ministry of Economy, "Prix des carburants - Flux instantané - v2"
          https://data.economie.gouv.fr/explore/dataset/prix-des-carburants-en-france-flux-instantane-v2/
LICENCE : Licence Ouverte / Etalab 2.0 (free reuse, cite the source)
UPDATES : the ministry refreshes this data every 10 minutes.

HOW IT WORKS
  1. We ask the ministry's API for all stations whose postcode starts with "75"
     (75 = the city of Paris), and only the columns we need.
  2. For each station we keep the diesel price ("gazole_prix") and the time the
     station last changed that price ("gazole_maj").
  3. Note: the French data has NO brand column. Brands for Paris are added later
     from OpenStreetMap (see tools/make_brand_reference.py).
"""

from .common import ask_for_json, make_row, to_number

URL = ("https://data.economie.gouv.fr/api/explore/v2.1/catalog/datasets/"
       "prix-des-carburants-en-france-flux-instantane-v2/exports/json")
COLUMNS_WE_NEED = "id,adresse,ville,cp,geom,gazole_prix,gazole_maj"


def collect(run_time):
    params = {"select": COLUMNS_WE_NEED, "where": 'startswith(cp, "75")'}
    try:
        records = ask_for_json(URL, params=params)
    except RuntimeError:
        # Backup plan: if the filtered request fails, download everything
        # (about 11,000 stations) and keep Paris ourselves.
        records = ask_for_json(URL, params={"select": COLUMNS_WE_NEED}, timeout=180)

    rows = []
    for r in records:
        postcode = str(r.get("cp") or "")
        if not postcode.startswith("75"):
            continue                                  # not Paris
        price = to_number(r.get("gazole_prix"))
        if price is None:
            continue                                  # station sells no diesel
        geom = r.get("geom") or {}
        rows.append(make_row(
            run_time, "FR", "Paris", "data.economie.gouv.fr",
            station_id=r.get("id"),
            station_name="",                          # not provided by the source
            brand="",                                 # added later from OpenStreetMap
            address=(r.get("adresse") or "").strip(),
            postcode=postcode,
            latitude=geom.get("lat"),
            longitude=geom.get("lon"),
            price_eur=price,
            price_updated_at=r.get("gazole_maj") or "",
        ))
    return rows
