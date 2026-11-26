"""Firmware page: BIOS, SSD, dock and peripheral firmware through fwupd."""
import threading

from gi.repository import Adw, GLib, Gtk

from .. import firmware, jobs, widgets
from ..system import shell_join
from .base import Page


class FirmwarePage(Page):
    name = "firmware"
    title = "Firmware"
    icon = "software-update-available-symbolic"
    loading_text = "Checking firmware…"

    def load(self):
        if not firmware.available():
            return None
        return firmware.load()

    def build(self, devices):
        if devices is None:
            return widgets.status_page(
                "dialog-information-symbolic", "Firmware updates aren't set up",
                "Install fwupd to update your BIOS, SSD and dock firmware "
                "from Driver Center.", "Check Again", self.reload,
                command="sudo apt install fwupd")

        updatable = [d for d in devices if d.updatable]
        with_update = [d for d in updatable if d.update]
        current = [d for d in updatable if not d.update]
        other = len(devices) - len(updatable)

        page = Adw.PreferencesPage()
        top = Adw.PreferencesGroup(
            description="Firmware is the low-level software inside your "
                        "hardware. Updates come from the Linux Vendor "
                        "Firmware Service, which hardware makers publish to.")
        check = Gtk.Button(label="Check for Updates", valign=Gtk.Align.CENTER)
        check.connect("clicked", self._on_check)
        top.set_header_suffix(check)
        if with_update:
            top.add(widgets.row(f"{len(with_update)} update(s) available",
                                icon="software-update-available-symbolic"))
        else:
            top.add(widgets.row("Your firmware is up to date",
                                icon="emblem-ok-symbolic"))
        page.add(top)

        if with_update:
            group = Adw.PreferencesGroup(title="Updates available")
            for dev in with_update:
                group.add(self._update_row(dev))
            page.add(group)

        if current:
            group = Adw.PreferencesGroup(title="Up to date")
            for dev in current:
                subtitle = f"{dev.vendor} · Version {dev.version}".strip(" ·")
                group.add(widgets.row(dev.name, subtitle,
                                      icon="emblem-ok-symbolic"))
            page.add(group)

        if other:
            note = Adw.PreferencesGroup()
            note.add(widgets.row(
                f"{other} other device(s) can't be updated from Ubuntu",
                "Their makers don't publish firmware to the Linux Vendor "
                "Firmware Service. Check the maker's website instead.",
                icon="dialog-information-symbolic"))
            page.add(note)
        return page

    def _update_row(self, dev):
        rel = dev.update
        exp = Adw.ExpanderRow(
            title=dev.name, use_markup=False,
            subtitle=f"{dev.version} → {rel.version}"
                     + (f" · {dev.vendor}" if dev.vendor else ""))
        exp.add_prefix(Gtk.Image.new_from_icon_name(
            "software-update-available-symbolic"))
        btn = Gtk.Button(label="Update", valign=Gtk.Align.CENTER)
        btn.add_css_class("suggested-action")
        btn.connect("clicked", lambda *_: self._confirm_update(dev))
        exp.add_suffix(btn)
        notes = rel.description or rel.summary or "No release notes provided."
        exp.add_row(widgets.row("What's new", notes, selectable=True))
        if rel.size:
            exp.add_row(widgets.row("Download size",
                                    GLib.format_size(rel.size)))
        if self.win.show_commands:
            exp.add_row(widgets.row(
                "Terminal command",
                shell_join(firmware.update_command(dev.device_id)),
                selectable=True))
        return exp

    def _on_check(self, btn):
        btn.set_sensitive(False)
        btn.set_label("Checking…")

        def work():
            rc, text = firmware.refresh()
            GLib.idle_add(done, rc, text)

        def done(rc, text):
            # rc 2 = metadata already current
            if rc in (0, 2):
                self.win.toast("Firmware list refreshed")
            else:
                self.win.toast("Couldn't check for firmware updates")
                print(text)
            self.reload()
            return False

        threading.Thread(target=work, daemon=True).start()

    def _confirm_update(self, dev):
        body = (f"Update {dev.name} from version {dev.version} to "
                f"{dev.update.version}?\n\nKeep your computer plugged in and "
                "don't turn it off during the update.")
        if dev.needs_reboot:
            body += " The update finishes the next time you restart."
        widgets.ask(self.win, "Update firmware?", body,
                    [("cancel", "Cancel", None),
                     ("update", "Update", "suggested")],
                    lambda rid: rid == "update" and self._run_update(dev))

    def _run_update(self, dev):
        if not self.win.begin_job():
            return
        win = widgets.ProgressWindow(self.win, f"Updating {dev.name}")
        win.start_pulse()
        win.present()
        info = {}

        def on_done(rc):
            self.win.end_job()
            if rc == 0:
                if dev.needs_reboot:
                    self.win.show_restart_banner()
                win.finish(True, "Firmware updated",
                           "Restart your computer to finish." if
                           dev.needs_reboot else "Your device is up to date.",
                           on_close=self.win.refresh_all)
            else:
                win.finish(False, "Firmware update didn't finish",
                           "Open “Show details” to see what happened. Your "
                           "device keeps its current firmware.",
                           on_close=self.win.refresh_all)

        jobs.Job(firmware.update_command(dev.device_id),
                 on_line=win.append,
                 on_progress=lambda pct, msg: win.set_progress(pct, msg),
                 on_info=lambda k, v: info.__setitem__(k, v),
                 on_done=on_done, percent_from_text=True).start()

