"""
Stores freshly-pulled data as one CSV per calendar month, in one folder per
data type (e.g. sales_items/sales_items_2026-10.csv), so history accumulates
over time without duplicating or leaving stale rows behind - and each folder
can be loaded directly with Power Query's "From Folder" connector.

Splitting by month keeps every file small enough to open in Excel and means a
daily run only rewrites the one or two months its window touches.
"""

import os
import time
import pandas as pd


def upsert_monthly(new_df: pd.DataFrame, folder: str, prefix: str, date_column: str, window_dates: list[str]) -> list[str]:
    """
    Merges new_df into the monthly CSVs <folder>/<prefix>_YYYY-MM.csv.

    For every month the window touches, any existing rows in that month's file
    whose date_column value falls inside window_dates are DROPPED and replaced
    by new_df's rows - i.e. this run's fresh pull fully supersedes whatever was
    previously stored for those dates. This matters because managers can go back and
    edit or add log entries after the fact (e.g. finishing up the previous
    night's notes the next morning) - a naive append
    would leave the old, now-wrong rows sitting alongside the corrected ones.
    Rows for dates outside the window (and months outside it) are left
    untouched, so history just accumulates run over run.

    window_dates are 'YYYYMMDD' strings. Returns the 'YYYY-MM' months written.
    """
    os.makedirs(folder, exist_ok=True)
    has_dates = date_column in new_df.columns  # an empty pull has no columns at all
    written = []

    for ym in sorted({d[:6] for d in window_dates}):
        month = f"{ym[:4]}-{ym[4:]}"
        month_dates = [d for d in window_dates if d[:6] == ym]
        path = os.path.join(folder, f"{prefix}_{month}.csv")
        new_rows = new_df[new_df[date_column].str[:6] == ym] if has_dates else new_df

        if os.path.exists(path):
            existing = pd.read_csv(path, dtype={date_column: str}, low_memory=False)
            existing = existing[~existing[date_column].isin(month_dates)]
            combined = pd.concat([existing, new_rows], ignore_index=True) if len(new_rows) else existing
        elif len(new_rows):
            combined = new_rows
        else:
            continue  # nothing stored and nothing new for this month

        combined = combined.sort_values(date_column, kind="stable").reset_index(drop=True)
        _write_atomic(combined, path)
        written.append(month)

    return written


def latest_date(folder: str, prefix: str, date_column: str) -> str | None:
    """Returns the newest date_column value saved in <folder>/<prefix>_YYYY-MM.csv,
    or None if no monthly file exists yet. Only the newest month's file is read."""
    if not os.path.isdir(folder):
        return None
    files = sorted(
        name for name in os.listdir(folder)
        if name.startswith(f"{prefix}_") and name.endswith(".csv")
    )
    for name in reversed(files):  # newest month first; skip any empty file
        dates = pd.read_csv(os.path.join(folder, name), dtype={date_column: str}, usecols=[date_column])[date_column]
        if len(dates.dropna()):
            return dates.max()
    return None


def _write_atomic(df: pd.DataFrame, path: str):
    """Writes to a temp file next to path, then swaps it in - so a crash or a
    killed run mid-write can never leave a half-written file. The temp file
    ends in .tmp, not .csv, so Power Query's folder connector (filtered to
    .csv) never picks it up. Retries the swap briefly in case OneDrive is
    holding the file while it uploads; still fails (loudly) if it stays locked,
    e.g. open in Excel."""
    tmp_path = path + ".tmp"
    df.to_csv(tmp_path, index=False)
    for attempt in range(6):
        try:
            os.replace(tmp_path, path)
            return
        except PermissionError:
            if attempt == 5:
                raise
            time.sleep(5)
