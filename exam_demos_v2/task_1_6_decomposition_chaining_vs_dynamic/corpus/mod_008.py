"""Retry helper."""
import time


def retry(fn, attempts: int = 3, backoff: float = 0.1):
    for i in range(attempts):
        try:
            return fn()
        except Exception:
            if i == attempts - 1:
                raise
            time.sleep(backoff * (2 ** i))
