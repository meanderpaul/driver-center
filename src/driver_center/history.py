"""Change history: driver changes logged by the helper plus fwupd's history."""
import json
from dataclasses import dataclass

from . import HISTORY_FILE, firmware
from .drivers import friendly_name


@dataclass
class Entry:
    time: float
    kind: str          # "driver" or "firmware"
    title: str
    ok: bool
    detail: str = ""
    revert: tuple = None  # (action, package, previous) for driver entries


def driver_revert(action, package, previous):
    """The helper call that undoes a logged driver change."""
    if action == "install":
        if previous and previous != "builtin":
            return ("install", previous, package)
        return ("remove", package, package)
    if action == "remove":
        return ("install", package, "builtin")
    return None


def parse_driver_log(lines):
    entries = []
    for line in lines:
        try:
            raw = json.loads(line)
        except ValueError:
            continue
        action = raw.get("action")
        pkg = raw.get("package", "")
        ok = raw.get("result") == "ok"
        verb = {"install": "Installed", "remove": "Removed"}.get(action, action)
        if not ok:
            verb = {"install": "Couldn't install",
                    "remove": "Couldn't remove"}.get(action, verb)
        entries.append(Entry(
            time=float(raw.get("time", 0)),
            kind="driver",
            title=f"{verb} {friendly_name(pkg)}",
            ok=ok,
            detail=pkg,
            revert=driver_revert(action, pkg, raw.get("previous", "")) if ok
            else None,
        ))
    return entries


def load(path=HISTORY_FILE):
    try:
        with open(path, encoding="utf-8") as fh:
            entries = parse_driver_log(fh.readlines())
    except OSError:
        entries = []
    for fw in firmware.history():
        ok = fw["state"] in (firmware.STATE_SUCCESS, firmware.STATE_NEEDS_REBOOT)
        pending = fw["state"] == firmware.STATE_NEEDS_REBOOT
        entries.append(Entry(
            time=fw["time"], kind="firmware",
            title=f"Updated {fw['name']} firmware to {fw['version']}" if ok
            else f"Firmware update for {fw['name']} failed",
            ok=ok,
            detail="Finishes after restart" if pending else "",
        ))
    entries.sort(key=lambda e: e.time, reverse=True)
    return entries
