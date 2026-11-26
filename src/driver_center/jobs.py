"""Run long commands in a thread and stream their output back to the UI."""
import re
import subprocess
import threading

from gi.repository import GLib

_PERCENT = re.compile(r"(\d{1,3})\s*%")


class Job:
    """Runs argv; calls back on the GTK main loop.

    Lines from the helper follow a tiny protocol:
      PROGRESS<TAB>percent<TAB>message
      INFO<TAB>key<TAB>value
      ERROR<TAB>message
    Anything else is plain log output.
    """

    def __init__(self, argv, stdin_text=None, on_line=None, on_progress=None,
                 on_info=None, on_done=None, percent_from_text=False):
        self.argv = argv
        self.stdin_text = stdin_text
        self.on_line = on_line
        self.on_progress = on_progress
        self.on_info = on_info
        self.on_done = on_done
        self.percent_from_text = percent_from_text
        self.errors = []

    def start(self):
        threading.Thread(target=self._run, daemon=True).start()

    def _emit(self, cb, *args):
        if cb:
            GLib.idle_add(lambda: cb(*args) and False)

    def _handle(self, segment):
        segment = segment.rstrip()
        if not segment:
            return
        parts = segment.split("\t")
        if parts[0] == "PROGRESS" and len(parts) >= 2:
            try:
                pct = float(parts[1])
            except ValueError:
                pct = None
            self._emit(self.on_progress, pct, parts[2] if len(parts) > 2 else "")
            return
        if parts[0] == "INFO" and len(parts) >= 3:
            self._emit(self.on_info, parts[1], parts[2])
            return
        if parts[0] == "ERROR":
            msg = "\t".join(parts[1:])
            self.errors.append(msg)
            self._emit(self.on_line, "Error: " + msg)
            return
        self._emit(self.on_line, segment)
        if self.percent_from_text:
            m = _PERCENT.search(segment)
            if m:
                self._emit(self.on_progress, float(m.group(1)), None)

    def _run(self):
        try:
            proc = subprocess.Popen(
                self.argv,
                stdin=subprocess.PIPE if self.stdin_text else subprocess.DEVNULL,
                stdout=subprocess.PIPE, stderr=subprocess.STDOUT, bufsize=0)
        except OSError as exc:
            self._emit(self.on_line, f"Could not start {self.argv[0]}: {exc}")
            self._emit(self.on_done, -1)
            return
        if self.stdin_text:
            try:
                proc.stdin.write(self.stdin_text.encode())
                proc.stdin.close()
            except OSError:
                pass
        pending = b""
        while True:
            chunk = proc.stdout.read(4096)
            if not chunk:
                break
            pending += chunk
            # Progress bars redraw with \r, so treat it as a line break too.
            pieces = re.split(rb"[\r\n]", pending)
            pending = pieces.pop()
            for piece in pieces:
                self._handle(piece.decode("utf-8", "replace"))
        if pending:
            self._handle(pending.decode("utf-8", "replace"))
        rc = proc.wait()
        self._emit(self.on_done, rc)
