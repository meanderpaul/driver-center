"""Reusable widgets and dialogs."""
from gi.repository import Adw, GLib, Gtk

from .system import plain


def row(title, subtitle=None, icon=None, selectable=False):
    r = Adw.ActionRow(title=title or "", use_markup=False)
    if subtitle:
        r.set_subtitle(subtitle)
    if selectable:
        r.set_subtitle_selectable(True)
    if icon:
        r.add_prefix(Gtk.Image.new_from_icon_name(icon))
    return r


def status_icon(ok):
    img = Gtk.Image.new_from_icon_name(
        "emblem-ok-symbolic" if ok else "dialog-warning-symbolic")
    img.add_css_class("success" if ok else "warning")
    img.set_tooltip_text("Working" if ok else "Needs attention")
    return img


def tag_label(text, css="dim-label"):
    lbl = Gtk.Label(label=text, valign=Gtk.Align.CENTER)
    lbl.add_css_class("caption")
    lbl.add_css_class(css)
    return lbl


def loading_page(text):
    page = Adw.StatusPage(title=text)
    spinner = Gtk.Spinner(spinning=True, width_request=32, height_request=32,
                          halign=Gtk.Align.CENTER)
    page.set_child(spinner)
    return page


def status_page(icon, title, description="", button_label=None, on_click=None,
                command=None):
    page = Adw.StatusPage(icon_name=icon, title=title,
                          description=GLib.markup_escape_text(description))
    box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=12,
                  halign=Gtk.Align.CENTER)
    if command:
        lbl = Gtk.Label(label=command, selectable=True)
        lbl.add_css_class("monospace")
        lbl.add_css_class("card")
        lbl.set_margin_top(6)
        box.append(lbl)
    if button_label:
        btn = Gtk.Button(label=button_label, halign=Gtk.Align.CENTER)
        btn.add_css_class("pill")
        btn.add_css_class("suggested-action")
        btn.connect("clicked", lambda *_: on_click())
        box.append(btn)
    if command or button_label:
        page.set_child(box)
    return page


def ask(parent, heading, body, responses, on_response, extra=None):
    """Show a question dialog.

    responses: list of (id, label, appearance) where appearance is None,
    "suggested" or "destructive". The last entry is the default action and
    the first is treated as "cancel".
    """
    appearances = {"suggested": Adw.ResponseAppearance.SUGGESTED,
                   "destructive": Adw.ResponseAppearance.DESTRUCTIVE}
    use_alert = hasattr(Adw, "AlertDialog")
    if use_alert:
        dlg = Adw.AlertDialog(heading=heading, body=body)
    else:
        dlg = Adw.MessageDialog(transient_for=parent, modal=True,
                                heading=heading, body=body)
    for rid, label, look in responses:
        dlg.add_response(rid, label)
        if look in appearances:
            dlg.set_response_appearance(rid, appearances[look])
    dlg.set_default_response(responses[-1][0])
    dlg.set_close_response(responses[0][0])
    if extra is not None:
        dlg.set_extra_child(extra)
    dlg.connect("response", lambda _d, rid: on_response(rid))
    if use_alert:
        dlg.present(parent)
    else:
        dlg.present()
    return dlg


class ProgressWindow(Adw.Window):
    """Modal window with a progress bar and a collapsible log."""

    def __init__(self, parent, title):
        super().__init__(transient_for=parent, modal=True, title=title,
                         default_width=540, default_height=-1)
        self.set_deletable(False)
        self._pulse_id = None
        self._on_close = None
        self._finished = False
        # Block closing (e.g. Alt+F4) while the job is still running.
        self.connect("close-request", self._on_close_request)

        toolbar = Adw.ToolbarView()
        header = Adw.HeaderBar(show_end_title_buttons=False,
                               show_start_title_buttons=False)
        toolbar.add_top_bar(header)

        box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=12,
                      margin_top=18, margin_bottom=18, margin_start=18,
                      margin_end=18)
        self.heading = Gtk.Label(label=title, xalign=0, wrap=True)
        self.heading.add_css_class("title-3")
        self.status = Gtk.Label(label="Starting…", xalign=0, wrap=True)
        self.status.add_css_class("dim-label")
        self.bar = Gtk.ProgressBar(show_text=True)

        self.buffer = Gtk.TextBuffer()
        self._end_mark = self.buffer.create_mark(
            "end", self.buffer.get_end_iter(), False)
        self.view = Gtk.TextView(buffer=self.buffer, editable=False,
                                 monospace=True, cursor_visible=False,
                                 wrap_mode=Gtk.WrapMode.WORD_CHAR)
        scroller = Gtk.ScrolledWindow(min_content_height=220, child=self.view)
        expander = Gtk.Expander(label="Show details", child=scroller)

        self.close_btn = Gtk.Button(label="Close", halign=Gtk.Align.END,
                                    sensitive=False)
        self.close_btn.add_css_class("pill")
        self.close_btn.connect("clicked", lambda *_: self._close())

        for w in (self.heading, self.status, self.bar, expander,
                  self.close_btn):
            box.append(w)
        toolbar.set_content(box)
        self.set_content(toolbar)

    def set_progress(self, pct, message=None):
        if pct is not None:
            self.stop_pulse()
            self.bar.set_fraction(max(0.0, min(1.0, pct / 100.0)))
            self.bar.set_text(f"{int(pct)}%")
        if message:
            self.status.set_label(message)

    def start_pulse(self):
        if self._pulse_id is None:
            self.bar.set_text("")
            self._pulse_id = GLib.timeout_add(120, self._pulse)

    def _pulse(self):
        self.bar.pulse()
        return True

    def stop_pulse(self):
        if self._pulse_id is not None:
            GLib.source_remove(self._pulse_id)
            self._pulse_id = None

    def append(self, line):
        self.buffer.insert(self.buffer.get_end_iter(), line + "\n")
        self.view.scroll_mark_onscreen(self._end_mark)

    def finish(self, ok, heading, message, on_close=None):
        self.stop_pulse()
        if ok:
            self.bar.set_fraction(1.0)
            self.bar.set_text("100%")
        else:
            self.bar.add_css_class("error")
        self.heading.set_label(heading)
        self.status.set_label(message)
        self._on_close = on_close
        self.close_btn.set_sensitive(True)
        self.close_btn.add_css_class("suggested-action")
        self.set_deletable(True)
        self._finished = True

    def _on_close_request(self, *_):
        if not self._finished:
            return True
        self._run_on_close()
        return False

    def _run_on_close(self):
        cb, self._on_close = self._on_close, None
        if cb:
            GLib.idle_add(lambda: cb() and False)

    def _close(self):
        self._run_on_close()
        self.close()


class MokGuideWindow(Adw.Window):
    """Step-by-step guide for the blue MOK enrollment screen at restart."""

    STEPS = [
        ("Restart your computer",
         "A blue screen titled “Perform MOK management” appears before Ubuntu "
         "starts. Press any key within 10 seconds."),
        ("Choose “Enroll MOK”",
         "Use the arrow keys to move and Enter to select. Your mouse won't "
         "work on this screen."),
        ("Choose “Continue”, then “Yes”", "This confirms the new key."),
        ("Type the password you chose",
         "Nothing appears as you type — that's normal. Press Enter."),
        ("Choose “Reboot”",
         "Ubuntu starts with your new driver working."),
    ]

    def __init__(self, parent, key_path, on_restart):
        super().__init__(transient_for=parent, modal=True,
                         title="Finish Secure Boot setup",
                         default_width=560, default_height=640)
        toolbar = Adw.ToolbarView()
        toolbar.add_top_bar(Adw.HeaderBar())
        page = Adw.PreferencesPage()

        intro = Adw.PreferencesGroup(
            title="One more step at restart",
            description="Your computer uses Secure Boot, so it needs to "
                        "approve the new driver once. Here's exactly what "
                        "you'll see.")
        page.add(intro)
        steps = Adw.PreferencesGroup()
        for i, (title, text) in enumerate(self.STEPS, start=1):
            r = row(title, text)
            num = Gtk.Label(label=str(i), width_chars=2)
            num.add_css_class("title-3")
            num.add_css_class("accent")
            r.add_prefix(num)
            steps.add(r)
        page.add(steps)

        missed = Adw.PreferencesGroup(
            title="Missed the blue screen?",
            description="Open a terminal, run this command, choose a password "
                        "and restart again:")
        missed.add(row("Command", f"sudo mokutil --import {key_path}",
                       selectable=True))
        page.add(missed)

        buttons = Gtk.Box(spacing=12, halign=Gtk.Align.END, margin_top=12,
                          margin_bottom=12, margin_end=12)
        later = Gtk.Button(label="Later")
        later.add_css_class("pill")
        later.connect("clicked", lambda *_: self.close())
        restart = Gtk.Button(label="Restart Now")
        restart.add_css_class("pill")
        restart.add_css_class("suggested-action")
        restart.connect("clicked", lambda *_: (self.close(), on_restart()))
        buttons.append(later)
        buttons.append(restart)

        toolbar.set_content(page)
        toolbar.add_bottom_bar(buttons)
        self.set_content(toolbar)


__all__ = ["row", "status_icon", "tag_label", "loading_page", "status_page",
           "ask", "ProgressWindow", "MokGuideWindow", "plain"]
