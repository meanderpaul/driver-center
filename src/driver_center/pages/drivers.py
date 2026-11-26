"""Drivers page: the drivers this computer is using, grouped by type.

Looking for other drivers (NVIDIA, Broadcom and so on) lives behind the
"Find Other Drivers" button, because most people never need it.
"""
from gi.repository import Adw, Gtk

from .. import installed, widgets
from ..system import plain, shell_join
from .base import Page


class DriversPage(Page):
    name = "drivers"
    title = "Drivers"
    icon = "system-run-symbolic"
    loading_text = "Checking your drivers…"

    def load(self):
        return installed.load()

    def build(self, summary):
        page = Adw.PreferencesPage()
        page.add(self._summary_group(summary))

        if summary.missing:
            page.add(self._missing_group(summary.missing))

        for (type_id, label, icon, _cats, collapsed), items in \
                summary.by_type():
            page.add(self._type_group(label, icon, items, collapsed))

        if summary.pending:
            page.add(self._pending_group(summary.pending))

        page.add(self._find_other_group(summary))
        return page

    # ----- sections -------------------------------------------------------
    def _summary_group(self, summary):
        group = Adw.PreferencesGroup()
        count = len(summary.drivers)
        if summary.missing:
            n = len(summary.missing)
            r = widgets.row(
                f"{n} device{'s' if n != 1 else ''} without a driver",
                "Something may not work until a driver is installed. "
                "Use Find Drivers to see what Ubuntu offers.",
                icon="dialog-warning-symbolic")
            btn = Gtk.Button(label="Find Drivers", valign=Gtk.Align.CENTER)
            btn.add_css_class("suggested-action")
            btn.connect("clicked", lambda *_: self.win.open_other_drivers())
            r.add_suffix(btn)
        else:
            r = widgets.row(
                "Your drivers are working",
                f"{count} driver{'s' if count != 1 else ''} in use. "
                "You don't need to change anything.",
                icon="emblem-ok-symbolic")
        group.add(r)
        return group

    def _missing_group(self, devices):
        group = Adw.PreferencesGroup(
            title="Needs attention",
            description="These devices don't have a driver running.")
        for dev in devices:
            r = widgets.row(plain(dev.name), plain(dev.vendor),
                            icon=installed_icon_for(dev.category))
            r.add_suffix(widgets.status_icon(False))
            group.add(r)
        return group

    def _type_group(self, label, icon, items, collapsed):
        group = Adw.PreferencesGroup(title=label)
        if collapsed:
            # Chipset and USB plumbing: useful to look at, noisy by default.
            exp = Adw.ExpanderRow(
                title=f"{len(items)} system drivers",
                subtitle="Chipset, USB and other parts that work "
                         "automatically", use_markup=False)
            exp.add_prefix(Gtk.Image.new_from_icon_name(icon))
            for drv in items:
                exp.add_row(self._driver_row(drv, icon, nested=True))
            group.add(exp)
            return group
        for drv in items:
            group.add(self._driver_row(drv, icon))
        return group

    def _driver_row(self, drv, icon, nested=False):
        used_by = ", ".join(drv.device_names[:3])
        if len(drv.device_names) > 3:
            used_by += f" and {len(drv.device_names) - 3} more"
        title = drv.package.label if drv.package else drv.title
        exp = Adw.ExpanderRow(title=plain(title),
                              subtitle=plain(used_by), use_markup=False)
        if not nested:
            exp.add_prefix(Gtk.Image.new_from_icon_name(icon))

        css = "accent" if drv.package else "dim-label"
        exp.add_suffix(widgets.tag_label(drv.source, css))
        exp.add_suffix(widgets.status_icon(True))

        details = [("Used by", "\n".join(drv.device_names) or "Unknown"),
                   ("Driver name", drv.module)]
        if drv.description and drv.description != title:
            details.append(("Description", drv.description))
        version = drv.package.version if drv.package else drv.version
        if version:
            details.append(("Version", version))
        if drv.package:
            details.append(("Package", drv.package.package))
        details.append(("Where it comes from", _source_text(drv)))
        if self.win.show_commands:
            details.append(("Terminal command",
                            shell_join(["modinfo", drv.module])))
        for name, value in details:
            exp.add_row(widgets.row(name, plain(value), selectable=True))

        if drv.package and drv.package.removable:
            exp.add_row(self._remove_row(drv.package))
        return exp

    def _remove_row(self, pkg):
        r = widgets.row(
            "Go back to the built-in driver",
            "Removes this driver and uses the open-source one that comes "
            "with Ubuntu.")
        btn = Gtk.Button(label="Remove…", valign=Gtk.Align.CENTER)
        btn.add_css_class("destructive-action")
        btn.connect("clicked", lambda *_: self._remove(pkg))
        r.add_suffix(btn)
        return r

    def _pending_group(self, packages):
        group = Adw.PreferencesGroup(title="Other driver packages")
        for pkg in packages:
            if pkg.module:
                sub = ("Installed, but not running yet. Restart your "
                       "computer to start using it.")
                icon = "system-reboot-symbolic"
            else:
                sub = "Support package from your computer's manufacturer."
                icon = "emblem-system-symbolic"
            if self.win.show_commands:
                sub += f"\ndpkg -s {pkg.package}"
            r = widgets.row(plain(pkg.label), sub, icon=icon)
            if pkg.removable:
                btn = Gtk.Button(label="Remove…", valign=Gtk.Align.CENTER)
                btn.connect("clicked", lambda *_, p=pkg: self._remove(p))
                r.add_suffix(btn)
            group.add(r)
        return group

    def _find_other_group(self, summary):
        group = Adw.PreferencesGroup(
            title="Having a problem?",
            description="If a device isn't working well — slow graphics, no "
                        "Wi-Fi, games that won't start — Ubuntu may offer "
                        "another driver for it, such as NVIDIA's own "
                        "graphics driver. Most computers don't need this.")
        r = widgets.row("Find other drivers",
                        "Checks which other drivers Ubuntu offers for your "
                        "hardware. Nothing is changed until you choose.",
                        icon="system-search-symbolic")
        btn = Gtk.Button(label="Find Other Drivers…", valign=Gtk.Align.CENTER)
        if not summary.missing:
            btn.add_css_class("flat")
        btn.connect("clicked", lambda *_: self.win.open_other_drivers())
        r.add_suffix(btn)
        r.set_activatable_widget(btn)
        if self.win.show_commands:
            r.set_subtitle(r.get_subtitle() + "\nubuntu-drivers devices")
        group.add(r)
        return group

    # ----- actions --------------------------------------------------------
    def _remove(self, pkg):
        self.win.confirm_driver_change(
            f"Remove {pkg.label}?",
            "This removes the driver and goes back to the open-source driver "
            "built into Ubuntu. You'll need to restart your computer "
            "afterwards.",
            "Remove", "remove", pkg.package, pkg.package, destructive=True)


def _source_text(drv):
    if drv.package:
        return ("An extra driver added to Ubuntu, usually from the hardware "
                "maker.")
    if drv.in_kernel:
        return "Comes with Ubuntu and is updated with your normal updates."
    return "Added separately (not part of the standard Ubuntu kernel)."


def installed_icon_for(category):
    for _id, _label, icon, cats, _c in installed.DRIVER_TYPES:
        if category in cats:
            return icon
    return "computer-symbolic"
