"""Deterministic 8-file corpus generator for the chained-review demo.

Exam reference: Task 1.6 / exam Q12 (the 14-file PR). The full multi_pass_review
demo at the repo root uses 50 files. THIS demo is intentionally small (8 files,
3 with seeded bugs) so the chaining pattern is visible end-to-end in seconds.

Generates `./corpus/` with 8 Python files. Three files (`mod_002.py`,
`mod_005.py`, `mod_007.py`) contain seeded bugs the reviewer should find;
the rest are clean. Running this script is idempotent — same input → same
files every time.

Run:
    uv run python exam_demos_v2/task_1_6_decomposition_chaining_vs_dynamic/corpus_gen.py
"""

from __future__ import annotations

import json
from pathlib import Path

CORPUS = Path(__file__).parent / "corpus"

# (filename, kind, content) — `kind` is "clean" or one of the seeded-bug labels
# the reviewer is expected to detect.
FILES = [
    ("mod_001.py", "clean",
     '''"""Order pricing helpers."""
def subtotal(items: list[dict]) -> float:
    return sum(i["price"] * i["qty"] for i in items)


def with_tax(amount: float, rate: float) -> float:
    return round(amount * (1 + rate), 2)
'''),

    ("mod_002.py", "off_by_one",
     '''"""Pagination — off-by-one bug: last item dropped."""
def paginate(items: list, page: int, size: int) -> list:
    start = (page - 1) * size
    end = page * size - 1   # BUG: should be `page * size`
    return items[start:end]
'''),

    ("mod_003.py", "clean",
     '''"""Format helpers."""
def fmt_currency(amount: float) -> str:
    return f"${amount:,.2f}"
'''),

    ("mod_004.py", "clean",
     '''"""Simple cache wrapper."""
class TTLCache:
    def __init__(self, ttl: int):
        self.ttl = ttl
        self._data: dict = {}

    def get(self, key):
        return self._data.get(key)

    def set(self, key, value):
        self._data[key] = value
'''),

    ("mod_005.py", "sql_injection",
     '''"""User lookup — SQL injection: f-string concat into SQL."""
def find_user(conn, username: str):
    # BUG: f-string interpolation into SQL — must use a parameterised query
    cur = conn.execute(f"SELECT * FROM users WHERE name = '{username}'")
    return cur.fetchone()
'''),

    ("mod_006.py", "clean",
     '''"""Email validation."""
import re

EMAIL_RE = re.compile(r"^[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\\.[A-Za-z]{2,}$")


def is_email(s: str) -> bool:
    return bool(EMAIL_RE.match(s))
'''),

    ("mod_007.py", "mutable_default",
     '''"""Audit log — mutable-default-argument bug."""
def append_event(name: str, payload: dict, log: list = []):
    # BUG: mutable default `log=[]` is shared across calls
    log.append({"name": name, "payload": payload})
    return log
'''),

    ("mod_008.py", "clean",
     '''"""Retry helper."""
import time


def retry(fn, attempts: int = 3, backoff: float = 0.1):
    for i in range(attempts):
        try:
            return fn()
        except Exception:
            if i == attempts - 1:
                raise
            time.sleep(backoff * (2 ** i))
'''),
]


def write_corpus() -> dict[str, str]:
    """Write all corpus files. Returns the ground-truth map (filename → kind)."""
    CORPUS.mkdir(exist_ok=True)
    truth: dict[str, str] = {}
    for name, kind, content in FILES:
        (CORPUS / name).write_text(content)
        truth[name] = kind
    (CORPUS / "ground_truth.json").write_text(json.dumps(truth, indent=2))
    return truth


def ground_truth() -> dict[str, str]:
    """Return the (filename → seeded-bug kind) map without writing files."""
    return {name: kind for name, kind, _ in FILES}


def main() -> None:
    truth = write_corpus()
    print(f"Wrote {len(FILES)} files to {CORPUS}/")
    for name, kind in truth.items():
        flag = "  BUG  " if kind != "clean" else "       "
        print(f"  {flag} {name}: {kind}")


if __name__ == "__main__":
    main()
