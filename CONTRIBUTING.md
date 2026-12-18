# Contributing

Contributions that make everyday AI usage clearer, safer, and more reliable are welcome.

## Design Standards

1. **Keep skills modular and single-responsibility.** Each skill under `skills/` should own one clear domain and keep `SKILL.md` concise (well under 500 lines), delegating tables and templates to `references/`.
2. **Zero external dependencies.** All scripts in `skills/*/scripts/` and `tools/` must run on Python 3.10+ using the standard library only.
3. **Graceful zero-shell degradation.** Every skill must work cleanly in chat-only environments (such as browser or desktop workspaces with code execution turned off).
4. **No jargon where plain English works.** Keep user-facing guidance direct, concrete, and free of unnecessary jargon.

## Verification Checklist Before Opening a PR

Run all checks from the repository root:

```bash
python3 -m unittest discover -s tests -v
python3 tools/build_dist.py --check-only
python3 tools/build_dist.py
./install.sh --target claude-code --dry-run
```

Every pull request must pass the full unit test suite, `agentskills.io` frontmatter validation, link integrity checks, and the privacy/leak gate in CI.
