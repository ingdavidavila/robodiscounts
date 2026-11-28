"""Fix patches for findings with a safe, mechanical fix.

The tool never edits your files. It writes a unified diff (relative to the project root) that you can review and
apply with `git apply` or `patch -p1`. Only fixes that the official docs spell out are generated; everything else is
listed under "not fixed automatically". Usage strings come out as TODO placeholders you must replace.
"""
from __future__ import annotations

import difflib
import re
from pathlib import Path

from .discover import Project
from .engine import Finding, load_rules

# Rules this module can fix with a patch; the scorecard reads this set.
FIXABLE_RULES = {"play.debuggable", "play.target_sdk", "play.exported_missing", "apple.deployment_target",
                 "apple.usage_strings", "apple.launch_screen", "apple.version_keys", "apple.export_compliance",
                 "apple.ats", "play.cleartext", "play.ads_location_only", "apple.settings_deeplink",
                 "apple.apple_pay_entitlement", "play.cleartext_config", "apple.push_entitlement", "play.fgs_type_permission", "play.debuggable_gradle"}
# Fixes that change behavior are generated only when a check shows the change is harmless:
#   cleartext / ATS: only when no plain-http URL appears in the project;
#   export compliance: only when no encryption code or library appears in the project;
#   version keys: point at the Xcode build setting when defined, else Xcode's new-project defaults (1.0 and 1).
_HTTP_URL = r"\bhttp://(?!schemas\.android\.com|www\.w3\.org|localhost|127\.0\.0\.1|10\.0\.2\.2|0\.0\.0\.0|xmlpull\.org|ns\.adobe\.com|www\.apple\.com/DTDs|www\.w3\.org|java\.sun\.com|maven\.apache\.org|schemas\.microsoft\.com|apache\.org|www\.gnu\.org)[\w.-]+\.[a-z]{2,}"
_CRYPTO = (r"(?i)cryptokit|commoncrypto|cccrypt|openssl|libsodium|cryptoswift|seckey|javax\.crypto|bouncycastle|"
           r"crypto-js|aes[_-]?(?:256|gcm|cbc)|pointycastle|chacha")
TODO_STRING = "TODO: explain why this app needs access (required by App Review)"


def _min_target_sdk() -> int:
    for r in load_rules():
        if r["id"] == "play.target_sdk":
            return r["check"]["min_target_sdk"]
    return 36


def _min_ios() -> str:
    for r in load_rules():
        if r["id"] == "apple.deployment_target":
            return ".".join(str(x) for x in r["check"]["min_version"]) if len(r["check"]["min_version"]) > 1 \
                else str(r["check"]["min_version"][0])
    return "13.0"


def _read(path: Path) -> str:
    try:
        return path.read_text(encoding="utf-8", errors="ignore")
    except OSError:
        return ""


class Edits:
    def __init__(self, root: Path):
        self.root = root
        self.text: dict[str, str] = {}
        self.orig: dict[str, str] = {}

    def get(self, rel: str) -> str | None:
        if rel not in self.text:
            try:
                data = (self.root / rel).read_bytes()
                if b"\0" in data[:1024]:
                    return None                      # binary plist or other non-text file
                self.orig[rel] = self.text[rel] = data.decode("utf-8")
            except (OSError, UnicodeDecodeError):
                return None
        return self.text[rel]

    def set(self, rel: str, new: str) -> None:
        self.text[rel] = new


def build_fixes(project: Project, findings: list[Finding]) -> tuple[Edits, list[str]]:
    ed = Edits(project.root)
    skipped: list[str] = []
    min_sdk, min_ios = _min_target_sdk(), _min_ios()
    done: set = set()

    for f in findings:
        key = (f.rule_id, f.location, f.detail)
        if key in done:
            continue
        done.add(key)
        if f.rule_id == "play.debuggable":
            t = ed.get(f.location)
            if t is not None:
                new = re.sub(r'\s+android:debuggable\s*=\s*"true"', "", t)
                if new != t:
                    ed.set(f.location, new)
                    continue
            skipped.append(f"{f.rule_id}: {f.location}")
        elif f.rule_id == "play.target_sdk":
            t = ed.get(f.location)
            if t is None or f.location.endswith(".apk"):
                skipped.append(f"{f.rule_id}: {f.location} (not a text file)")
                continue

            def bump(m):
                return m.group(1) + str(max(int(m.group(2)), min_sdk)) if int(m.group(2)) < min_sdk else m.group(0)
            new = re.sub(r"(\btargetSdk(?:Version)?[\"']?\s*(?:=|:|\s)\s*[\"']?)(\d+)\b", bump, t)
            if new != t:
                ed.set(f.location, new)
                continue
            skipped.append(f"{f.rule_id}: {f.location} (value is defined elsewhere)")
        elif f.rule_id == "play.exported_missing":
            m = re.match(r"<(\S+) (\S+)>", f.detail)
            t = ed.get(f.location)
            if not m or t is None:
                skipped.append(f"{f.rule_id}: {f.location}")
                continue
            tag, name = m.group(1), m.group(2)
            launcher = "LAUNCHER" in f.detail
            value = "true" if launcher else "false"
            if 'android:exported="false"' in f.detail:             # existing exported="false" on a launcher
                rx = re.compile(r"(<" + re.escape(tag) + r"\b[^>]*?android:name=\"" + re.escape(name)
                                + r"\"[^>]*?android:exported=\")false(\")")
                new = rx.sub(r"\1true\2", t, count=1)
            else:
                rx = re.compile(r"(<" + re.escape(tag) + r"\b)([^>]*?android:name=\"" + re.escape(name) + r"\")")
                new = rx.sub(r'\1 android:exported="' + value + r'"\2', t, count=1)
            if new != t:
                ed.set(f.location, new)
            else:
                skipped.append(f"{f.rule_id}: {f.location} ({name})")
        elif f.rule_id == "apple.deployment_target":
            t = ed.get(f.location)
            if t is None:
                skipped.append(f"{f.rule_id}: {f.location}")
                continue
            target = float(min_ios)
            new = re.sub(r"(IPHONEOS_DEPLOYMENT_TARGET\s*=\s*\"?)([0-9.]+)",
                         lambda m: m.group(1) + min_ios if float(m.group(2)) < target else m.group(0), t)
            new = re.sub(r"(platform\s*:ios\s*,\s*['\"])([0-9.]+)(['\"])",
                         lambda m: m.group(1) + min_ios + m.group(3) if float(m.group(2)) < target else m.group(0), new)
            if new != t:
                ed.set(f.location, new)
            elif ed.orig.get(f.location) == t:           # nothing to change and nothing changed earlier
                skipped.append(f"{f.rule_id}: {f.location}")
        elif f.rule_id == "apple.usage_strings":
            m = re.search(r"has no (NS\w+)", f.detail)
            if not m:
                continue
            plists = [l for l, _ in project.plists if l not in project.synthetic_plists
                      and "/macos/" not in "/" + l.lower() and l.endswith(".plist")]
            if not plists:
                skipped.append(f"{f.rule_id}: no editable Info.plist (generated or binary) for {m.group(1)}")
                continue
            for rel in plists:
                t = ed.get(rel)
                if t is None or f"<key>{m.group(1)}</key>" in t or "</dict>" not in t:
                    continue
                i = t.rfind("</dict>")
                ins = f"\t<key>{m.group(1)}</key>\n\t<string>{TODO_STRING}</string>\n"
                ed.set(rel, t[:i] + ins + t[i:])
        elif f.rule_id == "apple.launch_screen":
            t = ed.get(f.location)
            if t is None or "</dict>" not in t or "UILaunchScreen" in t or "UILaunchStoryboardName" in t:
                skipped.append(f"{f.rule_id}: {f.location}")
                continue
            i = t.rfind("</dict>")
            ed.set(f.location, t[:i] + "\t<key>UILaunchScreen</key>\n\t<dict/>\n" + t[i:])
        elif f.rule_id == "apple.version_keys":
            t = ed.get(f.location)
            if t is None or "</dict>" not in t:
                skipped.append(f"{f.rule_id}: {f.location}")
                continue
            settings = " ".join(_read(c) for c in project.config_files if c.name == "project.pbxproj" or c.suffix == ".xcconfig")
            ins = ""
            for key, setting, default in (("CFBundleShortVersionString", "MARKETING_VERSION", "1.0"),
                                          ("CFBundleVersion", "CURRENT_PROJECT_VERSION", "1")):
                if f"<key>{key}</key>" in t:
                    continue
                # point at the Xcode build setting when the project defines it, else start from Xcode's own default
                value = f"$({setting})" if re.search(setting + r"\s*=", settings) else default
                ins += f"\t<key>{key}</key>\n\t<string>{value}</string>\n"
            if ins:
                i = t.rfind("</dict>")
                ed.set(f.location, t[:i] + ins + t[i:])
        elif f.rule_id == "apple.export_compliance":
            real = [l for l, _ in project.plists if l not in project.synthetic_plists]
            t = ed.get(f.location) if f.location in real else None
            if t is None or "</dict>" not in t or "ITSAppUsesNonExemptEncryption" in t:
                skipped.append(f"{f.rule_id}: {f.location} (no editable Info.plist)")
                continue
            if project.find_in_files(_CRYPTO, None, limit=1):
                skipped.append(f"{f.rule_id}: {f.location} (encryption code found; the right value depends on export rules)")
                continue
            i = t.rfind("</dict>")
            ed.set(f.location, t[:i] + "\t<key>ITSAppUsesNonExemptEncryption</key>\n\t<false/>\n" + t[i:])
        elif f.rule_id == "apple.ats":
            t = ed.get(f.location)
            new = re.sub(r"(<key>NSAllowsArbitraryLoads</key>\s*)<true\s*/>", r"\1<false/>", t) if t else None
            if not new or new == t:
                skipped.append(f"{f.rule_id}: {f.location}")
            elif project.find_in_files(_HTTP_URL, None, limit=1):
                skipped.append(f"{f.rule_id}: {f.location} (plain http:// URLs found; list them as exceptions instead)")
            else:
                ed.set(f.location, new)
        elif f.rule_id == "play.cleartext":
            t = ed.get(f.location)
            new = re.sub(r'(android:usesCleartextTraffic\s*=\s*")true(")', r"\1false\2", t) if t else None
            if not new or new == t:
                skipped.append(f"{f.rule_id}: {f.location}")
            elif project.find_in_files(_HTTP_URL, None, limit=1) or "networkSecurityConfig" in t:
                skipped.append(f"{f.rule_id}: {f.location} (plain http:// URLs or a network security config found)")
            else:
                ed.set(f.location, new)
        elif f.rule_id == "play.ads_location_only":
            removed = False
            for m in project.android_manifests:
                rel = m.relative_to(project.root).as_posix()
                t = ed.get(rel)
                if t is None:
                    continue
                new = re.sub(r"[ \t]*<uses-permission\s+android:name=\"android\.permission\.ACCESS_(?:FINE|COARSE)_LOCATION\"\s*/>[ \t]*\r?\n?",
                             "", t)
                if new != t:
                    ed.set(rel, new)
                    removed = True
            if not removed:
                skipped.append(f"{f.rule_id}: {f.location} (permission not declared in an editable manifest)")
        elif f.rule_id == "apple.settings_deeplink":
            # the check reports the first file only, so fix every file that has such a link
            changed = False
            for rel in project.find_in_files(r"App-Prefs:|prefs:root=", None, limit=500, skip_platform_dirs=True):
                t = ed.get(rel)
                if t is None:
                    continue
                # Apple's documented way to open the app's own Settings page
                new = re.sub(r'URL\(\s*string:\s*"(?:App-Prefs|prefs):[^"]*"\s*\)',
                             "URL(string: UIApplication.openSettingsURLString)", t)
                new = re.sub(r'URLWithString:\s*@"(?:App-Prefs|prefs):[^"]*"', "URLWithString:UIApplicationOpenSettingsURLString", new)
                if new != t:
                    ed.set(rel, new)
                    changed = True
                else:
                    skipped.append(f"{f.rule_id}: {rel} (the link is built differently; use UIApplication.openSettingsURLString)")
            if not changed and not any(x.startswith(f.rule_id) for x in skipped):
                skipped.append(f"{f.rule_id}: {f.location}")
        elif f.rule_id == "play.cleartext_config":
            t = ed.get(f.location)
            new = re.sub(r'(<base-config[^>]*cleartextTrafficPermitted\s*=\s*")true(")', r"\1false\2", t) if t else None
            if not new or new == t:
                skipped.append(f"{f.rule_id}: {f.location}")
            elif project.find_in_files(_HTTP_URL, None, limit=1):
                skipped.append(f"{f.rule_id}: {f.location} (plain http:// URLs found; use domain-config for those domains instead)")
            else:
                ed.set(f.location, new)
        elif f.rule_id == "apple.push_entitlement":
            done_any = False
            for rel in [l for l, _ in project.entitlements if l.endswith(".entitlements")]:
                t = ed.get(rel)
                if t is None or "</dict>" not in t or "aps-environment" in t:
                    continue
                i = t.rfind("</dict>")
                # Xcode replaces "development" with "production" when it signs for distribution
                ed.set(rel, t[:i] + "\t<key>aps-environment</key>\n\t<string>development</string>\n" + t[i:])
                done_any = True
            if not done_any:
                skipped.append(f"{f.rule_id}: {f.location} (no .entitlements file to add aps-environment to)")
        elif f.rule_id == "play.fgs_type_permission":
            m = re.search(r"manifest lacks (FOREGROUND_SERVICE_\w+)", f.detail)
            t = ed.get(f.location)
            if not m or t is None or f"android.permission.{m.group(1)}" in t:
                skipped.append(f"{f.rule_id}: {f.location}")
                continue
            i = t.find("<application")
            if i < 0:
                skipped.append(f"{f.rule_id}: {f.location}")
                continue
            ed.set(f.location, t[:i] + f'<uses-permission android:name="android.permission.{m.group(1)}"/>\n    ' + t[i:])
        elif f.rule_id == "play.debuggable_gradle":
            t = ed.get(f.location)
            if t is None:
                skipped.append(f"{f.rule_id}: {f.location}")
                continue
            from .checks_extra import _REL_BLOCK
            new, pos = t, 0
            for m in _REL_BLOCK.finditer(t):
                depth, i = 1, m.end()
                while i < len(t) and depth:
                    depth += (t[i] == "{") - (t[i] == "}")
                    i += 1
                body = t[m.end():i]
                fixed = re.sub(r"(\b(?:is)?[dD]ebuggable\s*(?:=\s*)?)true\b", r"\1false", body)
                if fixed != body:
                    new = new.replace(body, fixed, 1)
            if new != t:
                ed.set(f.location, new)
            else:
                skipped.append(f"{f.rule_id}: {f.location}")
        elif f.rule_id == "apple.apple_pay_entitlement":
            files = [l for l, _ in project.entitlements if l.endswith(".entitlements")]
            done_any = False
            for rel in files:
                t = ed.get(rel)
                if t is None or "</dict>" not in t or "com.apple.developer.in-app-payments" in t:
                    continue
                i = t.rfind("</dict>")
                ins = ("\t<key>com.apple.developer.in-app-payments</key>\n\t<array>\n"
                       "\t\t<string>merchant.TODO.replace.with.your.merchant.id</string>\n\t</array>\n")
                ed.set(rel, t[:i] + ins + t[i:])
                done_any = True
            if not done_any:
                skipped.append(f"{f.rule_id}: {f.location} (no .entitlements file to add the merchant ID entitlement to)")
        elif f.rule_id.startswith(("play.", "apple.", "listing.", "both.")):
            skipped.append(f"{f.rule_id}: {f.location}")
    return ed, sorted(set(skipped))


def to_patch(ed: Edits) -> str:
    parts = []
    for rel in sorted(ed.text):
        old, new = ed.orig[rel], ed.text[rel]
        if old == new:
            continue
        lines = []
        for ln in difflib.unified_diff(old.splitlines(True), new.splitlines(True), f"a/{rel}", f"b/{rel}", n=3):
            lines.append(ln if ln.endswith("\n") else ln + "\n\\ No newline at end of file\n")
        parts.append("".join(lines))
    return "\n".join(p if p.endswith("\n") else p + "\n" for p in parts)
