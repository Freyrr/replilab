"""Limita i tentativi di accesso, anche quando arrivano insieme."""

import math
import time
from collections import deque
from collections.abc import Callable
from threading import Lock


class LoginThrottle:
    """Al massimo `attempts` tentativi falliti in `window` secondi.

    Il limite è unico: esiste un solo account e, dietro il proxy, un solo indirizzo.
    Vive in memoria perché l'API usa un solo processo.
    """

    def __init__(
        self,
        attempts: int = 5,
        window: float = 60,
        clock: Callable[[], float] = time.monotonic,
    ) -> None:
        self._attempts, self._window, self._clock = attempts, window, clock
        self._recent: deque[float] = deque()
        self._lock = Lock()

    def acquire(self) -> int:
        """Prenota un tentativo. Restituisce i secondi da attendere, 0 se è ammesso."""
        with self._lock:
            now = self._clock()
            while self._recent and now - self._recent[0] >= self._window:
                self._recent.popleft()
            if len(self._recent) >= self._attempts:
                return max(1, math.ceil(self._recent[0] + self._window - now))
            self._recent.append(now)
            return 0

    def reset(self) -> None:
        with self._lock:
            self._recent.clear()
