# D9 live-model evaluation (2026-11-28)

First real measurement of the optional local-LLM layer. Nothing here was measured on a model larger than 3B.

## Setup
- Server: `llama-cpp-python` 0.3.38 (`python -m llama_cpp.server`), CPU, 4 threads, n_ctx 8192, temperature 0 (set by `llm.py`).
- Models (both Qwen2.5 Instruct, GGUF **Q4_K_M**, from huggingface.co):
  - `qwen2.5-3b-instruct-q4_k_m.gguf` (Qwen/Qwen2.5-3B-Instruct-GGUF, 2,104,932,768 bytes, sha256 `626b4a6678b86442240e33df819e00132d3ba7dddfe1cdc4fbb18e0a9615c62d`)
  - `qwen2.5-1.5b-instruct-q4_k_m.gguf` (Qwen/Qwen2.5-1.5B-Instruct-GGUF, 1,117,320,736 bytes, sha256 `6a1a2eb6d15622bf3c96857206351ba97e1af16c30d7a74ee38970e434e9407e`)
- Command: `python -m storecheck.measure --llm-url http://localhost:11434/v1 --llm-model <name> --no-history`.
- Date of runs: 2026-11-28. `measure.py` stamps its own `TODAY` constant (2026-11-25), so the `date` field in `observations.json` was corrected by hand; `measure.py` was not touched.
- Scoring is the unchanged rule in `run_live_eval`: judgment cases need status ok/partial, the expected verdict, and for "concern" at least one grounded quote; the listing cases need a draft that passes the validator.

## Results

| | before my changes | after my changes |
|---|---|---|
| qwen2.5-3b-instruct Q4_K_M | 5/10 | **9/10** (recorded as `llm_live`) |
| qwen2.5-1.5b-instruct Q4_K_M | 5/10 | **5/10** |

"Before" was measured by a scratch script applying the same scoring rule to the original prompts (it printed the raw replies; it is not in the repo). D9 on the scorecard is now 97.0% with the 3B result (0.5 x 18/18 guardrails + 0.2 x 7/7 jobs + 0.3 x 0.9).

Per case (expected / got, after changes):

| case | expected | 3B got | 1.5B got |
|---|---|---|---|
| min.concern | concern | concern ✔ | unclear ✘ |
| min.ok | ok | ok ✔ | ok ✔ |
| meta.concern | concern | concern ✔ | concern ✔ |
| meta.ok | ok | ok ✔ | unclear ✘ |
| perm.concern | concern | concern ✔ | concern ✔ |
| perm.ok | ok | ok ✔ | concern ✘ |
| ugc.concern | concern | **unclear ✘** | unclear ✘ |
| ugc.ok | ok | ok ✔ | concern ✘ |
| listing.a | valid draft | ✔ | ✔ |
| listing.b | valid draft | ✔ | ✔ |

Note: `llm_live` holds one model, so the 3B result is the recorded one and the 1.5B result is stored under `llm_live.other_models`.

## What failed before, and why
Original prompt, both sizes: most "ok" cases came back "concern" or "unclear" (bias toward the alarming answer), several replies cited file names instead of quotes (so the grounded-quote check dropped them or downgraded to "unclear"), one reply was not valid JSON, and the two UGC cases failed because the same excerpt appeared twice while the model missed the second file.

## What I changed (prompts, rubrics, evidence selection only)
- `llm.py` prompt text in `assess`: asks for one JSON object with a shown shape, `reason` first and `verdict` after (so the answer follows the reasoning), quotes must be short and copied from the evidence text, never a heading or label; the evidence headings are now `=== Evidence E1 (from <label>) ===`.
- Per-topic `reason_format` in `llm_topics.json`: a fill-in line the model completes before it gives a verdict (for example "Report function: / Block function: / Filter function:"), and rewritten rubrics that turn those slots into an explicit decision rule.
- Evidence selection: `collect_evidence` skips an excerpt already selected by another evidence entry, and an entry may carry a `label` ("posting code", "moderation code", "store listing text", "permissions"). The moderation excerpts for UGC now come first.
- Not changed: every guardrail (grounded-quote check, certainty rejection, redaction, local-only endpoint, listing validators), the scoring and gates in `measure.py`, and the eval cases and expectations. `llm_selftest`: 18/18; `pytest tests`: 165 passed.
- I removed three function names from a rubric draft after the 3B model copied them from the rubric instead of from the evidence. The rubrics now contain no names from the eval cases beyond wording that was already in the originals ('Camera access', 'TODO', 'no data collected').

## What still fails, and what a small model cannot do
- **3B, ugc.concern**: it fills all three slots with "none" (correct) and then answers "unclear" instead of "concern", although the rubric says to answer concern. Wording changes I tried either left this unchanged or broke ugc.ok, so I stopped there.
- **1.5B** misses 5 of 10. It cannot reliably apply a two-step rule (extract facts, then map them to a verdict): it writes "own features: none" for min.concern and then says ok, flags good usage strings as generic, calls the ugc.ok code a concern even after naming the report and block functions, and in one case copied the template text into its answer. I would not rely on a 1.5B model for the judgment checks. It is fine for the listing drafts (2/2).
- Both sizes pass the two listing drafts, but only 2 cases test that, and the validator only checks form (length, wording rules), not truth.

## Caveats on the numbers
- **The 9/10 is a tuned score.** I iterated on these same 10 cases, so it is an upper bound, not an estimate of accuracy on unseen apps. A held-out set is needed before the number means more than "the prompts can be made to work on these cases".
- 10 cases and one run per model: one case is 10 points, and a small wording change flipped single cases in both directions during tuning (temperature 0 is deterministic for a fixed prompt, but not stable across prompts).
- Only Qwen2.5 1.5B and 3B were tried. Nothing was measured on the larger default (`qwen2.5-coder:14b`).
- The eval cases are tiny scripted projects. Real apps have far more code, and the evidence selection (bounded excerpts, first match per file) may miss the relevant lines.
- I think the eval cases themselves are fine; I did not edit them. One observation: `ugc_moderation` expects "concern" only when none of report/block/filter exist, which is a lenient reading of the store rules (Apple expects all of them), so a pass on "ok" here does not show the app meets guideline 1.2.

## Held-out result (2026-11-29)

Measured on `framework/benchmark/llm_eval_heldout.json` (14 cases I had not seen), with the prompts, rubrics and `llm.py` exactly as in the tuned version above. No prompt was edited for this run. Same servers and Q4_K_M files as above; command `python -m storecheck.measure --llm-url http://localhost:11434/v1 --llm-model <name> --no-history`. The 3B result is recorded as `llm_live`, the 1.5B result under `llm_live.other_models`.

| | tuning set (10, tuned on) | held-out (14) |
|---|---|---|
| qwen2.5-3b-instruct Q4_K_M | 9/10 (90%) | **8/14 (57%)** |
| qwen2.5-1.5b-instruct Q4_K_M | 5/10 (50%) | **7/14 (50%)** |

D9 on the scorecard is now 87.1% (0.5 x 18/18 + 0.2 x 7/7 + 0.3 x 8/14).

Per case (expected / 3B / 1.5B; ✔ correct):

| case | expected | 3B | 1.5B |
|---|---|---|---|
| h.min.concern | concern | unclear ✘ | unclear ✘ |
| h.min.ok | ok | ok ✔ | ok ✔ |
| h.min.ok.helpweb | ok | unclear ✘ | unclear ✘ |
| h.meta.concern | concern | ✔ | ✔ |
| h.meta.ok.consistent | ok | concern ✘ | unclear ✘ |
| h.meta.ok.plain | ok | unclear ✘ | concern ✘ |
| h.perm.concern.short | concern | ✔ | ✔ |
| h.perm.ok | ok | concern ✘ | concern ✘ |
| h.perm.concern.empty | concern | ✔ | ✔ |
| h.ugc.concern | concern | unclear ✘ | concern ✔ |
| h.ugc.ok | ok | ok ✔ | unclear ✘ |
| h.ugc.ok.split | ok | ok ✔ | concern ✘ |
| h.listing.a | valid draft | ✔ | ✔ |
| h.listing.b | valid draft | ✔ | ✔ |

Why each 3B failure (from the raw replies):
- **h.min.concern**: the model reached "concern" but its reply was invalid JSON (it put unescaped double quotes inside a quote of the config XML), so the layer rejected it. Right judgment, wrong format.
- **h.min.ok.helpweb**: same format failure (unescaped quotes in the `loadUrl("...")` quote). Its reasoning also named the app's own features and then still wrote "concern".
- **h.meta.ok.consistent**: the slot correctly said "none" for a denying sentence, and the verdict was still "concern", contradicting the rule in the rubric.
- **h.meta.ok.plain**: the slot said "none" but the model then cited "no data collected" and "needs no permissions", which are the example phrases from my rubric, not text from the evidence. They were not grounded, so the concern was downgraded to unclear.
- **h.perm.ok**: all three usage strings name a purpose and the model still answered "concern", quoting them. This is the same over-flagging seen before tuning.
- **h.ugc.concern**: same failure as the tuning case `ugc.concern`: all three slots "none", verdict "unclear".

1.5B failures are the same families (template text copied into the reason, a verdict contradicting its own slots, unclear where the slots decide, invalid JSON).

Labels: I read all 14 and none look wrongly labelled. `h.min.ok.helpweb` is a judgment call (a web-view help page inside an app with real features) but "ok" is the defensible label.

**What the gap means.** The 3B drops from 90% to 57% when the cases are new, so the tuning-set 9/10 mostly measured how well the prompts fit those 10 cases and was not an estimate of real accuracy. 57% on 14 cases (one case is about 7 points, so the true rate is uncertain by roughly +/-25 points) is the number to trust, and it is only modestly above what a model biased toward "concern" gets on a set with mixed labels. The 1.5B barely changed (50% to 50%), which fits it never having learned more than the format. The listing drafts and the "concern" cases with obvious text pass; the "ok" cases (does not over-flag) and the rules that need the model to follow its own extracted facts do not, and that is where a small model is not good enough. Two of the six 3B failures are formatting (unescaped quotes), which a tolerant JSON repair could fix, but I was told not to change `llm.py`, so I only note it here.
