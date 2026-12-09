# Diesel Price Monitor – five EU capitals

Business Programming course, Option C – Automated Market Price Comparison.

**Business question:** How much do diesel prices differ between brands and between
times of day (including nights and weekends) in Paris, Madrid, Lisbon, Berlin and Vienna?

## What this project does

A small Python program collects the current diesel price of the filling stations in five
capitals from **official government price databases**. A GitHub Actions "robot" runs it
automatically every 3 hours (8 snapshots per day, day and night), collecting all five capitals
at the same moment, over at least 7 days.

| Capital | Source (official) | How often we collect | Brand available? |
|---|---|---|---|
| Paris (FR) | Ministry of Economy – *Prix des carburants, flux instantané v2* (data.economie.gouv.fr) | every 3 hours | no → added from OpenStreetMap |
| Madrid (ES) | Ministry for the Ecological Transition (MITECO) REST service | every 3 hours | yes ("Rótulo") |
| Lisboa (PT) | DGEG – *Preços dos Combustíveis Online* | every 3 hours | yes ("Marca") |
| Berlin (DE) | MTS-K via the Tankerkönig API (free key) | every 3 hours | yes |
| Wien (AT) | E-Control Spritpreisrechner API | every 3 hours | names only → cleaned later |

Fuel: diesel only (FR *Gazole*, ES *Gasóleo A*, PT *Gasóleo simples*, DE *Diesel*, AT *DIE*).

## Project structure

```
run_all.py                     the conductor: runs the country collectors and saves results
collectors/common.py           shared tools (polite requests, number cleaning, saving, log)
collectors/france.py           Paris
collectors/spain.py            Madrid
collectors/portugal.py         Lisboa
collectors/germany.py          Berlin (needs the TANKERKOENIG_API_KEY secret)
collectors/austria.py          Wien
tools/overpass_turbo_query.txt  one-off query (run in the browser) for station brands from OpenStreetMap
tools/make_brand_reference.py  same download as a script (OpenStreetMap servers refuse GitHub's computers)
.github/workflows/collect.yml  the 3-hourly schedule (GitHub Actions)
data/<COUNTRY>/<date>.csv      collected prices, one file per country per day
data/collection_log.csv        one line per country per run (status + number of stations)
analysis/clean.py              builds the cleaned data (runs after every collection)
analysis/brands.py             brand name harmonisation and categories
analysis/dashboard.py          builds the dashboard and report charts
data/clean/diesel_clean.csv    cleaned data: one row per station per snapshot
data/clean/daily_summary.csv   one row per capital per day (Excel-friendly)
data/clean/cleaning_log.csv    what the cleaning removed / flagged
dashboard/index.html           interactive dashboard (download and open in a browser)
dashboard/charts/*.png         charts for the written report
tools/daily_report.py          daily health check of the collection
```

## Cleaning and analysis

After every collection the robot runs `analysis/clean.py` and `analysis/dashboard.py`.
The raw data is never changed; the clean files and the dashboard are rebuilt from scratch.

Cleaning: test runs before 7 Dec 2026 excluded · duplicates removed · impossible prices
(below 0.80 or above 3.50 EUR/L) removed · unusual prices (more than max(0.30 EUR, 4 x MAD)
from the capital's median in the same snapshot, e.g. motorway stations) **flagged and left out of the
analysis** · brands harmonised (e.g. Total / TotalEnergies / Total Access → TotalEnergies) and
grouped into **major / discount / supermarket / independent** · local time, weekday, part of day ·
price change versus the station's previous snapshot.

Dashboard questions: (1) price levels by capital, (2) cheapest and most expensive brands per capital,
(3) international brands across capitals, (4) time of day, (5) weekday vs weekend,
(6) how often prices change, (7) savings on a 50-litre tank, (8) data quality.

## How to run

**Automatically:** nothing to do – GitHub Actions runs `run_all.py` every 3 hours at minute 5 (UTC):
00:05, 03:05, 06:05, 09:05, 12:05, 15:05, 18:05, 21:05 UTC.

**Manually on GitHub:** *Actions* tab → *Collect diesel prices* → *Run workflow* (same as the automatic run).

**On your own computer (optional):**
```
pip install -r requirements.txt
python run_all.py
```
For Berlin, first set your key: `export TANKERKOENIG_API_KEY=your-key` (Mac/Linux).

## Responsible collection

* Only official public price data, no personal data.
* One request per country per run (Vienna: 48 small requests with 1-second pauses).
* One run every 3 hours; retries are limited; Tankerkönig requests are never retried.
* Every request identifies the project (User-Agent).

## Known limitations

* **Vienna:** E-Control returns only the cheapest stations near each search point,
  so Austrian prices are biased towards cheap stations.
* **Berlin:** Tankerkönig's terms do not allow passing on the raw data, so this repository
  is private and only aggregated German results are shared.
* **Madrid:** the source gives one time stamp per file, not per station.
* **Paris:** no brand in the official data; brands are matched from OpenStreetMap by location.
  The brand list (`data/reference/osm_fuel_stations.csv`) was downloaded once via
  [Overpass Turbo](https://overpass-turbo.eu/) with `tools/overpass_turbo_query.txt`, because the
  OpenStreetMap servers refused requests from GitHub Actions.
* Prices include each country's taxes, so price levels between countries mainly reflect tax.

## Sources and licences

| Capital | Source | Data / API address | Licence |
|---|---|---|---|
| Paris | Ministère de l'Économie – [Prix des carburants en France, flux instantané v2](https://data.economie.gouv.fr/explore/dataset/prix-des-carburants-en-france-flux-instantane-v2/) | [API](https://data.economie.gouv.fr/api/explore/v2.1/catalog/datasets/prix-des-carburants-en-france-flux-instantane-v2/records?limit=5) | [Licence Ouverte / Etalab 2.0](https://www.etalab.gouv.fr/licence-ouverte-open-licence/) |
| Madrid | Ministerio para la Transición Ecológica y el Reto Demográfico – [Precio de carburantes en las gasolineras españolas](https://datos.gob.es/en/catalogo/e05068001-precio-de-carburantes-en-las-gasolineras-espanolas) | [REST service](https://sedeaplicaciones.minetur.gob.es/ServiciosRESTCarburantes/PreciosCarburantes/help) | [datos.gob.es reuse conditions](https://datos.gob.es/en/terms) |
| Lisboa | DGEG – [Preços dos Combustíveis Online](https://precoscombustiveis.dgeg.gov.pt/) | [API example (diesel, Lisbon district)](https://precoscombustiveis.dgeg.gov.pt/api/PrecoComb/PesquisarPostos?idsTiposComb=2101&idDistrito=11&qtdPorPagina=50&pagina=1) | DGEG public data, cite source |
| Berlin | MTS-K via [Tankerkönig](https://creativecommons.tankerkoenig.de/) | [API documentation](https://creativecommons.tankerkoenig.de/) | [CC BY 4.0](https://creativecommons.org/licenses/by/4.0/) |
| Wien | E-Control – [Spritpreisrechner](https://www.spritpreisrechner.at/) | [API documentation](https://api.e-control.at/sprit/1.0/doc/) | E-Control, cite source |
| Brands | [OpenStreetMap](https://www.openstreetmap.org/) via [Overpass API](https://overpass-api.de/) | – | [ODbL](https://www.openstreetmap.org/copyright) – © OpenStreetMap contributors |
