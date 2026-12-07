"""
Wrapper that Windows Task Scheduler calls once a day. Runs main.main() and
captures everything it prints into logs/run_YYYY-MM-DD_HHMM.log.

If the run fails for any reason (bad token, CTUIT outage after retries, a
monthly CSV locked open in Excel, ...), a separate
logs/FAILED_YYYY-MM-DD_HHMM.log is also written with the error and the full
run output - so a failure is visible just by looking for FAILED_ files, without
opening every daily log. Nothing is lost by a failed run: the next run starts
from the newest saved day, so it picks up the missed days.

Run with the venv's pythonw.exe from Task Scheduler (no console window).

--catch-up (used by the "at sign-in" task): only runs if it's past the 5:00 AM
scheduled time and there's no successful run yet today - covers mornings where
the PC was restarted overnight (e.g. by IT) and nobody was signed in at 5:00.
"""

import os
import sys
import traceback
from datetime import datetime

PROJECT_DIR = os.path.dirname(os.path.abspath(__file__))
LOG_DIR = os.path.join(PROJECT_DIR, "logs")
SCHEDULED_HOUR = 5  # matches the daily 5:00 AM trigger in Task Scheduler


def run(catch_up: bool = False):
    os.chdir(PROJECT_DIR)  # .env and relative paths resolve from the project folder
    os.makedirs(LOG_DIR, exist_ok=True)

    if catch_up and (datetime.now().hour < SCHEDULED_HOUR or _succeeded_today()):
        return 0  # the 5:00 AM run is still to come, or already worked - nothing to catch up

    stamp = datetime.now().strftime("%Y-%m-%d_%H%M")
    log_path = os.path.join(LOG_DIR, f"run_{stamp}.log")

    with open(log_path, "w", encoding="utf-8") as log:
        # pythonw has no console, so send all print() output to the log file
        sys.stdout = sys.stderr = log
        print(f"Run started {datetime.now():%Y-%m-%d %H:%M:%S}")
        try:
            import main  # imported here so .env/config errors are logged too
            sys.argv = sys.argv[:1]  # main reads a date range from argv; daily runs never pass one
            main.main()
        except BaseException:
            error = traceback.format_exc()
            print(error)
            print(f"Run FAILED {datetime.now():%Y-%m-%d %H:%M:%S}")
            log.flush()
            _write_failure_file(stamp, error, log_path)
            return 1
        print(f"Run finished OK {datetime.now():%Y-%m-%d %H:%M:%S}")
    return 0


def _succeeded_today() -> bool:
    today = datetime.now().strftime("%Y-%m-%d")
    for name in os.listdir(LOG_DIR):
        if name.startswith(f"run_{today}_"):
            with open(os.path.join(LOG_DIR, name), encoding="utf-8") as f:
                if "Run finished OK" in f.read():
                    return True
    return False


def _write_failure_file(stamp: str, error: str, log_path: str):
    with open(log_path, encoding="utf-8") as f:
        full_output = f.read()
    failure_path = os.path.join(LOG_DIR, f"FAILED_{stamp}.log")
    with open(failure_path, "w", encoding="utf-8") as f:
        f.write(f"CTUIT Manager Log pull FAILED at {datetime.now():%Y-%m-%d %H:%M:%S}\n\n")
        f.write("ERROR\n-----\n")
        f.write(error.strip().splitlines()[-1] + "\n\n")
        f.write("FULL RUN OUTPUT\n---------------\n")
        f.write(full_output)


if __name__ == "__main__":
    sys.exit(run(catch_up="--catch-up" in sys.argv))
