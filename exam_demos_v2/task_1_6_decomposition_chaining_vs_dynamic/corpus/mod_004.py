"""Simple cache wrapper."""
class TTLCache:
    def __init__(self, ttl: int):
        self.ttl = ttl
        self._data: dict = {}

    def get(self, key):
        return self._data.get(key)

    def set(self, key, value):
        self._data[key] = value
