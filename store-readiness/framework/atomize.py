"""One-off migration: split the compound catalog items that have rules into atomic requirements.

Each atom is one testable sentence of the store's requirement with its own class:
  A automated   a deterministic rule decides it from what a normal scan is given (source project or built artifact)
  P partial     a rule decides part of the atom, or is a heuristic with a stated blind spot
  U unmapped    statically decidable in principle, no rule yet (a to-do list for real checks)
  N not_checkable  needs a person, the store console, a build or a running app (reason required)
A rule that only says "this policy area applies to your app" does not decide any condition, so the conditions are N.

Run from the repository root:  python framework/atomize.py
"""
import json
from pathlib import Path

CAT = Path(__file__).resolve().parent.parent / "storecheck" / "requirements.json"
CLASS = {"A": "automated", "P": "partial", "U": "unmapped", "N": "not_checkable"}

NOTE = "the rule only detects that this area applies; the condition itself is not tested"

# item id -> list of (atom text, class, [rules], reason)
ATOMS = {
 # ------------------------------------------------------------------ Apple: safety, performance, business
 "apple.guideline.1.2": [
  ("Apps with user-generated content provide a method for filtering objectionable material", "P", ["both.ugc_moderation"], "looks for filter code by name; cannot judge how good the filter is"),
  ("Apps with user-generated content provide a way to report offensive content with timely responses", "P", ["both.ugc_moderation"], "looks for report code by name; response time needs a person"),
  ("Apps with user-generated content let users block abusive users", "P", ["both.ugc_moderation"], "looks for block code by name"),
  ("Published contact information is easily accessible", "N", [], "needs the running app"),
 ],
 "apple.guideline.1.2.1": [
  ("Apps with creator content restricted by age identify age-restricted content", "N", [], "needs the running app"),
 ],
 "apple.guideline.1.3": [
  ("Kids Category apps do not include third-party analytics or advertising", "P", ["both.kids_third_party_sdks"], "detects known SDKs next to child-directed signals; the Kids Category itself is chosen in App Store Connect"),
  ("Kids Category apps do not link out of the app or offer purchases without a parental gate", "N", [], "needs the running app"),
 ],
 "apple.guideline.1.6": [
  ("Apps implement appropriate security measures for the user information they collect", "N", [], "judging 'appropriate' needs a security review; the transport settings checked by apple.ats are their own requirement"),
 ],
 "apple.guideline.2.3.3": [
  ("Screenshots use accepted sizes", "A", ["listing.apple_screenshots"], "checks the sizes of fastlane screenshot folders"),
  ("Screenshots show the app in use, not only title art or a login screen", "N", [], "needs a person"),
 ],
 "apple.guideline.2.3.6": [
  ("The age rating questions are answered honestly", "N", [], "answers live in App Store Connect; the tool only gives hints (rating_hints)"),
 ],
 "apple.guideline.2.3.7": [
  ("App name is at most 30 characters, subtitle at most 30, promotional text at most 170, description at most 4000, keywords at most 100 bytes", "A", ["listing.apple_text_limits"], "checks fastlane metadata files"),
  ("Metadata has no trademarks, pricing or misleading terms", "N", [], "needs a person"),
 ],
 "apple.guideline.2.4.1": [
  ("iPhone apps run on iPad where possible (device family setting)", "P", ["apple.ipad_support"], "reads the device family setting; 'where possible' is a judgment"),
  ("The app is usable on iPad when it claims support", "N", [], "needs the running app"),
 ],
 "apple.guideline.2.4.4": [
  ("Apps do not open Settings through private URL schemes", "A", ["apple.settings_deeplink"], ""),
  ("Apps do not suggest restarting the device or changing system settings unrelated to the app", "N", [], "needs a person"),
 ],
 "apple.guideline.2.5.1": [
  ("Apps do not link private frameworks", "P", ["apple.private_api"], "finds PrivateFrameworks paths only; frameworks linked by name need a list of private names, which Apple does not publish"),
  ("Apps do not call undocumented private API symbols", "N", [], "needs a list of private symbols, which Apple does not publish, and code analysis, which this tool does not do"),
 ],
 "apple.guideline.2.5.2": [
  ("Apps do not include libraries that download and run code changing the app's features", "P", ["apple.downloaded_code"], "detects known over-the-air update libraries; cannot tell what the downloaded code does"),
  ("Apps do not read or write data outside their container", "N", [], "needs code analysis, which this tool does not do"),
 ],
 "apple.guideline.2.5.4": [
  ("Background modes in Info.plist are used by the app", "P", ["apple.background_modes"], "detects declared modes with no matching code; libraries can use a mode without visible code"),
 ],
 "apple.guideline.2.5.6": [
  ("Apps that browse the web use the appropriate WebKit framework", "P", ["apple.web_engine"], "detects known alternative engines only"),
 ],
 "apple.guideline.2.5.11": [
  ("Apps sign up only for intents they can handle and users would expect", "N", [], NOTE),
  ("Intent vocabulary and phrases in the plist relate to the app", "N", [], NOTE),
 ],
 "apple.guideline.2.5.12": [
  ("Call and message blockers only block confirmed spam", "N", [], NOTE),
  ("Blocking features and list criteria are explained in marketing text", "N", [], NOTE),
  ("Data from call and message tools is not used for tracking, profiles or sale", "N", [], NOTE),
 ],
 "apple.guideline.2.5.14": [
  ("Apps request explicit consent and show a clear indication when recording the screen, camera, microphone or input", "P", ["apple.screen_recording_consent"], "detects screen recording code only; consent UI needs the running app"),
 ],
 "apple.guideline.2.5.17": [
  ("Matter apps use Apple's support framework to start pairing", "N", [], NOTE),
  ("Matter components other than Apple's SDK are certified by the Connectivity Standards Alliance", "N", [], NOTE),
 ],
 "apple.guideline.2.5.18": [
  ("Display advertising is not placed in extensions (CocoaPods targets)", "P", ["apple.ads_in_extensions"], "reads Podfile targets; ad SDKs are identified by a name list, so unlisted ones are missed"),
  ("Display advertising is not placed in extensions (Swift Package Manager targets)", "P", ["apple.ads_in_extensions_spm"], "reads package product dependencies of extension targets; ad SDKs are identified by a name list"),
  ("Display advertising is not placed in extensions (Carthage, manual frameworks)", "N", [], "linked frameworks are build output; needs the built app"),
  ("Display advertising is limited to the main binary and does not run in App Clips or widgets", "N", [], "needs the running app"),
 ],
 "apple.guideline.3.1.1": [
  ("Digital content and features are unlocked with in-app purchase, not other payment methods", "P", ["both.payments_iap"], "detects payment SDKs without in-app purchase code"),
  ("Apps with in-app purchases provide a way to restore them", "P", ["apple.iap_restore"], "in-app purchase code is detected by text signals"),
  ("Apps do not use their own mechanisms to unlock content such as license keys or QR codes", "N", [], "needs the running app"),
 ],
 "apple.guideline.3.1.2": [
  ("Auto-renewable subscriptions last at least seven days", "N", [], NOTE + "; periods are set in App Store Connect"),
  ("Subscriptions provide ongoing value and work on all the user's devices", "N", [], NOTE),
 ],
 "apple.guideline.3.1.5": [
  ("Cryptocurrency wallets are offered by an organization developer", "N", [], NOTE),
  ("Apps do not mine cryptocurrency on the device", "N", [], NOTE),
  ("Exchanges and offerings meet licensing rules", "N", [], NOTE),
 ],
 "apple.guideline.4.2": [
  ("Apps are not primarily a website wrapper (Capacitor, Cordova, single web view)", "P", ["both.remote_web_content"], "detects three common wrapper shapes (Capacitor, Cordova, single-activity web view); other wrappers are missed"),
  ("Apps provide lasting entertainment value or utility beyond a web clipping", "N", [], "needs a person"),
 ],
 "apple.guideline.4.2.1": [
  ("ARKit apps provide rich, integrated augmented reality experiences", "N", [], NOTE),
 ],
 "apple.guideline.4.2.2": [
  ("Apps are not primarily marketing materials, web clippings or a collection of links", "P", ["both.remote_web_content"], "detects wrapper shapes only"),
 ],
 "apple.guideline.4.2.6": [
  ("Apps built from a commercialized template are submitted by the content provider", "N", [], NOTE),
 ],
 "apple.guideline.4.2.7": [
  ("Remote desktop clients connect only to a user-owned computer on the local network", "N", [], NOTE),
  ("Remote desktop clients show no storefront and offer no purchases outside in-app purchase", "N", [], NOTE),
 ],
 "apple.guideline.4.4": [
  ("Extensions comply with the App Extension Programming Guide", "N", [], NOTE),
  ("Extensions are disclosed accurately in marketing text and contain no marketing, advertising or purchases", "N", [], NOTE),
 ],
 "apple.guideline.4.4.1": [
  ("Keyboard extensions provide input, a next-keyboard control and work without full access", "N", [], NOTE),
  ("Keyboard extensions do not launch other apps or repurpose keys", "N", [], NOTE),
 ],
 "apple.guideline.4.4.2": [
  ("Safari extensions run on the current Safari and do not interfere with its UI or include misleading code", "N", [], NOTE),
 ],
 "apple.guideline.4.5.2": [
  ("Apps using the media library or MusicKit declare a usage description", "P", ["apple.usage_strings"], "text-signal detection of what the app does; apps that use the feature through unlisted libraries are missed"),
  ("Apple Music playback is user-initiated and the app does not monetize access to Apple Music", "N", [], "needs the running app"),
 ],
 "apple.guideline.4.5.3": [
  ("Apple services are not used to spam, phish or send unsolicited messages", "N", [], NOTE),
  ("Player IDs and aliases are not reverse looked-up or harvested", "N", [], NOTE),
 ],
 "apple.guideline.4.5.4": [
  ("Push notifications are not required for the app to function", "N", [], NOTE),
  ("Push notifications are not used for promotions without opt-in and an opt-out", "N", [], NOTE),
 ],
 "apple.guideline.4.5.5": [
  ("Game Center Player IDs are used as the Game Center terms allow and are not displayed", "N", [], NOTE),
 ],
 "apple.guideline.4.7": [
  ("Apps that host mini apps, games, plug-ins or emulators meet the conditions in 4.7.1 to 4.7.5", "N", [], NOTE),
 ],
 "apple.guideline.4.8": [
  ("Apps with third-party sign-in also offer an equivalent privacy-focused login such as Sign in with Apple", "P", ["apple.sign_in_with_apple"], "detects third-party login SDKs without Sign in with Apple; exemptions need a person"),
 ],
 "apple.guideline.4.9": [
  ("Apple Pay apps show all material purchase information before the sale and use Apple Pay branding correctly", "N", [], "needs the running app"),
 ],
 "apple.apple_pay_entitlement": [
  ("Apps that use Apple Pay have the merchant IDs entitlement", "P", ["apple.apple_pay_entitlement"], "Apple Pay code is detected by API names in text; Apple's entitlement documentation is the source"),
 ],
 "apple.guideline.2.1": [
  ("Placeholder text, empty websites and other temporary content are scrubbed before submission", "P", ["both.placeholder_content"], "finds lorem ipsum and TODO placeholders in store listing files only (design-time text in app resources is too common to search); empty websites and other temporary content need a person"),
  ("The app was tested on-device and includes demo account details if it has a login", "N", [], "needs the running app and the console"),
 ],
 "apple.guideline.2.3.12": [
  ("The What's New text is at most 4000 characters", "A", ["listing.apple_release_notes"], "fastlane release_notes.txt"),
  ("What's New clearly describes new features and product changes", "N", [], "needs a person"),
 ],
 "apple.guideline.2.5.5": [
  ("Apps are fully functional on IPv6-only networks", "P", ["apple.ipv4_only"], "finds IPv4 address literals and IPv4-only APIs; real IPv6-only behavior needs runtime testing"),
 ],
 # ------------------------------------------------------------------ Apple: privacy
 "apple.guideline.5.1.1": [
  ("Apps that use a protected resource declare a purpose string for it", "P", ["apple.usage_strings"], "text-signal detection of what the app does; apps that use the feature through unlisted libraries are missed"),
  ("Purpose strings are specific, not empty or placeholders", "A", ["apple.usage_string_quality"], "flags empty, short and placeholder strings; whether a string is clear and complete needs a person"),
  ("Apps with data collection link a privacy policy", "P", ["both.privacy_policy"], "finds a link in code, config and listing files; cannot see the store console field"),
  ("Apps that allow account creation also allow account deletion", "P", ["apple.account_deletion"], "heuristic on sign-up code without deletion code"),
  ("Apps collect only data relevant to the app and let users opt out", "N", [], "needs a person"),
 ],
 "apple.guideline.5.1.2": [
  ("Apps do not track users without permission through App Tracking Transparency", "P", ["privacy_draft.tracking"], "flags likely tracking SDKs in the privacy draft; the tracking prompt itself is not checked"),
 ],
 "apple.guideline.5.1.3": [
  ("Health data from health APIs is not used for advertising or data mining", "P", ["apple.health_data_ads"], "detects health APIs next to an ad SDK; cannot see what data reaches it"),
 ],
 "apple.guideline.5.1.4": [
  ("Apps for kids do not include third-party analytics or advertising", "P", ["both.kids_third_party_sdks"], "same detection as 1.3"),
 ],
 "apple.guideline.5.1.5": [
  ("Location services are used only when directly relevant and carry a purpose string", "P", ["apple.usage_strings"], "purpose string checked; relevance needs a person"),
 ],
 "apple.guideline.5.4": [
  ("VPN apps use NEVPNManager and are offered by organizations", "N", [], NOTE),
  ("VPN apps declare data collected before any purchase or use and do not sell it", "N", [], NOTE),
 ],
 "apple.guideline.5.5": [
  ("MDM apps request the capability from Apple and are offered by eligible organizations", "N", [], NOTE),
  ("MDM apps declare data collected on a screen before any purchase or use", "N", [], NOTE),
 ],
 # ------------------------------------------------------------------ Apple: technical requirements
 "apple.privacy_manifest": [
  ("The app includes a privacy manifest (PrivacyInfo.xcprivacy)", "A", ["apple.privacy_manifest"], ""),
 ],
 "apple.privacy_manifest_keys": [
  ("Privacy manifest keys have the documented types (NSPrivacyTracking is a Boolean, the domain and type lists are arrays)", "A", ["apple.privacy_manifest_consistency"], ""),
  ("When NSPrivacyTracking is true the tracking domains are listed, and domains are listed only when it is true", "A", ["apple.privacy_manifest_consistency"], ""),
 ],
 "apple.bundle_id": [
  ("The bundle ID contains only letters, digits, hyphens and periods", "A", ["apple.bundle_id_format"], ""),
 ],
 "google.version_code": [
  ("versionCode is a positive integer no greater than 2100000000", "A", ["play.version_code"], "literal values in Gradle files"),
 ],
 "google.application_id": [
  ("The application ID has at least two segments, each starting with a letter, with only letters, digits and underscores", "A", ["play.application_id"], "reads applicationId in Gradle files when it is a literal"),
 ],
 "apple.required_reason_api": [
  ("Required-reason APIs used by the app's own native code are declared with a reason in its privacy manifest", "P", ["apple.required_reason_api"], "finds API names by text search against Apple's official list; usage in libraries, other languages or generated code is missed"),
  ("Required-reason APIs used by third-party SDKs are covered by the SDK's manifest", "N", [], "needs the installed Pods or frameworks, which a source checkout does not contain"),
  ("Declared reason codes are valid for the API category", "A", ["apple.reason_codes"], "checks the manifest against Apple's reason list"),
 ],
 "apple.third_party_sdk_manifests": [
  ("Apps that use an SDK on Apple's list include the SDK's privacy manifest and signature", "P", ["apple.third_party_sdk_manifest"], "detects the SDK from dependency files; cannot see versions, manifests or signatures"),
 ],
 "apple.privacy_labels": [
  ("App Privacy answers match the data the app and its SDKs collect", "P", ["privacy_draft"], "draft only; the answers are entered in App Store Connect"),
 ],
 "apple.usage_strings": [
  ("Info.plist has a usage description for each protected resource the code uses", "P", ["apple.usage_strings"], "text-signal detection of what the app does; apps that use the feature through unlisted libraries are missed"),
 ],
 "apple.ats": [
  ("NSAllowsArbitraryLoads is not enabled without need", "A", ["apple.ats"], ""),
 ],
 "apple.export_compliance": [
  ("Info.plist declares ITSAppUsesNonExemptEncryption", "A", ["apple.export_compliance"], ""),
 ],
 "apple.version_keys": [
  ("Info.plist has CFBundleShortVersionString and CFBundleVersion", "A", ["apple.version_keys"], ""),
  ("The version strings have the documented format (digits and periods; at most three integers for the short version)", "A", ["apple.version_format"], "literal values only; build variables are not resolved"),
 ],
 "apple.app_icon": [
  ("The app icon set has a 1024x1024 image", "A", ["apple.app_icon"], "size only"),
  ("The icon has no transparency or rounded corners", "N", [], "the guideline pages read do not state this rule, so there is nothing to test it against"),
 ],
 "apple.launch_screen": [
  ("The app declares a launch screen", "A", ["apple.launch_screen"], ""),
 ],
 "apple.deployment_target": [
  ("The iOS deployment target is the supported minimum or higher", "A", ["apple.deployment_target"], ""),
 ],
 "apple.xcode_version": [
  ("Builds are made with the required Xcode version", "P", ["apple.xcode_version"], "only when the version appears in CI config"),
 ],
 "apple.push_entitlement": [
  ("Apps that use push notifications have the aps-environment entitlement", "P", ["apple.push_entitlement"], "push code is detected by text signals"),
 ],
 "apple.age_rating": [
  ("The age rating matches the app's content", "N", [], "answers live in App Store Connect; the tool only gives hints (rating_hints)"),
 ],
 "apple.screenshots": [
  ("Screenshots use accepted device sizes and counts", "A", ["listing.apple_screenshots"], "fastlane folders only"),
 ],
 "apple.metadata_limits": [
  ("Store text fields respect their length limits", "A", ["listing.apple_text_limits"], "fastlane folders only"),
 ],
 "apple.privacy_policy_url": [
  ("A privacy policy URL is provided", "P", ["both.privacy_policy"], "finds a link in code, config and listing files; cannot see the URL entered in App Store Connect"),
 ],
 # ------------------------------------------------------------------ Google Play
 "google.target_api": [
  ("The app targets the required API level or higher", "A", ["play.target_sdk", "play.target_sdk_unknown"], "source Gradle, version catalogs, Expo, Unity, Cordova and MAUI config, and built APK and AAB manifests"),
 ],
 "google.app_bundle": [
  ("New apps are published as Android App Bundles", "P", ["play.aab"], "checks that an AAB accompanies an APK; cannot see what is uploaded to the Play Console"),
 ],
 "google.page_size_16kb": [
  ("64-bit native libraries are aligned for 16 KB pages", "A", ["play.16kb"], "APK, AAB and repo Android libraries (arm64-v8a, x86_64)"),
 ],
 "google.exported": [
  ("Components with an intent filter in the app's own manifest declare android:exported", "A", ["play.exported_missing"], ""),
  ("Components merged in from libraries declare android:exported", "N", [], "needs the merged manifest; checked when a built APK or AAB is supplied"),
 ],
 "google.fgs_types": [
  ("Foreground services declare a foreground service type", "P", ["play.fgs_type"], "heuristic: cannot tell which services run in the foreground"),
  ("Declared foreground service types are ones Android defines", "A", ["play.fgs_type_invalid"], ""),
  ("Each declared foreground service type has its FOREGROUND_SERVICE permission", "A", ["play.fgs_type_permission"], "reads the project's manifests; permissions merged from libraries are not visible"),
 ],
 "google.signing": [
  ("Release builds are not signed with the debug key", "A", ["play.release_debug_signing"], "debug-key check on Gradle files"),
 ],
 "google.debuggable": [
  ("Release builds are not debuggable", "A", ["play.debuggable", "play.debuggable_gradle"], "manifest attribute and the release build type in Gradle"),
 ],
 "google.restricted_permissions": [
  ("Restricted permissions (SMS, call log, all files, background location and others) have a permitted use", "P", ["play.sensitive_permissions"], "flags the permissions; the permitted-use declaration is made in Play Console"),
 ],
 "google.data_safety": [
  ("The Data safety form matches the data the app and its SDKs collect", "P", ["privacy_draft"], "draft only; the form is filled in Play Console"),
 ],
 "google.privacy_policy": [
  ("A privacy policy link is provided", "P", ["both.privacy_policy"], "finds a link in code, config and listing files; cannot see the Play Console field"),
 ],
 "google.account_deletion": [
  ("Apps that allow account creation provide in-app and web account deletion", "P", ["play.account_deletion"], "heuristic on sign-up code without deletion code"),
 ],
 "google.payments": [
  ("Digital goods use Google Play Billing", "P", ["both.payments_iap"], "detects payment SDKs without billing code"),
 ],
 "google.ugc": [
  ("Apps with user-generated content have moderation, reporting and blocking", "P", ["both.ugc_moderation"], "looks for moderation code by name"),
 ],
 "google.listing_text": [
  ("Title, short description and full description respect their limits", "A", ["listing.play_text_limits"], "fastlane and F-Droid metadata files"),
 ],
 "apple.listing_keywords": [
  ("Keywords are provided", "A", ["listing.apple_keywords_present"], "judged only when the project keeps a default-language Apple metadata folder"),
  ("Each keyword is longer than two characters", "A", ["listing.apple_keyword_length"], "fastlane keywords.txt"),
 ],
 "google.listing_images": [
  ("The app icon is a 32-bit PNG with alpha, 512 x 512 px, at most 1024 KB", "A", ["listing.play_icon"], "fastlane and F-Droid image folders"),
  ("The feature graphic is 1024 x 500 px", "A", ["listing.play_feature_size"], "fastlane and F-Droid image folders"),
  ("The feature graphic is a JPEG or 24-bit PNG without alpha", "A", ["listing.play_feature_alpha"], "fastlane and F-Droid image folders"),
  ("A feature graphic is provided", "A", ["listing.play_feature_missing"], "judged only when the project keeps other Play listing images"),
 ],
 "google.listing_required_text": [
  ("A title, short description and full description are provided for each listing language", "A", ["listing.play_required_text"], "fastlane and F-Droid metadata files"),
 ],
 "google.listing_screenshots": [
  ("The listing has two to eight phone screenshots", "A", ["listing.play_screenshots"], "count"),
  ("Phone screenshots are PNG or JPEG, up to 8 MB, each side 320 to 3,840 px", "A", ["listing.play_screenshot_sizes"], "fastlane and F-Droid screenshot folders"),
 ],
 "google.content_rating": [
  ("The content rating questionnaire is answered honestly", "N", [], "answers live in Play Console; the tool only gives hints (rating_hints)"),
 ],
 "google.cleartext": [
  ("The app does not allow cleartext traffic by default", "A", ["play.cleartext"], "manifest attribute, including a Gradle manifest placeholder that resolves to a literal"),
  ("A network security config does not allow cleartext for every domain", "A", ["play.cleartext_config"], "base-config attribute"),
 ],
 "google.ads": [
  ("Location permission is not requested solely for ads", "P", ["play.ads_location_only"], "ad SDK plus declared location permission plus no location code found by name"),
  ("Apps do not monetize the lock screen with ads", "P", ["play.ads_lockscreen"], "ad SDK next to lock-screen code"),
  ("Ads are shown only inside the app serving them (no overlays)", "P", ["play.ads_overlay"], "ad SDK next to the overlay permission"),
  ("The advertising ID is not linked to persistent device identifiers", "P", ["play.ads_persistent_ids"], "ad SDK next to identifier reads"),
  ("The advertising ID opt-out is verified on each access", "P", ["play.aaid_opt_out"], "text search for the advertising ID call without any opt-out check anywhere in the project"),
  ("Ads are appropriate for the content rating, not deceptive and not disruptive", "N", [], "needs the running app"),
 ],
 "google.families": [
  ("Apps that target children include only certified ad SDKs", "P", ["both.kids_third_party_sdks"], "detects known SDKs next to child-directed signals; certification is not checked"),
 ],
 "google.sdk_policy": [
  ("Persistent device identifiers are not linked to other personal data or resettable identifiers", "P", ["play.persistent_device_ids"], "flags reads of IMEI, IMSI and SIM serial; whether they are linked to other data needs a person"),
  ("Included SDKs do not sell data or collect it without disclosure", "N", [], "needs the Play SDK Index and vendor disclosures"),
 ],
 "google.spam_min_functionality": [
  ("Apps are not thin wrappers around a website", "P", ["both.remote_web_content"], "detects three common wrapper shapes; other wrappers are missed"),
  ("Apps are not repetitive or spam content", "N", [], "needs a person"),
 ],
 "google.webview_js_interface": [
  ("WebViews with a JavaScript interface do not load untrusted content", "P", ["play.webview_js_interface"], "detects addJavascriptInterface; whether the content is trusted needs a person"),
 ],
}


# Atoms that restate another atom's check (the store says it twice: in a guideline and in a technical page). The
# duplicate is kept for traceability but not counted, so one check is not scored twice.
DUPLICATES = {
    "apple.guideline.2.3.3#1": "apple.screenshots#1",
    "apple.guideline.2.3.7#1": "apple.metadata_limits#1",
    "apple.guideline.5.1.1#1": "apple.usage_strings#1",
    "apple.guideline.4.5.2#1": "apple.usage_strings#1",
    "apple.guideline.5.1.5#1": "apple.usage_strings#1",
    "apple.guideline.5.1.1#3": "apple.privacy_policy_url#1",
    "apple.guideline.5.1.4#1": "apple.guideline.1.3#1",
}
# Items removed because the cited page is not a store requirement (audit 2026-11-28).
REMOVE_ITEMS = {
    "google.cleartext": "cites Android's application-element reference; cleartext traffic is a security recommendation, not a Google Play requirement (the rules stay as advisories)",
}

NEW_ITEMS = [
    ("apple.listing_keywords", "App Store keywords", "apple",
     "https://developer.apple.com/help/app-store-connect/reference/app-information/platform-version-information"),
    ("google.listing_images", "App icon and feature graphic", "google", "https://support.google.com/googleplay/android-developer/answer/9866151"),
    ("google.listing_required_text", "Required listing text", "google", "https://support.google.com/googleplay/android-developer/answer/9866151"),
    ("google.version_code", "versionCode range", "google", "https://developer.android.com/studio/publish/versioning"),
    ("apple.privacy_manifest_keys", "Privacy manifest key types and tracking declaration", "apple",
     "https://developer.apple.com/documentation/bundleresources/app-privacy-configuration/nsprivacytracking"),
    ("apple.bundle_id", "Bundle ID format", "apple",
     "https://developer.apple.com/documentation/bundleresources/information-property-list/cfbundleidentifier"),
    ("apple.apple_pay_entitlement", "Apple Pay merchant IDs entitlement", "apple",
     "https://developer.apple.com/documentation/bundleresources/entitlements/com.apple.developer.in-app-payments"),
    ("google.application_id", "Application ID naming rules", "google",
     "https://developer.android.com/build/configure-app-module"),
]


def main():
    d = json.loads(CAT.read_text(encoding="utf-8"))
    by_id = {i["id"]: i for i in d["items"]}
    for iid, title, store, src in NEW_ITEMS:
        if iid not in by_id:
            it = {"id": iid, "store": store, "source": src, "title": title, "class": "partial", "rules": [], "reason": ""}
            d["items"].append(it)
            by_id[iid] = it
    missing = [k for k in ATOMS if k not in by_id and k not in REMOVE_ITEMS]
    if missing:
        raise SystemExit(f"unknown catalog ids: {missing}")
    d["items"] = [i for i in d["items"] if i["id"] not in REMOVE_ITEMS]
    by_id = {i["id"]: i for i in d["items"]}
    for iid, atoms in ATOMS.items():
        if iid in REMOVE_ITEMS:
            continue
        it = by_id[iid]
        it["atoms"] = []
        classes = {x[1] for x in atoms}
        for n, (text, cls, rules, reason) in enumerate(atoms, 1):
            a = {"id": f"{iid}#{n}", "text": text, "class": CLASS[cls], "rules": rules}
            if reason:
                a["reason"] = reason
            if a["id"] in DUPLICATES:
                a["duplicate_of"] = DUPLICATES[a["id"]]
            if cls == "N" and not reason:
                raise SystemExit(f"{a['id']}: not_checkable needs a reason")
            it["atoms"].append(a)
    for it in d["items"]:
        if it.get("atoms") and not it["rules"]:
            it["rules"] = sorted({r for a in it["atoms"] for r in a["rules"]})
            if it["rules"]:
                it["class"] = "partial"
                it["reason"] = "split into atoms; see each atom"
    CAT.write_text(json.dumps(d, indent=1, ensure_ascii=False), encoding="utf-8")
    left = [i["id"] for i in d["items"] if i["class"] in ("partial", "automated") and "atoms" not in i]
    print("atomized", len(ATOMS), "items; with rules but not atomized:", left)


if __name__ == "__main__":
    main()
