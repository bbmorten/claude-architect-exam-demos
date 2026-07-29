"""Generate a synthetic 50-file Python corpus, 15 files with seeded bugs.

Each template has a CLEAN variant (no bug) and a BUGGY variant with a known,
locally-detectable defect. The generator picks templates at random and, for
the 15 files chosen to be buggy, swaps in the buggy variant.

The manifest returned alongside the files is ground truth — used by the
reviewer to score precision/recall.
"""

from __future__ import annotations

import random
from dataclasses import dataclass, asdict
from pathlib import Path


@dataclass(frozen=True)
class Template:
    name: str            # short identifier
    bug_kind: str        # short tag for the seeded bug
    clean: str           # source for the clean variant
    buggy: str           # source for the buggy variant


# 10 templates × 2 variants = the bug catalogue the model will face.
# Each clean variant is deliberately written so a careful reviewer would NOT
# flag it (no false-positive bait).
_T = [
    Template(
        name="accumulator",
        bug_kind="mutable_default_argument",
        clean=(
            "def add_item(item, items=None):\n"
            "    if items is None:\n"
            "        items = []\n"
            "    items.append(item)\n"
            "    return items\n"
        ),
        buggy=(
            "def add_item(item, items=[]):\n"
            "    items.append(item)\n"
            "    return items\n"
        ),
    ),
    Template(
        name="int_parser",
        bug_kind="bare_except",
        clean=(
            "def parse_int(s):\n"
            "    try:\n"
            "        return int(s)\n"
            "    except (TypeError, ValueError):\n"
            "        return None\n"
        ),
        buggy=(
            "def parse_int(s):\n"
            "    try:\n"
            "        return int(s)\n"
            "    except:\n"
            "        return None\n"
        ),
    ),
    Template(
        name="config_loader",
        bug_kind="resource_leak",
        clean=(
            "def read_config(path):\n"
            "    with open(path) as f:\n"
            "        return f.read()\n"
        ),
        buggy=(
            "def read_config(path):\n"
            "    f = open(path)\n"
            "    return f.read()\n"
        ),
    ),
    Template(
        name="api_client",
        bug_kind="hardcoded_secret",
        clean=(
            "import os\n"
            "import requests\n\n"
            "def get_user(uid):\n"
            "    token = os.environ['API_TOKEN']\n"
            "    return requests.get(\n"
            "        f'https://api.example.com/users/{uid}',\n"
            "        headers={'Authorization': f'Bearer {token}'},\n"
            "    )\n"
        ),
        buggy=(
            "import requests\n\n"
            "API_KEY = 'sk-prod-1f8a2b9c4d6e7f0a1b2c3d4e5f607182'\n\n"
            "def get_user(uid):\n"
            "    return requests.get(\n"
            "        f'https://api.example.com/users/{uid}',\n"
            "        headers={'Authorization': f'Bearer {API_KEY}'},\n"
            "    )\n"
        ),
    ),
    Template(
        name="user_lookup",
        bug_kind="sql_injection",
        clean=(
            "def find_user(db, name):\n"
            "    return db.execute(\n"
            "        'SELECT id, name FROM users WHERE name = ?', (name,)\n"
            "    ).fetchone()\n"
        ),
        buggy=(
            "def find_user(db, name):\n"
            "    q = f\"SELECT id, name FROM users WHERE name = '{name}'\"\n"
            "    return db.execute(q).fetchone()\n"
        ),
    ),
    Template(
        name="status_check",
        bug_kind="is_for_str_compare",
        clean=(
            "def is_active(status):\n"
            "    return status == 'active'\n"
        ),
        buggy=(
            "def is_active(status):\n"
            "    return status is 'active'\n"
        ),
    ),
    Template(
        name="stats",
        bug_kind="shadow_builtin",
        clean=(
            "def stats(values):\n"
            "    return {'min': min(values), 'max': max(values)}\n"
        ),
        buggy=(
            "def stats(list):\n"
            "    return {'min': min(list), 'max': max(list)}\n"
        ),
    ),
    Template(
        name="fetcher",
        bug_kind="missing_await",
        clean=(
            "async def fetch_and_size(client, url):\n"
            "    response = await client.get(url)\n"
            "    return len(response.content)\n"
        ),
        buggy=(
            "async def fetch_and_size(client, url):\n"
            "    response = client.get(url)\n"
            "    return len(response.content)\n"
        ),
    ),
    Template(
        name="summer",
        bug_kind="off_by_one_range",
        clean=(
            "def sum_inclusive(n):\n"
            "    \"\"\"Return 1 + 2 + ... + n.\"\"\"\n"
            "    total = 0\n"
            "    for i in range(1, n + 1):\n"
            "        total += i\n"
            "    return total\n"
        ),
        buggy=(
            "def sum_inclusive(n):\n"
            "    \"\"\"Return 1 + 2 + ... + n.\"\"\"\n"
            "    total = 0\n"
            "    for i in range(1, n):\n"
            "        total += i\n"
            "    return total\n"
        ),
    ),
    # The buggy variant uses `assert` for runtime validation, which is silently
    # stripped when Python runs with the -O flag, so the check disappears in
    # production. Real bug, locally detectable.
    Template(
        name="withdraw",
        bug_kind="assert_for_validation",
        clean=(
            "def withdraw(account, amount):\n"
            "    if amount <= 0:\n"
            "        raise ValueError('amount must be positive')\n"
            "    account.balance -= amount\n"
        ),
        buggy=(
            "def withdraw(account, amount):\n"
            "    assert amount > 0, 'amount must be positive'\n"
            "    account.balance -= amount\n"
        ),
    ),
]


def _render(template: Template, buggy: bool, index: int) -> str:
    """Render a template with a tiny header so files look distinct."""
    body = template.buggy if buggy else template.clean
    header = (
        f"# module_{index:03d}.py — auto-generated for the multi-pass review demo.\n"
        f"# template: {template.name}\n\n"
    )
    return header + body


def generate(out_dir: Path, total: int = 50, n_buggy: int = 15,
             seed: int = 42) -> list[dict]:
    """Write `total` files into `out_dir`; mark `n_buggy` of them as buggy.

    Returns the ground-truth manifest: one dict per file with
    {file, template, is_buggy, expected_bug_kind}. expected_bug_kind is "" for
    clean files.
    """
    rng = random.Random(seed)
    out_dir.mkdir(parents=True, exist_ok=True)

    # Clear any prior run so re-runs are deterministic.
    for f in out_dir.glob("module_*.py"):
        f.unlink()

    buggy_indices = set(rng.sample(range(total), n_buggy))

    manifest: list[dict] = []
    for i in range(total):
        template = rng.choice(_T)
        is_buggy = i in buggy_indices
        filename = f"module_{i:03d}.py"
        (out_dir / filename).write_text(_render(template, is_buggy, i))
        entry = asdict(template)
        # Strip the big source strings — keep the manifest lean.
        entry.pop("clean", None)
        entry.pop("buggy", None)
        entry.pop("bug_kind", None)
        entry["file"] = filename
        entry["is_buggy"] = is_buggy
        entry["expected_bug_kind"] = template.bug_kind if is_buggy else ""
        manifest.append(entry)

    return manifest


if __name__ == "__main__":
    import json
    import sys

    target = Path(sys.argv[1]) if len(sys.argv) > 1 else Path(__file__).parent / "corpus"
    m = generate(target)
    print(f"wrote {len(m)} files to {target}")
    print(f"buggy:  {sum(1 for x in m if x['is_buggy'])}")
    print(f"clean:  {sum(1 for x in m if not x['is_buggy'])}")
    print("first 5 entries:")
    for entry in m[:5]:
        print(f"  {json.dumps(entry)}")
