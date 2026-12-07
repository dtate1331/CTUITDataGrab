"""
Date helpers for the rolling-window pull.
"""

from datetime import date, timedelta


def get_business_dates(n_days: int, end_date: date = None) -> list[str]:
    """
    Returns n_days consecutive business dates as 'YYYYMMDD' strings, oldest first,
    ending at end_date (default: yesterday - "today" usually isn't closed out /
    fully settled in CTUIT yet, so pulling it tends to give incomplete data).
    """
    if end_date is None:
        end_date = date.today() - timedelta(days=1)
    return [(end_date - timedelta(days=i)).strftime("%Y%m%d") for i in range(n_days - 1, -1, -1)]
