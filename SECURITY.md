# Security Policy

## Design Posture

- **No network calls or telemetry:** None of the skills or helper scripts make outbound HTTP requests, collect analytics, or phone home.
- **No external dependencies:** All helper scripts use Python's standard library only, minimizing supply-chain risk.
- **No silent file mutations:** All audit scripts (`session_audit.py`, `slop_check.py`, `diff_hygiene.py`) are read-only and print results to stdout.
- **Verifiable release archives:** Every GitHub Release publishes `SHA256SUMS.txt` alongside deterministic `.zip` bundles so security teams can verify package integrity before uploading to enterprise workspaces.

## Reporting an Issue

If you find a security bug (such as path traversal in packaging or unsafe parsing in a helper script), please open a private security advisory on GitHub or report it responsibly before disclosing publicly.
