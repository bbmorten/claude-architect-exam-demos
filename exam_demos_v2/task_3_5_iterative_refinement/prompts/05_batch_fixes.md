<!-- ── CONCEPT: batch fixes for interacting bugs ──
These four bugs interact through STEP ORDERING. Fixed sequentially, each
fix regresses the last (the conversation oscillates between bug reports);
fixed together, the pipeline lands in one consistent state. Batch when
fixes interact; sequential is fine when they don't. -->

# Prompt v5 — batch fixes (when issues interact)

The current `slugify` has FOUR bugs reported on the same day. Fix all
four IN ONE PASS — do not fix them sequentially, because they interact.
After fixing, return:

1. The updated function.
2. A short note on which fixes interacted, and why a sequential fix
   order would have been wrong.

## Bugs

- **Bug A** (`Café & Crème"` → `caf-crme`): the `&` is being treated as
  punctuation BEFORE diacritic folding. Folding should happen first so
  `é` → `e` is preserved.
- **Bug B** (`"foo--bar"` → `"foo--bar"`): consecutive separators are
  not being collapsed. Should be `"foo-bar"`.
- **Bug C** (`"already-hyphenated"` → `"already--hyphenated"`):
  the spaces-to-dashes step is running after a dash-from-punctuation
  step, double-dashing. Need to defer dash collapse to the end.
- **Bug D** (`""` → `"-"`): leading/trailing dash stripping doesn't
  handle the case where the whole string collapsed to one dash. Strip
  AFTER the collapse.

The fixes interact through ordering: A↔B (which step folds before
which strips), B↔C (collapse must come after all dash-introducing
steps), C↔D (strip after collapse, not before). Fixing them one at a
time would either regress the previous fix or fail to converge.
