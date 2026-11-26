"""Installed drivers: what the computer is using right now, grouped by type.

This is fast (no `ubuntu-drivers` call): it reads the hardware list, asks
`modinfo` about each driver in use, and checks dpkg for extra driver packages
such as NVIDIA or Broadcom Wi-Fi. Looking for *other* drivers is a separate,
slower step (see drivers.py) that the user only starts when something is wrong.
"""
import re
from dataclasses import dataclass, field

from . import hardware, system
from .drivers import friendly_name

# (id, label, icon, hardware categories, collapsed by default)
DRIVER_TYPES = [
    ("graphics", "Graphics", "video-display-symbolic", {"display"}, False),
    ("network", "Network and Wi-Fi", "network-wireless-symbolic",
     {"network"}, False),
    ("bluetooth", "Bluetooth", "bluetooth-active-symbolic", {"bluetooth"},
     False),
    ("audio", "Sound", "audio-speakers-symbolic", {"audio"}, False),
    ("camera", "Cameras", "camera-web-symbolic", {"camera"}, False),
    ("storage", "Storage", "drive-harddisk-symbolic", {"storage"}, False),
    ("input", "Keyboard, mouse and input", "input-keyboard-symbolic",
     {"input"}, False),
    ("printer", "Printers and scanners", "printer-symbolic", {"printer"},
     False),
    ("system", "System and USB", "computer-symbolic",
     {"usbctl", "usb", "system"}, True),
]
TYPE_ORDER = {t[0]: i for i, t in enumerate(DRIVER_TYPES)}
_CATEGORY_TYPE = {cat: t[0] for t in DRIVER_TYPES for cat in t[3]}

# Plain names for common drivers. Anything missing falls back to modinfo's
# own description, then the module name.
FRIENDLY = {
    "i915": "Intel graphics", "xe": "Intel graphics (Xe)",
    "amdgpu": "AMD graphics", "radeon": "AMD Radeon graphics (older cards)",
    "nouveau": "NVIDIA graphics (open-source)",
    "nvidia": "NVIDIA graphics (proprietary)",
    "vmwgfx": "VMware virtual graphics", "virtio-pci": "Virtual machine device",
    "virtio_gpu": "Virtual machine graphics", "qxl": "Virtual machine graphics",
    "bochs-drm": "Virtual machine graphics", "simpledrm": "Basic display",
    "iwlwifi": "Intel Wi-Fi", "ath9k": "Qualcomm Atheros Wi-Fi",
    "ath10k_pci": "Qualcomm Atheros Wi-Fi", "ath11k_pci": "Qualcomm Wi-Fi",
    "ath12k": "Qualcomm Wi-Fi", "mt7921e": "MediaTek Wi-Fi",
    "mt7921u": "MediaTek USB Wi-Fi", "rtw88_8822ce": "Realtek Wi-Fi",
    "rtw89_8852ae": "Realtek Wi-Fi", "rtw89_8852be": "Realtek Wi-Fi",
    "brcmfmac": "Broadcom Wi-Fi (open-source)",
    "wl": "Broadcom Wi-Fi (proprietary)", "bcma-pci-bridge": "Broadcom bridge",
    "r8169": "Realtek Ethernet", "r8125": "Realtek 2.5G Ethernet",
    "e1000e": "Intel Ethernet", "igc": "Intel 2.5G Ethernet",
    "igb": "Intel Gigabit Ethernet", "tg3": "Broadcom Ethernet",
    "alx": "Qualcomm Atheros Ethernet", "atlantic": "Aquantia 10G Ethernet",
    "btusb": "Bluetooth", "snd_hda_intel": "HD Audio",
    "snd_sof_pci_intel_tgl": "Intel Smart Sound", "snd_sof_pci_intel_cnl":
    "Intel Smart Sound", "snd_sof_pci_intel_mtl": "Intel Smart Sound",
    "snd-usb-audio": "USB audio", "snd_usb_audio": "USB audio",
    "uvcvideo": "USB webcam", "nvme": "NVMe SSD", "ahci": "SATA drives",
    "usb-storage": "USB drives", "uas": "USB drives (fast mode)",
    "usbhid": "USB keyboards and mice", "i2c_hid_acpi": "Touchpad",
    "xhci_hcd": "USB 3 ports", "ehci-pci": "USB 2 ports",
    "thunderbolt": "Thunderbolt", "pcieport": "PCI Express ports",
    "mei_me": "Intel Management Engine", "i801_smbus": "System bus (SMBus)",
    "intel-lpss": "Intel low-power devices", "usblp": "USB printer",
    "rtsx_pci": "Memory card reader", "sdhci-pci": "Memory card reader",
    "intel_pch_thermal": "Temperature sensor",
}

# Extra driver packages that don't come with the kernel.
EXTRA_PATTERNS = ["nvidia-driver-*", "bcmwl-kernel-source", "oem-*-meta",
                  "*-dkms"]
# Packages whose kernel module name we know, so they can be shown inline.
_PACKAGE_MODULE = [(re.compile(r"^nvidia-driver-"), "nvidia"),
                   (re.compile(r"^bcmwl-kernel-source$"), "wl")]
# Extras that the helper can remove (it re-checks against ubuntu-drivers).
_REMOVABLE = re.compile(r"^(nvidia-driver-\d+(-[a-z]+)*|bcmwl-kernel-source)$")


def _norm(module):
    return module.replace("-", "_")


@dataclass
class ExtraPackage:
    package: str
    version: str = ""

    @property
    def label(self):
        return friendly_name(self.package)

    @property
    def module(self):
        for rx, mod in _PACKAGE_MODULE:
            if rx.match(self.package):
                return mod
        return None

    @property
    def removable(self):
        return bool(_REMOVABLE.match(self.package))


@dataclass
class InstalledDriver:
    module: str
    type: str
    devices: list = field(default_factory=list)
    description: str = ""
    version: str = ""
    in_kernel: bool = True
    package: ExtraPackage = None

    @property
    def title(self):
        name = FRIENDLY.get(self.module) or FRIENDLY.get(_norm(self.module))
        return name or self.description or self.module

    @property
    def source(self):
        if self.package is not None:
            return "Extra driver"
        return "Built into Ubuntu" if self.in_kernel else "Installed separately"

    @property
    def device_names(self):
        seen = []
        for d in self.devices:
            if d.name not in seen:
                seen.append(d.name)
        return seen


@dataclass
class DriverSummary:
    drivers: list = field(default_factory=list)       # InstalledDriver
    missing: list = field(default_factory=list)       # hardware.Device
    pending: list = field(default_factory=list)       # ExtraPackage, not loaded

    def by_type(self):
        groups = {}
        for drv in self.drivers:
            groups.setdefault(drv.type, []).append(drv)
        return [(t, groups[t[0]]) for t in DRIVER_TYPES if t[0] in groups]


def parse_modinfo(text):
    """Parse `modinfo <module>` output into a dict of the first value per key."""
    info = {}
    for line in text.splitlines():
        key, sep, value = line.partition(":")
        if sep and key and " " not in key.strip():
            info.setdefault(key.strip(), value.strip())
    return info


def module_info(module):
    """Return (description, version, in_kernel) for a driver."""
    if not system.which("modinfo"):
        return "", "", True
    rc, out, _err = system.run(["modinfo", module], timeout=10)
    if rc != 0:
        return "", "", True  # built directly into the kernel image
    info = parse_modinfo(out)
    builtin = info.get("filename") == "(builtin)"
    in_tree = builtin or info.get("intree", "").upper() == "Y"
    return info.get("description", ""), info.get("version", ""), in_tree


def parse_extra_packages(text):
    """Parse dpkg-query output (Package, Status-Abbrev, Version per line)."""
    found = []
    for line in text.splitlines():
        parts = line.split("\t")
        if len(parts) < 2:
            continue
        pkg, status = parts[0].split(":")[0], parts[1]
        if len(status) >= 2 and status[:2] == "ii":
            found.append(ExtraPackage(pkg, parts[2] if len(parts) > 2 else ""))
    return found


def extra_packages():
    if not system.which("dpkg-query"):
        return []
    _rc, out, _err = system.run(
        ["dpkg-query", "-W", "-f=${Package}\t${db:Status-Abbrev}\t${Version}\n",
         *EXTRA_PATTERNS], timeout=30)
    return parse_extra_packages(out)


def device_modules(dev):
    if dev.bus == "USB":
        return list(dev.modules)
    return [dev.driver] if dev.driver else []


def summarize(devices, extras, info=module_info):
    """Group devices by the driver they use. `info` is injectable for tests."""
    by_module = {}
    missing = []
    for dev in devices:
        mods = device_modules(dev)
        if not mods:
            if dev.needs_attention:
                missing.append(dev)
            continue
        for mod in mods:
            by_module.setdefault(mod, []).append(dev)

    extras_by_module = {}
    for pkg in extras:
        if pkg.module:
            extras_by_module.setdefault(pkg.module, pkg)

    result = DriverSummary(missing=missing)
    used_extras = set()
    for mod, devs in by_module.items():
        dtype = min((_CATEGORY_TYPE.get(d.category, "system") for d in devs),
                    key=lambda t: TYPE_ORDER[t])
        desc, version, in_kernel = info(mod)
        drv = InstalledDriver(module=mod, type=dtype, devices=devs,
                              description=desc, version=version,
                              in_kernel=in_kernel)
        pkg = extras_by_module.get(_norm(mod)) or extras_by_module.get(mod)
        if pkg:
            drv.package = pkg
            used_extras.add(pkg.package)
        result.drivers.append(drv)

    result.drivers.sort(key=lambda d: (TYPE_ORDER[d.type], d.title.lower()))
    # Driver packages that are installed but not running yet (usually a
    # restart is needed), plus support packages like OEM enablement.
    result.pending = [p for p in extras if p.package not in used_extras
                      and (p.module or p.package.startswith("oem-"))]
    return result


def load():
    return summarize(hardware.list_devices(), extra_packages())
