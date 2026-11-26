"""Devices page: a Device Manager-style list of hardware."""
from gi.repository import Adw, Gtk

from .. import hardware, widgets
from ..system import shell_join
from .base import Page


class DevicesPage(Page):
    name = "devices"
    title = "Devices"
    icon = "computer-symbolic"
    loading_text = "Looking at your hardware…"

    def load(self):
        return hardware.list_devices()

    def build(self, devices):
        if not devices:
            return widgets.status_page(
                "dialog-question-symbolic", "No devices found",
                "Driver Center couldn't read your hardware list. Make sure "
                "the pciutils and usbutils packages are installed.",
                command="sudo apt install pciutils usbutils")

        page = Adw.PreferencesPage()
        attention = [d for d in devices if d.needs_attention]
        summary = Adw.PreferencesGroup()
        if attention:
            s = widgets.row(
                f"{len(attention)} device(s) may need a driver",
                "Look for the warning icon below, then open Drivers → Find Drivers.",
                icon="dialog-warning-symbolic")
        else:
            s = widgets.row(
                "All your hardware is working",
                f"{len(devices)} devices found, each with a driver loaded.",
                icon="emblem-ok-symbolic")
        summary.add(s)
        page.add(summary)

        for cat_id, label, icon in hardware.CATEGORIES:
            items = [d for d in devices if d.category == cat_id]
            if not items:
                continue
            group = Adw.PreferencesGroup(title=label)
            for dev in items:
                group.add(self._device_row(dev, icon))
            page.add(group)
        return page

    def _device_row(self, dev, icon):
        subtitle = (f"{dev.vendor} · Driver: {dev.driver}" if dev.driver
                    else f"{dev.vendor} · No driver loaded")
        exp = Adw.ExpanderRow(title=dev.name, subtitle=subtitle,
                              use_markup=False)
        exp.add_prefix(Gtk.Image.new_from_icon_name(icon))
        if dev.driver or not dev.needs_attention:
            exp.add_suffix(widgets.status_icon(True) if dev.driver
                           else Gtk.Box())
        else:
            exp.add_suffix(widgets.status_icon(False))

        details = [
            ("Connection", f"{dev.bus} · {dev.location}"),
            ("Hardware ID", dev.hw_id or "Unknown"),
        ]
        if dev.modules:
            details.append(("Kernel modules", ", ".join(dev.modules)))
        if dev.needs_attention:
            details.append(("What to do",
                            "Open the Drivers tab and choose Find Drivers "
                            "to see if Ubuntu has a driver for this device."))
        if self.win.show_commands and dev.inspect_command:
            details.append(("Terminal command", shell_join(dev.inspect_command)))
        for title, value in details:
            exp.add_row(widgets.row(title, value, selectable=True))
        return exp
