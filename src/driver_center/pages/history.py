"""History page: past driver and firmware changes, with undo for drivers."""
import datetime

from gi.repository import Adw, Gtk

from .. import history, widgets
from ..drivers import friendly_name
from .base import Page


def _when(ts):
    if not ts:
        return "Unknown time"
    dt = datetime.datetime.fromtimestamp(ts)
    return dt.strftime("%b %-d, %Y at %-I:%M %p")


class HistoryPage(Page):
    name = "history"
    title = "History"
    icon = "document-open-recent-symbolic"
    loading_text = "Loading history…"

    def load(self):
        return history.load()

    def build(self, entries):
        if not entries:
            return widgets.status_page(
                "document-open-recent-symbolic", "No changes yet",
                "Driver and firmware changes you make will appear here, so "
                "you can see what changed and undo it.")
        page = Adw.PreferencesPage()
        group = Adw.PreferencesGroup(title="Recent changes")
        # Only the newest successful driver change can be undone safely.
        undo_target = next((e for e in entries
                            if e.kind == "driver" and e.revert), None)
        for entry in entries[:200]:
            subtitle = f"{_when(entry.time)} · " + (
                "Succeeded" if entry.ok else "Failed")
            if entry.detail:
                subtitle += f" · {entry.detail}"
            icon = ("system-run-symbolic" if entry.kind == "driver"
                    else "software-update-available-symbolic")
            r = widgets.row(entry.title, subtitle, icon=icon)
            r.add_suffix(widgets.status_icon(entry.ok))
            if entry is undo_target:
                btn = Gtk.Button(label="Undo", valign=Gtk.Align.CENTER)
                btn.connect("clicked", lambda *_, e=entry: self._undo(e))
                r.add_suffix(btn)
            group.add(r)
        page.add(group)
        return page

    def _undo(self, entry):
        action, package, previous = entry.revert
        if action == "install":
            heading = f"Go back to {friendly_name(package)}?"
            body = "This reinstalls the driver you were using before."
        else:
            heading = f"Remove {friendly_name(package)}?"
            body = ("This goes back to the open-source driver built into "
                    "Ubuntu.")
        body += " You'll need to restart your computer afterwards."
        self.win.confirm_driver_change(
            heading, body, "Undo Change", action, package, previous,
            destructive=(action == "remove"))
