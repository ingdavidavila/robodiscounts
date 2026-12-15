# Goal framework

## 1. The goal

> A filter that gets **any type of app** ready for **Google Play and the App Store**: it examines the stores'
> requirements against the app and makes recommendations accordingly.

Constraints the owner set along the way:

- **Language agnostic**: works on any language or framework, from files and archives, not by parsing source code.
- **Runs on Linux, macOS and Windows**; the tool itself has no mobile app.
- **Input**: a GitHub link or a local folder (and built `.apk` / `.ipa`).
- **Local-first**: a local LLM may add explanations; nothing leaves the machine unless asked.
- **Recommendations, not verdicts**: it never claims an app will be approved.

### What "ready" means here

A static tool cannot decide everything a store reviewer decides. So readiness has three parts, and the tool must
report all three:

1. **Automated findings**: requirements it can decide from the package, each with the store's source and fix.
2. **Assisted answers**: drafts and hints for the forms only the developer can complete (privacy labels, ratings).
3. **Manual checklist**: requirements that need a human, the store console or a running app, listed so nothing is
   silently skipped.

## 2. Dimensions

Nine dimensions, each with a metric a script computes, a weight, and a **gate**. The goal is achieved only when
**every gate passes**, the real-app corpus was measured, and the last two recorded runs both passed.

| | Dimension | Weight | Gate | Metric |
|---|---|---|---|---|
| D1 | Requirement coverage | 20 | 80% | 0.7 x static coverage + 0.3 x checklist coverage of the requirements catalog |
| D2 | Correctness | 20 | 90% | 0.45 x synthetic benchmark + 0.45 x real-app benchmark + 0.10 x file-format readers verified |
| D3 | Verification | 10 | 90% | 0.6 x rules verified + 0.2 x rules fresh + 0.2 x SDK mappings verified |
| D4 | Actionability | 10 | 80% | 0.5 x rule schema complete + 0.5 x auto-fixable share (target 30% of rules) |
| D5 | Stack reach | 10 | 75% | stacks validated on at least 2 real apps (1 app counts half) over the target stack list |
| D6 | Portability and delivery | 10 | 90% | installable package, 3-OS CI, OSes observed passing, GUI test, stdlib-only |
| D7 | Safety and privacy | 5 | 100% | six static checks: network use, patches never written, GUI local and tokened, URL allowlist, tests, offline mode tested with the network cut |
| D8 | Robustness | 5 | 90% | no crashes, a note whenever a check is skipped, scan time within 10 s |
| D9 | AI assistance | 10 | 80% | 0.5 x guardrails hold + 0.2 x planned AI jobs built and covered + 0.3 x live-model accuracy (unmeasured = 0) |

Overall = weighted average. It is a progress indicator; the **gates** decide whether the goal is met.

### D9 AI assistance

The optional local LLM does two jobs, both advisory: **judgment checks** for questions a static rule cannot decide
(`--assess`: thin website wrapper, listing vs permissions, usage-string purpose, UGC moderation adequacy) and
**drafts and fix notes** (`--draft-listing`, `--explain`: store listing text, privacy wording, per-finding fixes).

Rules the layer must keep, each enforced in code and tested in `storecheck/llm_selftest.py`:

- the model never adds, removes or changes a scanner finding;
- a judgment answer is strict JSON; every quote must appear verbatim in the evidence the model was sent, and a
  "concern" with no grounded quote is shown as "unclear";
- claims of certainty about approval, invented retention or sharing statements, unsafe commands, over-length or
  policy-violating listing text are rejected, not shown;
- evidence is bounded and secrets and emails are redacted before anything is sent;
- the endpoint must be local unless `--allow-remote-llm` is given.

Guardrails say the layer is safe with *any* model. They do not say a model is *good*; that is the live part. It is
scored only on a **held-out set** (`framework/benchmark/llm_eval_heldout.json`, 14 cases written after the prompts were
tuned and never shown to the tuner), recorded in `framework/observations.json` as `llm_live` with the model name and
date by `python -m storecheck.measure --llm-url URL --llm-model NAME --no-history`. A score on the tuning set
(`llm_eval.json`, recorded as `llm_tuned`) is shown but not scored: the first live run reached 9/10 on it after the
prompts were tuned on those same cases, which is an upper bound, not an estimate. Prompts must not be edited against
the held-out cases. Until a held-out result is recorded it counts as 0, so D9 cannot pass.
Weights changed 2026-11-27: D9 added at the owner's request, D1 and D2 each gave up 5 points.

### D1 Requirement coverage

The denominator is the **requirements catalog** (`framework/requirements.json`), built from the stores' own
structure, not from what the tool already does:

- every numbered section of Apple's App Review Guidelines (parsed from the page; 125 on 2026-11-25),
- Google Play's Policy Center topics plus the specific Play policies read so far,
- Apple and Android technical requirements outside those lists (privacy manifest, deployment target, target API ...).

Items that have rules are split into **atoms**: single requirements, each one sentence of the store's text with its
own class (`framework/atomize.py` holds the split and its reasons; the scorecard counts atoms where an item has them,
else the item). Atomizing was the owner's choice on 2026-11-28 after the partial-credit ceiling showed that notes
could not reach the gate.

What `automated` means (the line is drawn here so the number is not read as "always checked"): a deterministic rule
decides the atom **exactly** from what a source project or built artifact holds (a manifest key, a Gradle value, a
plist type, a file size). If the rule first has to *guess that the app does something* from text signals (uses the
camera, shows ads, has a web wrapper, calls push), or only sees part of the evidence, the atom is `partial`. A rule
that only says "this policy area applies" decides no condition, so the conditions are `not_checkable`. Applying the
looser reading (signal-triggered checks count as automated) would have given D1 about 85% instead of 80%; that gap is
a definition, so it is stated here.

Each item has a class:

| Class | Weight | Meaning |
|---|---|---|
| `automated` | 1.0 | deterministic rule covering the whole statically testable requirement |
| `partial` | 0.5 | rule or hint covers part of it (heuristic, narrower scope, or draft only) |
| `unmapped` | 0 | statically checkable in principle, not built yet (a to-do list; 0 right now) |
| `not_checkable` | excluded from static coverage | needs a human, console or running app; **a reason is required** |
| `out_of_scope` | excluded everywhere | applies only to platforms the goal excludes (tvOS, Mac App Store); **a reason is required** |

- **Static coverage** = (automated + 0.5 x partial) / (items - not_checkable - out_of_scope).
- **Checklist coverage** = share of `not_checkable` items the tool actually lists in its manual checklist.
- If more than 75% of the catalog units are `not_checkable` (cap raised from 60% on 2026-11-28, see `EXCLUDED_CAP` in `measure.py` for the reason), or any reference is broken, D1 is halved.
- **Ceiling (found 2026-11-28).** Partial credit is 0.5, so with every checkable item `partial` the score tops out near
  67% (0.7 x 0.53 + 0.3). The 80% gate therefore needs about half of the checkable items to be `automated`. Adding
  rules that only state that a policy area applies cannot get there. Whether to split compound items into atomic
  requirements, tighten or loosen what `automated` means, or change the gate is the owner's decision (rule 4 below).

### D2 Correctness

- **Synthetic benchmark** (`benchmark/synthetic.json`): for every rule, a seeded-defect case that must fire and a
  near-miss case that must not, plus every false positive and silent miss real apps have taught us, plus corrupt
  inputs. Score = 0.4 x recall + 0.4 x (1 - false-positive rate) + 0.2 x share of rules having both a positive and a
  negative case.
- **Real benchmark** (`benchmark/real_apps.json`, pinned commits): each finding is labeled `tp`, `fp` or
  `unverified` with evidence. Precision = tp / (tp + fp + known false positives that came back). Known-issue recall =
  true issues the tool must find. Score = precision x recall x min(1, verified fraction / 0.8). **Any unlabeled
  finding halves the score** until it is triaged against the source.

- **Readers verified** (`framework/readers.json`): every file-format reader the tool wrote itself (binary manifests,
  ELF headers, image sizes) counts as verified only when it was run against an independent reference on real data and
  a test keeps it that way. Added 2026-11-25 after manifest work showed the scorecard could not see this kind of trust.

### D3 Verification

Every rule carries the official source and the date it was checked. A rule marked "partly" counts half. Rules older
than 90 days are stale. SDK-to-data mappings count separately.

### D4-D8

As in the table. Exact formulas are in `storecheck/measure.py`; the data they read is in this folder.

## 3. Anti-gaming rules

The score is only useful if it cannot be improved by changing the ruler.

1. **The denominator comes from the stores.** Adding or reclassifying a catalog item needs a source URL; marking an
   item `not_checkable` needs a reason; the excluded share is capped (see D1).
2. **Labels need evidence.** A finding is `tp` or `fp` only if checked against the source code; otherwise
   `unverified`, which counts for nothing.
3. **Fix the tool, not the test.** A failing benchmark case is fixed in the tool unless the case itself is wrong, and
   then the reason is written in the review log.
4. **Weights, gates and targets change only with a logged reason** in `REVIEW_LOG.md`, and never in the same change
   that would raise the score.
5. **Real-world surprises go into the benchmark first.** When a real app exposes a false positive or a silent
   miss, add a case before fixing it.
6. **Unmeasured means zero.** A part that was not run (for example, no corpus) counts as 0 and is printed as
   NOT MEASURED.

## 4. Protocol: after every work command

1. Run the test suite.
2. Run the scorecard and record it:
   ```bash
   python -m storecheck.measure --corpus <corpus dir> \
       --log "<what was done>" --review "<framework re-evaluation>"
   ```
   (`framework/benchmark/fetch.sh` fetches the corpus at the pinned commits.)
3. Compare with the previous run (printed automatically; stored in `history.jsonl`).
4. If any dimension went down, fix it or write down why before reporting. **Check the CI run of the push on all three systems** and fix failures before reporting.
5. Report to the owner: the scorecard, what moved and why, and the **lowest-scoring weighted gaps**.
6. **Re-evaluate the framework itself** (the `--review` text is recorded in `REVIEW_LOG.md`):
   - Does every dimension still serve the goal? Is anything missing?
   - Did the work expose a requirement type not in the catalog? Add it.
   - Did a real app show a failure the benchmark would not have caught? Add a case.
   - Did any metric get easier to raise than the thing it stands for? Tighten it.
7. Choose the next work from the largest remaining gap x weight.

## 5. Known limits of this framework

- **Catalog completeness is not measurable.** It is anchored to the stores' own numbering, but the Google side and
  the technical list are only as complete as the pages read. Mitigation: audit it against the stores' indexes at each
  review.
- **Classification and labels are one reviewer's judgment**, recorded with reasons. The atoms got a first audit on 2026-11-28 (`ATOM_AUDIT.md`: 8 findings, 11 atoms corrected) by the same reviewer; a person should repeat it.
- **The real corpus is 31 apps** across 13 stacks (two or more per stack). Single-reviewer labels; most findings on the newer stacks are advisory.
- **OS observation is a hand-edited list** (`observations.json`), now backed by a CI run link. Windows failed unnoticed for four pushes because the scorecard did not read CI; the list should be replaced by the CI result.
- **No store decisions are in the benchmark.** Precision is measured against the source code, not against what a
  store reviewer did.
