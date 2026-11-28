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
