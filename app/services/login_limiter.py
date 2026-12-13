"""Limit failed sign-in attempts per email (OWASP A07, API4).

After MAX_FAILURES failed attempts for one email within WINDOW_SECONDS, every
sign-in for that email returns 429 until the window expires, even with the
correct password: otherwise guessing could continue. A successful sign-in
before the limit clears the counter. Unknown emails are counted the same way,
so the limit does not reveal which emails are registered.

State is local to the process and bounded in memory; with several workers each
one keeps its own counters (shared storage such as Redis would be needed).
"""

import logging
from collections import OrderedDict
from time import monotonic

from fastapi import HTTPException, status


logger = logging.getLogger("app.auth")

MAX_FAILURES = 5
WINDOW_SECONDS = 15 * 60
MAX_TRACKED_EMAILS = 10_000


class LoginLimiter:
    def __init__(
        self,
        max_failures: int = MAX_FAILURES,
        window_seconds: float = WINDOW_SECONDS,
        max_tracked: int = MAX_TRACKED_EMAILS,
    ):
        self.max_failures = max_failures
        self.window_seconds = window_seconds
        self.max_tracked = max_tracked
        # email -> (window start, failures); ordered by window start.
        self._failures: OrderedDict[str, tuple[float, int]] = OrderedDict()

    def _prune(self, now: float) -> None:
        while self._failures:
            start, _ = next(iter(self._failures.values()))
            if now - start < self.window_seconds:
                break
            self._failures.popitem(last=False)

    def check(self, email: str) -> None:
        now = monotonic()
        self._prune(now)
        entry = self._failures.get(email)
        if entry is not None and entry[1] >= self.max_failures:
            retry_after = max(1, int(self.window_seconds - (now - entry[0])))
            logger.warning("Sign-in blocked: too many failed attempts for one email")
            raise HTTPException(
                status_code=status.HTTP_429_TOO_MANY_REQUESTS,
                detail="Too many failed sign-in attempts. Try again later.",
                headers={"Retry-After": str(retry_after)},
            )

    def record_failure(self, email: str) -> None:
        now = monotonic()
        self._prune(now)
        start, count = self._failures.get(email, (now, 0))
        if email not in self._failures and len(self._failures) >= self.max_tracked:
            # Evict the oldest window to keep memory bounded.
            self._failures.popitem(last=False)
        self._failures[email] = (start, count + 1)

    def record_success(self, email: str) -> None:
        self._failures.pop(email, None)

    def reset(self) -> None:
        self._failures.clear()


login_limiter = LoginLimiter()
