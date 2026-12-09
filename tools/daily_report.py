"""
daily_report.py - the morning health check of the data collection.

Reads data/collection_log.csv and data/<COUNTRY>/*.csv and prints a short report:
  - overall status (ALL OK / PROBLEMS)
  - totals: rows, snapshots, unique stations - in total and in the last 24 hours
  - per country: runs ok in the last 24 h (expected 8), stations per run,
    sudden drops in station count, diesel price average/min/max, impossible prices
  - missed run slots (the robot should run every 3 hours at about :05 UTC)
  - progress: full days collected, weekend coverage, towards 7 and 14 days

Run:  python tools/daily_report.py            (looks at the last 24 hours)
"""

import csv
import statistics
from collections import defaultdict
from datetime import datetime, timedelta, timezone
from pathlib import Path

DATA = Path(__file__).resolve().parent.parent / "data"
COUNTRIES = {"FR": "Paris", "ES": "Madrid", "PT": "Lisboa", "DE": "Berlin", "AT": "Wien"}
RUNS_PER_DAY = 8
PRICE_MIN, PRICE_MAX = 0.80, 3.50        # anything outside is an impossible diesel price
DROP_WARNING = 0.70                      # warn if a run has < 70 % of the usual station count
SCHEDULE_START = datetime(2026, 12, 7, 0, 0, tzinfo=timezone.utc)  # first automatic 3-hour run


def parse_time(text):
    return datetime.fromisoformat(text)


def slot(t):
    """The 3-hour schedule slot a run belongs to (00, 03, 06 ... UTC)."""
    return t.replace(hour=t.hour - t.hour % 3, minute=0, second=0, microsecond=0)


def main(now=None):
    now = now or datetime.now(timezone.utc)
    since = now - timedelta(hours=24)
    problems = []

    # ---- 1. the log: one line per country per run ----
    log = list(csv.DictReader((DATA / "collection_log.csv").open(encoding="utf-8")))
    for row in log:
        row["t"] = parse_time(row["run_time_utc"])
    recent_log = [r for r in log if r["t"] >= since]

    # ---- 2. the price rows ----
    rows = defaultdict(list)
    for code in COUNTRIES:
        for f in sorted((DATA / code).glob("*.csv")):
            for r in csv.DictReader(f.open(encoding="utf-8")):
                r["t"] = parse_time(r["run_time_utc"])
                rows[code].append(r)

    all_rows = [r for code in rows for r in rows[code]]
    recent_rows = [r for r in all_rows if r["t"] >= since]
    lines = []
    lines.append(f"Diesel collection report - {now:%a %d %b %Y, %H:%M} UTC (last 24 h since {since:%d %b %H:%M} UTC)")
    lines.append("")
    lines.append("TOTALS")
    lines.append(f"  Price rows:       {len(all_rows):,} in total | {len(recent_rows):,} in the last 24 h")
    lines.append(f"  Snapshots (runs): {len({r['run_time_utc'] for r in all_rows})} in total | "
                 f"{len({r['run_time_utc'] for r in recent_rows})} in the last 24 h")
    lines.append(f"  Unique stations:  {len({(r['country'], r['station_id']) for r in all_rows}):,}")
    lines.append("")

    # ---- 3. per country ----
    lines.append("PER CAPITAL (last 24 h)")
    expected_slots = []
    s = slot(since) + timedelta(hours=3)
    while s <= now - timedelta(minutes=30):       # give the robot 30 min to finish
        if s >= SCHEDULE_START:
            expected_slots.append(s)
        s += timedelta(hours=3)

    for code, city in COUNTRIES.items():
        mine = [r for r in recent_log if r["country"] == code]
        ok_runs = [r for r in mine if r["status"] == "ok"]
        failed = [r for r in mine if r["status"] in ("error", "empty", "skipped")]
        ok_slots = {slot(r["t"]) for r in ok_runs}
        missed = [x for x in expected_slots if x not in ok_slots]

        per_run_all = defaultdict(int)
        for r in rows[code]:
            per_run_all[r["run_time_utc"]] += 1
        recent_counts = [n for t, n in per_run_all.items() if parse_time(t) >= since]
        older_counts = [n for t, n in per_run_all.items() if parse_time(t) < since]
        usual = statistics.median(older_counts or recent_counts or [0])

        prices = [float(r["price_eur"]) for r in rows[code] if r["t"] >= since and r["price_eur"]]
        impossible = [p for p in prices if not PRICE_MIN <= p <= PRICE_MAX]

        total_rows = len(rows[code])
        recent_n = sum(recent_counts)
        line = (f"  {code} {city:7} rows {total_rows:,} total / {recent_n:,} new | "
                f"runs ok {len(ok_slots)}/{max(len(expected_slots), len(ok_slots)) or RUNS_PER_DAY}")
        if recent_counts:
            line += f" | stations/run {min(recent_counts)}-{max(recent_counts)} (usual {usual:.0f})"
        if prices:
            line += (f" | price avg {statistics.mean(prices):.3f} "
                     f"min {min(prices):.3f} max {max(prices):.3f} EUR")
        lines.append(line)

        if missed:
            problems.append(f"{city}: missed/failed run slots " +
                            ", ".join(f"{x:%d %b %H:%M}" for x in missed) + " UTC")
        for r in failed:
            problems.append(f"{city}: {r['status']} at {r['t']:%d %b %H:%M} UTC - {r['message'][:120]}")
        if recent_counts and usual and min(recent_counts) < DROP_WARNING * usual:
            problems.append(f"{city}: station count dropped to {min(recent_counts)} (usual {usual:.0f})")
        if impossible:
            problems.append(f"{city}: {len(impossible)} impossible prices (outside {PRICE_MIN}-{PRICE_MAX} EUR)")
        if not ok_runs:
            last_ok = max((r["t"] for r in log if r["country"] == code and r["status"] == "ok"), default=None)
            problems.append(f"{city}: NO successful run in 24 h (last success: "
                            f"{last_ok:%d %b %H:%M} UTC)" if last_ok else f"{city}: never succeeded")

    # ---- 4. progress ----
    full_days = defaultdict(int)
    for r in log:
        if r["status"] == "ok" and r["t"] >= SCHEDULE_START:
            full_days[(r["t"].date(), r["country"])] += 1
    days = sorted({d for d, _ in full_days})
    complete = [d for d in days if all(full_days[(d, c)] >= RUNS_PER_DAY - 1 for c in COUNTRIES)]
    weekend = [d for d in complete if d.weekday() >= 5]
    lines.append("")
    lines.append("PROGRESS")
    lines.append(f"  Days with (almost) all 8 runs in all 5 capitals: {len(complete)} "
                 f"(target 7, optional 14) | weekend days covered: {len(weekend)}")
    if days:
        lines.append(f"  Collecting since {days[0]:%a %d %b}")

    status = "ALL OK" if not problems else f"PROBLEMS ({len(problems)})"
    header = [f"STATUS: {status}"] + [f"  ! {p}" for p in problems] + [""]
    print("\n".join(header + lines))
    return 0 if not problems else 1


if __name__ == "__main__":
    main()
