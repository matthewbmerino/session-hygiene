# Four-Lens Diff Review Checklist

Run through these four lenses in order before declaring code ready to merge or commit.

## 1. Correctness & Failure Modes
- [ ] Are boundary conditions handled explicitly (empty input, `None`, zero, negative values, huge inputs)?
- [ ] Do errors fail loudly with actionable messages instead of being silently caught or returning fake defaults?
- [ ] Are file paths, URLs, and external inputs validated before use (no path traversal, no unsafe shell interpolation)?

## 2. Simplicity & Reuse
- [ ] Can any new helper, class, or config layer be deleted without losing clarity?
- [ ] Is business logic cleanly separated from CLI/file/network I/O?
- [ ] Are unused imports, dead branches, and commented-out code removed?
- [ ] Are magic numbers lifted into named constants or a typed config object?

## 3. Blast Radius & Safety
- [ ] Does `git status` / `git diff` contain *only* files required for this task?
- [ ] Are protected files (production configs, live data, migrations, lockfiles) untouched unless explicitly requested?
- [ ] Are debug leftovers (`print`, `console.log`, `breakpoint()`, stray `TODO`s) and hardcoded secrets completely absent?

## 4. Verification Proof
- [ ] Do unit tests verify both happy paths *and* realistic failure/edge cases?
- [ ] Did the full test suite and linters pass *after* the final edit?
- [ ] For high-stakes logic, did a fresh-eyes review (separate chat or second reviewer) inspect the diff?
