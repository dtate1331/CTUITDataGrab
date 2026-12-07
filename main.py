"""
Entry point for scheduled runs. Adds new Manager Log days from CTUIT to the
monthly CSVs in MANAGER_LOG_DIR (default OUTPUT_DIR/manager_log):
    manager_log_2026-12.csv
This folder is the growing "database" (load it with Power Query's From Folder
connector).

Each daily run picks up where the files leave off: it pulls every business
date from the day after the newest one already saved through yesterday. Days
already saved are never pulled again, and if a run was missed (PC off, CTUIT
down) the next one fills the gap.

Usage:
    python main.py                        # add any new days through yesterday
    python main.py 20261101 20261130      # re-pull a specific date range,
                                          # replacing those days' rows
"""

import sys
from datetime import datetime, timedelta

import pandas as pd

import config
import date_utils
import fetch_manager_log
import runlock
import storage

NAME = "manager_log"


def main():
    runlock.acquire()  # refuse to run alongside another pull (see runlock.py)

    if len(sys.argv) == 3:
        dates = _date_range(sys.argv[1], sys.argv[2])
    else:
        dates = _new_dates()
        if not dates:
            print("Already up to date through yesterday - nothing to pull.")
            return
    pull_and_store(dates)


def _new_dates() -> list[str]:
    """Business dates from the day after the newest saved one through
    yesterday. If nothing is saved yet, just yesterday."""
    yesterday = date_utils.get_business_dates(1)[0]
    latest = storage.latest_date(config.MANAGER_LOG_DIR, NAME, "Business Date")
    if latest is None:
        return [yesterday]
    start = (datetime.strptime(latest, "%Y%m%d") + timedelta(days=1)).strftime("%Y%m%d")
    return _date_range(start, yesterday) if start <= yesterday else []


def pull_and_store(dates: list[str]):
    """Pulls the given 'YYYYMMDD' business dates and saves them into the
    monthly CSVs. Works one calendar month at a time - one CTUIT export per
    month, saved before moving on - so a long pull that fails partway keeps
    every month it already finished."""
    print(f"Pulling business dates {dates[0]} through {dates[-1]} ({len(dates)} days)")

    for month in sorted({d[:6] for d in dates}):
        month_dates = [d for d in dates if d[:6] == month]
        df = fetch_manager_log.fetch_manager_log(month_dates[0], month_dates[-1])
        _store(df, config.MANAGER_LOG_DIR, month_dates)


def _store(df: pd.DataFrame, folder: str, dates: list[str]):
    """Writes df into <folder>/manager_log_YYYY-MM.csv (one file per month)."""
    months = storage.upsert_monthly(df, folder, NAME, "Business Date", dates)
    print(f"{NAME}: {len(df)} rows saved in {', '.join(months) or 'no months (no data)'}")


def _date_range(start: str, end: str) -> list[str]:
    """Every 'YYYYMMDD' date from start through end, inclusive."""
    first = datetime.strptime(start, "%Y%m%d")
    last = datetime.strptime(end, "%Y%m%d")
    if last < first:
        raise SystemExit("End date is before start date.")
    return [(first + timedelta(days=i)).strftime("%Y%m%d") for i in range((last - first).days + 1)]


if __name__ == "__main__":
    main()
