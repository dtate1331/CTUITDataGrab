"""
Pulls the Manager Log (CTUIT export -38) for a range of business dates.

The whole range is exported in one CTUIT job (a month takes about a minute;
one job per day would be ~30s each). Each row is tagged with a "Business Date"
('YYYYMMDD') taken from CTUIT's own "Log Date" column - that's what
storage.upsert_monthly keys on to replace a date's rows on re-pull. The rest
of the columns are passed through exactly as CTUIT exports them.
"""

from datetime import datetime, timedelta

import pandas as pd

import ctuit_client

MANAGER_LOG_EXPORT_ID = -38

# OMLLogTypeID 0 / "All" = every log type, as in CTUIT's example request.
MANAGER_LOG_OPTIONS = [
    {"name": "OMLLogTypeID", "value": "0"},
    {"name": "OMLLogTypeID_text", "value": "All"},
]


def fetch_manager_log(start_date: str, end_date: str) -> pd.DataFrame:
    """start_date / end_date: 'YYYYMMDD', both inclusive. Returns an empty
    DataFrame when CTUIT has no log entries in the range. If CTUIT says the
    range is too large to export, falls back to one export per day."""
    start_iso = _iso(start_date)
    end_iso = _iso(end_date)
    try:
        content = ctuit_client.run_export(MANAGER_LOG_EXPORT_ID, start_iso, end_iso, MANAGER_LOG_OPTIONS)
    except ctuit_client.ExportTooLarge:
        if start_date == end_date:
            raise
        print(f"  {start_date}-{end_date} too large for one export; pulling day by day")
        return pd.concat([fetch_manager_log(d, d) for d in _days(start_date, end_date)], ignore_index=True)

    if not content:
        return pd.DataFrame()

    df = ctuit_client.content_to_dataframe(content)
    df.insert(0, "Business Date", pd.to_datetime(df["Log Date"], format="%m/%d/%Y").dt.strftime("%Y%m%d"))
    return df


def _iso(yyyymmdd: str) -> str:
    return datetime.strptime(yyyymmdd, "%Y%m%d").strftime("%Y-%m-%d")


def _days(start: str, end: str) -> list[str]:
    first = datetime.strptime(start, "%Y%m%d")
    last = datetime.strptime(end, "%Y%m%d")
    return [(first + timedelta(days=i)).strftime("%Y%m%d") for i in range((last - first).days + 1)]
