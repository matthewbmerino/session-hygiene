# Changelog

All notable changes to this project will be documented in this file.

## [1.0.0] - 2026-12-18

### Added
- **`session-hygiene` skill:** Desk Check (`Green`/`Yellow`/`Red`), Briefcase Handoffs, Living State Docs, Memory Hygiene (keep vs. prune), 2-Strike Pivot Rule, Second-Desk Cold Review, work-mode right-sizing (`compact`/`compress`/`new`/`clear`/`plan`/`goal`/`swarm`/`schedule`), platform command matrix, and pure-stdlib `scripts/session_audit.py`.
- **`clear-writing` skill:** Direct, proportional-length writing discipline, anti-AI-slop reference catalog, voice calibration workflow, and pure-stdlib `scripts/slop_check.py`.
- **`clean-engineering` skill:** Contract-first specs, single-responsibility & failure-mode invariants, 4-lens diff review checklist, and pure-stdlib `scripts/diff_hygiene.py`.
- **Cross-platform packaging & verification:** `tools/build_dist.py` (spec validator, relative-link checker, privacy/leak gate, deterministic ZIP builder, `SHA256SUMS.txt`), Antigravity plugin bundle (`plugin.json` + SVG icon), `install.sh` / `install.ps1` with `--skills` selection and `--dry-run`, full `unittest` suite, and GitHub Actions CI + Release workflows.
