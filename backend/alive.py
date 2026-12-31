"""Know whether the app's window is still open: the page keeps one event stream open for as long as it is."""
import asyncio
import threading
import time
from collections.abc import AsyncIterator

from fastapi import Request

SECONDS_BETWEEN_SIGNS = 15
SECONDS_BETWEEN_LOOKS = 1
# The last thing a window hears when the app ends for good. A browser drops an event that has no data.
ENDING = "event: ending\ndata: {}\n\n"


class Windows:
    """Counts the open windows of the app."""

    def __init__(self) -> None:
        """Start with none, and none ever seen."""
        self._lock = threading.Lock()
        self._open = 0
        self._last_closed: float | None = None
        self._is_ending = False
        self._is_final = False

    async def stream(self, request: Request) -> AsyncIterator[str]:
        """Keep one window's stream open with a sign of life every so often, until the window goes."""
        with self._lock:
            self._open += 1
        try:
            next_sign = 0.0
            while not self._is_ending and not await request.is_disconnected():
                if time.monotonic() >= next_sign:
                    next_sign = time.monotonic() + SECONDS_BETWEEN_SIGNS
                    yield ": alive\n\n"
                await asyncio.sleep(SECONDS_BETWEEN_LOOKS)
            if self._is_final:
                yield ENDING
        finally:
            with self._lock:
                self._open -= 1
                self._last_closed = time.monotonic()

    def end(self, is_final: bool) -> None:
        """Let every stream end, because the app does; `is_final` tells the windows that it is not coming back."""
        self._is_final = is_final
        self._is_ending = True

    def expect(self) -> None:
        """Count from now, because windows that were open before a restart should come back."""
        with self._lock:
            self._last_closed = time.monotonic()

    def count(self) -> int:
        """How many windows are open."""
        with self._lock:
            return self._open

    def gone_for(self) -> float:
        """How many seconds there has been no window; 0 while one is open or before the first one came."""
        with self._lock:
            if self._open or self._last_closed is None:
                return 0.0
            return time.monotonic() - self._last_closed
