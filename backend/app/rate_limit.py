from collections import deque
from threading import Lock
from time import monotonic

from fastapi import HTTPException


class RequestLimit:
    def __init__(self, limit: int, window: int = 60):
        self.limit = limit
        self.window = window
        self.requests: dict[str, deque[float]] = {}
        self.lock = Lock()

    def check(self, key: str) -> None:
        now = monotonic()
        earlier = now - self.window
        with self.lock:
            for bucket, records in list(self.requests.items()):
                while records and records[0] <= earlier:
                    records.popleft()
                if not records:
                    del self.requests[bucket]
            records = self.requests.setdefault(key, deque())
            if len(records) >= self.limit:
                raise HTTPException(429, "Too many attempts. Wait a minute and try again.",
                                    headers={"Retry-After": str(self.window)})
            records.append(now)
