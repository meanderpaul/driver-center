"""Find Other Drivers: the drivers Ubuntu *could* use, opened only on request.

This runs `ubuntu-drivers devices` (slow, and full of choices most people
never need), so it lives in its own window instead of the main Drivers page.
"""
import threading
import traceback

from gi.repository import Adw, GLib, Gtk

from .. import drivers, system, widgets
from ..system import plain


class OtherDriversWindow(Adw.Window):
    def __init__(self, win):
        super().__init__(transient_for=win, modal=True,
                         title="Find Other Drivers", default_width=720,
                         default_height=640)
        self.win = win
        self.toolbar = Adw.ToolbarView()
        header = Adw.HeaderBar()
        again = Gtk.Button(icon_name="view-refresh-symbolic",
                           tooltip_text="Check Again")
        again.connect("clicked", lambda *_: self.reload())
        header.pack_start(again)
        self.toolbar.add_top_bar(header)
        self.set_content(self.toolbar)
        self._generation = 0
        self.reload()

    # ----- loading --------------------------------------------------------
    def reload(self):
        self._generation += 1
        gen = self._generation
        self.toolbar.set_content(widgets.loading_page(
            "Looking for other drivers…"))

        def work():
            try:
                result = (drivers.load(), system.secure_boot_state()), None
            except Exception as exc:  # noqa: BLE001 - shown to the user
                traceback.print_exc()
                result = None, exc
            GLib.idle_add(self._loaded, gen, *result)

        threading.Thread(target=work, daemon=True).start()

    def _loaded(self, gen, data, error):
        if gen != self._generation:
            return False
        if error is not None:
            self.toolbar.set_content(self._error_page(error))
        else:
            self.toolbar.set_content(self._build(*data))
        return False

    def _error_page(self, error):
        if isinstance(error, drivers.ToolMissing):
            return widgets.status_page(
                "dialog-information-symbolic",
                "Driver detection isn't installed",
                "Driver Center uses Ubuntu's own driver detection tool. "
                "Install it, then press Check Again.",
                "Check Again", self.reload,
                command="sudo apt install ubuntu-drivers-common")
        return widgets.status_page(
            "dialog-error-symbolic", "Couldn't check for drivers",
            str(error), "Try Again", self.reload)

    # ----- content --------------------------------------------------------
    def _build(self, devices, secure_boot):
        # Only show devices where there is a real choice to make.
        devices = [d for d in devices if _has_choice(d)]
        if not devices:
            return widgets.status_page(
                "emblem-ok-symbolic", "No other drivers available",
                "Ubuntu doesn't offer any other drivers for your hardware. "
                "The drivers you have are the right ones.",
                "Close", self.close)

        page = Adw.PreferencesPage()
        intro = Adw.PreferencesGroup(
            description="Only change a driver if something isn't working. "
                        "The Recommended choice is usually best, and you "
                        "can always switch back.")
        if secure_boot:
            intro.add(widgets.row(
                "Secure Boot is on",
                "Some drivers need a one-time approval when your computer "
                "restarts. Driver Center will walk you through it.",
                icon="security-high-symbolic"))
        page.add(intro)
        for dev in devices:
            page.add(self._device_group(dev))
        return page

    def _device_group(self, dev):
        active = dev.active_option()
        using = active.label if active else (dev.kernel_driver or "none")
        group = Adw.PreferencesGroup(
            title=plain(dev.model or "Unknown device"),
            description=plain(f"{dev.vendor} · Using now: {using}"))

        apply_btn = Gtk.Button(label="Apply", valign=Gtk.Align.CENTER,
                               sensitive=False)
        apply_btn.add_css_class("suggested-action")
        group.set_header_suffix(apply_btn)

        state = {"selected": active}
        first = None
        for opt in dev.sorted_options():
            subtitle = " · ".join(t for t in opt.tags if t != "Recommended")
            if opt is active:
                subtitle = "In use · " + subtitle
            if self.win.show_commands and not opt.builtin:
                subtitle += f"\nsudo apt install {opt.package}"
            r = widgets.row(opt.label, subtitle)
            check = Gtk.CheckButton(valign=Gtk.Align.CENTER)
            if first is None:
                first = check
            else:
                check.set_group(first)
            check.set_active(opt is active)
            r.add_prefix(check)
            r.set_activatable_widget(check)
            if opt.recommended:
                r.add_suffix(widgets.tag_label("Recommended", "accent"))

            def on_toggled(btn, opt=opt):
                if btn.get_active():
                    state["selected"] = opt
                    apply_btn.set_sensitive(opt is not active)

            check.connect("toggled", on_toggled)
            group.add(r)

        apply_btn.connect("clicked", lambda *_: self._apply(
            active, state["selected"]))
        return group

    def _apply(self, active, selected):
        if selected is None or selected is active:
            return
        self.close()  # the confirm and progress dialogs belong to the main window
        if selected.builtin:
            if active is None or active.builtin:
                return
            self.win.confirm_driver_change(
                f"Switch to {selected.label}?",
                f"This removes {active.label} and goes back to the "
                "open-source driver built into Ubuntu. You'll need to "
                "restart your computer afterwards.",
                "Switch", "remove", active.package, active.package,
                destructive=True)
            return
        body = ("This downloads and installs the driver from Ubuntu's "
                "software sources. Keep your computer connected to the "
                "internet. You'll need to restart afterwards.")
        if not selected.from_distro:
            body += "\n\nThis driver comes from a third party, not from Ubuntu."
        previous = active.package if active and not active.builtin else "builtin"
        self.win.confirm_driver_change(
            f"Install {selected.label}?", body, "Install", "install",
            selected.package, previous)


def _has_choice(dev):
    """A device is worth showing if there's more than one option, or its only
    option isn't installed yet."""
    if len(dev.options) > 1:
        return True
    return any(not o.installed and not o.builtin for o in dev.options)
