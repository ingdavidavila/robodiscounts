"""Adversarial probes written during the atom audit (2026-11-28): each requirement marked `automated` in the catalog
is tried with variants a real project uses. Expectations record what the tool does today, including the two known gaps."""
import tempfile
import unittest
from pathlib import Path

from storecheck.engine import scan

NS = 'xmlns:android="http://schemas.android.com/apk/res/android"'


def mk(files):
    d = Path(tempfile.mkdtemp())
    for n, c in files.items():
        f = d / n
        f.parent.mkdir(parents=True, exist_ok=True)
        f.write_text(c, encoding="utf-8")
    return d


def has(files, rule, store="both"):
    _, f = scan(str(mk(files)), store)
    rules = {rule} if isinstance(rule, str) else set(rule)
    return any(x.rule_id in rules for x in f)


def M(app=""):
    return f'<manifest {NS} package="a.b"><application {app}/></manifest>'


def PL(extra=""):
    return f'<?xml version="1.0"?><plist version="1.0"><dict><key>CFBundleIdentifier</key><string>a.b</string>{extra}</dict></plist>'


PBX = "GENERATE_INFOPLIST_FILE = YES;\nMARKETING_VERSION = 1.0;\nCURRENT_PROJECT_VERSION = 1;\nINFOPLIST_KEY_ITSAppUsesNonExemptEncryption = NO;\nINFOPLIST_KEY_UILaunchScreen_Generation = YES;\nIPHONEOS_DEPLOYMENT_TARGET = 16.0;\nINFOPLIST_KEY_CFBundleDisplayName = A;\n"


class AtomProbes(unittest.TestCase):
    def test_debuggable_manifest_attr(self):
        self.assertIs(has({"app/src/main/AndroidManifest.xml":M('android:debuggable="true"')},("play.debuggable", "play.debuggable_gradle")), True)

    def test_debuggable_groovy_release_buildtype(self):
        self.assertIs(has({"app/src/main/AndroidManifest.xml":M(),"app/build.gradle":'android { buildTypes { release { debuggable true } } }'},("play.debuggable", "play.debuggable_gradle")), True)

    def test_debuggable_kotlin_release_isdebuggable(self):
        self.assertIs(has({"app/src/main/AndroidManifest.xml":M(),"app/build.gradle.kts":'android { buildTypes { getByName("release") { isDebuggable = true } } }'},("play.debuggable", "play.debuggable_gradle")), True)

    def test_debuggable_debug_buildtype_only_no_flag(self):
        self.assertIs(has({"app/src/main/AndroidManifest.xml":M(),"app/build.gradle":'android { buildTypes { debug { debuggable true } } }'},("play.debuggable", "play.debuggable_gradle")), False)

    def test_signing_groovy_release_uses_debug(self):
        self.assertIs(has({"app/src/main/AndroidManifest.xml":M(),"app/build.gradle":'android { buildTypes { release { signingConfig signingConfigs.debug } } }'},"play.release_debug_signing"), True)

    def test_signing_kotlin_getbyname_debug(self):
        self.assertIs(has({"app/src/main/AndroidManifest.xml":M(),"app/build.gradle.kts":'android { buildTypes { release { signingConfig = signingConfigs.getByName("debug") } } }'},"play.release_debug_signing"), True)

    def test_signing_release_key_present(self):
        self.assertIs(has({"app/src/main/AndroidManifest.xml":M(),"app/build.gradle":'android { signingConfigs { release { storeFile file("k") } } buildTypes { release { signingConfig signingConfigs.release } } }'},"play.release_debug_signing"), False)

    def test_exported_activity_alias_with_filter(self):
        self.assertIs(has({"app/src/main/AndroidManifest.xml":f'<manifest {NS}><application><activity-alias android:name=".A" android:targetActivity=".M"><intent-filter><action android:name="x"/></intent-filter></activity-alias></application></manifest>'},"play.exported_missing"), True)

    def test_exported_receiver_with_filter(self):
        self.assertIs(has({"app/src/main/AndroidManifest.xml":f'<manifest {NS}><application><receiver android:name=".R"><intent-filter><action android:name="x"/></intent-filter></receiver></application></manifest>'},"play.exported_missing"), True)

    def test_exported_provider_without_exported(self):
        self.assertIs(has({"app/src/main/AndroidManifest.xml":f'<manifest {NS}><application><provider android:name=".P" android:authorities="a"/></application></manifest>'},"play.exported_missing"), False)

    def test_ats_arbitrary_loads_true(self):
        self.assertIs(has({"App/Info.plist":PL("<key>NSAppTransportSecurity</key><dict><key>NSAllowsArbitraryLoads</key><true/></dict>")},"apple.ats"), True)

    def test_ats_only_web_content_true(self):
        self.assertIs(has({"App/Info.plist":PL("<key>NSAppTransportSecurity</key><dict><key>NSAllowsArbitraryLoadsInWebContent</key><true/></dict>")},"apple.ats"), False)

    def test_generated_plist_export_key_via_build_setting_satisfied(self):
        self.assertIs(has({"A.xcodeproj/project.pbxproj":PBX},"apple.export_compliance","apple"), False)

    def test_generated_plist_launch_screen_via_build_setting_satisfied(self):
        self.assertIs(has({"A.xcodeproj/project.pbxproj":PBX},"apple.launch_screen","apple"), False)

    def test_generated_plist_versions_via_build_settings_satisfied(self):
        self.assertIs(has({"A.xcodeproj/project.pbxproj":PBX},"apple.version_keys","apple"), False)

    def test_generated_plist_export_key_missing_flagged(self):
        self.assertIs(has({"A.xcodeproj/project.pbxproj":PBX.replace("INFOPLIST_KEY_ITSAppUsesNonExemptEncryption = NO;\n","")},"apple.export_compliance","apple"), True)

    def test_privacy_manifest_present_in_subfolder(self):
        self.assertIs(has({"App/Info.plist":PL(),"Sources/PrivacyInfo.xcprivacy":PL()},"apple.privacy_manifest"), False)

    def test_privacy_manifest_absent(self):
        self.assertIs(has({"App/Info.plist":PL()},"apple.privacy_manifest"), True)

    def test_private_api_dlopen_path(self):
        self.assertIs(has({"App/Info.plist":PL(),"A.xcodeproj/project.pbxproj":"x","src/a.m":'dlopen("/System/Library/PrivateFrameworks/Foo.framework/Foo", 1);'},"apple.private_api","apple"), True)

    def test_private_api_loaded_by_name_via_nsbundle(self):
        self.assertIs(has({"App/Info.plist":PL(),"A.xcodeproj/project.pbxproj":"x","src/a.m":'[[NSBundle bundleWithPath:@"/System/Library/PrivateFrameworks/X.framework"] load];'},"apple.private_api","apple"), True)

    def test_private_api_framework_linked_via_framework_flag(self):
        # KNOWN GAP: frameworks linked by name need a list of private names Apple does not publish (atom is partial)
        self.assertIs(has({"App/Info.plist":PL(),"A.xcodeproj/project.pbxproj":'OTHER_LDFLAGS = "-framework MobileBluetooth";'},"apple.private_api","apple"), False)

    def test_cleartext_manifest_attr(self):
        self.assertIs(has({"app/src/main/AndroidManifest.xml":M('android:usesCleartextTraffic="true"')},"play.cleartext"), True)

    def test_cleartext_manifest_placeholder(self):
        # KNOWN GAP: a manifest placeholder that resolves to true is not followed (stated in the atom's reason)
        self.assertIs(has({"app/src/main/AndroidManifest.xml":M('android:usesCleartextTraffic="${cleartext}"'),"app/build.gradle":'android { defaultConfig { manifestPlaceholders = [cleartext: "true"] } }'},"play.cleartext"), False)

    def test_target_sdk_literal_low(self):
        self.assertIs(has({"app/src/main/AndroidManifest.xml":M(),"app/build.gradle":'android { defaultConfig { targetSdkVersion 30 } }'},"play.target_sdk"), True)

    def test_target_sdk_computed_unknown_reported(self):
        self.assertIs(has({"app/src/main/AndroidManifest.xml":M(),"app/build.gradle":'android { defaultConfig { targetSdkVersion rootProject.ext.t } }'},"play.target_sdk_unknown"), True)

    def test_ipad_iphone_only_flagged(self):
        self.assertIs(has({"App/Info.plist":PL(),"A.xcodeproj/project.pbxproj":"TARGETED_DEVICE_FAMILY = 1;\n"},"apple.ipad_support","apple"), True)


if __name__ == "__main__":
    unittest.main()
