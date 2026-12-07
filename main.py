"""
Entry point for scheduled runs. Every run pulls the trailing WINDOW_DAYS of
business dates (ending yesterday) from CTUIT and upserts the results into
monthly CSVs in MANAGER_LOG_DIR (default OUTPUT_DIR/manager_log):
    manager_log_2026-12.csv
This folder is the growing "database" (load it with Power Query's From Folder
connector). Each run's fresh pull replaces whatever was previously stored for
those same dates (picks up log entries edited after the fact), while older
history outside the window just accumulates.

Usage:
    python main.py                        # trailing WINDOW_DAYS ending yesterday
    python main.py 20261101 20261130      # a specific date range (backfill)
"""

import sys
from datetime import datetime, timedelta

import pandas as pd

import config
import date_utils
import fetch_manager_log
import runlock
import storage

WINDOW_DAYS = 14


def main():
    runlock.acquire()  # refuse to run alongside another pull (see runlock.py)

    if len(sys.argv) == 3:
        dates = _date_range(sys.argv[1], sys.argv[2])
    else:
        dates = date_utils.get_business_dates(WINDOW_DAYS)
    pull_and_store(dates)


def pull_and_store(dates: list[str]):
    """Pulls the given 'YYYYMMDD' business dates and upserts them into the
    monthly CSVs. Works one calendar month at a time - one CTUIT export per
    month, saved before moving on - so a long backfill that fails partway
    keeps every month it already finished."""
    print(f"Pulling business dates {dates[0]} through {dates[-1]} ({len(dates)} days)")

    for month in sorted({d[:6] for d in dates}):
        month_dates = [d for d in dates if d[:6] == month]
        df = fetch_manager_log.fetch_manager_log(month_dates[0], month_dates[-1])
        _store(df, config.MANAGER_LOG_DIR, "manager_log", month_dates)


def _store(df: pd.DataFrame, folder: str, name: str, dates: list[str]):
    """Writes df into <folder>/<name>_YYYY-MM.csv (one file per month)."""
    months = storage.upsert_monthly(df, folder, name, "Business Date", dates)
    print(f"{name}: {len(df)} rows refreshed in {', '.join(months) or 'no months (no data)'}")


def _date_range(start: str, end: str) -> list[str]:
    """Every 'YYYYMMDD' date from start through end, inclusive."""
    first = datetime.strptime(start, "%Y%m%d")
    last = datetime.strptime(end, "%Y%m%d")
    if last < first:
        raise SystemExit("End date is before start date.")
    return [(first + timedelta(days=i)).strftime("%Y%m%d") for i in range((last - first).days + 1)]


if __name__ == "__main__":
    main()
