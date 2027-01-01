"""The app's window on the screen: open it, and bring it to the front. Standard library only."""
import ctypes
import os
import shutil
import socket
import subprocess
import time
import webbrowser
from pathlib import Path

from backend.instance import HOST, record_window

TITLE = "Model Forge"
BROWSERS = (r"Microsoft\Edge\Application\msedge.exe", r"Google\Chrome\Application\chrome.exe")
BROWSER_WINDOW = "Chrome_WidgetWin"
READY_SECONDS = 20
RESTORE = 9
MAXIMIZE = 3
START_MAXIMIZED = "--start-maximized"
ERROR_IN_FRONT = 0x10010


def find_browser() -> str | None:
    """The path of Edge or Chrome."""
    for browser in BROWSERS:
        for variable in ("ProgramFiles(x86)", "ProgramFiles", "LOCALAPPDATA"):
            path = Path(os.environ.get(variable, "")) / browser
            if path.is_file():
                return str(path)
    return shutil.which("msedge") or shutil.which("chrome")


def browser_windows() -> dict[int, str]:
    """Every visible browser window with its title."""
    user32 = ctypes.WinDLL("user32")
    found: dict[int, str] = {}

    @ctypes.WINFUNCTYPE(ctypes.c_bool, ctypes.c_void_p, ctypes.c_void_p)
    def look(window: int, _extra: int) -> bool:
        """Keep a browser's window."""
        title, kind = ctypes.create_unicode_buffer(200), ctypes.create_unicode_buffer(200)
        user32.GetWindowTextW(ctypes.c_void_p(window), title, 200)
        user32.GetClassNameW(ctypes.c_void_p(window), kind, 200)
        if kind.value.startswith(BROWSER_WINDOW) and user32.IsWindowVisible(ctypes.c_void_p(window)):
            found[window] = title.value
        return True

    user32.EnumWindows(look, None)
    return found


def open_window(port: int, maximized: bool = True) -> None:
    """Open the app in a window of its own, or in the default browser when Edge and Chrome are missing.

    Every copy's window has the same title, so the new one is known by not having been there before. `maximized`
    makes it fill the screen: a browser that is already running does not read that from the command, so the window
    is also told once it is found.
    """
    address = f"http://{HOST}:{port}"
    browser = find_browser()
    if not browser:
        webbrowser.open(address)
        return
    before = browser_windows()
    subprocess.Popen([browser, f"--app={address}", *([START_MAXIMIZED] if maximized else [])])
    deadline = time.monotonic() + READY_SECONDS
    while time.monotonic() < deadline:
        for window, title in browser_windows().items():
            if title == TITLE and window not in before:
                record_window(window)
                if maximized:
                    ctypes.WinDLL("user32").ShowWindow(ctypes.c_void_p(window), MAXIMIZE)
                return
        time.sleep(0.2)


def is_answering(port: int) -> bool:
    """Whether the server takes connections."""
    with socket.socket() as probe:
        probe.settimeout(1)
        return probe.connect_ex((HOST, port)) == 0


def open_window_when_ready(port: int, maximized: bool = True) -> None:
    """Wait for the server to answer, then open the window."""
    deadline = time.monotonic() + READY_SECONDS
    while not is_answering(port) and time.monotonic() < deadline:
        time.sleep(0.2)
    open_window(port, maximized)


def show_window(port: int, window: int | None, maximized: bool = True) -> None:
    """Bring this copy's window to the front, or open one when it is gone."""
    if window is None or browser_windows().get(window) != TITLE:
        open_window(port, maximized)
        return
    user32 = ctypes.WinDLL("user32")
    if user32.IsIconic(ctypes.c_void_p(window)):
        user32.ShowWindow(ctypes.c_void_p(window), RESTORE)
    user32.SetForegroundWindow(ctypes.c_void_p(window))


def say(message: str) -> None:
    """Show a message box, for the desktop app, which has no console to write to."""
    ctypes.windll.user32.MessageBoxW(None, message, TITLE, ERROR_IN_FRONT)
