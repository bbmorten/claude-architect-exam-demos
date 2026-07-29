"""Placeholder bundle-stats diff script — not the focus of the demo.

In a real project this would:
  - load dist/stats.json,
  - load .bundle-stats/<base-ref>.json (cached prior build),
  - compute per-package gzipped size deltas,
  - print a markdown table.

For the demo we just print a fake report so the skill body has a real
script to point to.
"""

from __future__ import annotations

import json
import sys


# ── CONCEPT: skills ship supporting files ─────────────────────────────────
# A skill directory can carry scripts the model RUNS (via the whitelisted
# Bash pattern in SKILL.md) rather than reads — the script's code never
# enters the context window; only its printed output does. Deterministic
# work stays in code, judgment stays with the model. See CONCEPTS.md#skill
def main() -> int:
    base = "main"
    for arg in sys.argv[1:]:
        if arg.startswith("--diff-against="):
            base = arg.split("=", 1)[1]
    report = {
        "base": base,
        "total_before_kb": 412,
        "total_after_kb": 437,
        "delta_kb": 25,
        "top": [
            {"pkg": "lodash", "before": 0, "after": 24, "delta": 24,
             "imported_by": "packages/web/lib/format.ts:3"},
            {"pkg": "@acme/ui", "before": 38, "after": 39, "delta": 1,
             "imported_by": "packages/web/app/page.tsx:8"},
        ],
        "suggestions": [
            "lodash: replace `import _ from 'lodash'` with named imports "
            "from `lodash-es` (tree-shakeable). Saves ~20 KB.",
        ],
    }
    print(json.dumps(report, indent=2))
    return 0


if __name__ == "__main__":
    sys.exit(main())
