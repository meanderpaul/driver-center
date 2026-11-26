"""Firmware updates through fwupd's fwupdmgr --json interface (no GTK)."""
import json
import re
from dataclasses import dataclass, field

from . import system

# fwupd update states
STATE_SUCCESS = 2
STATE_FAILED = 3
STATE_NEEDS_REBOOT = 4
STATE_FAILED_TRANSIENT = 5


@dataclass
class Release:
    version: str
    summary: str = ""
    description: str = ""
    size: int = 0


@dataclass
class FirmwareDevice:
    device_id: str
    name: str
    vendor: str = ""
    version: str = ""
    flags: list = field(default_factory=list)
    update: Release = None

    @property
    def updatable(self):
        return "updatable" in self.flags or "updatable-hidden" in self.flags

    @property
    def needs_reboot(self):
        return "needs-reboot" in self.flags or "needs-shutdown" in self.flags


def available():
    return bool(system.which("fwupdmgr"))


def _json(text):
    start = text.find("{")
    if start < 0:
        return {}
    try:
        return json.loads(text[start:])
    except ValueError:
        return {}


def _flags(value):
    if isinstance(value, list):
        return [str(v) for v in value]
    if isinstance(value, str):
        return [v for v in re.split(r"[|,\s]+", value) if v]
    return []


def strip_markup(text):
    text = re.sub(r"<li>", "\n• ", text or "")
    text = re.sub(r"</p>\s*<p>", "\n\n", text)
    text = re.sub(r"<[^>]+>", "", text)
    lines = [re.sub(r"[ \t]+", " ", l).strip() for l in text.splitlines()]
    return "\n".join(lines).strip()


def _release(raw):
    return Release(
        version=str(raw.get("Version", "")),
        summary=str(raw.get("Summary", "")),
        description=strip_markup(str(raw.get("Description", ""))),
        size=int(raw.get("Size", 0) or 0),
    )


def parse_devices(devices_json, updates_json=""):
    devices = []
    for raw in _json(devices_json).get("Devices", []):
        dev_id = raw.get("DeviceId") or raw.get("DeviceID")
        if not dev_id:
            continue
        devices.append(FirmwareDevice(
            device_id=dev_id,
            name=raw.get("Name", "Unknown device"),
            vendor=raw.get("Vendor", ""),
            version=str(raw.get("Version", "")),
            flags=_flags(raw.get("Flags", [])),
        ))
    by_id = {d.device_id: d for d in devices}
    for raw in _json(updates_json).get("Devices", []):
        dev = by_id.get(raw.get("DeviceId") or raw.get("DeviceID"))
        releases = raw.get("Releases") or []
        if dev and releases:
            dev.update = _release(releases[0])
    return devices


def load():
    _rc, dev_out, _err = system.run(["fwupdmgr", "get-devices", "--json"],
                                    timeout=120)
    # Exit code 2 means "nothing to do" (no updates); output may not be JSON.
    _rc, upd_out, _err = system.run(["fwupdmgr", "get-updates", "--json"],
                                    timeout=120)
    return parse_devices(dev_out, upd_out)


def refresh():
    rc, out, err = system.run(["fwupdmgr", "refresh", "--force"], timeout=300)
    return rc, (out + err).strip()


def update_command(device_id):
    return ["fwupdmgr", "update", device_id, "--assume-yes",
            "--no-reboot-check"]


def parse_history(text):
    """Return a list of dicts from `fwupdmgr get-history --json`."""
    entries = []
    for raw in _json(text).get("Devices", []):
        releases = raw.get("Releases") or [{}]
        state = raw.get("UpdateState", 0)
        try:
            state = int(state)
        except (TypeError, ValueError):
            state = {"success": 2, "failed": 3, "needs-reboot": 4,
                     "failed-transient": 5}.get(str(state), 0)
        entries.append({
            "time": float(raw.get("Modified") or raw.get("Created") or 0),
            "name": raw.get("Name", "Firmware"),
            "version": str(releases[0].get("Version", raw.get("Version", ""))),
            "state": state,
        })
    return entries


def history():
    if not available():
        return []
    _rc, out, _err = system.run(["fwupdmgr", "get-history", "--json"],
                                timeout=60)
    return parse_history(out)
