# Changelog

All notable changes to this project will be documented in this file.

## [1.2.0] - 2026-12-18

### Added
- **First-class OpenAI Codex CLI & ChatGPT support:** added `codex` and `chatgpt` to `session_audit.py` (`--platform codex|chatgpt`), updated `platform-commands.md`, `handoff-templates.md`, all `SKILL.md` compatibility fields, and `README.md`, and added `--target codex` (`-Target codex`) + `CODEX_HOME` override to `install.sh` and `install.ps1`.
- **Windows CI verification (`verify-windows`):** added a `windows-latest` GitHub Actions job executing the full Python test suite and end-to-end `install.ps1` scenarios (`-Target hermes|codex|antigravity-plugin|project`, `-Skills`, `-Dest`, `-DryRun`, and error guards).
- **Determinism & schema checks:** added double-build `SHA256SUMS.txt` byte-determinism verification in both unit tests and CI, `plugin.json` `author` schema validation, and extension-less file scanning in `scan_for_leaks`.

### Changed
- **Supply-chain hardening:** pinned GitHub Actions in `ci.yml` and `release.yml` to verified commit SHAs.

### Fixed
- **Stdin UTF-8/BOM parity:** unified `sys.stdin.buffer` `utf-8-sig` + `errors="replace"` decoding across `slop_check.py` and `diff_hygiene.py` (matching `session_audit.py`).
- **Modern API key detection (`diff_hygiene.py`):** expanded `possible_secret` to detect hyphenated `sk-ant-*` and `sk-proj-*` keys.
- **Unpunctuated negation detection (`slop_check.py`):** updated `dramatic_negation` to catch unpunctuated *"it's not just X but Y"* phrases.

## [1.1.1] - 2026-12-18

### Fixed
- **`slop_check.py`:** explicitly grouped `filler_opener` alternation, excluded inline-suppressed lines from `word_count` and sentence-length metrics, and stripped double-backtick inline code spans (`` ``...`` ``).
- **`session_audit.py`:** restricted `large_paste_count` to user messages only so long assistant outputs are not penalized, and decoded stdin with `utf-8-sig` + `errors="replace"` while preserving `StringIO` test mock compatibility.

## [1.1.0] - 2026-12-18

### Added
- **Suppression and tuning flags for CLI auditors:**
  - `slop_check.py`: repeatable `--ignore-rule` and `--ignore-term` flags (with inflection and punctuation handling) plus inline `<!-- slop-check: ignore -->` and `# slop-check: ignore` line suppressions.
  - `diff_hygiene.py`: repeatable `--ignore-rule`, `--max-added-lines`, and `--max-files` flags, plus inline `# diff-hygiene: ignore` / `// diff-hygiene: ignore` suppressions (never bypassing `possible_secret` or `protected_file` blockers).
- **Installer path overrides and validation (`install.sh`, `install.ps1`):** `HERMES_HOME`, `ANTIGRAVITY_CONFIG_DIR`, `CLAUDE_CONFIG_DIR`, and `--dest` / `-Dest` overrides, strict non-existent path and allowlist checks, owned-entry plugin updates, and 18 end-to-end tests in `tests/test_installers.py`.
- **README proof-of-value & tuning docs:** real CLI outputs for `session_audit.py` and before/after `slop_check.py`, plus rule-tuning documentation.

### Changed
- **Python & CI alignment:** standardized on Python 3.10+ across skills and docs, expanded CI to Python `3.10`–`3.13`, upgraded GitHub Actions to Node 24 major tags (`checkout@v7`, `setup-python@v7`, `action-gh-release@v3`), added least-privilege CI permissions, and added `SHA256SUMS.txt` verification and isolated installer checks in CI.

### Fixed
- **`diff_hygiene.py`:** multi-line `silent_exception_swallow` detection (including trailing whitespace), comment/string filtering for `debug_leftover`, deleted-file and binary-file `--protect` checks, hunk-aware header tracking, and CRLF/BOM/non-UTF8 handling.
- **`slop_check.py`:** `certainly!` opener matching, narrowed technical false positives (`realm`, `underscore`, `beacon`), tilde code-fence stripping, and UTF-8 BOM / non-UTF8 resilience.
- **`session_audit.py`:** narrowed false-positive triggers on normal engineering and bug-report phrasing, fixed empty `{"messages": []}` JSON parsing, UTF-8 BOM detection, malformed JSONL handling, and nested content-block extraction.

## [1.0.0] - 2026-12-18

### Added
- **`session-hygiene` skill:** Desk Check (`Green`/`Yellow`/`Red`), Briefcase Handoffs, Living State Docs, Memory Hygiene (keep vs. prune), 2-Strike Pivot Rule, Second-Desk Cold Review, work-mode right-sizing (`compact`/`compress`/`new`/`clear`/`plan`/`goal`/`swarm`/`schedule`), platform command matrix, and pure-stdlib `scripts/session_audit.py`.
- **`clear-writing` skill:** Direct, proportional-length writing discipline, anti-AI-slop reference catalog, voice calibration workflow, and pure-stdlib `scripts/slop_check.py`.
- **`clean-engineering` skill:** Contract-first specs, single-responsibility & failure-mode invariants, 4-lens diff review checklist, and pure-stdlib `scripts/diff_hygiene.py`.
- **Cross-platform packaging & verification:** `tools/build_dist.py` (spec validator, relative-link checker, privacy/leak gate, deterministic ZIP builder, `SHA256SUMS.txt`), Antigravity plugin bundle (`plugin.json` + SVG icon), `install.sh` / `install.ps1` with `--skills` selection and `--dry-run`, full `unittest` suite, and GitHub Actions CI + Release workflows.
