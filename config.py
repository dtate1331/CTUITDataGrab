"""
Loads configuration and secrets from the .env file.
Import from here instead of calling os.getenv() directly elsewhere.
"""

import os
from dotenv import load_dotenv

load_dotenv()  # reads .env in the project root into environment variables

# Sent as the X-UserId / X-UserAuthToken headers on every CTUIT (RADAR) call.
CTUIT_USER_ID = os.getenv("CTUIT_USER_ID")
CTUIT_AUTH_TOKEN = os.getenv("CTUIT_AUTH_TOKEN")

# Which CTUIT location group to export. 1 is the group used in CTUIT's example.
CTUIT_LOCATION_GROUP_ID = int(os.getenv("CTUIT_LOCATION_GROUP_ID", "1"))

CTUIT_BASE_URL = "https://radar-api.compeat.com"

# Where the master CSVs live. Point this at a OneDrive-synced SharePoint folder
# and OneDrive handles the upload. Defaults to the local output/ folder.
OUTPUT_DIR = os.getenv("OUTPUT_DIR", "output")

# Folder the monthly manager_log_YYYY-MM.csv files go in. Defaults to
# OUTPUT_DIR/manager_log; set it to write straight into a specific folder.
MANAGER_LOG_DIR = os.getenv("MANAGER_LOG_DIR") or os.path.join(OUTPUT_DIR, "manager_log")

_required = {
    "CTUIT_USER_ID": CTUIT_USER_ID,
    "CTUIT_AUTH_TOKEN": CTUIT_AUTH_TOKEN,
}

missing = [name for name, value in _required.items() if not value]
if missing:
    raise RuntimeError(
        f"Missing required .env values: {', '.join(missing)}. "
        "Check that .env exists in the project root and is filled in."
    )
