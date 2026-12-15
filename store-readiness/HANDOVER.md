# storecheck: handover note (2026-12-07)

What this is, how to run it, how it is measured, what is fragile, and what only a person can finish.

## What it is
`storecheck` checks an app (a project folder, a GitHub link, or a built `.apk`/`.aab`/`.ipa`) against Google Play and
App Store requirements and tells you what is wrong and how to fix it. Python 3.10+, standard library only, runs on
Linux, macOS and Windows. It never parses source code and never edits your files. 91 rules (32 Google Play, 53 Apple,
6 both), each with a source URL and the date it was last checked against the store page.

```bash
pip install ./store-readiness            # from the repo root
python -m storecheck path/to/app         # report; exit code 1 if any blocker
python -m storecheck path --claude-prompt fixes.md   # prompt for Claude Code (tags: auto-fix / edit / ask me / note)
python -m storecheck path --fix-plan fixes.patch     # diff for 17 safe fixes; review, then git apply
python -m storecheck path --privacy-draft            # Data safety / App Privacy draft
python -m storecheck path --checklist                # what a person must still decide
python -m storecheck.gui                             # local web page: work list, per-finding status, copy prompt, Re-check
```
Optional local-LLM help (`--assess`, `--draft-listing`, `--explain`) needs an OpenAI-compatible server you run yourself
(for example Ollama); only local addresses are allowed unless `--allow-remote-llm` is given.

See `OFFLINE.md` for running it with no network and no assistant (`--offline`, offline install bundle, `tests/test_offline.py`).

## Map of the code
| Where | What |
|---|---|
| `storecheck/discover.py`, `frameworks.py` | read a project: manifests, plists, Gradle, `.csproj`, `export_presets.cfg`, listing files, archives; per-stack readers |
| `storecheck/checks.py`, `checks_extra.py` | check types (functions). A rule picks one and supplies parameters |
| `storecheck/rules/*.json` | the rules (data): check, fix text, severity, source, `verified` date |
| `storecheck/fixes.py` | the 17 patch generators (`FIXABLE_RULES`) |
| `storecheck/prompt.py`, `gui.py`, `gui_page.html` | Claude Code prompt builder, local web page |
| `storecheck/llm.py`, `llm_topics.json`, `llm_selftest.py` | optional LLM layer and its guardrail self-test |
| `storecheck/requirements.json` | the requirements catalog (items and atoms) the D1 score counts |
| `storecheck/measure.py` | the scorecard |
| `framework/` | `FRAMEWORK.md` (goal and rules of measurement), benchmarks, `ATOM_AUDIT.md`, `LLM_LIVE_REPORT.md`, `history.jsonl`, `REVIEW_LOG.md` |
| `validation/REAL_APP_SCANS.md` | every false positive real apps taught us (43 so far) |

## How progress is measured
Nine dimensions with gates; the goal is met only when all pass and the real-app corpus was run. Defined in
`framework/FRAMEWORK.md`. Re-run and record:

```bash
cd store-readiness
bash framework/benchmark/fetch.sh                                   # 31 real apps at pinned commits into framework/benchmark/corpus
python -m storecheck.measure --corpus framework/benchmark/corpus --log "what changed" --review "does the framework still fit?"
python -m pytest tests -q                                           # 172 tests
```
Last run: **92.0%, all nine gates pass.**

| | Score | Gate | What the margin hides |
|---|---|---|---|
| D1 Requirement coverage | 80.2% | 80% | 0.2 points. Rests on one reviewer's classification of 36 "automated" atoms; one reclassified atom flips it |
| D2 Correctness | 100% | 90% | labels on real apps are single-reviewer |
| D3 Verification | 91.9% | 90% | rules were verified 2026-11-24 to 2026-11-28; they go stale (90 days) from late February 2027 |
| D4 Actionability | 81.1% | 80% | share of rules with an automatic fix; every ~5 new rules need one more fix |
| D5 Stack reach | 100% | 75% | 13 stacks, 2+ real apps each; the newer stacks mostly yield advisories |
| D6 Portability | 100% | 90% | `framework/observations.json` is hand-edited (backed by a CI run link); it should read CI instead |
| D7 Safety | 100% | 100% | all-or-nothing: no network outside `llm.py`/`gui.py`, fixes never write files |
| D8 Robustness | 99.5% | 90% | slowest real-app scan about 6 s of the 10 s limit; each new rule re-reads project text |
| D9 AI assistance | 87.1% | 80% | passes with 5 of 14 held-out answers; the 3B model got 8 of 14 (about +/-25 points); not measured on a 14B model |

## Decisions already made (so they are not re-litigated by accident)
- D1 counts single requirements (atoms), not whole guidelines. "Automated" means a rule decides the atom exactly from the
  package; anything that first guesses from text signals what the app does is "partial" (`FRAMEWORK.md`). The looser
  reading would score about 85%.
- The `not_checkable` cap that halves D1 was raised from 60% to 75% in its own commit (`1f02f5d`), before the atoms.
- D9 scores only the held-out set (`framework/benchmark/llm_eval_heldout.json`); prompts must not be edited against it.
  A fresh held-out set is needed before any further prompt tuning.
- `measure.py` `TODAY` used to be a fixed date (so rules could never go stale); it is now today's date.

## Known gaps and unverified assumptions
- Godot: the iOS `Info.plist` keys written from `privacy/*` export options are assumed, not read from Godot's source.
- .NET MAUI: assumed that a manifest `targetSdkVersion` overrides the one from the `.csproj` target framework.
- SDK data mappings not verified (vendor sites blocked or bot-walled): AppsFlyer, Branch, Amplitude, Segment, PostHog,
  Google/Apple sign-in, other push and in-app purchase libraries, and the installed-apps and calendar API rows.
- `apple.ipv4_only` API names come from memory of Apple's IPv6 guide (rule marked partly verified).
- Listing checks are exact only when the project keeps listing files (fastlane/F-Droid layout); apps that upload through the
  store console are not checked there. Ad-SDK atoms depend on a name list; unlisted SDKs are missed.
- Nothing scores whether an app that passes is approved, or whether Claude Code clears findings correctly from the
  generated prompt (a possible tenth dimension).
- The GUI and CLI were exercised by scripts, a driven browser, and CI on Linux/macOS/Windows; nobody has used them by hand
  on macOS or Windows.

## Maintenance
1. **Store pages move.** Re-read a rule's `source` and update `verified`; do this for rules verified 2026-11-24 before
   about 2027-02-22. Thresholds that change yearly: Play target API level, Apple Xcode and deployment minimums.
2. **Adding a rule:** JSON in `storecheck/rules/`, a check function in `checks_extra.py` if none fits, one positive and one
   negative case in `framework/benchmark/synthetic.json`, a catalog atom in `framework/atomize.py` (then
   `python framework/atomize.py`), run the corpus, label any new real-app finding by hand, run the scorecard.
3. **Check CI after every push** (Windows once failed for four pushes unnoticed).
4. **New real-app surprise?** Add a benchmark case before fixing, then record it in `validation/REAL_APP_SCANS.md`.

## Where things live outside the repository
- Progress page (published, private): https://claude.ai/artifact/2NLktAo4aFGdefoCmB9ptA. It was last republished before the
  D9 result and the Claude Code interface, so it shows 7 of 9 gates; republish it from the scorecard if it is still wanted.
- A cloud environment `robodiscounts-store-check` (allows Hugging Face) was created to run the live model evaluation. It can
  be deleted in Claude settings if it is no longer needed. The tuning session's branch `claude/d9-live-eval` is already merged.
- Model files used for the live runs (Qwen2.5 1.5B and 3B Q4_K_M) lived in a temporary cloud session, not in the repository.

## What only a person can finish
1. Independent audit of the D1 atoms (method in `framework/ATOM_AUDIT.md`).
2. Run the held-out AI evaluation on your own model: `python -m storecheck.measure --llm-url http://localhost:11434/v1 --llm-model qwen2.5-coder:14b --no-history`.
3. Try it on a real app of yours on macOS or Windows.
4. Merge the branch (pull request #5 against the default branch `claude/laughing-keller-bpj6wk`) and decide whether to tag a release.
