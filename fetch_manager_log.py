"""
Pulls the Manager Log (CTUIT export -38) for a given business date.

Each date is exported on its own so every row can be tagged with a
"Business Date" column - that's what storage.upsert_monthly keys on to
replace a date's rows on re-pull. The rest of the columns are passed through
exactly as CTUIT exports them.
"""

from datetime import datetime

import pandas as pd

import ctuit_client

MANAGER_LOG_EXPORT_ID = -38

# OMLLogTypeID 0 / "All" = every log type, as in CTUIT's example request.
MANAGER_LOG_OPTIONS = [
    {"name": "OMLLogTypeID", "value": "0"},
    {"name": "OMLLogTypeID_text", "value": "All"},
]


def fetch_manager_log(business_date: str) -> pd.DataFrame:
    """business_date: 'YYYYMMDD', e.g. '20261206'. Returns an empty DataFrame
    when CTUIT has no log entries for that date."""
    iso_date = datetime.strptime(business_date, "%Y%m%d").strftime("%Y-%m-%d")
    content = ctuit_client.run_export(MANAGER_LOG_EXPORT_ID, iso_date, iso_date, MANAGER_LOG_OPTIONS)
    if not content:
        return pd.DataFrame()

    df = ctuit_client.content_to_dataframe(content)
    df.insert(0, "Business Date", business_date)
    return df
