import os
import sys
import unittest

sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "src"))

from driver_center import installed  # noqa: E402
from driver_center.hardware import Device  # noqa: E402

MODINFO_IWLWIFI = """filename:       /lib/modules/6.8.0/kernel/drivers/net/wireless/intel/iwlwifi/iwlwifi.ko.zst
license:        GPL
description:    Intel(R) Wireless WiFi driver for Linux
intree:         Y
name:           iwlwifi
parm:           debug:debug output mask (uint)
"""

MODINFO_NVIDIA = """filename:       /lib/modules/6.8.0/updates/dkms/nvidia.ko.zst
version:        550.120
description:    NVIDIA kernel module
license:        NVIDIA
name:           nvidia
"""

DPKG = ("nvidia-driver-550\tii \t550.120-0ubuntu1\n"
        "bcmwl-kernel-source\tun \t\n"
        "oem-somerville-meta\tii \t24.04ubuntu1\n"
        "nvidia-driver-535\trc \t535.1\n")


def fake_info(mod):
    return {"nvidia": ("NVIDIA kernel module", "550.120", False),
            "iwlwifi": ("Intel(R) Wireless WiFi driver for Linux", "", True),
            }.get(mod, ("", "", True))


def devices():
    return [
        Device("display", "GA106 [GeForce RTX 3060]", "NVIDIA", driver="nvidia",
               bus="PCI", location="01:00.0"),
        Device("display", "Alder Lake-S GT1", "Intel", driver="i915",
               bus="PCI", location="00:02.0"),
        Device("network", "Wi-Fi 6 AX201", "Intel", driver="iwlwifi",
               bus="PCI", location="00:14.3"),
        Device("network", "BCM4360", "Broadcom", driver="", bus="PCI",
               location="03:00.0"),
        Device("system", "SMBus", "Intel", driver="", bus="PCI",
               location="00:1f.4"),
        Device("usbctl", "USB 3.2 controller", "Intel", driver="xhci_hcd",
               bus="PCI", location="00:14.0"),
        Device("camera", "Integrated Camera", "Chicony",
               driver="uvcvideo, snd-usb-audio", bus="USB", location="Port 3-6",
               modules=["uvcvideo", "snd-usb-audio"]),
    ]


class ModinfoTests(unittest.TestCase):
    def test_parse(self):
        info = installed.parse_modinfo(MODINFO_IWLWIFI)
        self.assertEqual(info["description"],
                         "Intel(R) Wireless WiFi driver for Linux")
        self.assertEqual(info["intree"], "Y")

    def test_out_of_tree(self):
        info = installed.parse_modinfo(MODINFO_NVIDIA)
        self.assertNotIn("intree", info)
        self.assertEqual(info["version"], "550.120")


class ExtraPackageTests(unittest.TestCase):
    def test_only_installed(self):
        pkgs = installed.parse_extra_packages(DPKG)
        self.assertEqual([p.package for p in pkgs],
                         ["nvidia-driver-550", "oem-somerville-meta"])
        self.assertEqual(pkgs[0].module, "nvidia")
        self.assertTrue(pkgs[0].removable)
        self.assertFalse(pkgs[1].removable)
        self.assertEqual(pkgs[0].label, "NVIDIA driver 550")


class SummaryTests(unittest.TestCase):
    def setUp(self):
        self.s = installed.summarize(
            devices(), installed.parse_extra_packages(DPKG), info=fake_info)

    def test_grouped_by_type_in_order(self):
        types = [t[0] for t, _items in self.s.by_type()]
        self.assertEqual(types, ["graphics", "network", "camera",
                                 "system"])

    def test_extra_driver_linked_to_module(self):
        nv = next(d for d in self.s.drivers if d.module == "nvidia")
        self.assertEqual(nv.package.package, "nvidia-driver-550")
        self.assertEqual(nv.source, "Extra driver")
        self.assertEqual(nv.type, "graphics")

    def test_builtin_driver(self):
        wifi = next(d for d in self.s.drivers if d.module == "iwlwifi")
        self.assertEqual(wifi.title, "Intel Wi-Fi")
        self.assertEqual(wifi.source, "Built into Ubuntu")

    def test_missing_only_important(self):
        self.assertEqual([d.name for d in self.s.missing], ["BCM4360"])

    def test_usb_device_with_two_drivers(self):
        mods = {d.module: d.type for d in self.s.drivers}
        self.assertEqual(mods["uvcvideo"], "camera")
        self.assertEqual(mods["snd-usb-audio"], "camera")
        self.assertEqual(
            next(d for d in self.s.drivers if d.module == "snd-usb-audio").title,
            "USB audio")

    def test_pending_lists_unloaded_and_oem(self):
        self.assertEqual([p.package for p in self.s.pending],
                         ["oem-somerville-meta"])
        s2 = installed.summarize(
            [d for d in devices() if d.driver != "nvidia"],
            installed.parse_extra_packages(DPKG), info=fake_info)
        self.assertIn("nvidia-driver-550", [p.package for p in s2.pending])


if __name__ == "__main__":
    unittest.main()
