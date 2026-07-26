"""Deterministic transient-failure simulation for retry demonstrations."""

from __future__ import annotations

from threading import Lock


class SimulatedTransientError(ConnectionError):
    """A retryable transient error raised only by this demo."""


class FailureSimulator:
    """Track execution attempts outside graph state.

    A failed node invocation does not successfully commit its returned state.
    Therefore, retry-attempt bookkeeping must not depend on a state update made
    by the failing invocation.
    """

    def __init__(self) -> None:
        self._attempts: dict[str, int] = {}
        self._lock = Lock()

    def next_attempt(self, key: str) -> int:
        """Record and return the next attempt number for one task key."""

        with self._lock:
            attempt = self._attempts.get(key, 0) + 1
            self._attempts[key] = attempt
            return attempt

    def attempts_for(self, key: str) -> int:
        """Return the recorded attempt count for one task key."""

        with self._lock:
            return self._attempts.get(key, 0)

    def reset(self, key: str | None = None) -> None:
        """Reset one task key, or reset the complete simulator."""

        with self._lock:
            if key is None:
                self._attempts.clear()
            else:
                self._attempts.pop(key, None)


failure_simulator = FailureSimulator()
