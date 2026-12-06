"""
run_all.py - the "conductor". The GitHub robot runs THIS file every hour.

What it does each time it runs:
  1. Notes the current time (UTC).
  2. Decides which countries to collect:
       - Paris, Madrid, Lisboa: every hour
       - Berlin, Wien: every 3 hours (00, 03, 06, ... UTC) to stay gentle
     (with --all, e.g. for a manual test, it collects all five at once)
  3. Runs each country's recipe. If one country fails, the others still run.
  4. Saves the rows and writes one log line per country.

Run it yourself (optional):   python run_all.py --all
"""

import argparse
import sys
import traceback

from collectors import austria, france, germany, portugal, spain
from collectors.common import now_utc, save_rows, write_log
from collectors.germany import SkipCountry

HOURLY = {"FR": france, "ES": spain, "PT": portugal}
EVERY_3_HOURS = {"DE": germany, "AT": austria}


def main():
    parser = argparse.ArgumentParser(description="Collect diesel prices for 5 capitals.")
    parser.add_argument("--all", action="store_true", help="collect all five countries now")
    args = parser.parse_args()

    run_time = now_utc()
    countries = dict(HOURLY)
    if args.all or run_time.hour % 3 == 0:
        countries.update(EVERY_3_HOURS)

    print(f"Run at {run_time.isoformat()} - countries: {', '.join(countries)}")
    successes = 0
    for code, module in countries.items():
        try:
            rows = module.collect(run_time)
            save_rows(code, rows, run_time)
            status = "ok" if rows else "empty"
            write_log(run_time, code, status, len(rows))
            print(f"  {code}: {status}, {len(rows)} stations")
            successes += 1
        except SkipCountry as reason:
            write_log(run_time, code, "skipped", 0, str(reason))
            print(f"  {code}: skipped - {reason}")
        except Exception as problem:  # any error: log it, continue with next country
            write_log(run_time, code, "error", 0, f"{type(problem).__name__}: {problem}")
            print(f"  {code}: ERROR - {problem}")
            traceback.print_exc()

    # Exit with an error code only if NOTHING worked, so GitHub shows a red cross.
    if successes == 0:
        sys.exit(1)


if __name__ == "__main__":
    main()
