"""Application entry point."""
import sys

import gi

gi.require_version("Gtk", "4.0")
gi.require_version("Adw", "1")

from gi.repository import Adw, Gio, Gtk  # noqa: E402

from . import APP_ID, APP_NAME, ISSUES, VERSION, WEBSITE  # noqa: E402
from .window import MainWindow  # noqa: E402


class DriverCenterApp(Adw.Application):
    def __init__(self):
        super().__init__(application_id=APP_ID,
                         flags=Gio.ApplicationFlags.DEFAULT_FLAGS)

    def do_startup(self):
        Adw.Application.do_startup(self)
        for name, callback, accels in (
                ("about", self._on_about, []),
                ("quit", lambda *_: self.quit(), ["<Control>q"])):
            action = Gio.SimpleAction.new(name, None)
            action.connect("activate", callback)
            self.add_action(action)
            if accels:
                self.set_accels_for_action(f"app.{name}", accels)
        self.set_accels_for_action("win.refresh", ["F5", "<Control>r"])

    def do_activate(self):
        win = self.props.active_window
        if not win:
            win = MainWindow(application=self)
        win.present()

    def _on_about(self, *_):
        kwargs = dict(
            application_name=APP_NAME, application_icon=APP_ID,
            developer_name="Meanderpaul", version=VERSION, website=WEBSITE,
            issue_url=ISSUES, license_type=Gtk.License.GPL_3_0,
            comments="See your hardware, install drivers and update firmware.",
            developers=["Meanderpaul https://github.com/meanderpaul"])
        if hasattr(Adw, "AboutDialog"):
            Adw.AboutDialog(**kwargs).present(self.props.active_window)
        else:
            Adw.AboutWindow(transient_for=self.props.active_window,
                            **kwargs).present()


def main():
    return DriverCenterApp().run(sys.argv)
