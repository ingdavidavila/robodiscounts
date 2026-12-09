# Audit of the requirement atoms (2026-11-28)

**Scope.** The single requirements ("atoms") that `framework/atomize.py` produced from the 84 catalog items that
have rules, plus the catalog items that stayed human-only. Done right after the atoms were made, because D1 passed its
gate by 0.4 points on the strength of my own classification.

**Who audited.** The same reviewer who wrote the atoms (an AI model), working adversarially and from primary sources.
This is **not** an independent audit; a person should repeat it. What it adds over the first pass is evidence: each
claim below was checked against the store's page or tried against the tool.

## Method

1. **Source fidelity.** For every atom classed `automated`, does the cited store page actually state the requirement
   in the atom's words, and is the cited page a store requirement at all?
2. **Exactness probes.** For every `automated` atom, 26 variants of how real projects express the requirement (Groovy
   and Kotlin Gradle, activity aliases and receivers, generated Info.plist build settings, privacy manifests in
   subfolders, private-framework references and so on) were run through the tool. They are now permanent tests in
   `tests/test_atom_audit.py`.
3. **Double counting.** Does the same check appear as an automated atom twice, once in a guideline and once in a
   technical page?
4. **Trigger test.** Does the rule decide the atom exactly, or does it first guess from text signals or a name list
   what the app does? (Definition in `FRAMEWORK.md`.)
5. **Human-only list.** Were any `not_checkable` atoms or items actually statically decidable?

## Findings and what changed

| # | Finding | Evidence | Change |
|---|---|---|---|
| 1 | Two atoms under Apple guideline 1.6 were not in the guideline: "industry-standard encryption in transit" and an Android cleartext rule | 1.6 says "appropriate security measures"; it names neither encryption nor ATS nor Android | Replaced by one human-only atom; the ATS and cleartext checks keep their own technical items |
| 2 | The Apple Pay merchant entitlement was attributed to guideline 4.9, which does not mention it | Guideline 4.9 is about purchase information and branding; the entitlement is in Apple's entitlement docs | New item `apple.apple_pay_entitlement` (source: the entitlement page), atom `partial` because Apple Pay code is found by API names |
| 3 | Catalog item `google.cleartext` cited Android's application-element reference, which is a security recommendation, not a Google Play requirement | The cited page | Item removed from the catalog (the two rules stay as advisories) |
| 4 | "Release builds are not debuggable" only checked the manifest; `debuggable true` / `isDebuggable = true` in the release build type was missed | Two probes failed | New rule `play.debuggable_gradle` (blocker) with 3 benchmark cases; the atom now lists both rules |
| 5 | "Apps do not link private frameworks" matched PrivateFrameworks paths only | A probe with `-framework MobileBluetooth` failed; Apple does not publish a list of private names | Downgraded to `partial` with that reason |
| 6 | Three atoms decide from a **name list of ad SDKs** (ads in extensions, CocoaPods and Swift packages) and one from a **device-family setting** whose "where possible" is a judgment | Trigger test | Downgraded to `partial` |
| 7 | Seven atoms restated another atom's check (screenshot sizes, text limits, purpose strings, privacy policy link, kids SDKs) because the stores say things in a guideline and again in a technical page | Same rule, same substance | Marked `duplicate_of`; kept for traceability, not counted |
| 8 | A cleartext check does not follow a manifest placeholder that resolves to `true` | One probe | Kept as `automated`; the gap is stated in the atom's reason and pinned in a test |

Probes that passed (24 of 26 before fixes): manifest and Kotlin/Groovy signing configs, activity alias and receiver
`exported`, ATS arbitrary loads versus web-content-only, privacy manifests in subfolders, generated Info.plist keys
supplied by build settings (export compliance, launch screen, version keys) and their absence, `dlopen` and
`NSBundle` paths to private frameworks, literal and computed `targetSdk`, iPhone-only device family.

## Result

| | Before the audit | After |
|---|---|---|
| Automated atoms | 36 | 25 |
| Partial | 46 | 46 |
| Human-only | 135 | 135 |
| Counted units | 219 | 208 |
| D1 | 80.4% | 77.3% |

**D1 fails its gate again.** The audit lowered it because 11 atoms were over-classified, duplicated or not a store
requirement. That is the audit doing its job; the lower number is the accurate one.

## Not audited, and open doubts

- **Partial atoms were not re-audited for under-claiming.** Some may be exact enough to count as automated.
- **Human-only atoms were reviewed, not tested.** Two possible static checks were noticed and not built: Apple 2.3.12
  ("What's New") could check that fastlane release notes exist and are not placeholders; several 2.3 metadata clauses
  have narrow static parts (for example keyword length is already covered).
- **The probes are 26 cases**, chosen by the same reviewer; they find gaps that reviewer can imagine.
- **"Automated" is evidence-dependent.** A rule that needs fastlane screenshot folders counts as automated because it is
  exact when the files exist; a project without them is simply not checked. The tool's notes say so when a check is
  skipped.
- **Unlisted ad SDKs, other wrapper frameworks and unlisted private frameworks** are the recurring blind spot of every
  `partial` atom.

## What a second reviewer should do

Open `storecheck/requirements.json`, filter atoms with `"class": "automated"`, and for each: read the cited page, read
the rule in `storecheck/rules/*.json`, and try to build a project that violates the requirement without triggering the
finding. Anything found is a new probe in `tests/test_atom_audit.py` and either a rule fix or a downgrade.
