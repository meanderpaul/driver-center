"""Driver Center - a friendly driver and firmware manager for Ubuntu."""
import os

APP_ID = "io.github.meanderpaul.DriverCenter"
APP_NAME = "Driver Center"
VERSION = "1.1.0"
WEBSITE = "https://github.com/meanderpaul/driver-center"
ISSUES = WEBSITE + "/issues"

# The privileged helper. pkexec only shows the app's own polkit prompt when the
# helper lives at its installed path; the override exists for development.
HELPER_PATH = os.environ.get(
    "DRIVER_CENTER_HELPER", "/usr/libexec/driver-center/driver-center-helper"
)
HISTORY_FILE = "/var/lib/driver-center/history.jsonl"
