"""Checks added for the requirement areas beyond the first rule set.

Every threshold comes from a rule's parameters (rules/extra.json), each with its source and date.
Each check takes (project, params) and returns a list of (location, message[, severity]).
"""
from __future__ import annotations

import json
import re

from .checks import ANDROID, TOOLS, _manifest_roots, _target_sdk_values
from .discover import Project
from .media import image_size

COMPONENTS = ("activity", "activity-alias", "service", "receiver")


# --- Android ----------------------------------------------------------------------------------
def _known_target_below(p: Project, minimum: int) -> bool:
    vals = [v for _, v in _target_sdk_values(p)]
    return bool(vals) and all(v < minimum for v in vals)


def android_exported_missing(p: Project, a: dict):
    """Android 12+: components with an intent-filter must declare android:exported explicitly."""
    if _known_target_below(p, 31):
        return []
    out = []
    for label, root in _manifest_roots(p):
        app = root.find("application")
        if app is None:
            continue
        for comp in app:
            if comp.tag not in COMPONENTS or comp.get(TOOLS + "node") == "remove":
                continue
            name = comp.get(ANDROID + "name", "?")
            filters = comp.findall("intent-filter")
            exported = comp.get(ANDROID + "exported")
            launcher = any(c.get(ANDROID + "name") == "android.intent.category.LAUNCHER"
                           for f in filters for c in f.findall("category"))
            if filters and exported is None:
                out.append((label, f"<{comp.tag} {name}> has an intent-filter but no android:exported"
                                   + (" (it is a LAUNCHER activity)" if launcher else "")))
            if launcher and exported == "false":
                out.append((label, f"<{comp.tag} {name}> is a LAUNCHER activity but android:exported=\"false\""))
    return out


_FGS_SIGNAL = (r"startForeground|startForegroundService|ServiceCompat\.startForeground|ForegroundService|"
               r"flutter_foreground_task|foreground-service|react-native-foreground-service|notifee")
_LIBRARY_SERVICE = re.compile(r"^(androidx\.|android\.|com\.google\.(android|firebase)\.|com\.facebook\.)")


def android_fgs_type_missing(p: Project, a: dict):
    """Android 14: foreground services must declare a type. Reported only when the code starts foreground
    services, and only for the app's own services that aren't system-bound or library-provided."""
    if _known_target_below(p, 34) or not p.find_signal(_FGS_SIGNAL):
        return []
    out = []
    for label, root in _manifest_roots(p):
        perms = {e.get(ANDROID + "name", "").rsplit(".", 1)[-1] for e in root.iter("uses-permission")
                 if e.get(TOOLS + "node") != "remove"}
        if "FOREGROUND_SERVICE" not in perms:
            continue
        app = root.find("application")
        missing = []
        for sv in (app.findall("service") if app is not None else []):
            name = sv.get(ANDROID + "name", "?")
            if (sv.get(ANDROID + "foregroundServiceType") is not None or sv.get(TOOLS + "node") == "remove"
                    or sv.get(ANDROID + "permission") is not None or sv.get(ANDROID + "enabled") == "false"
                    or _LIBRARY_SERVICE.match(name)):
                continue
            missing.append(name)
        if missing:
            out.append((label, "FOREGROUND_SERVICE is declared and the code starts foreground services; "
                               "services without foregroundServiceType: " + ", ".join(missing[:6])
                               + (" ..." if len(missing) > 6 else "")))
    return out


def _balanced(text: str, open_idx: int) -> str:
    depth, i = 0, open_idx
    while i < len(text):
        c = text[i]
        if c == "{":
            depth += 1
        elif c == "}":
            depth -= 1
            if depth == 0:
                return text[open_idx:i + 1]
        i += 1
    return text[open_idx:]


_SIGNING_REF = re.compile(
    r"signingConfig\s*(?:=\s*)?(signingConfigs(?:\.getByName\(\s*[\"'][^\"']*[\"']\s*\)"
    r"|\.named\(\s*[\"'][^\"']*[\"']\s*\)|\[\s*[\"'][^\"']*[\"']\s*\]|\.\w+))")


def android_release_debug_signing(p: Project, a: dict):
    """Flag a release build type whose only signing config is the debug one. A debug fallback next to a real
    release config (for example when no keystore is present on a dev machine) is not flagged."""
    out = []
    for g in p.gradle_files:
        text = g.read_text(encoding="utf-8", errors="ignore")
        for bt in re.finditer(r"\bbuildTypes\s*\{", text):
            block = _balanced(text, bt.end() - 1)
            for rel in re.finditer(r"\b(?:release|getByName\(\s*[\"']release[\"']\s*\))\s*\{", block):
                refs = [m.group(1) for m in _SIGNING_REF.finditer(_balanced(block, rel.end() - 1))]
                if refs and all(re.search(r"debug", r) for r in refs):
                    out.append((g.relative_to(p.root).as_posix(), "release build type is signed only with the debug key"))
    return out


# --- iOS --------------------------------------------------------------------------------------
def _is_ios_plist(label: str, d: dict) -> bool:
    return "LSMinimumSystemVersion" not in d and "/macos/" not in "/" + label.lower().replace("\\", "/")


def _real_ios_plists(p: Project):
    return [(l, d) for l, d in p.plists if l not in p.synthetic_plists and _is_ios_plist(l, d)]


def ios_app_icon(p: Project, a: dict):
    want = a["size"]
    if not p.has_ios_project and not p.appicon_sets:
        return []
    if p.has_icon_composer:
        return []
    out = []
    ios_sets = 0
    for cj in p.appicon_sets:
        try:
            data = json.loads(cj.read_text(encoding="utf-8", errors="ignore"))
        except ValueError:
            continue
        images = data.get("images", [])
        is_ios = any(i.get("idiom") in ("iphone", "ipad", "ios-marketing") or
                     (i.get("idiom") == "universal" and i.get("platform") == "ios") for i in images)
        if not is_ios:
            continue
        ios_sets += 1
        label = cj.relative_to(p.root).as_posix()
        big = [i for i in images if i.get("size") == f"{want}x{want}"]
        if not big:
            out.append((label, f"no {want}x{want} entry in the app icon set"))
            continue
        fn = big[0].get("filename")
        if not fn:
            out.append((label, f"the {want}x{want} icon slot has no image file"))
            continue
        path = cj.parent / fn
        size = image_size(path) if path.exists() else None
        if size is None and path.exists() and path.stat().st_size < 1024 and \
                path.read_bytes()[:24].startswith(b"version https://git-lfs"):
            out.append((label, f"{fn} is a Git LFS pointer, not the image; fetch the LFS files and scan again",
                        "advisory"))
            continue
        if size is None:
            out.append((label, f"{fn} is missing or not a readable PNG/JPEG"))
        elif size != (want, want):
            out.append((path.relative_to(p.root).as_posix(), f"icon is {size[0]}x{size[1]}, expected {want}x{want}"))
    if not ios_sets and p.has_ios_project and p.plists and not any(l in p.synthetic_plists for l, _ in p.plists):
        out.append(("(project)", "no iOS app icon set (AppIcon.appiconset) or Icon Composer .icon bundle found"))
    return out


def ios_launch_screen(p: Project, a: dict):
    out = []
    for label, d in _real_ios_plists(p):
        if not any(k.startswith(("UILaunchScreen", "UILaunchStoryboard")) for k in d):
            out.append((label, "no UILaunchScreen or UILaunchStoryboardName"))
    return out


def _versions(text: str, rx: str):
    return [m.group(1) for m in re.finditer(rx, text)]


def _as_tuple(v: str):
    return tuple(int(x) for x in re.findall(r"\d+", v)[:2] or [0])


_PBX_CFG = re.compile(r"(\w{24})\s*/\*\s*([^*]*?)\s*\*/\s*=\s*\{\s*isa = XCBuildConfiguration;(.*?)\n\t\t\};", re.S)
_PBX_LIST = re.compile(r"(\w{24})\s*/\*[^*]*\*/\s*=\s*\{\s*isa = XCConfigurationList;\s*buildConfigurations = \((.*?)\);", re.S)
_PBX_TARGET = re.compile(r"isa = PBXNativeTarget;(.*?)\n\t\t\};", re.S)
_PBX_PROJECT = re.compile(r"isa = PBXProject;(.*?)\n\t\t\};", re.S)
_IOS_DT = re.compile(r"IPHONEOS_DEPLOYMENT_TARGET\s*=\s*\"?([0-9.]+)")
_NOT_IOS = re.compile(r"SDKROOT\s*=\s*\"?(watchos|macosx|appletvos|xros)|(WATCHOS|TVOS|MACOSX|XROS)_DEPLOYMENT_TARGET")


def _pbx_effective_ios_targets(text: str):
    """Deployment targets that actually apply: each iOS native target's own value, else the project-level
    one for the same configuration. A project-level default that every target overrides is not reported.
    None when the file cannot be parsed this way (the caller falls back to listing every value)."""
    cfgs = {m.group(1): (m.group(2), m.group(3)) for m in _PBX_CFG.finditer(text)}
    lists = {m.group(1): re.findall(r"(\w{24})", m.group(2)) for m in _PBX_LIST.finditer(text)}
    proj = _PBX_PROJECT.search(text)
    targets = [m.group(1) for m in _PBX_TARGET.finditer(text)]
    if not cfgs or not proj or not targets:
        return None
    pl = re.search(r"buildConfigurationList = (\w{24})", proj.group(1))
    project_by_name = {}
    for cid in lists.get(pl.group(1), []) if pl else []:
        if cid in cfgs:
            m = _IOS_DT.search(cfgs[cid][1])
            project_by_name[cfgs[cid][0]] = m.group(1) if m else None
    out = []
    for body in targets:
        tl = re.search(r"buildConfigurationList = (\w{24})", body)
        for cid in lists.get(tl.group(1), []) if tl else []:
            if cid not in cfgs:
                continue
            name, cbody = cfgs[cid]
            m = _IOS_DT.search(cbody)
            if m:
                out.append(m.group(1))
            elif not _NOT_IOS.search(cbody) and project_by_name.get(name):
                out.append(project_by_name[name])
    return out


def ios_deployment_target(p: Project, a: dict):
    minimum = tuple(a["min_version"])
    sources = []
    for f in p.config_files:
        if f.name == "project.pbxproj":
            ptxt = f.read_text(encoding="utf-8", errors="ignore")
            eff = _pbx_effective_ios_targets(ptxt)
            if eff is not None:
                label = f.relative_to(p.root).as_posix()
                sources.append((label, " ".join(f"IPHONEOS_DEPLOYMENT_TARGET = {v};" for v in eff),
                                r"IPHONEOS_DEPLOYMENT_TARGET\s*=\s*\"?([0-9.]+)"))
                continue
        if f.name == "project.pbxproj" or f.suffix == ".xcconfig":
            sources.append((f.relative_to(p.root).as_posix(), f.read_text(encoding="utf-8", errors="ignore"),
                            r"IPHONEOS_DEPLOYMENT_TARGET\s*=\s*\"?([0-9.]+)"))
        elif f.name in ("app.json",) or re.fullmatch(r"app\.config\.\w+", f.name):
            sources.append((f.relative_to(p.root).as_posix(), f.read_text(encoding="utf-8", errors="ignore"),
                            r"[\"']?deploymentTarget[\"']?\s*:\s*[\"']([0-9.]+)"))
    for name, text, _lock in p.texts:
        low = name.replace("\\", "/").rsplit("/", 1)[-1].lower()
        if low == "podfile":
            text = re.sub(r"(?m)^\s*#.*$", "", text)
            sources.append((name, text, r"platform\s*:ios\s*,\s*[\"']([0-9.]+)"))
        elif low == "package.swift":
            text = re.sub(r"(?m)//.*$", "", text)
            sources.append((name, text, r"\.iOS\(\s*\.v(\d+)\s*\)"))
    out, seen = [], set()
    for label, text, rx in sources:
        for v in _versions(text, rx):
            if _as_tuple(v) < minimum and (label, v) not in seen:
                seen.add((label, v))
                out.append((label, f"deployment target {v} is below iOS {'.'.join(map(str, minimum))}"))
    return out


_XCODE_RX = [r"xcode-version\s*:\s*[\"']?(\d+)", r"Xcode[_ -](\d+)(?:\.\d+)*(?:\.app)?", r"\bxcode\s*:\s*[\"']?(\d+)"]


def ios_xcode_version(p: Project, a: dict):
    minimum = a["min_major"]
    out = []
    for name, text, _lock in p.texts:
        low = name.replace("\\", "/").lower()
        is_ci = (".github/workflows/" in low or low.endswith((".gitlab-ci.yml", "bitrise.yml", "codemagic.yaml",
                                                              "codemagic.yml", ".xcode-version", "fastfile"))
                 or ".circleci/" in low)
        if not is_ci:
            continue
        rxs = [r"^\s*(\d+)(?:\.\d+)*\s*$"] if low.endswith(".xcode-version") else _XCODE_RX
        for rx in rxs:
            for m in re.finditer(rx, text, re.M):
                if int(m.group(1)) < minimum:
                    if re.search(r"(?i)archive|testflight|upload|app[_-]?store|\bpilot\b|\bdeliver\b|\bgym\b|build_app|altool|"
                                 r"exportArchive", text):
                        out.append((name, f"CI builds with Xcode {m.group(1)}; uploads need Xcode {minimum} or later"))
                    else:   # tests/lint jobs are not uploads: mention, but do not claim a blocked upload
                        out.append((name, f"CI selects Xcode {m.group(1)} (no archive or upload step in this file); "
                                          f"uploads need Xcode {minimum} or later", "advisory"))
                    break
    return out


def ios_push_entitlement(p: Project, a: dict):
    plists = _real_ios_plists(p)
    if not plists or not p.has_ios_project:
        return []
    hit = p.find_signal(a["signal"])
    if not hit:
        return []
    if any("aps-environment" in d for _, d in p.entitlements):
        return []
    where = "no .entitlements file" if not p.entitlements else "no aps-environment in the entitlements"
    return [(hit, f"push notification code found but {where}")]


def ios_background_modes(p: Project, a: dict):
    out = []
    for label, d in _real_ios_plists(p):
        modes = d.get("UIBackgroundModes")
        if not isinstance(modes, list):
            continue
        for m in modes:
            sig = a["signals"].get(m)
            if sig and not p.find_signal(sig):
                out.append((label, f"UIBackgroundModes has '{m}' but no matching code was found"))
        if "location" in modes and not any(k.startswith("NSLocation") for k in d):
            out.append((label, "UIBackgroundModes has 'location' but no NSLocation...UsageDescription"))
    return out


# --- Both stores ------------------------------------------------------------------------------
_DEP_FILES = {"package.json", "pubspec.yaml", "podfile", "package.swift", "build.gradle", "build.gradle.kts",
              "libs.versions.toml", "cargo.toml", "requirements.txt", "config.xml"}


def payments_without_iap(p: Project, a: dict):
    """A payment SDK is judged by dependency declarations only: the word 'stripe' also appears in art and text."""
    rx = re.compile(a["payment"])
    hit = next((n for n, t, lock in p.texts
                if not lock and n.replace("\\", "/").rsplit("/", 1)[-1].lower() in _DEP_FILES and rx.search(t)), None)
    if not hit or p.find_signal(a["iap"]):
        return []
    return [(hit, "a payment SDK is declared and no in-app purchase library was found")]


def _is_android_listing(path) -> bool:
    return any(x.lower() == "android" for x in path.parts)


def listing_limits(p: Project, a: dict):
    limits = a["limits"]          # file name -> {"max": n, "unit": "chars"|"bytes", "min": n?}
    android = a["android"]
    out = []
    for f in p.listing_files:
        if _is_android_listing(f.relative_to(p.root)) != android or f.name not in limits:
            continue
        text = f.read_text(encoding="utf-8", errors="ignore").rstrip("\n")
        rule = limits[f.name]
        n = len(text.encode("utf-8")) if rule.get("unit") == "bytes" else len(text)
        if n > rule["max"]:
            out.append((f.relative_to(p.root).as_posix(), f"{n} {rule.get('unit', 'chars')}, limit {rule['max']}"))
        if rule.get("min") and 0 < n < rule["min"]:
            out.append((f.relative_to(p.root).as_posix(), f"{n} chars, minimum {rule['min']}"))
    return out


def listing_screenshots(p: Project, a: dict):
    out = []
    if not a["android"]:
        ok = {tuple(s) for s in a["sizes"]}
        groups: dict = {}
        for f in p.screenshots:
            rel = f.relative_to(p.root)
            if _is_android_listing(rel) or any("phonescreenshots" in x.lower() for x in rel.parts):
                continue
            groups.setdefault(f.parent, []).append(f)
            size = image_size(f)
            if size and size not in ok:
                out.append((rel.as_posix(), f"{size[0]}x{size[1]} is not an accepted App Store screenshot size"))
        for d, files in groups.items():
            if len(files) > a["max"]:
                out.append((d.relative_to(p.root).as_posix(), f"{len(files)} screenshots, at most {a['max']} per device size"))
        return out
    groups = {}
    for f in p.screenshots:
        rel = f.relative_to(p.root)
        if _is_android_listing(rel) and "phonescreenshots" in str(rel).lower():
            groups.setdefault(f.parent, []).append(f)
    for d, files in groups.items():
        if not a["min"] <= len(files) <= a["max"]:
            out.append((d.relative_to(p.root).as_posix(), f"{len(files)} phone screenshots, Play wants {a['min']} to {a['max']}"))
    return out


def privacy_policy(p: Project, a: dict):
    urls = [f for f in p.listing_files if f.name == "privacy_url.txt"]
    out = []
    for f in urls:
        v = f.read_text(encoding="utf-8", errors="ignore").strip()
        if v and not v.lower().startswith("https://"):
            out.append((f.relative_to(p.root).as_posix(), f"privacy policy URL is not https: {v[:60]}"))
    if urls or p.find_signal(a["signal"]):
        return out
    from . import privacy
    if any(r["strength"].startswith("likely") for r in privacy.build_draft(p)["rows"]):
        out.append(("(project)", "SDK data collection was detected but no privacy policy link or URL was found "
                                 "in app code, config or store metadata"))
    return out


def ugc_without_moderation(p: Project, a: dict):
    hit = p.find_signal(a["ugc"])
    if not hit or p.find_signal(a["moderation"]):
        return []
    return [(hit, "user-generated content features found but no report/block moderation code was found")]


NATIVE_IOS = (".swift", ".m", ".mm", ".h", ".c", ".cc", ".cpp")


def apple_required_reason_api(p: Project, a: dict):
    """Required-reason APIs used by the app's own native code must be declared in a privacy manifest."""
    if not p.has_ios and not p.privacy_manifests:
        return []
    declared = set(p.declared_privacy_apis)
    for _, d in p.privacy_manifests:
        for e in d.get("NSPrivacyAccessedAPITypes", []) or []:
            if isinstance(e, dict) and e.get("NSPrivacyAccessedAPIType"):
                declared.add(e["NSPrivacyAccessedAPIType"])
    out = []
    for cat, rx in a["categories"].items():
        hits = p.find_in_files(rx, NATIVE_IOS, 1, skip_platform_dirs=True)
        if hits and cat not in declared:
            out.append((hits[0], f"uses a {cat.replace('NSPrivacyAccessedAPICategory', '')} required-reason API but "
                                 f"{cat} is not declared in a privacy manifest"))
    return out


def _dependency_names(p: Project) -> dict:
    """Lowercase dependency name -> file it was found in (Podfile(.lock), Package.*, pubspec.*, package.json)."""
    found: dict[str, str] = {}

    def add(n, where):
        n = n.strip().lower()
        if n:
            found.setdefault(n, where)
    for name, text, _lock in p.texts:
        base = name.replace("\\", "/").rsplit("/", 1)[-1].lower()
        if base == "podfile.lock":
            for m in re.finditer(r"(?m)^\s*-\s+\"?([A-Za-z0-9_.+-]+)(?:/[\w.+-]+)?\"?\s*\(", text):
                add(m.group(1), name)
        elif base == "podfile":
            for m in re.finditer(r"pod\s+['\"]([^'\"/]+)", text):
                add(m.group(1), name)
        elif base == "package.resolved":
            for m in re.finditer(r'"identity"\s*:\s*"([^"]+)"', text):
                add(m.group(1), name)
        elif base == "package.swift":
            for m in re.finditer(r'\.package\(\s*url:\s*"[^"]*/([^/"]+?)(?:\.git)?"', text):
                add(m.group(1), name)
        elif base in ("pubspec.yaml", "pubspec.lock"):
            for m in re.finditer(r"(?m)^  ([a-z][a-z0-9_]*):", text):
                add(m.group(1), name)
        elif base == "package.json":
            for m in re.finditer(r'"(@?[\w./-]+)"\s*:\s*"', text):
                n = m.group(1)
                add(n, name)
                if n.startswith("@capacitor/"):
                    add("capacitor", name)
                if n.startswith("cordova"):
                    add("cordova", name)
    return found


def apple_third_party_sdk_manifest(p: Project, a: dict):
    if not p.has_ios:
        return []
    deps = _dependency_names(p)
    listed = [s for s in a["sdks"] if s.lower() in deps]
    if not listed:
        return []
    return [(deps[listed[0].lower()], "uses SDKs on Apple's privacy-manifest list: " + ", ".join(listed[:12])
             + (" ..." if len(listed) > 12 else ""))]


def apple_private_api(p: Project, a: dict):
    if not p.has_ios:
        return []
    return [(h, "references Apple's private frameworks") for h in p.find_in_files(a["pattern"], None, 3)]


def apple_web_engine(p: Project, a: dict):
    if not p.has_ios:
        return []
    if any(k.startswith("com.apple.developer.web-browser-engine") for _, d in p.entitlements for k in d):
        return []
    hit = p.find_signal(a["pattern"])
    return [(hit, "embeds a non-WebKit browser engine")] if hit else []


def apple_ipad_support(p: Project, a: dict):
    out = []
    for label, d in _real_ios_plists(p):
        fam = d.get("UIDeviceFamily")
        if isinstance(fam, list) and fam and all(str(x) == "1" for x in fam):
            out.append((label, "UIDeviceFamily lists only iPhone"))
    if out:
        return out
    vals, where = [], "(project)"
    for f in p.config_files:
        if f.name == "project.pbxproj":
            vals += re.findall(r"TARGETED_DEVICE_FAMILY\s*=\s*\"?([\d,]+)\"?", f.read_text(encoding="utf-8", errors="ignore"))
            where = f.relative_to(p.root).as_posix()
    if vals and all(v == "1" for v in vals):
        out.append((where, "every target in the project is iPhone only (TARGETED_DEVICE_FAMILY = 1)"))
    return out


def apple_iap_restore(p: Project, a: dict):
    if not p.has_ios:
        return []
    hit = p.find_signal(a["iap"])
    if not hit or p.find_signal(a["restore"]):
        return []
    return [(hit, "in-app purchase code found but no restore-purchases code")]


_DO_OPEN = re.compile(r"\bdo(?:\s*\|[^|]*\|)?\s*$")
_TARGET = re.compile(r"^\s*(?:abstract_)?target\s+['\"]([^'\"]+)['\"]\s+do\b")


def apple_ads_in_extensions(p: Project, a: dict):
    """Display advertising belongs in the main app binary, not in extensions, widgets, App Clips or watch apps."""
    if not p.has_ios:
        return []
    ad, ext = re.compile(a["ad_pods"]), re.compile(a["extension_targets"])
    out = []
    for name, text, lock in p.texts:
        if lock or name.replace("\\", "/").rsplit("/", 1)[-1].lower() != "podfile":
            continue
        stack: list[str | None] = []
        for line in text.splitlines():
            line = line.split("#", 1)[0]
            m = _TARGET.match(line)
            if m:
                stack.append(m.group(1))
                continue
            if re.match(r"^\s*end\b", line):
                if stack:
                    stack.pop()
                continue
            if _DO_OPEN.search(line.rstrip()):
                stack.append(None)
                continue
            pm = re.match(r"^\s*pod\s+['\"]([^'\"]+)['\"]", line)
            if pm and ad.search(pm.group(1)):
                targets = [t for t in stack if t]
                if any(ext.search(t) for t in targets):
                    out.append((name, f"ad SDK '{pm.group(1)}' is in the extension target '{next(t for t in targets if ext.search(t))}'"))
    return out


_PBX_NATIVE = re.compile(r"\w{24}\s*/\*\s*([^*]*?)\s*\*/\s*=\s*\{\s*isa = PBXNativeTarget;(.*?)\n\t\t\};", re.S)


def apple_ads_in_extensions_spm(p: Project, a: dict):
    """Ad SDKs added as Swift packages to an extension target (the Podfile version of this check reads CocoaPods)."""
    if not p.has_ios:
        return []
    ad = re.compile(a["ad_pods"])
    out = []
    for f in p.config_files:
        if f.name != "project.pbxproj":
            continue
        text = f.read_text(encoding="utf-8", errors="ignore")
        for m in _PBX_NATIVE.finditer(text):
            name, body = m.group(1), m.group(2)
            if "app-extension" not in body and "watchkit" not in body.lower() and "app-clip" not in body.lower() \
                    and not re.search(a["extension_targets"], name):
                continue
            deps = re.search(r"packageProductDependencies = \((.*?)\);", body, re.S)
            for d in re.findall(r"/\*\s*([^*]+?)\s*\*/", deps.group(1)) if deps else []:
                if ad.search(d):
                    out.append((f.relative_to(p.root).as_posix(), f"ad SDK package '{d}' is in the extension target '{name}'"))
    return out


def apple_health_data_ads(p: Project, a: dict):
    if not p.has_ios:
        return []
    h, ad = p.find_signal(a["health"]), p.find_signal(a["ads"])
    return [(h, f"health or fitness data APIs and an ad SDK ({ad}) are both present")] if h and ad else []


def both_kids_third_party_sdks(p: Project, a: dict):
    flag = p.find_signal(a["child_signal"])
    if not flag:
        return []
    from . import privacy
    names = []
    for sig in privacy.DATA["signals"]:
        if sig["id"] in a["sdk_ids"]:
            hits = [h for h in p.find_signals(sig["pattern"], limit=400) if privacy._evidence_ok(h)]
            if hits:
                names.append(sig["name"])
    if not names:
        return []
    return [(flag, "child-directed signals found together with third-party analytics/ad SDKs: " + ", ".join(names))]


def apple_vpn_app(p: Project, a: dict):
    hit = p.find_signal(a["pattern"]) if p.has_ios else None
    return [(hit, "VPN code found")] if hit else []


def apple_screen_recording_consent(p: Project, a: dict):
    hit = p.find_signal(a["pattern"]) if p.has_ios else None
    return [(hit, "screen recording code found")] if hit else []


def ios_signal_note(p: Project, a: dict):
    """Generic informational check: a pattern (optionally limited to file suffixes) marks a policy area that applies."""
    if not p.has_ios:
        return []
    if a.get("suffixes"):
        hits = p.find_in_files(a["pattern"], tuple(a["suffixes"]), limit=1,
                               skip_platform_dirs=bool(a.get("skip_platform_dirs")))
        hit = hits[0] if hits else None
    elif a.get("skip_platform_dirs"):
        hits = p.find_in_files(a["pattern"], None, limit=1, skip_platform_dirs=True)
        hit = hits[0] if hits else None
    else:
        hit = p.find_signal(a["pattern"])
    return [(hit, a["what"])] if hit else []


AD_SDK_RX = (r"(?i)play-services-ads|com\.google\.android\.gms\.ads|google_mobile_ads|react-native-google-mobile-ads|"
             r"applovin|com\.unity3d\.ads|unity-ads|ironsource|vungle|chartboost|adcolony|com\.facebook\.ads|"
             r"audience-network|com\.mbridge|com\.inmobi|com\.startapp|pangle|com\.bytedance\.sdk\.openadsdk|"
             r"tapjoy|smaato|mopub")


def _declared_permissions(p: Project) -> set:
    from .checks import ANDROID, TOOLS, _manifest_roots
    out = {short for _, short in p.extra_permissions}
    for _, root in _manifest_roots(p):
        for el in list(root.iter("uses-permission")) + list(root.iter("uses-permission-sdk-23")):
            if el.get(TOOLS + "node") != "remove":
                out.add(el.get(ANDROID + "name", "").rsplit(".", 1)[-1])
    return out


_ANDROID_DEP_SUFFIXES = (".gradle", ".kts", ".toml", ".json", ".yaml", ".yml", ".xml", ".kt", ".java", ".dart", ".cs",
                         ".csproj", ".js", ".ts", ".tsx", ".jsx", ".properties", ".cfg", ".gd", ".lua")
_IOS_ONLY_PATH = re.compile(r"(?i)\.framework/|\.xcframework/|/pods/|\.xcodeproj/|(^|/)ios/(?!.*\.(gradle|kts)$)")


def _android_dep_hit(p: Project, pattern: str):
    """First file that is plausibly part of the Android build (dependency files and Android-capable source),
    not an iOS framework header or Pods copy that merely mentions an SDK name."""
    hits = p.find_in_files(pattern, _ANDROID_DEP_SUFFIXES, limit=40)
    return next((h for h in hits if not _IOS_ONLY_PATH.search(h.replace("\\", "/"))), None)


def android_ads_combo(p: Project, a: dict):
    """Google Play Ads / SDK policy conflicts that show up as a combination of facts in the project.

    Optional parameters, all of which must hold for a hit: `ads` (an ad SDK is a dependency), `permissions`
    (one of these is declared), `pattern` (code or config matches), `absent_pattern` (no code matches this)."""
    if not (p.has_android):
        return []
    ad_hit = None
    if a.get("ads"):
        ad_hit = _android_dep_hit(p, AD_SDK_RX)
        if not ad_hit:
            return []
    perm_hit = None
    if a.get("permissions"):
        declared = _declared_permissions(p) & set(a["permissions"])
        if not declared:
            return []
        perm_hit = sorted(declared)[0]
    where = None
    if a.get("pattern"):
        hits = p.find_in_files(a["pattern"], None, limit=1)
        if not hits:
            return []
        where = hits[0]
    if a.get("absent_pattern") and p.find_in_files(a["absent_pattern"], None, limit=1):
        return []
    detail = a["what"].format(ad=ad_hit or "", perm=perm_hit or "")
    return [(where or ad_hit or "(project)", detail)]


_REASONS = {
    "NSPrivacyAccessedAPICategoryFileTimestamp": {"DDA9.1", "C617.1", "3B52.1", "0A2A.1"},
    "NSPrivacyAccessedAPICategorySystemBootTime": {"35F9.1", "8FFB.1", "3D61.1"},
    "NSPrivacyAccessedAPICategoryDiskSpace": {"85F4.1", "E174.1", "7D9E.1", "B728.1"},
    "NSPrivacyAccessedAPICategoryActiveKeyboards": {"3EC4.1", "54BD.1"},
    "NSPrivacyAccessedAPICategoryUserDefaults": {"CA92.1", "1C8F.1", "C56D.1", "AC6B.1"},
}


def apple_reason_codes_valid(p: Project, a: dict):
    """Each declared required-reason category must be one Apple lists, with at least one reason from that category's list."""
    out = []
    for label, d in p.privacy_manifests:
        for ent in d.get("NSPrivacyAccessedAPITypes", []) if isinstance(d, dict) else []:
            if not isinstance(ent, dict):
                continue
            cat = ent.get("NSPrivacyAccessedAPIType")
            reasons = ent.get("NSPrivacyAccessedAPITypeReasons") or []
            if cat not in _REASONS:
                out.append((label, f"unknown required-reason category {cat!r}"))
            elif not reasons:
                out.append((label, f"{cat} is declared with no reason"))
            else:
                bad = [r for r in reasons if r not in _REASONS[cat]]
                if bad:
                    out.append((label, f"{', '.join(map(str, bad))} is not a reason Apple lists for {cat}"))
    return out


_WEAK_STRING = re.compile(r"(?i)^\W*(todo|tbd|fixme|placeholder|lorem|xxx+|test|description|usage|string|n/?a|none)\b")


def apple_usage_string_quality(p: Project, a: dict):
    """Purpose strings must clearly and completely describe the use of the data: flag empty and placeholder strings."""
    out = []
    for label, d in p.plists:
        if label in p.synthetic_plists:
            continue
        for k, v in d.items():
            if not (k.endswith("UsageDescription") and isinstance(v, str)):
                continue
            t = v.strip()
            if not t:
                out.append((label, f"{k} is empty"))
            elif len(t) < 8 or _WEAK_STRING.search(t) or t == k:
                out.append((label, f"{k} is a placeholder or too short to explain the use: {t[:50]!r}"))
    return out


def android_cleartext_config(p: Project, a: dict):
    """A network security config that permits cleartext traffic for every domain."""
    out = []
    for name, text, _lock in p.texts:
        base = name.replace("\\", "/").rsplit("/", 1)[-1].lower()
        if "network_security_config" not in base and "networksecurityconfig" not in base:
            continue
        low = "/" + name.replace("\\", "/").lower()
        if "/debug/" in low or "/androidtest/" in low:
            continue                      # debug and test variants are not shipped
        if re.search(r"<base-config[^>]*cleartextTrafficPermitted\s*=\s*\"true\"", text):
            out.append((name, "base-config permits cleartext traffic for every domain"))
    return out


def play_screenshot_sizes(p: Project, a: dict):
    """Play phone screenshots: PNG or JPEG, up to 8 MB, each side between 320 and 3,840 px."""
    out = []
    for f in p.screenshots:
        rel = f.relative_to(p.root)
        if not (_is_android_listing(rel) and "phonescreenshots" in str(rel).lower()):
            continue
        size = image_size(f)
        if size and (min(size) < a["min_px"] or max(size) > a["max_px"]):
            out.append((rel.as_posix(), f"{size[0]}x{size[1]}: each side must be {a['min_px']} to {a['max_px']} px"))
        try:
            if f.stat().st_size > a["max_bytes"]:
                out.append((rel.as_posix(), f"{f.stat().st_size // (1024 * 1024)} MB, limit {a['max_bytes'] // (1024 * 1024)} MB"))
        except OSError:
            pass
    return out


def apple_privacy_manifest_consistency(p: Project, a: dict):
    """PrivacyInfo.xcprivacy keys have the documented types, and tracking and tracking domains agree.

    Apple: NSPrivacyTracking is a Boolean; when true, NSPrivacyTrackingDomains must list the domains; the domains
    list takes effect when NSPrivacyTracking is true."""
    out = []
    for label, d in p.privacy_manifests:
        if not isinstance(d, dict):
            continue
        tracking, domains = d.get("NSPrivacyTracking"), d.get("NSPrivacyTrackingDomains")
        if "NSPrivacyTracking" in d and not isinstance(tracking, bool):
            out.append((label, "NSPrivacyTracking must be a Boolean"))
        if "NSPrivacyTrackingDomains" in d and not (isinstance(domains, list) and all(isinstance(x, str) for x in domains)):
            out.append((label, "NSPrivacyTrackingDomains must be an array of strings"))
        for key in ("NSPrivacyCollectedDataTypes", "NSPrivacyAccessedAPITypes"):
            if key in d and not (isinstance(d[key], list) and all(isinstance(x, dict) for x in d[key])):
                out.append((label, f"{key} must be an array of dictionaries"))
        if tracking is True and not domains:
            out.append((label, "NSPrivacyTracking is true but NSPrivacyTrackingDomains lists no domains"))
        if tracking is not True and isinstance(domains, list) and domains:
            out.append((label, "NSPrivacyTrackingDomains lists domains but NSPrivacyTracking is not true"))
    return out


_APP_ID_RX = re.compile(r"\bapplicationId\s*(?:=\s*)?[\"']([^\"'$+]+)[\"']")
_APP_ID_OK = re.compile(r"^[A-Za-z][A-Za-z0-9_]*(\.[A-Za-z][A-Za-z0-9_]*)+$")
_BUNDLE_OK = re.compile(r"^[A-Za-z0-9.\-]+$")


def android_application_id(p: Project, a: dict):
    """applicationId: at least two segments, each starting with a letter, characters [A-Za-z0-9_] only."""
    out = []
    for rel, text in p.sdk_sources:
        if not rel.replace("\\", "/").rsplit("/", 1)[-1] in ("build.gradle", "build.gradle.kts"):
            continue
        for m in _APP_ID_RX.finditer(text):
            if not _APP_ID_OK.match(m.group(1).strip()):
                out.append((rel, f"application ID {m.group(1).strip()!r} breaks the naming rules"))
    return out


def apple_bundle_id_format(p: Project, a: dict):
    """CFBundleIdentifier: only letters, digits, hyphens and periods."""
    out = []
    for label, d in p.plists:
        v = d.get("CFBundleIdentifier")
        if label in p.synthetic_plists or not isinstance(v, str) or "$" in v:
            continue
        if not _BUNDLE_OK.match(v.strip()):
            out.append((label, f"bundle ID {v.strip()!r} has characters other than letters, digits, hyphens and periods"))
    return out


_REL_BLOCK = re.compile(r"""(?:\brelease\b|(?:getByName|named|create|maybeCreate)\(\s*["']release["']\s*\))\s*(?:\{|\bconfigure\s*\{)""")


def android_gradle_release_debuggable(p: Project, a: dict):
    """A release build type that sets debuggable (Groovy `debuggable true`, Kotlin `isDebuggable = true`)."""
    out = []
    for rel, text in p.sdk_sources:
        if rel.replace("\\", "/").rsplit("/", 1)[-1] not in ("build.gradle", "build.gradle.kts"):
            continue
        for m in _REL_BLOCK.finditer(text):
            depth, i = 1, m.end()
            while i < len(text) and depth:
                depth += (text[i] == "{") - (text[i] == "}")
                i += 1
            if re.search(r"\b(?:is)?[dD]ebuggable\s*(?:=\s*)?true\b", text[m.end():i]):
                out.append((rel, "the release build type is debuggable"))
    return out


_VALID_FGS = {"camera", "connectedDevice", "dataSync", "health", "location", "mediaPlayback", "mediaProjection",
              "microphone", "phoneCall", "remoteMessaging", "shortService", "specialUse", "systemExempted"}
_FGS_PERMISSION = {"camera": "FOREGROUND_SERVICE_CAMERA", "connectedDevice": "FOREGROUND_SERVICE_CONNECTED_DEVICE",
                   "dataSync": "FOREGROUND_SERVICE_DATA_SYNC", "health": "FOREGROUND_SERVICE_HEALTH",
                   "location": "FOREGROUND_SERVICE_LOCATION", "mediaPlayback": "FOREGROUND_SERVICE_MEDIA_PLAYBACK",
                   "mediaProjection": "FOREGROUND_SERVICE_MEDIA_PROJECTION", "microphone": "FOREGROUND_SERVICE_MICROPHONE",
                   "phoneCall": "FOREGROUND_SERVICE_PHONE_CALL", "remoteMessaging": "FOREGROUND_SERVICE_REMOTE_MESSAGING",
                   "specialUse": "FOREGROUND_SERVICE_SPECIAL_USE", "systemExempted": "FOREGROUND_SERVICE_SYSTEM_EXEMPTED"}


def _fgs_types(p: Project):
    from .checks import ANDROID, _manifest_roots
    for label, root in _manifest_roots(p):
        for svc in root.iter("service"):
            t = svc.get(ANDROID + "foregroundServiceType")
            if t:
                yield label, svc.get(ANDROID + "name", "?"), [x.strip() for x in t.split("|") if x.strip()]


def android_fgs_type_invalid(p: Project, a: dict):
    """Declared foregroundServiceType values must be ones Android 14 defines."""
    return [(label, f"service {name}: '{t}' is not a foreground service type")
            for label, name, types in _fgs_types(p) for t in types if t not in _VALID_FGS and "@" not in t]


def android_fgs_type_permission(p: Project, a: dict):
    """Android 14: each foreground service type needs its FOREGROUND_SERVICE_<TYPE> permission in the manifest."""
    declared = _declared_permissions(p)
    return [(label, f"service {name} declares type '{t}' but the manifest lacks {_FGS_PERMISSION[t]}")
            for label, name, types in _fgs_types(p) for t in types
            if t in _FGS_PERMISSION and _FGS_PERMISSION[t] not in declared]


def android_version_code(p: Project, a: dict):
    """versionCode must be a positive integer no greater than 2100000000 (Google Play's maximum)."""
    out = []
    for rel, text in p.sdk_sources:
        if rel.replace("\\", "/").rsplit("/", 1)[-1] not in ("build.gradle", "build.gradle.kts"):
            continue
        for m in re.finditer(r"\bversionCode\s*(?:=\s*)?(-?\d+)\b", text):
            v = int(m.group(1))
            if v <= 0 or v > 2100000000:
                out.append((rel, f"versionCode {v} is outside 1 to 2100000000"))
    return out


def apple_version_format(p: Project, a: dict):
    """CFBundleShortVersionString: up to three period-separated integers; CFBundleVersion: period-separated integers."""
    out = []
    for label, d in p.plists:
        if label in p.synthetic_plists:
            continue
        sv, bv = d.get("CFBundleShortVersionString"), d.get("CFBundleVersion")
        if isinstance(sv, str) and "$" not in sv and sv != "localized" \
                and not re.fullmatch(r"\d+(\.\d+){0,2}", sv.strip()):
            out.append((label, f"CFBundleShortVersionString {sv.strip()!r} must be up to three period-separated integers"))
        if isinstance(bv, str) and "$" not in bv and bv != "localized" and not re.fullmatch(r"\d+(\.\d+)*", bv.strip()):
            out.append((label, f"CFBundleVersion {bv.strip()!r} must be period-separated integers"))
    return out


def apple_release_notes_limit(p: Project, a: dict):
    out = []
    for f in p.listing_files:
        if f.name == "release_notes.txt" and not _is_android_listing(f.relative_to(p.root)):
            n = len(f.read_text(encoding="utf-8", errors="ignore").rstrip("\n"))
            if n > a["max"]:
                out.append((f.relative_to(p.root).as_posix(), f"{n} characters, limit {a['max']}"))
    return out


def _play_images(p: Project, stem: str):
    return [f for f in p.listing_images if f.stem.lower() == stem and _is_android_listing(f.relative_to(p.root))]


def play_icon(p: Project, a: dict):
    """Play app icon: 32-bit PNG with alpha, 512 x 512 px, at most 1024 KB."""
    from .media import png_format
    out = []
    for f in _play_images(p, "icon"):
        rel, fmt, size = f.relative_to(p.root).as_posix(), png_format(f), image_size(f)
        if fmt is None:
            out.append((rel, "the icon must be a PNG"))
            continue
        if size and size != (512, 512):
            out.append((rel, f"{size[0]}x{size[1]}: the icon must be 512 x 512 px"))
        if fmt[0] != 6 or fmt[1] != 8:
            out.append((rel, "the icon must be a 32-bit PNG with an alpha channel"))
        if f.stat().st_size > 1024 * 1024:
            out.append((rel, "the icon is larger than 1024 KB"))
    return out


def play_feature_graphic_size(p: Project, a: dict):
    return [(f.relative_to(p.root).as_posix(), f"{s[0]}x{s[1]}: the feature graphic must be 1024 x 500 px")
            for f in _play_images(p, "featuregraphic") for s in [image_size(f)] if s and s != (1024, 500)]


def play_feature_graphic_alpha(p: Project, a: dict):
    from .media import has_alpha
    return [(f.relative_to(p.root).as_posix(), "the feature graphic must be a JPEG or a 24-bit PNG without alpha")
            for f in _play_images(p, "featuregraphic") if has_alpha(f)]


def play_feature_graphic_missing(p: Project, a: dict):
    """Play requires a feature graphic. Only judged when the project keeps Play listing images (an icon or screenshots)."""
    have_images = any(_is_android_listing(f.relative_to(p.root)) for f in p.listing_images + p.screenshots)
    if have_images and not _play_images(p, "featuregraphic"):
        return [("(project)", "the Play listing images have no featureGraphic")]
    return []


def play_required_text(p: Project, a: dict):
    """Play requires a title, a short description and a full description in the default language.

    Only a default-language folder (en-US, en-GB or en) is judged: other translations may legitimately fall back."""
    locales: dict = {}
    for f in p.listing_files:
        rel = f.relative_to(p.root)
        if _is_android_listing(rel) and f.parent.name in ("en-US", "en-GB", "en") \
                and f.name in ("title.txt", "short_description.txt", "full_description.txt"):
            locales.setdefault(f.parent, {})[f.name] = f.read_text(encoding="utf-8", errors="ignore").strip()
    out = []
    for d, files in locales.items():
        for name in ("title.txt", "short_description.txt", "full_description.txt"):
            if not files.get(name):
                out.append((d.relative_to(p.root).as_posix(), f"{name} is missing or empty"))
    return out


def _apple_default_keywords(p: Project):
    """(folder, keyword list or None) for the default-language Apple metadata folder, when the project keeps one."""
    out = []
    for f in p.listing_files:
        rel = f.relative_to(p.root)
        if not _is_android_listing(rel) and f.parent.name in ("en-US", "en-GB", "en", "default") and f.name == "name.txt":
            kw = f.parent / "keywords.txt"
            out.append((f.parent, kw.read_text(encoding="utf-8", errors="ignore") if kw.exists() else None))
    return out


def apple_keywords_present(p: Project, a: dict):
    return [(d.relative_to(p.root).as_posix(), "keywords.txt is missing or empty (keywords are required)")
            for d, kw in _apple_default_keywords(p) if kw is None or not kw.strip()]


def apple_keyword_length(p: Project, a: dict):
    out = []
    for d, kw in _apple_default_keywords(p):
        short = [k.strip() for k in (kw or "").split(",") if k.strip() and len(k.strip()) <= 2]
        if short:
            out.append((d.relative_to(p.root).as_posix(), f"keywords of two characters or fewer: {', '.join(short[:5])}"))
    return out


def placeholder_content(p: Project, a: dict):
    """Placeholder text left in store listing files (App Review 2.1 asks for it to be scrubbed).

    App resources are not searched: design-time text (tools:text, storyboards, demos, storybooks) is common in
    shipped apps' source and would drown the signal."""
    out = []
    rx = re.compile(a["pattern"])
    for f in p.listing_files:
        t = f.read_text(encoding="utf-8", errors="ignore")
        if rx.search(t) or re.search(r"(?im)^\s*(todo|tbd|fixme)\b", t):
            out.append((f.relative_to(p.root).as_posix(), "store listing text contains placeholder text"))
    return out


def apple_pay_entitlement(p: Project, a: dict):
    """Apple Pay code needs the merchant-ID entitlement; the missing-entitlement case is statically decidable."""
    if not p.has_ios_project and not p.plists:
        return []
    hits = p.find_in_files(a["pattern"], NATIVE_IOS, limit=1, skip_platform_dirs=True)
    if not hits:
        return []
    if any(a["entitlement"] in d for _, d in p.entitlements):
        return []
    where = "no .entitlements file" if not p.entitlements else f"no {a['entitlement']} in the entitlements"
    return [(hits[0], f"Apple Pay code found but {where}")]


_LOCAL = re.compile(r"^https?://(?:localhost|127\.|10\.|192\.168\.|172\.(?:1[6-9]|2\d|3[01])\.|[^/]*\.local\b)", re.I)


def both_remote_web_content(p: Project, a: dict):
    """Apps whose main content is a remote website: Apple 4.2 / 4.2.2 and Google Play's Spam policy (web views)."""
    out = []
    for name, text, lock in p.texts:
        base = name.replace("\\", "/").rsplit("/", 1)[-1].lower()
        if re.fullmatch(r"capacitor\.config\.(json|ts|js)", base):
            m = re.search(r"server['\"]?\s*:\s*\{[^}]*?url['\"]?\s*:\s*['\"](https?://[^'\"]+)", text, re.S)
            if m and not _LOCAL.match(m.group(1)):
                out.append((name, f"Capacitor loads a remote site as the app: {m.group(1)[:60]}"))
        elif base == "config.xml":
            m = re.search(r"<content\s+[^>]*src\s*=\s*['\"](https?://[^'\"]+)", text)
            if m and not _LOCAL.match(m.group(1)):
                out.append((name, f"Cordova content src is a remote site: {m.group(1)[:60]}"))
    if not out:
        acts = 0
        for _, root in _manifest_roots(p):
            app = root.find("application")
            acts += len([x for x in (app if app is not None else []) if x.tag == "activity"
                         and x.get(TOOLS + "node") != "remove"])
        if acts == 1:
            hit = p.find_in_files(a["load_url"], (".kt", ".java"), 1)
            if hit:
                out.append((hit[0], "the app's only activity loads a remote website in a web view"))
    return out


def play_webview_js_interface(p: Project, a: dict):
    if not p.has_android:
        return []
    return [(h, "exposes an object to web content with addJavascriptInterface")
            for h in p.find_in_files(a["pattern"], (".kt", ".java"), 3)]


CHECKS_EXTRA = {f.__name__: f for f in (
    apple_ads_in_extensions, apple_health_data_ads, both_kids_third_party_sdks, apple_vpn_app,
    apple_screen_recording_consent, both_remote_web_content, play_webview_js_interface,
    apple_required_reason_api, apple_third_party_sdk_manifest, apple_private_api, apple_web_engine,
    apple_ipad_support, apple_iap_restore, ios_signal_note, apple_pay_entitlement, android_ads_combo, apple_ads_in_extensions_spm, placeholder_content, apple_privacy_manifest_consistency, android_application_id,
    apple_bundle_id_format, android_gradle_release_debuggable, android_fgs_type_invalid,
    android_fgs_type_permission, android_version_code, apple_version_format, apple_release_notes_limit, play_icon, play_feature_graphic_size,
    play_feature_graphic_alpha, play_feature_graphic_missing, play_required_text, apple_keywords_present,
    apple_keyword_length,
    apple_reason_codes_valid, apple_usage_string_quality, android_cleartext_config, play_screenshot_sizes,
    android_exported_missing, android_fgs_type_missing, android_release_debug_signing, ios_app_icon,
    ios_launch_screen, ios_deployment_target, ios_xcode_version, ios_push_entitlement, ios_background_modes,
    payments_without_iap, listing_limits, listing_screenshots, privacy_policy, ugc_without_moderation)}
