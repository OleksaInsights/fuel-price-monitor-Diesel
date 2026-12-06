"""
spain.py - diesel prices for MADRID.

SOURCE  : Spanish Ministry for the Ecological Transition (MITECO),
          REST service "Precios Carburantes - Estaciones Terrestres"
          https://sedeaplicaciones.minetur.gob.es/ServiciosRESTCarburantes/PreciosCarburantes/
LICENCE : Spanish government open data (datos.gob.es) - free reuse, cite the source
UPDATES : every station must report its prices; the service refreshes about every 30 min.

HOW IT WORKS
  1. We download the stations of the province of Madrid (two official addresses are tried).
  2. We keep only stations in the municipality of Madrid.
  3. Diesel = the field "Precio Gasoleo A". Spain writes decimals with a comma
     ("1,489"), so we convert it to a number (1.489).
  4. Brand = the field "Rótulo" (the sign above the station).
  5. Spain gives one time stamp for the whole file ("Fecha"), not per station.
"""

from .common import ask_for_json, make_row, to_coordinate, to_number

# The ministry runs the same service under two addresses. We try both.
SERVERS = [
    "https://energia.serviciosmin.gob.es/ServiciosRestCarburantes/PreciosCarburantes/EstacionesTerrestres/",
    "https://sedeaplicaciones.minetur.gob.es/ServiciosRESTCarburantes/PreciosCarburantes/EstacionesTerrestres/",
]
MADRID_PROVINCE = "FiltroProvincia/28"   # 28 = province of Madrid (smaller answer)


def collect(run_time):
    # The Spanish server is sometimes busy or refuses cloud computers ("503").
    # We ask each address for the province of Madrid, with a short retry each.
    problems = []
    data = None
    for server in SERVERS:
        try:
            data = ask_for_json(server + MADRID_PROVINCE, timeout=90, tries=2, wait_seconds=20)
            break
        except RuntimeError as problem:
            problems.append(str(problem))
    if data is None:
        raise RuntimeError(" | ".join(problems))
    file_time = data.get("Fecha", "")                 # e.g. "08/12/2026 14:31:02"
    rows = []
    for s in data.get("ListaEESSPrecio", []):
        if (s.get("Municipio") or "").strip().lower() != "madrid":
            continue
        if (s.get("Provincia") or "").strip().upper() != "MADRID":
            continue
        price = to_number(s.get("Precio Gasoleo A"))
        if price is None:
            continue
        rows.append(make_row(
            run_time, "ES", "Madrid", "MITECO (minetur.gob.es)",
            station_id=s.get("IDEESS"),
            station_name=(s.get("Rótulo") or "").strip(),
            brand=(s.get("Rótulo") or "").strip(),
            address=(s.get("Dirección") or "").strip(),
            postcode=(s.get("C.P.") or "").strip(),
            latitude=to_coordinate(s.get("Latitud")),
            longitude=to_coordinate(s.get("Longitud (WGS84)")),
            price_eur=price,
            price_updated_at=file_time,
        ))
    return rows
