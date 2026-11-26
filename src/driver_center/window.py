"""Main window: header with page switcher, restart banner and the four pages."""
import threading

from gi.repository import Adw, Gio, GLib, Gtk

from . import APP_NAME, HELPER_PATH, aptplan, jobs, settings, system, widgets
from .pages import DevicesPage, DriversPage, FirmwarePage, HistoryPage
from .pages.other_drivers import OtherDriversWindow


class MainWindow(Adw.ApplicationWindow):
    def __init__(self, **kwargs):
        super().__init__(**kwargs)
        self.set_title(APP_NAME)
        self.set_default_size(1000, 740)
        self.set_size_request(600, 480)
        self._settings = settings.load()
        self._busy = False

        show_cmds = Gio.SimpleAction.new_stateful(
            "show-commands", None,
            GLib.Variant.new_boolean(self.show_commands))
        show_cmds.connect("change-state", self._on_show_commands)
        self.add_action(show_cmds)
        refresh = Gio.SimpleAction.new("refresh", None)
        refresh.connect("activate", lambda *_: self.refresh_all())
        self.add_action(refresh)

        self.stack = Adw.ViewStack(vexpand=True)
        self.pages = [DevicesPage(self), DriversPage(self), FirmwarePage(self),
                      HistoryPage(self)]
        for page in self.pages:
            self.stack.add_titled_with_icon(page, page.name, page.title,
                                            page.icon)

        header = Adw.HeaderBar()
        header.set_title_widget(Adw.ViewSwitcher(
            stack=self.stack, policy=Adw.ViewSwitcherPolicy.WIDE))
        refresh_btn = Gtk.Button(icon_name="view-refresh-symbolic",
                                 tooltip_text="Refresh (F5)",
                                 action_name="win.refresh")
        header.pack_start(refresh_btn)
        menu = Gio.Menu()
        menu.append("Show Terminal Commands", "win.show-commands")
        menu.append(f"About {APP_NAME}", "app.about")
        header.pack_end(Gtk.MenuButton(icon_name="open-menu-symbolic",
                                       menu_model=menu,
                                       tooltip_text="Main Menu"))

        self.banner = Adw.Banner(
            title="Restart your computer to finish setting up your drivers",
            button_label="Restart Now")
        self.banner.connect("button-clicked",
                            lambda *_: system.request_reboot())

        content = Gtk.Box(orientation=Gtk.Orientation.VERTICAL)
        content.append(self.banner)
        content.append(self.stack)

        toolbar = Adw.ToolbarView()
        toolbar.add_top_bar(header)
        toolbar.set_content(content)
        self.toasts = Adw.ToastOverlay(child=toolbar)
        self.set_content(self.toasts)

        self.banner.set_revealed(system.reboot_required())
        self.refresh_all()

    # ----- shared state -------------------------------------------------
    @property
    def show_commands(self):
        return bool(self._settings.get("show_commands", False))

    def _on_show_commands(self, action, value):
        action.set_state(value)
        self._settings["show_commands"] = value.get_boolean()
        settings.save(self._settings)
        for page in self.pages:
            page.rebuild()

    def toast(self, text):
        self.toasts.add_toast(Adw.Toast(title=GLib.markup_escape_text(text)))

    def refresh_all(self):
        for page in self.pages:
            page.reload()
        if system.reboot_required():
            self.show_restart_banner()

    def show_restart_banner(self):
        self.banner.set_revealed(True)

    def begin_job(self):
        if self._busy:
            self.toast("Please wait for the current change to finish")
            return False
        self._busy = True
        return True

    def end_job(self):
        self._busy = False

    # ----- driver changes -------------------------------------------------
    def open_other_drivers(self):
        OtherDriversWindow(self).present()

    def confirm_driver_change(self, heading, body, label, action, package,
                              previous, destructive=False):
        def on_response(rid):
            if rid == "go":
                self._prepare_driver_change(action, package, previous)

        widgets.ask(self, heading, body,
                    [("cancel", "Cancel", None),
                     ("go", label, "destructive" if destructive
                      else "suggested")],
                    on_response)

    def _prepare_driver_change(self, action, package, previous):
        if action != "install" or not aptplan.nvidia_suffix(package):
            self._run_driver_job(action, package, previous)
            return
        # NVIDIA: find out whether Secure Boot will need a key (MOK) enrolled.
        self.toast("Preparing…")

        def work():
            needs_key = (system.secure_boot_state() is True and
                         aptplan.signed_modules_package(package) is None)
            GLib.idle_add(done, needs_key)

        def done(needs_key):
            if needs_key:
                self._ask_mok_password(package, previous)
            else:
                self._run_driver_job(action, package, previous)
            return False

        threading.Thread(target=work, daemon=True).start()

    def _ask_mok_password(self, package, previous, error=None):
        box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=8)
        first = Gtk.PasswordEntry(show_peek_icon=True,
                                  placeholder_text="Choose a password")
        second = Gtk.PasswordEntry(show_peek_icon=True,
                                   placeholder_text="Type it again")
        box.append(first)
        box.append(second)
        if error:
            lbl = Gtk.Label(label=error, wrap=True, xalign=0)
            lbl.add_css_class("error")
            box.append(lbl)

        body = ("Your computer uses Secure Boot. To let this driver load, "
                "you'll approve it once on a blue screen when you restart.\n\n"
                "Choose a temporary password (8 or more characters, no "
                "spaces). You'll type it on that screen once, then never "
                "need it again.")

        def on_response(rid):
            if rid != "go":
                return
            a, b = first.get_text(), second.get_text()
            if a != b:
                problem = "The passwords don't match."
            elif not (8 <= len(a) <= 64) or not all(
                    32 < ord(c) < 127 for c in a):
                problem = ("Use 8–64 letters, numbers or symbols, without "
                           "spaces.")
            else:
                self._run_driver_job("install", package, previous, password=a)
                return
            self._ask_mok_password(package, previous, problem)

        widgets.ask(self, "Set a Secure Boot password", body,
                    [("cancel", "Cancel", None),
                     ("go", "Continue", "suggested")],
                    on_response, extra=box)

    def _run_driver_job(self, action, package, previous, password=None):
        if not self.begin_job():
            return
        title = ("Installing driver" if action == "install"
                 else "Removing driver")
        win = widgets.ProgressWindow(self, title)
        win.set_progress(0, "Waiting for your password…")
        win.present()

        argv = ["pkexec", HELPER_PATH, f"{action}-driver", package,
                "--previous", previous or ""]
        stdin_text = None
        if password:
            argv.append("--mok-password-stdin")
            stdin_text = password + "\n"
        info = {}

        def on_done(rc):
            self.end_job()
            if rc == 0:
                self.show_restart_banner()
                win.finish(True, "All done",
                           "Restart your computer to start using the new "
                           "driver.",
                           on_close=lambda: self._after_driver_job(info))
            elif rc in (126, 127):
                win.finish(False, "Cancelled",
                           "Nothing was changed because the password prompt "
                           "was cancelled or the password was wrong.")
            else:
                win.finish(False, "The change didn't finish",
                           "Open “Show details” to see what happened. You "
                           "can try again, or check your internet "
                           "connection.", on_close=self.refresh_all)

        jobs.Job(argv, stdin_text=stdin_text, on_line=win.append,
                 on_progress=lambda pct, msg: win.set_progress(pct, msg),
                 on_info=lambda k, v: info.__setitem__(k, v),
                 on_done=on_done).start()

    def _after_driver_job(self, info):
        self.refresh_all()
        mok = info.get("mok")
        key = info.get("mok-key", "/var/lib/shim-signed/mok/MOK.der")
        if mok == "enrolled":
            widgets.MokGuideWindow(self, key, system.request_reboot).present()
        elif mok in ("needs-password", "failed", "key-missing"):
            body = ("The driver is installed, but Secure Boot still needs to "
                    "approve it. Open a terminal and run:\n\n"
                    f"sudo mokutil --import {key}\n\n"
                    "Choose a password, restart, and follow the blue screen "
                    "(Enroll MOK → Continue → Yes → password → Reboot).")
            widgets.ask(self, "One more step for Secure Boot", body,
                        [("ok", "OK", "suggested")], lambda _rid: None)
