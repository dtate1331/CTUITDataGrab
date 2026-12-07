"""
Client for CTUIT's (RADAR) export API. Every export is a three-step job:

    1. POST /api/Export/Queue               -> queues the export, returns its id
    2. GET  /api/Export/Queue/{id}          -> poll until status is Complete
    3. GET  /api/Export/Queue/{id}/Content  -> download the finished file

run_export() wraps all three, so callers just ask for an export and get the
file's bytes back (or None when CTUIT reports there is no data).
"""

import io
import time

import pandas as pd
import requests
from requests.adapters import HTTPAdapter
from urllib3.util.retry import Retry

import config

_QUEUE_URL = f"{config.CTUIT_BASE_URL}/api/Export/Queue"

# Export queue status values, from CTUIT's API docs.
STATUS_SCHEDULED = 1
STATUS_PROCESSING = 2
STATUS_COMPLETE = 3
STATUS_ERRORED = 4
STATUS_NO_DATA = 5
STATUS_NOT_CONFIGURED = 6
STATUS_TOO_LARGE = 7

_STATUS_NAMES = {
    1: "Scheduled", 2: "Processing", 3: "Complete", 4: "Errored",
    5: "NoData", 6: "NotConfigured", 7: "TooLarge",
}

POLL_INTERVAL_SECONDS = 5
POLL_TIMEOUT_SECONDS = 15 * 60

# Shared session used for every CTUIT call. Retries transient failures
# (dropped connections, timeouts, rate limiting, 5xx) with exponential backoff
# - 2, 4, 8, 16, 32s - so one network blip doesn't fail a whole scheduled run.
# 4xx errors other than 429 (bad token, bad export id) are NOT retried.
# POST is retried too: at worst a retry queues a duplicate export job on
# CTUIT's side, which is harmless - we only ever read the one whose id we got.
session = requests.Session()
session.mount("https://", HTTPAdapter(max_retries=Retry(
    total=5,
    backoff_factor=2,
    status_forcelist=[429, 500, 502, 503, 504],
    allowed_methods=["GET", "POST"],
    raise_on_status=False,
)))


class ExportFailed(RuntimeError):
    """CTUIT finished the export job but could not produce a file."""


class ExportTooLarge(ExportFailed):
    """CTUIT refused the export because the date range has too much data."""


def _headers(accept: str = "application/json") -> dict:
    return {
        "accept": accept,
        "X-UserId": str(config.CTUIT_USER_ID),
        "X-UserAuthToken": config.CTUIT_AUTH_TOKEN,
    }


def _get_field(obj: dict, name: str):
    """Reads a field from a CTUIT JSON response regardless of key casing
    (e.g. 'id' vs 'ID' vs 'Id')."""
    for key, value in obj.items():
        if key.lower() == name.lower():
            return value
    raise KeyError(f"'{name}' not found in CTUIT response: {obj}")


def queue_export(export_id: int, start_date: str, end_date: str,
                 options: list[dict] | None = None,
                 location_group_id: int | None = None,
                 output_type: int = 1) -> int:
    """
    Step 1: queues an export and returns the queue id to poll.
    start_date / end_date: 'YYYY-MM-DD' (both inclusive; equal for one day).
    options: the export's [{'name': ..., 'value': ...}] option list.
    """
    payload = {
        "startDate": f"{start_date}T00:00:00",
        "endDate": f"{end_date}T00:00:00",
        "exportID": export_id,
        "locationGroupID": location_group_id or config.CTUIT_LOCATION_GROUP_ID,
        "outputType": output_type,
        "options": options or [],
    }
    headers = _headers()
    headers["content-Type"] = "application/json-patch+json"

    response = session.post(_QUEUE_URL, headers=headers, json=payload, timeout=60)
    response.raise_for_status()
    return _get_field(response.json(), "id")


def get_status(queue_id: int) -> int:
    """Step 2: returns the export's current status code (see STATUS_* above)."""
    response = session.get(f"{_QUEUE_URL}/{queue_id}", headers=_headers(), timeout=60)
    response.raise_for_status()
    return int(_get_field(response.json(), "status"))


def get_content(queue_id: int) -> bytes:
    """Step 3: downloads the finished export file."""
    response = session.get(f"{_QUEUE_URL}/{queue_id}/Content", headers=_headers("*/*"), timeout=300)
    response.raise_for_status()
    return response.content


def wait_for_export(queue_id: int) -> int:
    """Polls until the export leaves Scheduled/Processing; returns the final status."""
    deadline = time.time() + POLL_TIMEOUT_SECONDS
    while True:
        status = get_status(queue_id)
        if status not in (STATUS_SCHEDULED, STATUS_PROCESSING):
            return status
        if time.time() > deadline:
            raise TimeoutError(
                f"CTUIT export {queue_id} still {_STATUS_NAMES.get(status, status)} "
                f"after {POLL_TIMEOUT_SECONDS // 60} minutes."
            )
        time.sleep(POLL_INTERVAL_SECONDS)


def run_export(export_id: int, start_date: str, end_date: str,
               options: list[dict] | None = None, **kwargs) -> bytes | None:
    """
    Queues an export, waits for it, and returns the file's bytes.
    Returns None when CTUIT reports NoData; raises ExportFailed for
    Errored / NotConfigured, and ExportTooLarge for TooLarge.
    """
    queue_id = queue_export(export_id, start_date, end_date, options, **kwargs)
    status = wait_for_export(queue_id)

    if status == STATUS_COMPLETE:
        return get_content(queue_id)
    if status == STATUS_NO_DATA:
        return None
    error = ExportTooLarge if status == STATUS_TOO_LARGE else ExportFailed
    raise error(
        f"CTUIT export {export_id} ({start_date} to {end_date}, queue id {queue_id}) "
        f"ended with status {_STATUS_NAMES.get(status, status)}."
    )


def content_to_dataframe(content: bytes) -> pd.DataFrame:
    """Parses an export file into a DataFrame. Handles both Excel (.xlsx,
    which starts with the zip signature 'PK') and CSV output.
    CTUIT's CSVs aren't always UTF-8: log text typed with curly quotes comes
    through as Windows-1252, so fall back to that when UTF-8 fails."""
    if content[:2] == b"PK":
        return pd.read_excel(io.BytesIO(content), dtype=str)
    try:
        text = content.decode("utf-8-sig")
    except UnicodeDecodeError:
        text = content.decode("cp1252", errors="replace")
    return pd.read_csv(io.StringIO(text), dtype=str)
