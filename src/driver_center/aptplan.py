"""Work out which packages a driver change needs (no GTK, no root)."""
import os
import re

from . import system

NVIDIA_REMOVE_PATTERNS = [
    "nvidia-driver-*", "nvidia-dkms-*", "nvidia-kernel-common-*",
    "nvidia-kernel-source-*", "nvidia-utils-*", "nvidia-compute-utils-*",
    "nvidia-firmware-*", "libnvidia-*", "xserver-xorg-video-nvidia-*",
    "linux-modules-nvidia-*", "linux-objects-nvidia-*",
    "linux-signatures-nvidia-*",
]


def nvidia_suffix(pkg):
    """'nvidia-driver-535-open' -> '535-open'; None for other packages."""
    m = re.match(r"^nvidia-driver-(\d+(?:-[a-z]+)*)$", pkg)
    return m.group(1) if m else None


def _installed(patterns):
    _rc, out, _err = system.run(
        ["dpkg-query", "-W", "-f=${Package}\t${db:Status-Abbrev}\n", *patterns],
        timeout=30)
    pkgs = []
    for line in out.splitlines():
        pkg, _, status = line.partition("\t")
        if len(status) >= 2 and status[1] in "iUFHWt":
            pkgs.append(pkg.split(":")[0])
    return pkgs


def kernel_flavours():
    """Kernel flavours to try, most specific first (e.g. 'generic-hwe-24.04')."""
    flavours = []
    for pkg in _installed(["linux-image-*"]):
        name = pkg[len("linux-image-"):]
        # Skip versioned images like linux-image-6.8.0-45-generic.
        if not re.match(r"^\d", name) and not name.startswith("unsigned"):
            flavours.append(name)
    flavours.sort(key=lambda f: (-len(f), f))
    release = os.uname().release
    m = re.match(r"^\d+\.\d+\.\d+-\d+-(.+)$", release)
    if m and m.group(1) not in flavours:
        flavours.append(m.group(1))
    return flavours


def has_candidate(pkg):
    rc, out, _err = system.run(["apt-cache", "policy", pkg], timeout=30)
    if rc != 0:
        return False
    m = re.search(r"Candidate:\s*(\S+)", out)
    return bool(m) and m.group(1) != "(none)"


def signed_modules_package(driver_pkg):
    """Pre-built, Ubuntu-signed kernel modules for an NVIDIA driver, if any.

    With these, Secure Boot works without enrolling a key; without them the
    driver is built locally by DKMS and needs a MOK key enrolled at restart.
    """
    suffix = nvidia_suffix(driver_pkg)
    if not suffix:
        return None
    for flavour in kernel_flavours():
        candidate = f"linux-modules-nvidia-{suffix}-{flavour}"
        if has_candidate(candidate):
            return candidate
    return None


def nvidia_installed_packages():
    return _installed(NVIDIA_REMOVE_PATTERNS)
