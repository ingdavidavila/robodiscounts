# storecheck

Checks an app against Google Play and Apple App Store requirements and recommends fixes. **Language-agnostic**: it never parses source code. It reads what the stores inspect (manifests, `Info.plist`, Gradle files, privacy manifests, `.so` libraries, built `.apk`/`.aab`/`.ipa`) and runs text-pattern searches that work in any language or framework (native, Flutter, React Native, Capacitor, Unity, Rust, Go, ...).

Runs on Linux, macOS and Windows (CI runs the tests on all three; see `.github/workflows/storecheck.yml`). Python 3.10+, standard library only.
**It runs entirely on your machine: no account, no cloud service, no telemetry. See [OFFLINE.md](OFFLINE.md) for installing and using it with no network and no AI assistant (`--offline`).**

```bash
pip install ./store-readiness      # or: pip install git+https://github.com/<you>/<repo>#subdirectory=store-readiness
storecheck path/to/app             # command line
storecheck-gui                     # local web page
```

```bash
python -m storecheck path/to/project            # or a built .apk / .aab / .ipa
python -m storecheck path --store apple --format json
python -m storecheck path --explain             # advisory notes from a local LLM (Ollama etc.)
```
Exit code is 1 when any blocker is found (usable in CI).

## Working with Claude Code
storecheck can hand the findings to Claude Code (or any coding agent) as a ready-to-paste prompt.
```bash
python -m storecheck path/to/app --claude-prompt fixes-prompt.md      # or '-' to print; --min-severity likely
claude "$(cat fixes-prompt.md)"                                       # run Claude Code in the project folder
python -m storecheck path/to/app                                      # then check what is left
```
The prompt lists each finding with where it is, what the store says, its source, and a tag: `auto-fix` (storecheck can
write the patch: `--fix-plan`), `edit` (a clear change), `ask me` (needs a fact only the owner has, such as a privacy
policy URL or wording; the agent must ask first) or `note` (a policy area applies; say whether the app meets it). It
tells the agent not to invent owner facts, to keep changes minimal, not to commit, to verify by running storecheck
again, and to report what was fixed and what was not. Text copied from your project is shown inside inline code and
marked as data, so instructions hidden in file names or code do not reach the agent as instructions.

In the web page each finding has a status (Open, Working, Done, Won't fix, remembered in your browser per project), a
checkbox, a **Copy prompt** button, and the toolbar has **Copy prompt for Claude Code** for the ticked findings (or every
open one), a preview you can add instructions to, and **Re-check**, which scans again, marks findings that are gone as
done, reopens ones that are still there, and flags new ones.

## GUI
```bash
python -m storecheck.gui            # opens a browser page; --port N, --no-browser
```
Paste a **GitHub link** (`https://github.com/owner/repo`, optionally `/tree/branch`) or a **local folder path** (or built `.apk`/`.aab`/`.ipa`) and press Check. Results show findings, the privacy draft, optional local-AI notes, and JSON / Markdown downloads.
- GitHub repos are shallow-cloned with your machine's `git` into a temp folder that is deleted afterwards (private repos work if git credentials are set up). Only `https://github.com/...` links are accepted.
- The server listens on 127.0.0.1 only, requires a random token in the URL it prints, and checks the Host header. The page never inserts repo text as HTML.
- No blockers is not a guarantee of approval.

## What it checks
91 rules (32 Google Play, 53 Apple, 6 both), each with its source and the date it was checked; rules marked "partly"
say what could not be confirmed. Areas: targetSdk, AAB, 16 KB page sizes, `android:exported`, foreground-service types,
debug signing, restricted permissions; Apple privacy manifest and required-reason APIs, third-party SDK manifests,
deployment target, Xcode version in CI, usage strings, ATS, export compliance, icon and launch screen, push and
background modes; payments and in-app purchase rules; Play Ads policy conflicts (location only for ads, lock-screen and
overlay ads, advertising ID handling) and persistent device identifiers; listing text limits and screenshots; privacy
policy link; user-generated content moderation; and many "this policy area applies to your app" notes (VPN, health
data, kids, Apple Pay, extensions, subscriptions, push and more). Newer checks read the stores' own formats exactly (privacy manifest keys and reason codes, application and bundle ID rules, screenshot sizes). Many of the notes only state that a policy applies;
the manual checklist (`--checklist`) lists what a person must still decide.

```bash
python -m storecheck path --fix-plan fixes.patch    # unified diff of safe fixes; never edits your files
python -m storecheck path --privacy-draft           # also prints age and content rating hints
python -m storecheck app.aab                        # APK and AAB manifests are decoded (build/outputs is scanned too)
python -m storecheck path --checklist               # what storecheck cannot decide or does not check yet
```
`--fix-plan` writes patches for 17 rules: remove `android:debuggable`, raise `targetSdk`, add `android:exported`,
raise the iOS deployment target, add `TODO` usage strings (you must replace them), add a default launch screen and
version keys, set `ITSAppUsesNonExemptEncryption` (only if no encryption code is found), turn off arbitrary ATS loads and
cleartext traffic (only if no plain `http://` URL is found), remove a location permission that only an ad SDK needed, replace private Settings links with the documented API, add an Apple Pay merchant entitlement with a placeholder ID, tighten a network security config that allows cleartext everywhere, and add `aps-environment` to an existing entitlements file, add a missing foreground-service permission, and switch off `debuggable` in a Gradle release build type.
Everything else is listed as "not fixed automatically". Patches are tested with `git apply` and checked on real apps.

## Supported project styles
Reads real files (`AndroidManifest.xml`, `Info.plist` including renamed variants, Gradle, privacy manifests) and,
when the repo has no such files, the config that generates them: Xcode build settings (`INFOPLIST_KEY_*`),
Expo (`app.json`, `app.config.*`, read as text), Unity (`ProjectSettings.asset`), Cordova (`config.xml`), .NET MAUI
(target framework in the `.csproj`), Godot (`export_presets.cfg`), NativeScript and Capacitor config. Checked on 31 real
open-source apps across 13 stacks (Android, iOS, Flutter, React Native, Expo, Capacitor, Cordova, Unity, MAUI, Godot,
NativeScript, SwiftUI, Kotlin Multiplatform).
Plists inferred from config are reported with lower certainty. Run it on a repo and see `notes` in the report for
anything it skipped.

## Privacy label draft
```bash
python -m storecheck path --privacy-draft              # Markdown draft
python -m storecheck path --privacy-draft --format json
python -m storecheck path --privacy-draft --explain    # + local-LLM 'Data we collect' wording ([CONFIRM] on guesses)
```
Maps evidence (known SDKs in dependency files, Android permissions, iOS usage-description keys, sensitive API names) to Google Data safety categories and Apple App Privacy types, flags likely tracking, and lists the questions only you can answer (purposes, sharing, linked to identity, encryption, deletion). SDK-sent data is "likely collected"; permission/API-only evidence is "possible" because the stores only count data that leaves the device. Mappings live in `storecheck/privacy_data.json` and use verified Apple and Google category/type names. SDK-to-data mappings are verified for 18 of 26 signal groups (Firebase, AdMob, Sentry, Facebook, Adjust, Mixpanel, OneSignal, RevenueCat, Stripe, and the device-ID, location, camera, audio, contacts and health API rows) against each vendor's disclosure page or the stores' own definitions; the rest (AppsFlyer, Branch, Amplitude, Segment, PostHog, sign-in, other push and IAP libraries, installed-apps and calendar rows) are marked "mapping NOT verified" in the draft.

## How progress is measured
See [`framework/FRAMEWORK.md`](framework/FRAMEWORK.md): nine weighted dimensions with pass gates, a requirements catalog
built from the stores' own numbering, and a benchmark with labeled real apps.

```bash
python -m storecheck.measure --corpus <dir> --log "what changed" --review "does the framework still fit?"
```

## Severity
- **blocker**: the store will reject the build
- **likely**: commonly rejected or flagged
- **advisory**: heuristic; confirm by hand

## Rules are data
`storecheck/rules/*.json`. Each rule has a check type and parameters, a fix, a source URL and a `verified` flag. Store thresholds change often (for example the minimum targetSdk), so each rule carries a `verified` date (empty = not verified) and the report shows it. Verified 2026-11-24: Play target API (36), 16 KB page sizes, AAB requirement, Apple privacy-manifest/required-reason enforcement, Apple privacy type names. Also verified: Play account-deletion rule and Data safety names/purposes. Not yet verified: most of the Play restricted-permission list (only SMS and Call Log confirmed), and Apple ATS and export-compliance pages (returned no content), plus the full text of guidelines 4.8/5.1.1 (only a summary was readable). Add your own rules with `--rules-dir`.

## Local LLM
Optional and advisory. Judgment questions: `python -m storecheck path --assess` (or name topics: `--assess min_functionality ugc_moderation`).
Store listing draft: `--draft-listing`. Findings and privacy wording: `--explain`. Every model answer is checked before it is shown
(quotes must appear in the evidence sent, listing text must fit the store limits and wording rules, no claims of certainty),
secrets and emails are redacted from what is sent, and non-local endpoints are refused unless you pass `--allow-remote-llm`.
Check the guardrails with `python -m storecheck.llm_selftest`; check a model with `python -m storecheck.measure --llm-url ... --llm-model ...`.
`--explain` sends the findings (not your source code) to any OpenAI-compatible endpoint (default Ollama at `localhost:11434`) for plain-language explanations. It is advisory and never changes findings.

## Known limits
- Cannot guarantee approval; review is human.
- Many rules are notes that a policy applies, not proof of a violation; D1 in the scorecard counts them as half.
- Signal-based checks (usage strings, Sign in with Apple, account deletion, ads and SDK policy) are text heuristics and can false-positive or miss.
- Text signals look in dependency files, config and code; vendored libraries, translations, scenes, shaders and minified bundles are skipped.
- No server-side checks, no iOS code-signing validation (needs a Mac), no store console data (age rating answers, Data safety form).
- The local LLM layer is checked for safety, not yet for answer quality: no model was available to run the live evaluation.
- `build/`, `node_modules/`, `Pods/` and similar directories are skipped when scanning a folder.
