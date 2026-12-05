"""Gom flow Zeek thanh cua so truot; ho tro timeout flush cua so partial (Phase 04)."""

from __future__ import annotations

import time
from collections import deque
from dataclasses import dataclass


@dataclass
class WindowEmit:
    rows: list[dict]
    partial: bool
    reason: str  # "step" | "timeout"


class SlidingWindowBuffer:
    def __init__(
        self,
        window_size: int,
        overlap: float = 0.5,
        timeout_sec: float = 30.0,
        min_partial: int = 64,
    ):
        self.window_size = int(window_size)
        self.step = max(1, int(window_size * (1 - overlap)))
        self.timeout_sec = float(timeout_sec)
        self.min_partial = max(1, int(min_partial))
        self._buffer: deque[dict] = deque(maxlen=self.window_size)
        self._count = 0
        self._last_add_mono = time.monotonic()
        self._waiting = True

    def add(self, row: dict, now: float | None = None) -> WindowEmit | None:
        """Them 1 flow. Tra WindowEmit khi du step day du; None neu chua den luc."""
        now = time.monotonic() if now is None else now
        self._buffer.append(row)
        self._count += 1
        self._last_add_mono = now
        if self._count >= self.window_size and (self._count - self.window_size) % self.step == 0:
            self._waiting = False
            return WindowEmit(rows=list(self._buffer), partial=False, reason="step")
        self._waiting = True
        return None

    def poll_timeout(self, now: float | None = None) -> WindowEmit | None:
        """Flush partial neu idle > timeout va buffer >= min_partial."""
        now = time.monotonic() if now is None else now
        if len(self._buffer) < self.min_partial:
            return None
        if (now - self._last_add_mono) < self.timeout_sec:
            return None
        # Chi flush 1 lan moi chu ky idle -- danh dau bang cap nhat last_add
        self._last_add_mono = now
        return WindowEmit(rows=list(self._buffer), partial=True, reason="timeout")

    def flows_until_next_window(self) -> int:
        if self._count < self.window_size:
            return self.window_size - self._count
        remainder = (self._count - self.window_size) % self.step
        return self.step - remainder if remainder else self.step

    @property
    def buffered(self) -> int:
        return len(self._buffer)

    @property
    def idle_sec(self) -> float:
        return time.monotonic() - self._last_add_mono
