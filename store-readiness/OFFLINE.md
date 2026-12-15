# Running storecheck entirely on your own machine

storecheck is built to work with no network, no account and no cloud service. This page says exactly what that covers,
how to install it on a machine that is not connected, how to use it without any AI assistant, and what you give up.

## What needs the network (and how to turn it off)
Nothing in the checker does. These are the only things that can:

| Feature | Needs network? | Offline |
|---|---|---|
| Scan a project folder or a built `.apk`/`.aab`/`.ipa` | no | works |
| Report, `--fix-plan` patches, `--privacy-draft`, `--checklist`, `--claude-prompt` | no | works |
| The local web page (`python -m storecheck.gui`) | no (it listens on 127.0.0.1 only) | works |
| A GitHub link typed into the web page | yes (it runs `git clone`) | disabled by `--offline`; clone yourself and scan the folder |
| The optional AI layer (`--assess`, `--draft-listing`, `--explain`) | only if the model server is elsewhere | works with a model server on this machine; a non-local address is refused |
| Installing it | only to download it once | see below |

Turn the guard on with `--offline` (both commands) or `STORECHECK_OFFLINE=1`. In offline mode GitHub links are disabled,
a non-local model address is refused even when `--allow-remote-llm` is given, and the web page hides the GitHub option.
The test suite proves this: `tests/test_offline.py` cuts every network connection except to this machine and runs the
scan, report, patch, prompt, privacy draft, checklist, web page and a local model server through it. The code has no
telemetry, no update check and no external fonts or scripts.

## Install with no internet
The package has no dependencies, so one file is enough.

On any machine that can reach the internet once (needs Python 3.10+):
```bash
cd store-readiness
python3 -m pip install build
bash tools/build-offline-bundle.sh     # writes dist/storecheck-offline-<version>/ and a .tar.gz with a SHA256SUMS file
```
Copy that folder to the offline machine, then:
```bash
sha256sum -c SHA256SUMS
python3 -m venv ~/storecheck-env
~/storecheck-env/bin/pip install --no-index --no-deps storecheck-*.whl
~/storecheck-env/bin/storecheck path/to/app --offline
~/storecheck-env/bin/storecheck-gui --offline
```
On Windows use `py -m venv` and `Scripts\pip` / `Scripts\storecheck`. You can also run it straight from a copy of the folder
with `python -m storecheck` and no install at all.

## Use it without Claude Code or any assistant
1. `storecheck path/to/app --offline` and read the findings (each says where, what, how to fix, and the store source).
2. `storecheck path --fix-plan fixes.patch`, read the diff, `git apply fixes.patch`. It never edits files itself.
3. Make the other changes by hand. `--checklist` lists what a person must decide; `--privacy-draft` drafts the Data safety
   and privacy label answers.
4. Run it again until the findings you care about are gone.

`--claude-prompt` only writes text. You can paste it into Claude Code, another coding agent, or ignore it.

## A local AI model (optional)
Run your own server that speaks the OpenAI chat format on this machine, for example Ollama or llama.cpp's `llama-server`, with
a model you downloaded on a connected machine and copied over (the model files are not part of storecheck).
```bash
storecheck path --assess --offline --llm-url http://localhost:11434/v1 --model <your-model>
```
Honest limits: the best small model measured (Qwen2.5 3B, Q4) got 8 of 14 held-out judgment cases right; a 14B model was not
measured. Judgment answers are advisory, quotes are checked against the evidence, and the checker never depends on them.

## Keeping it current without a network
A local copy ages. Store requirements change (Play's target API level, Apple's Xcode and deployment minimums, policy text),
and the rules record the date each was last checked against the store page. The report adds a note when any rule is older than
90 days. To update offline: rebuild the bundle from a newer version of the repository on a connected machine and install the
new wheel, or edit the JSON in `storecheck/rules/` yourself (a rule's `check` parameters, `fix` text and `verified` date are
plain data), or add your own rules with `--rules-dir`.

## What you give up
- GitHub links in the web page (clone yourself; the folder mode is identical).
- Automatic rule updates and the store-page re-verification described in `HANDOVER.md` (that maintenance needs a connection once
  in a while, on whichever machine you maintain it from).
- The AI notes unless you run a model locally.
