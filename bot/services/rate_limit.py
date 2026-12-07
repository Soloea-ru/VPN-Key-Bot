from __future__ import annotations

import asyncio
import time
from collections import deque


class RateLimiter:
    def __init__(
        self,
        *,
        new_requests_per_hour: int,
        denied_cooldown_hours: int,
        reissue_cooldown_seconds: int,
        admin_interval: float,
    ) -> None:
        self.new_requests_per_hour = new_requests_per_hour
        self.denied_cooldown_hours = denied_cooldown_hours
        self.reissue_cooldown_seconds = reissue_cooldown_seconds
        self.admin_interval = admin_interval
        self._new_request_times: deque[float] = deque()
        self._dropped_since_digest = 0
        self._digest_sent_this_hour = False
        self._hour_bucket = 0
        self._reissue_at: dict[int, float] = {}
        self._last_issuer_alert = 0.0
        self.admin_queue: asyncio.Queue[tuple[int, str, object | None]] = asyncio.Queue()

    def _rotate_hour(self, now: float) -> None:
        bucket = int(now // 3600)
        if bucket != self._hour_bucket:
            self._hour_bucket = bucket
            self._digest_sent_this_hour = False
            self._dropped_since_digest = 0

    def allow_new_request(self) -> bool:
        now = time.monotonic()
        self._rotate_hour(now)
        cutoff = now - 3600
        while self._new_request_times and self._new_request_times[0] < cutoff:
            self._new_request_times.popleft()
        if len(self._new_request_times) >= self.new_requests_per_hour:
            self._dropped_since_digest += 1
            return False
        self._new_request_times.append(now)
        return True

    def take_digest(self) -> int:
        now = time.monotonic()
        self._rotate_hour(now)
        if self._digest_sent_this_hour or self._dropped_since_digest == 0:
            return 0
        dropped = self._dropped_since_digest
        self._dropped_since_digest = 0
        self._digest_sent_this_hour = True
        return dropped

    def allow_reissue(self, telegram_id: int) -> bool:
        now = time.monotonic()
        last = self._reissue_at.get(telegram_id, 0.0)
        if now - last < self.reissue_cooldown_seconds:
            return False
        self._reissue_at[telegram_id] = now
        return True

    def allow_issuer_alert(self, min_interval: float = 60.0) -> bool:
        now = time.monotonic()
        if now - self._last_issuer_alert < min_interval:
            return False
        self._last_issuer_alert = now
        return True
