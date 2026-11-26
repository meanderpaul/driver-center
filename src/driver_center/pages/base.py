"""Base class: load data in a thread, then build the page on the main loop."""
import threading
import traceback

from gi.repository import Adw, GLib

from .. import widgets


class Page(Adw.Bin):
    name = "page"
    title = "Page"
    icon = "applications-system-symbolic"
    loading_text = "Loading…"

    def __init__(self, win):
        super().__init__()
        self.win = win
        self.data = None
        self._generation = 0

    # Subclasses implement these two.
    def load(self):
        raise NotImplementedError

    def build(self, data):
        raise NotImplementedError

    def reload(self):
        self._generation += 1
        gen = self._generation
        self.set_child(widgets.loading_page(self.loading_text))

        def work():
            try:
                result, error = self.load(), None
            except Exception as exc:  # noqa: BLE001 - shown to the user
                traceback.print_exc()
                result, error = None, exc
            GLib.idle_add(self._loaded, gen, result, error)

        threading.Thread(target=work, daemon=True).start()

    def _loaded(self, gen, result, error):
        if gen != self._generation:
            return False
        if error is not None:
            self.set_child(self.error_page(error))
            return False
        self.data = result
        self.set_child(self.build(result))
        return False

    def rebuild(self):
        """Rebuild from cached data (e.g. after toggling 'Show commands')."""
        if self.data is not None:
            self.set_child(self.build(self.data))

    def error_page(self, error):
        return widgets.status_page(
            "dialog-error-symbolic", "Something went wrong",
            str(error), "Try Again", self.reload)
