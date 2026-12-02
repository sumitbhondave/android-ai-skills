# Changelog

All notable changes to this project will be documented in this file.

## [1.1.1] - 2026-12-02
### Fixed
- Test suite: integrity tests now back up and restore skill files in binary mode — on Windows, text-mode restore converted LF to CRLF, corrupting `GEMINI.md` mid-run and cascading into 4 test failures (hidden-file test, installer tests, "CHECKSUMS.txt is fresh").
- Windows CI: added `.gitattributes` forcing LF line endings — Windows runners checked out text files with CRLF, changing file bytes so SHA256 hashes never matched `CHECKSUMS.txt` (generated with LF), failing "Verify Checksums" and silently aborting installs.
- `install.py` now exits with code 1 when installation fails (integrity check, missing skill) instead of exiting 0 — CI failures now surface at the correct step.
- Windows CI: normalized path separators when comparing against `CHECKSUMS.txt` (`gen-checksums.py`, `install.py`) — `os.path.relpath` returns backslashes on Windows, which never matched the forward-slash paths stored in the manifest, failing "Verify Checksums" and "Install Smoke" on `windows-latest`.
- Regenerated `CHECKSUMS.txt` — stale hashes for `skills/review-pr/README.md` and `skills/review-pr/command.md` caused the "Verify Checksums" CI step (and, downstream, the "Install Smoke" jobs) to fail on all platforms.
### Added
- Version-controlled pre-commit hook (`.githooks/pre-commit`) that blocks commits with stale checksums. One-time activation: `git config core.hooksPath .githooks`.

## [1.1.0] - 2026-11-05
### Added
- `review-pr`: prompt-injection guard — PR content is treated as untrusted data; commands and approvals can never be sourced from PR content.
- `review-pr`: `--profile` flag is now a real, documented parameter (`skill.json`), with precedence chain and unknown-profile fallback.
- `review-pr`: two new review profiles — `concurrency` and `maintainability` (5 total, defined in `config.json`).
- `review-pr`: label pipeline hardening — `gh label list --limit 1000` plus 422/already-exists fallback logic.
- `review-pr`: stale head-SHA guard — re-fetches `headRefOid` before posting; aborts with re-run/abort options if the PR head moved during the review dialogue.

## [1.0.0] - 2026-10-22
### Initial Release
- Initial public release of `android-ai-skills`.
- Includes the `review-pr` skill for deep auditing of GitHub PRs.
- Provides a universal toolset for Installation, Uninstallation, and Updating.
- Implements a GPG-signed manifest system for authenticity verification.
- Includes a developer test suite and a global configuration system.
