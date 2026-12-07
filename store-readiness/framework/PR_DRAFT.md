<!-- Draft pull request description. Not opened yet. Suggested base: claude/laughing-keller-bpj6wk (the repository's default
branch; this branch was cut from its tip, so the diff is only the store-readiness work). Basing on `main` instead would also
carry that branch's unmerged robodiscounts changes (open PR #4). Delete this file after the PR is opened. -->

# Add storecheck: a store-readiness checker for Google Play and the App Store (with a Claude Code handoff)

## Summary
Adds `store-readiness/`, a self-contained Python package (standard library only) that checks an app, given as a folder,
a GitHub link or a built `.apk`/`.aab`/`.ipa`, against Google Play and App Store requirements, says what is wrong and
how to fix it, and can hand the findings to Claude Code as a ready-to-paste prompt. It does not touch the existing
`robodiscounts` code.

## What it does
- **91 rules** (32 Google Play, 53 Apple, 6 both), each with a source URL and the date it was checked against the store
  page. Works on native Android and iOS, Flutter, React Native, Expo, Capacitor, Cordova, Unity, .NET MAUI, Godot,
  NativeScript and Kotlin Multiplatform projects without parsing source code.
- **Reports** findings by severity with where, what, how to fix, and source; a manual checklist of what a person must still
  decide; a Data safety / App Privacy label draft.
- **Fixes:** `--fix-plan` writes a diff for 17 safe fixes (never edits files). Each was tested with `git apply` and on real apps.
- **Claude Code handoff:** `--claude-prompt` and the local web page (`python -m storecheck.gui`) build a prompt that tags each
  finding `auto-fix` / `edit` / `ask me` / `note`, forbids inventing owner facts, treats text copied from the project as data,
  and asks the agent to verify by re-running. The page has per-finding status, filters, copy-prompt, and Re-check.
- **Optional local-LLM help** (`--assess`, `--draft-listing`, `--explain`) behind guardrails: quotes must appear in the
  evidence sent, secrets are redacted, endpoints must be local, listing text is validated against the stores' rules.

## How it was built and measured
A scorecard (`framework/FRAMEWORK.md`, `python -m storecheck.measure`) with nine weighted dimensions and gates was defined
first and run after every change, against 231 synthetic cases and 31 pinned real open-source apps (13 stacks). Latest run:
**92.0%, all nine gates pass** (D1 80.2%, D2 100%, D3 91.9%, D4 81.1%, D5 100%, D6 100%, D7 100%, D8 99.5%, D9 87.1%).
Every false positive found on real apps became a benchmark case first (43 are written up in `validation/REAL_APP_SCANS.md`).
Details and history: `framework/REVIEW_LOG.md`, `framework/history.jsonl`. Start with `store-readiness/HANDOVER.md`.

## Reviewer notes (where to look hardest)
- **D1 passes by 0.2 points** and depends on how requirements were split and classified (`framework/atomize.py`,
  `framework/ATOM_AUDIT.md`). The audit was done by the author, not independently; an independent pass is the most valuable review.
- **D9 passes on a lenient gate:** a 3B model got 8 of 14 held-out cases (`framework/LLM_LIVE_REPORT.md`); not run on a 14B model.
- Two framework changes were made on purpose and logged separately: the not-checkable cap 60% to 75% (`1f02f5d`), and the
  stricter definition of "automated" (`FRAMEWORK.md`).
- Unverified assumptions (Godot plist keys, MAUI manifest precedence, several SDK data mappings) are listed in `HANDOVER.md`.

## Test plan
- [x] `python -m pytest tests -q`: 172 passed (includes guardrail, atom-audit probe, prompt and GUI endpoint tests)
- [x] `python -m storecheck.llm_selftest`: 18/18 guardrail cases
- [x] `python -m storecheck.measure --corpus <31 apps>`: goal achieved, all nine gates
- [x] CI (`.github/workflows/storecheck.yml`): green on ubuntu, macOS and Windows, Python 3.10 and 3.13 (latest recorded run on `b38a1f9`)
- [x] GUI driven in a real browser: check, select, preview, status, Re-check, no console errors
- [ ] Independent audit of the D1 atoms
- [ ] Held-out AI evaluation on a 14B model: `python -m storecheck.measure --llm-url http://localhost:11434/v1 --llm-model qwen2.5-coder:14b --no-history`
- [ ] Manual try-out on macOS and Windows with a real app

## Not included
No store decisions are in the benchmark (precision is measured against the code, not against what a reviewer did), and nothing
yet measures whether Claude Code clears findings correctly from the generated prompt.

🤖 Generated with [Claude Code](https://claude.com/claude-code)

https://claude.ai/code/session_01BSiQTLpmKv8JPpyDtCqc8J
