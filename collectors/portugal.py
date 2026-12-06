"""
portugal.py - diesel prices for LISBON (Lisboa).

SOURCE  : DGEG - Direção-Geral de Energia e Geologia, "Preços dos Combustíveis Online"
          https://precoscombustiveis.dgeg.gov.pt/
LICENCE : DGEG public data - free reuse with source attribution
UPDATES : by law every station reports its price whenever it changes it.

HOW IT WORKS
  1. We ask DGEG's search service for stations in the district of Lisboa (id 11)
     that sell "Gasóleo simples" (fuel id 2101 = ordinary diesel).
  2. The answer comes in pages of up to 500 stations; we read all pages.
  3. We keep only stations in the municipality of Lisboa (the capital itself).
  4. Prices look like "1,679 €" -> converted to 1.679. Brand = field "Marca".
"""

from .common import ask_for_json, make_row, to_number

URL = "https://precoscombustiveis.dgeg.gov.pt/api/PrecoComb/PesquisarPostos"
DIESEL_ID = 2101          # Gasóleo simples
LISBOA_DISTRICT_ID = 11
PAGE_SIZE = 500


def collect(run_time):
    rows = []
    page = 1
    while True:
        params = {"idsTiposComb": DIESEL_ID, "idDistrito": LISBOA_DISTRICT_ID,
                  "qtdPorPagina": PAGE_SIZE, "pagina": page}
        data = ask_for_json(URL, params=params)
        stations = data.get("resultado") or []
        for s in stations:
            if (s.get("Municipio") or "").strip().lower() != "lisboa":
                continue
            price = to_number(s.get("Preco"))
            if price is None:
                continue
            rows.append(make_row(
                run_time, "PT", "Lisboa", "DGEG",
                station_id=s.get("Id"),
                station_name=(s.get("Nome") or "").strip(),
                brand=(s.get("Marca") or "").strip(),
                address=(s.get("Morada") or "").strip(),
                postcode=(s.get("CodPostal") or "").strip(),
                latitude=s.get("Latitude"),
                longitude=s.get("Longitude"),
                price_eur=price,
                price_updated_at=s.get("DataAtualizacao") or "",
            ))
        if len(stations) < PAGE_SIZE:      # last page reached
            break
        page += 1
        if page > 20:                      # safety stop, should never happen
            break
    return rows
