# review-pr

Review an already-raised GitHub PR (or a local `.diff`), surface bugs/security/perf/quality issues,
and post inline comments ONLY after user approval.

## 5-Step Summary

1. **Input**: Detects if input is a live PR (via `gh`) or a local file.
2. **Map**: Builds an anti-hallucination line map to ensure comments land on added lines.
3. **Analyze**: Exhaustive audit across 5 categories: **Bugs, Security, Performance, Concurrency,
   Quality** — plus a **test-coverage check** (flags changed logic with no updated tests, capped at
   MINOR severity). Focus is adjustable via profiles.
4. **Gate**: User selects which comments to post and the review event.
5. **Post**: Applies comments via GitHub API with a mandatory watermark.

## Limitations

- **Online only**: this skill requires an active internet connection by design — it talks to
  GitHub (via `gh`) and official documentation sources. A network connectivity check runs at
  the very start; with no internet, the skill stops immediately with a friendly message
  instead of wasting time on analysis that cannot complete.
- Requires `gh` CLI for live PRs.
- **API rate limits**: bulk inline posting respects GitHub rate limits — on 403/429 the skill
  waits per `Retry-After`/`X-RateLimit-Reset` and retries once, then stops gracefully and
  reports which findings remain (they are always included in the summary).
- **Version verification**: release pages are often JS-rendered, so the audit falls back to
  machine-readable sources (GitHub Releases API, Gradle version feeds, Maven Central/Google
  Maven) before flagging a version as unverified. Coupling checks are doc-driven — the skill
  discovers relevant tool pairs from the project's own dependencies and verifies them against
  official compatibility matrices, so new toolchains are covered without skill updates.
- **Android coverage sweep**: a context-triggered checklist gates on the diff — manifest,
  navigation, coroutines/Flow, Room, WorkManager, Compose, network security, logging/PII,
  secrets, R8 rules, build variants, device compatibility (foldables/tablets/Wear/TV/Auto),
  and OS-version-conditional code. Only checks matching the changed areas run; the seed list
  is extensible from current official Android docs, so new OS requirements are covered
  without skill updates.
- **Deduplication**: existing comments are fetched with `--paginate` (no silent 30-comment
  cap), thread resolution is read from the authoritative GraphQL `reviewThreads.isResolved`
  state (no "fixed"/"done" text guessing), outdated threads are re-checked against the
  current diff, and the duplicate action is explicit — same-root-cause findings are skipped
  with a reference, partial overlaps are posted with a link to the existing thread.
- **Local .diff mode fully specified**: the line map runs in both modes (Step 2 covers both;
  only auth/PR-status are live-only), Steps 4–5 have explicit local branches (proposal-only
  gate; report written to `review-report.md`, zero `gh` calls), very large PRs fall back to
  per-file API fetch or local clone diff when `gh pr diff` hits GitHub's diff limits, and
  review bodies are size-checked before posting (~65 KB GitHub cap) with progressive
  `<details>` degradation that never drops findings or counts.
- **Cross-platform**: works on macOS, Linux, and Windows. The skill detects the OS/shell at
  runtime and adapts its commands (PowerShell users get translated idioms; `gh`-native
  filters are preferred over POSIX tools). Git Bash and WSL also work out of the box.
- **Authentication**: local, interactive use only — authenticate once with `gh auth login`.
  No token env vars are used or required.
- Only supports "Right-side" (new code) inline comments; multi-line findings are highlighted as a
  range when the lines are contiguous added lines, otherwise anchored to a single line.
  Findings in deleted code are surfaced in the summary review (they cannot be posted inline).
- Analysis is based on the provided diff; full repo context is preferred but not always available.

## Profiles

Focus the review with the optional `--profile` flag. Valid values are defined in `config.json`
under `profiles` — adding a new profile requires only a config edit, no skill changes.

```
/review-pr 7 --profile security
```

| Profile           | Focus                                                                          | Use when                            |
|:------------------|:-------------------------------------------------------------------------------|:------------------------------------|
| `default`         | Comprehensive: bugs, security, performance, concurrency, quality               | Everyday reviews (default)          |
| `security`        | OWASP MASVS: secret leaks, injection, IPC/Intent safety, insecure data storage | Auth, crypto, storage, IPC changes  |
| `performance`     | Memory, latency, main-thread I/O, recomposition, battery                       | UI, lists, images, background work  |
| `concurrency`     | Race conditions, coroutine scope misuse, threading, lifecycle leaks            | Coroutines, Flow, threading changes |
| `maintainability` | Architecture, testability, complexity, deprecated APIs                         | Refactors, new modules, large diffs |

Precedence: `--profile` flag → `config.json` `default_profile` → comprehensive audit.

## Required `gh` Scopes

- `repo` (read/write)
- `pull_requests` (read/write)
