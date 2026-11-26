"""Driver detection through ubuntu-drivers (no GTK)."""
import os
import re
from dataclasses import dataclass, field

from . import system


class ToolMissing(Exception):
    """A required command-line tool is not installed."""


@dataclass
class DriverOption:
    package: str
    free: bool = False
    from_distro: bool = False
    recommended: bool = False
    builtin: bool = False
    installed: bool = False

    @property
    def is_nvidia(self):
        return self.package.startswith("nvidia-driver-")

    @property
    def label(self):
        return friendly_name(self.package)

    @property
    def tags(self):
        tags = []
        if self.recommended:
            tags.append("Recommended")
        if self.builtin:
            tags.append("Built in")
        tags.append("Open source" if self.free else "Proprietary")
        tags.append("Tested by Ubuntu" if self.from_distro else "Third-party")
        return tags


@dataclass
class DriverDevice:
    syspath: str
    modalias: str = ""
    vendor: str = ""
    model: str = ""
    options: list = field(default_factory=list)
    kernel_driver: str = ""

    def active_option(self):
        """The option the system is currently set up to use."""
        for opt in self.options:
            if opt.installed and not opt.builtin:
                return opt
        for opt in self.options:
            if opt.builtin:
                return opt
        return None

    def sorted_options(self):
        return sorted(self.options, key=lambda o: (
            not o.recommended, o.builtin, o.package))


def friendly_name(pkg):
    m = re.match(r"^nvidia-driver-(\d+)((?:-[a-z]+)*)$", pkg)
    if m:
        version, extra = m.group(1), m.group(2)
        name = f"NVIDIA driver {version}"
        notes = []
        if "-server" in extra:
            notes.append("server")
        if "-open" in extra:
            notes.append("open kernel module")
        return name + (f" ({', '.join(notes)})" if notes else "")
    m = re.match(r"^xserver-xorg-video-(\w+)$", pkg)
    if m:
        return f"{m.group(1).capitalize()} (open-source, built in)"
    if pkg.startswith("oem-") and pkg.endswith("-meta"):
        return "Manufacturer enablement package"
    if pkg == "bcmwl-kernel-source":
        return "Broadcom Wi-Fi driver"
    return pkg


def parse_ubuntu_drivers(text):
    """Parse `ubuntu-drivers devices` output."""
    devices = []
    current = None
    for raw in text.splitlines():
        line = raw.strip()
        header = re.match(r"^==\s*(.*?)\s*==$", line)
        if header:
            current = DriverDevice(syspath=header.group(1))
            devices.append(current)
            continue
        if current is None or ":" not in line:
            continue
        key, _, value = line.partition(":")
        key, value = key.strip(), value.strip()
        if key == "modalias":
            current.modalias = value
        elif key == "vendor":
            current.vendor = value
        elif key == "model":
            current.model = value
        elif key == "driver":
            pkg, _, flags = value.partition(" - ")
            words = set(flags.split())
            current.options.append(DriverOption(
                package=pkg.strip(),
                free="free" in words and "non-free" not in words,
                from_distro="distro" in words,
                recommended="recommended" in words,
                builtin="builtin" in words,
            ))
    return [d for d in devices if d.options]


def installed_packages(names):
    """Return the subset of package names that are installed."""
    names = [n for n in names if n]
    if not names or not system.which("dpkg-query"):
        return set()
    _rc, out, _err = system.run(
        ["dpkg-query", "-W", "-f=${Package}\t${db:Status-Abbrev}\n", *names],
        timeout=30)
    found = set()
    for line in out.splitlines():
        pkg, _, status = line.partition("\t")
        if len(status) >= 2 and status[1] in "iUFHWt":
            found.add(pkg.split(":")[0])
    return found


def kernel_driver(syspath):
    link = os.path.join(syspath, "driver")
    if os.path.exists(link):
        return os.path.basename(os.path.realpath(link))
    return ""


def detect_text():
    if not system.which("ubuntu-drivers"):
        raise ToolMissing("ubuntu-drivers-common")
    rc, out, err = system.run(["ubuntu-drivers", "devices"], timeout=180)
    if rc != 0 and not out.strip():
        raise RuntimeError(err.strip() or "ubuntu-drivers failed")
    return out


def load():
    devices = parse_ubuntu_drivers(detect_text())
    installed = installed_packages(
        [o.package for d in devices for o in d.options])
    for dev in devices:
        dev.kernel_driver = kernel_driver(dev.syspath)
        for opt in dev.options:
            opt.installed = opt.package in installed
    return devices
