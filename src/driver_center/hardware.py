"""Hardware discovery: PCI devices via lspci, USB devices via sysfs (no GTK)."""
import glob
import os
import re
from dataclasses import dataclass, field

from . import system

# (id, label shown to users, icon)
CATEGORIES = [
    ("display", "Display adapters", "video-display-symbolic"),
    ("network", "Network adapters", "network-wireless-symbolic"),
    ("bluetooth", "Bluetooth", "bluetooth-active-symbolic"),
    ("audio", "Audio and multimedia", "audio-speakers-symbolic"),
    ("camera", "Cameras", "camera-web-symbolic"),
    ("storage", "Storage controllers", "drive-harddisk-symbolic"),
    ("input", "Keyboards, mice and input", "input-keyboard-symbolic"),
    ("printer", "Printers", "printer-symbolic"),
    ("usbctl", "USB controllers", "media-removable-symbolic"),
    ("usb", "Other USB devices", "media-removable-symbolic"),
    ("system", "System devices", "computer-symbolic"),
]
CATEGORY_LABEL = {c[0]: c[1] for c in CATEGORIES}
CATEGORY_ICON = {c[0]: c[2] for c in CATEGORIES}

# Categories where "no driver loaded" usually means something doesn't work.
IMPORTANT = {"display", "network", "bluetooth", "audio", "storage", "camera"}

_ID_SUFFIX = re.compile(r"\s*\[([0-9a-fA-F]{4})\]$")


@dataclass
class Device:
    category: str
    name: str
    vendor: str
    driver: str = ""
    bus: str = ""
    location: str = ""
    hw_id: str = ""
    modules: list = field(default_factory=list)

    @property
    def needs_attention(self):
        return not self.driver and self.category in IMPORTANT

    @property
    def inspect_command(self):
        if self.bus == "PCI":
            return ["lspci", "-nnk", "-s", self.location]
        if self.bus == "USB" and self.hw_id:
            return ["lsusb", "-v", "-d", self.hw_id]
        return []


def _split_id(value):
    """'Intel Corporation [8086]' -> ('Intel Corporation', '8086')."""
    m = _ID_SUFFIX.search(value)
    if not m:
        return value.strip(), ""
    return value[: m.start()].strip(), m.group(1).lower()


def pci_category(class_code):
    c = class_code.lower()
    if c.startswith("03"):
        return "display"
    if c == "0d11":
        return "bluetooth"
    if c.startswith("02") or c.startswith("0d"):
        return "network"
    if c.startswith("04"):
        return "audio"
    if c.startswith("01") or c == "0805":
        return "storage"
    if c == "0c03":
        return "usbctl"
    return "system"


def parse_lspci(text):
    """Parse `lspci -vmmnnk` output into Device objects."""
    devices = []
    for block in re.split(r"\n\s*\n", text.strip()):
        fields = {}
        modules = []
        for line in block.splitlines():
            if ":" not in line:
                continue
            key, _, value = line.partition(":")
            key, value = key.strip(), value.strip()
            if key == "Module":
                modules.append(value)
            else:
                fields[key] = value
        if "Slot" not in fields:
            continue
        cls_name, cls_code = _split_id(fields.get("Class", ""))
        vendor, vid = _split_id(fields.get("Vendor", ""))
        name, did = _split_id(fields.get("Device", ""))
        devices.append(Device(
            category=pci_category(cls_code),
            name=name or cls_name or "Unknown device",
            vendor=vendor or "Unknown vendor",
            driver=fields.get("Driver", ""),
            bus="PCI",
            location=fields["Slot"],
            hw_id=f"{vid}:{did}" if vid and did else "",
            modules=modules,
        ))
    return devices


def list_pci():
    if not system.which("lspci"):
        return []
    rc, out, _err = system.run(["lspci", "-vmmnnk"], timeout=30)
    return parse_lspci(out) if rc == 0 else []


def parse_lsusb(text):
    """Map 'vvvv:pppp' -> description from plain `lsusb` output."""
    names = {}
    for line in text.splitlines():
        m = re.search(r"ID ([0-9a-fA-F]{4}:[0-9a-fA-F]{4})\s*(.*)$", line)
        if m:
            names[m.group(1).lower()] = m.group(2).strip()
    return names


_USB_IFACE_CATEGORY = {
    "e0": "bluetooth", "01": "audio", "03": "input", "0e": "camera",
    "08": "storage", "07": "printer", "02": "network", "0a": "network",
}
# Priority when a device has several interfaces (e.g. webcam with a mic).
_USB_PRIORITY = ["camera", "bluetooth", "network", "printer", "storage",
                 "audio", "input"]


def _read(path):
    try:
        with open(path, encoding="utf-8", errors="replace") as fh:
            return fh.read().strip()
    except OSError:
        return ""


def list_usb(sysfs_root="/sys/bus/usb/devices", lsusb_text=None):
    if lsusb_text is None:
        lsusb_text = ""
        if system.which("lsusb"):
            _rc, lsusb_text, _err = system.run(["lsusb"], timeout=30)
    names = parse_lsusb(lsusb_text)
    devices = []
    try:
        entries = sorted(os.listdir(sysfs_root))
    except OSError:
        return devices
    for entry in entries:
        if ":" in entry:
            continue  # an interface, not a device
        path = os.path.join(sysfs_root, entry)
        vid = _read(os.path.join(path, "idVendor")).lower()
        pid = _read(os.path.join(path, "idProduct")).lower()
        if not vid or vid == "1d6b":  # missing or a Linux root hub
            continue
        classes, drivers = [], []
        for iface in sorted(glob.glob(os.path.join(sysfs_root, entry + ":*"))):
            cls = _read(os.path.join(iface, "bInterfaceClass")).lower()
            if cls:
                classes.append(cls)
            link = os.path.join(iface, "driver")
            if os.path.exists(link):
                drv = os.path.basename(os.path.realpath(link))
                if drv not in drivers and drv not in ("usb", "hub"):
                    drivers.append(drv)
        if classes and all(c == "09" for c in classes):
            continue  # hubs
        cats = {_USB_IFACE_CATEGORY.get(c, "usb") for c in classes}
        category = next((c for c in _USB_PRIORITY if c in cats), "usb")
        hw_id = f"{vid}:{pid}"
        desc = names.get(hw_id, "")
        name = _read(os.path.join(path, "product")) or desc or "USB device"
        vendor = _read(os.path.join(path, "manufacturer")) or (
            desc.split(" ")[0] if desc else "Unknown vendor")
        devices.append(Device(
            category=category, name=name, vendor=vendor,
            driver=", ".join(drivers), bus="USB",
            location=f"Port {entry}", hw_id=hw_id, modules=drivers,
        ))
    return devices


def list_devices():
    devices = list_pci() + list_usb()
    order = {c[0]: i for i, c in enumerate(CATEGORIES)}
    devices.sort(key=lambda d: (order.get(d.category, 99), d.name.lower()))
    return devices
