"""Exercise generated Android setup, device validation and safe cleanup without SDK installs."""

from contextlib import redirect_stdout
import io
import os
from pathlib import Path
import subprocess
import tempfile
import unittest
import xml.etree.ElementTree as ET

from biucingcli.cli import main


class AndroidEnvironmentTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.root = Path(self.tmp.name)
        with redirect_stdout(io.StringIO()):
            main(
                [
                    "create",
                    "android",
                    "demo",
                    "--package-name",
                    "com.example.demo",
                    "--output-dir",
                    str(self.root),
                    "--non-interactive",
                ]
            )
        self.project = self.root / "demo"
        self.sdk = self.root / "sdk with spaces"
        self.jdk = self.root / "jdk"
        self.script(self.jdk / "bin/java", "#!/bin/sh\necho 'openjdk version \"17.0.2\"' >&2\n")
        self.script(self.jdk / "bin/javac", "#!/bin/sh\nexit 0\n")
        for name in (
            "platform-tools/adb",
            "platforms/android-35/android.jar",
            "build-tools/34.0.0/aapt2",
            "ndk/28.2.13676358/source.properties",
            "cmake/3.22.1/bin/cmake",
        ):
            self.script(self.sdk / name, "#!/bin/sh\nexit 0\n")
        self.env = dict(
            os.environ,
            JAVA_HOME=str(self.jdk),
            ANDROID_HOME=str(self.sdk),
            ANDROID_SDK_ROOT=str(self.sdk),
        )
        self.env.pop("ANDROID_SERIAL", None)

    def script(self, path, content):
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(content)
        path.chmod(0o755)

    def run_env(self, *args, env=None):
        return subprocess.run(
            [str(self.project / "scripts/android-env"), *args],
            cwd=self.project,
            env=env or self.env,
            capture_output=True,
            text=True,
        )

    def test_setup_preserves_signing_and_matches_ide_and_cli(self):
        local = self.project / "local.properties"
        local.write_text("biucing.release.keyAlias=keep-me\n")
        idea = self.project / ".idea/gradle.xml"
        idea.parent.mkdir()
        idea.write_text(
            '<project version="4"><component name="GradleSettings">'
            '<option name="linkedExternalProjectsSettings"><GradleProjectSettings>'
            '<option name="externalProjectPath" value="/other/project"/>'
            '<option name="gradleJvm" value="keep-jdk"/>'
            "</GradleProjectSettings></option></component></project>"
        )
        result = self.run_env("setup")
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertIn("biucing.release.keyAlias=keep-me", local.read_text())
        self.assertEqual(self.run_env("doctor").returncode, 0)
        tree = ET.parse(self.project / ".idea/gradle.xml")
        self.assertEqual(
            tree.findall(".//option[@name='gradleJvm']")[-1].get("value"), "#GRADLE_LOCAL_JAVA_HOME"
        )
        self.assertEqual(tree.findall(".//option[@name='gradleJvm']")[0].get("value"), "keep-jdk")
        self.script(
            self.project / "gradlew",
            '#!/bin/sh\nprintf "%s\\n" "$JAVA_HOME" "$ANDROID_HOME" "$GRADLE_USER_HOME"\n',
        )
        result = self.run_env("gradle", "help")
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertIn(str(self.project / ".gradle/user-home"), result.stdout)
        self.assertIn(str(self.sdk), result.stdout)
        self.assertEqual(self.run_env("setup").returncode, 0)
        self.assertEqual(local.read_text().count("sdk.dir="), 1)

    def test_missing_sdk_and_wrong_jdk_fail_before_setup(self):
        (self.sdk / "cmake/3.22.1/bin/cmake").unlink()
        result = self.run_env("setup")
        self.assertNotEqual(result.returncode, 0)
        self.assertIn("cmake;3.22.1", result.stderr)
        self.assertFalse((self.project / ".idea").exists())
        self.script(self.jdk / "bin/java", "#!/bin/sh\necho 'openjdk version \"11.0.1\"' >&2\n")
        self.assertIn("Expected JDK 17", self.run_env("doctor").stderr)

    def test_device_type_api_abi_and_ambiguity(self):
        self.script(
            self.sdk / "platform-tools/adb",
            """#!/bin/sh
if [ "$1" = devices ]; then printf 'List of devices attached\na\tdevice\n';
  [ "${MULTIPLE:-}" != yes ] || printf 'b\tdevice\n'; exit 0; fi
case "$5" in
ro.build.characteristics) echo "${DEVICE_KIND:-default}";;
ro.build.version.sdk) echo "${DEVICE_API:-35}";;
ro.product.cpu.abilist) echo "${DEVICE_ABI:-arm64-v8a}";;
esac
""",
        )
        for platform, kind in [("mobile", "default"), ("wear", "watch"), ("tv", "tv")]:
            result = self.run_env("device", platform, env=dict(self.env, DEVICE_KIND=kind))
            self.assertEqual(result.returncode, 0, result.stderr)
        self.assertIn("is mobile", self.run_env("device", "wear").stderr)
        self.assertIn(
            "below required",
            self.run_env("device", "mobile", env=dict(self.env, DEVICE_API="20")).stderr,
        )
        self.assertIn(
            "ABI is unsupported",
            self.run_env("device", "mobile", env=dict(self.env, DEVICE_ABI="x86")).stderr,
        )
        self.assertIn(
            "set ANDROID_SERIAL",
            self.run_env("device", "mobile", env=dict(self.env, MULTIPLE="yes")).stderr,
        )
        self.assertEqual(
            self.run_env(
                "device", "mobile", env=dict(self.env, MULTIPLE="yes", ANDROID_SERIAL="a")
            ).returncode,
            0,
        )
        self.assertIn(
            "offline or unauthorized",
            self.run_env("device", "mobile", env=dict(self.env, ANDROID_SERIAL="missing")).stderr,
        )

    def test_cleanup_rejects_symlinks_before_any_deletion(self):
        build = self.project / ".build"
        build.mkdir()
        keep = build / "keep"
        keep.touch()
        external = self.root / "outside"
        external.mkdir()
        (self.project / "app/build").symlink_to(external, target_is_directory=True)
        result = self.run_env("clean")
        self.assertNotEqual(result.returncode, 0)
        self.assertTrue(keep.exists())
        (self.project / "app/build").unlink()
        cache = self.project / ".gradle/user-home"
        (cache / "caches").mkdir(parents=True)
        (cache / "gradle.properties").write_text("keep=local-configuration\n")
        self.script(self.project / "gradlew", "#!/bin/sh\nexit 99\n")
        self.assertEqual(self.run_env("clean").returncode, 0)
        self.assertFalse(build.exists())
        self.assertFalse((cache / "caches").exists())
        self.assertTrue((cache / "gradle.properties").exists())

    def test_make_activates_once_and_keeps_missing_tools_actionable(self):
        binary = self.root / "bin"
        self.script(
            binary / "mise",
            """#!/bin/sh
if [ "$1" = ls ]; then [ "${MISSING:-}" != yes ] || echo 'java missing'; exit 0; fi
[ "$1" = exec ] || exit 9
shift; shift
export ACTIVE=yes
exec "$@"
""",
        )
        self.script(self.project / "scripts/doctor", '#!/bin/sh\n[ "$ACTIVE" = yes ]\n')
        env = dict(self.env, PATH=f"{binary}:/usr/bin:/bin")
        result = subprocess.run(
            ["make", "doctor"], cwd=self.project, env=env, capture_output=True, text=True
        )
        self.assertEqual(result.returncode, 0, result.stderr)
        result = subprocess.run(
            ["make", "doctor"],
            cwd=self.project,
            env=dict(env, MISSING="yes"),
            capture_output=True,
            text=True,
        )
        self.assertIn("tools-install", result.stderr)

    def test_build_restores_locked_components_before_gradle(self):
        self.script(self.project / "scripts/doctor", "#!/bin/sh\nexit 0\n")
        self.script(self.project / "scripts/verify-gradle-supply-chain", "#!/bin/sh\nexit 0\n")
        self.script(
            self.project / "scripts/components",
            '#!/usr/bin/env python3\nfrom pathlib import Path\nPath("resolved").touch()\n',
        )
        self.script(self.project / "scripts/android-env", "#!/bin/sh\ntest -f resolved\n")
        result = subprocess.run(
            ["make", "ANDROID_TOOLS_READY=1", "build"],
            cwd=self.project,
            env=self.env,
            capture_output=True,
            text=True,
        )
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertTrue((self.project / "resolved").exists())
