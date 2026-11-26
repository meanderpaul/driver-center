"""Build the Drivers page and Find Other Drivers window against a fake GTK.

This catches typos and logic errors in the UI code without a display. Real
GTK behaviour still has to be checked on a desktop.
"""
import os
import sys
import types
import unittest

sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "src"))


class _Meta(type):
    def __getattr__(cls, name):
        if name.startswith("__"):
            raise AttributeError(name)
        return _Stub()


class _Stub(metaclass=_Meta):
    """Accepts any constructor args, attribute or call."""
    calls = []

    def __init__(self, *args, **kwargs):
        self._kwargs = kwargs

    def __getattr__(self, name):
        def method(*args, **kwargs):
            _Stub.calls.append((name, args, kwargs))
            if name == "get_subtitle":
                return self._kwargs.get("subtitle", "")
            return _Stub()
        return method

    @classmethod
    def new_from_icon_name(cls, *_a):
        return cls()


class _Module(types.ModuleType):
    def __getattr__(self, name):
        if name.startswith("__"):
            raise AttributeError(name)
        stub = type(name, (_Stub,), {})
        setattr(self, name, stub)
        return stub


def install_fake_gi():
    gi = types.ModuleType("gi")
    gi.require_version = lambda *a: None
    repo = types.ModuleType("gi.repository")
    for name in ("Gtk", "Adw", "GLib", "Gio"):
        setattr(repo, name, _Module(name))
    repo.GLib.markup_escape_text = staticmethod(lambda t: t)
    repo.GLib.idle_add = staticmethod(lambda fn, *a: fn(*a))
    gi.repository = repo
    sys.modules["gi"] = gi
    sys.modules["gi.repository"] = repo


install_fake_gi()

from driver_center import drivers, installed  # noqa: E402
from driver_center.pages import drivers as drivers_page  # noqa: E402
from driver_center.pages import other_drivers  # noqa: E402
from test_installed import DPKG, devices, fake_info  # noqa: E402


class FakeWin:
    show_commands = True

    def __init__(self):
        self.opened = 0
        self.confirmed = []

    def open_other_drivers(self):
        self.opened += 1

    def confirm_driver_change(self, *args, **kwargs):
        self.confirmed.append(args)


UBUNTU_DRIVERS = """== /sys/devices/pci0000:00/0000:00:01.0/0000:01:00.0 ==
modalias : pci:v000010DEd00002504sv00001462sd0000397Dbc03sc00i00
vendor   : NVIDIA Corporation
model    : GA106 [GeForce RTX 3060 Lite Hash Rate]
driver   : nvidia-driver-550 - distro non-free recommended
driver   : nvidia-driver-535 - distro non-free
driver   : xserver-xorg-video-nouveau - distro free builtin
"""


class DriversPageTests(unittest.TestCase):
    def test_build_with_problems_and_extras(self):
        summary = installed.summarize(
            devices(), installed.parse_extra_packages(DPKG), info=fake_info)
        win = FakeWin()
        page = drivers_page.DriversPage(win)
        page.build(summary)
        page._remove(summary.drivers[0].package or
                     installed.ExtraPackage("nvidia-driver-550"))
        self.assertEqual(win.confirmed[-1][3], "remove")

    def test_build_all_good(self):
        summary = installed.summarize(
            [d for d in devices() if d.driver], [], info=fake_info)
        self.assertFalse(summary.missing)
        drivers_page.DriversPage(FakeWin()).build(summary)


class OtherDriversTests(unittest.TestCase):
    def _window(self):
        w = other_drivers.OtherDriversWindow.__new__(
            other_drivers.OtherDriversWindow)
        w.win = FakeWin()
        w.close = lambda: None
        return w

    def test_build_and_apply(self):
        devs = drivers.parse_ubuntu_drivers(UBUNTU_DRIVERS)
        devs[0].options[2].installed = True  # nouveau in use
        w = self._window()
        w._build(devs, True)
        active = devs[0].active_option()
        recommended = devs[0].sorted_options()[0]
        w._apply(active, recommended)
        args = w.win.confirmed[-1]
        self.assertEqual(args[3:6], ("install", "nvidia-driver-550", "builtin"))

    def test_nothing_to_choose(self):
        devs = drivers.parse_ubuntu_drivers(UBUNTU_DRIVERS)
        devs[0].options = devs[0].options[2:]  # only built-in
        devs[0].options[0].installed = True
        self.assertFalse(other_drivers._has_choice(devs[0]))
        self._window()._build(devs, False)


if __name__ == "__main__":
    unittest.main()
