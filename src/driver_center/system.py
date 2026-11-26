"""Small system helpers shared by the app and the privileged helper (no GTK)."""
import os
import shlex
import shutil
import subprocess


def which(name):
    return shutil.which(name)


def run(cmd, timeout=60, env=None):
    """Run a command and return (returncode, stdout, stderr). Never raises."""
    try:
        proc = subprocess.run(
            cmd, capture_output=True, text=True, timeout=timeout, env=env,
            errors="replace",
        )
        return proc.returncode, proc.stdout, proc.stderr
    except (OSError, subprocess.TimeoutExpired) as exc:
        return -1, "", str(exc)


def shell_join(cmd):
    return shlex.join(cmd)


def secure_boot_state():
    """True if Secure Boot is on, False if off/legacy BIOS, None if unknown."""
    if not which("mokutil"):
        return None
    _rc, out, err = run(["mokutil", "--sb-state"], timeout=10)
    text = (out + err).lower()
    if "secureboot enabled" in text:
        return True
    if "secureboot disabled" in text or "not supported" in text:
        return False
    return None


def reboot_required():
    return os.path.exists("/run/reboot-required") or os.path.exists(
        "/var/run/reboot-required"
    )


def request_reboot():
    """Ask the desktop to restart (shows its own confirmation where possible)."""
    for cmd in (["gnome-session-quit", "--reboot"], ["systemctl", "reboot"]):
        if which(cmd[0]):
            try:
                subprocess.Popen(cmd, stdin=subprocess.DEVNULL,
                                 stdout=subprocess.DEVNULL,
                                 stderr=subprocess.DEVNULL)
                return True
            except OSError:
                continue
    return False


def plain(text):
    """Make text safe for widgets that may interpret Pango markup."""
    if not text:
        return ""
    return text.replace("&", "and").replace("<", "").replace(">", "")
