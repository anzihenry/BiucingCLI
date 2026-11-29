"""Generated HarmonyOS environment, installation and device-result contracts."""

from contextlib import redirect_stdout
import io
import json
import os
from pathlib import Path
import signal
import subprocess
import sys
import tempfile
import time
import unittest

from biucingcli.cli import main


class HarmonyEnvironmentTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.root = Path(self.tmp.name).resolve()
        with redirect_stdout(io.StringIO()):
            main(
                [
                    "create",
                    "harmonyos",
                    "demo",
                    "--bundle-name",
                    "com.example.demo",
                    "--output-dir",
                    str(self.root),
                    "--non-interactive",
                ]
            )
        self.project = self.root / "demo"
        self.home = self.root / "DevEco with spaces.app"
        self.sdk = self.home / "Contents/sdk"
        self.bin = self.root / "bin"
        self.script(
            self.bin / "node",
            "#!"
            + sys.executable
            + '\nimport sys\nprint("v24.14.1") if "--version" in sys.argv else print(__file__)\n',
        )
        tools = self.home / "Contents/tools"
        self.script(tools / "ohpm/bin/ohpm", "#!/bin/sh\nexit 0\n")
        self.script(tools / "hvigor/bin/hvigorw", "#!/bin/sh\nexit 0\n")
        for path, data in [
            (tools / "ohpm/package.json", {"version": "26.0.0.630"}),
            (tools / "hvigor/hvigor-ohos-plugin/package.json", {"version": "6.26.8"}),
            (
                self.sdk / "default/openharmony/native/oh-uni-package.json",
                {"version": "26.0.0.105"},
            ),
        ]:
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_text(json.dumps(data))
        native = self.sdk / "default/openharmony/native"
        self.script(native / "llvm/bin/clang", '#!/bin/sh\necho "clang version 15.0.4"\n')
        self.script(
            native / "build-tools/cmake/bin/cmake", '#!/bin/sh\necho "cmake version 3.28.2"\n'
        )
        self.env = dict(
            os.environ,
            DEVECO_HOME=str(self.home),
            DEVECO_SDK_HOME=str(self.sdk),
            HOS_SDK_HOME=str(self.sdk / "default/openharmony"),
            OHOS_SDK_HOME=str(self.sdk / "default/openharmony"),
            PATH=f"{self.bin}:{os.environ['PATH']}",
        )
        self.script(self.project / "scripts/verify-supply-chain", "#!/bin/sh\nexit 0\n")
        self.script(self.project / "scripts/components", "#!/usr/bin/env python3\npass\n")

    def script(self, path, text):
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(text)
        path.chmod(0o755)

    def run_env(self, *args):
        return subprocess.run(
            [sys.executable, str(self.project / "scripts/harmony-env"), *args],
            cwd=self.project,
            env=self.env,
            capture_output=True,
            text=True,
        )

    def test_setup_preserves_config_and_rejects_unreviewed_toolchain(self):
        rc = self.project / ".ohpmrc"
        rc.write_text("registry=https://example.invalid\n")
        result = self.run_env("setup")
        self.assertEqual(result.returncode, 0, result.stderr)
        config = json.loads((self.project / ".biucing/environment.json").read_text())
        self.assertEqual(config["env"]["HVIGOR_USER_HOME"], str(self.project / ".hvigor/user-home"))
        self.assertIn("registry=https://example.invalid", rc.read_text())
        self.assertIn("cache=" + str(self.project / ".ohpm/cache"), rc.read_text())
        before = (self.project / ".biucing/environment.json").read_bytes()
        package = self.home / "Contents/tools/ohpm/package.json"
        package.write_text('{"version":"wrong"}')
        result = self.run_env("setup")
        self.assertNotEqual(result.returncode, 0)
        self.assertIn("Toolchain mismatch", result.stderr)
        self.assertEqual((self.project / ".biucing/environment.json").read_bytes(), before)

    def test_make_activates_once_for_multiple_goals(self):
        log = self.root / "calls"
        self.env["CALLS"] = str(log)
        self.script(
            self.bin / "mise",
            """#!/bin/sh
if [ "$1" = ls ]; then [ "${MISSING:-}" != yes ] || echo 'node missing'; exit 0; fi
[ "$1" = exec ] || exit 1
shift; shift
printf 'exec\\n' >> "$CALLS"
export ACTIVE=yes
exec "$@"
""",
        )
        for name in ("doctor", "lint"):
            self.script(
                self.project / "scripts" / name,
                '#!/bin/sh\n[ "$ACTIVE" = yes ] || exit 1\necho active >> "$CALLS"\n',
            )
        result = subprocess.run(
            ["make", "doctor", "lint"],
            cwd=self.project,
            env=self.env,
            capture_output=True,
            text=True,
        )
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertEqual(log.read_text().splitlines(), ["exec", "active", "active"])
        result = subprocess.run(
            ["make", "doctor"],
            cwd=self.project,
            env=dict(self.env, MISSING="yes"),
            capture_output=True,
            text=True,
        )
        self.assertIn("tools-install", result.stderr)

    def test_install_restores_lock_on_error_and_signal(self):
        lock = self.project / "oh-package-lock.json5"
        original = lock.read_bytes()
        ohpm = self.bin / "ohpm"
        self.script(ohpm, "#!/bin/sh\necho changed > oh-package-lock.json5\nexit 3\n")
        result = self.run_env("install")
        self.assertNotEqual(result.returncode, 0)
        self.assertEqual(lock.read_bytes(), original)
        self.script(
            ohpm,
            "#!"
            + sys.executable
            + '\nfrom pathlib import Path\nimport time,os\nPath("child.pid").write_text(str(os.getpid()))\nPath("oh-package-lock.json5").write_text("changed")\nPath("started").touch()\ntime.sleep(60)\n',
        )
        process = subprocess.Popen(
            [sys.executable, str(self.project / "scripts/harmony-env"), "install"],
            cwd=self.project,
            env=self.env,
        )
        try:
            deadline = time.monotonic() + 10
            while not (self.project / "started").exists() and time.monotonic() < deadline:
                time.sleep(0.02)
            self.assertTrue((self.project / "started").exists())
            process.send_signal(signal.SIGTERM)
            self.assertNotEqual(process.wait(timeout=15), 0)
            self.assertEqual(lock.read_bytes(), original)
            with self.assertRaises(ProcessLookupError):
                os.kill(int((self.project / "child.pid").read_text()), 0)
        finally:
            if process.poll() is None:
                process.kill()
            process.wait()

    def test_cleanup_validates_all_paths_and_preserves_configuration(self):
        generated = self.project / ".biucing/core-test"
        generated.mkdir(parents=True)
        (generated / "keep").touch()
        for name in ("environment.json", "release/build-profile.json5.backup"):
            p = self.project / ".biucing" / name
            p.parent.mkdir(parents=True, exist_ok=True)
            p.write_text("keep")
        external = self.root / "outside"
        external.mkdir()
        (self.project / "entry/build").symlink_to(external, target_is_directory=True)
        self.assertNotEqual(self.run_env("clean").returncode, 0)
        self.assertTrue((generated / "keep").exists())
        (self.project / "entry/build").unlink()
        self.assertEqual(self.run_env("clean").returncode, 0)
        self.assertTrue((self.project / ".biucing/environment.json").exists())
        self.assertTrue((self.project / ".biucing/release/build-profile.json5.backup").exists())
        self.assertFalse(generated.exists())

    def test_device_transport_success_is_not_test_success(self):
        self.script(
            self.bin / "hdc",
            "#!"
            + sys.executable
            + '\nimport os,sys\nprint("device-a" if sys.argv[1:] == ["list","targets"] else os.environ["REPORT"])\n',
        )
        command = [sys.executable, str(self.project / "scripts/device-test")]
        good = "OHOS_REPORT_STATUS: numtests=2\nOHOS_REPORT_STATUS_CODE: 0\nOHOS_REPORT_STATUS_CODE: 0\n"
        for report, success in [
            (good, True),
            ("command succeeded", False),
            (good.replace("numtests=2", "numtests=3"), False),
            (good + "OHOS_REPORT_STATUS_CODE: -2", False),
        ]:
            result = subprocess.run(
                command,
                cwd=self.project,
                env=dict(self.env, HDC_TARGET="device-a", REPORT=report),
                capture_output=True,
                text=True,
            )
            self.assertEqual(result.returncode == 0, success, result.stderr)
            data = json.loads((self.project / ".biucing/device-tests/result.json").read_text())
            self.assertEqual(data["success"], success)

        result = subprocess.run(
            command,
            cwd=self.project,
            env=dict(self.env, HDC_TARGET="missing", REPORT=good),
            capture_output=True,
            text=True,
        )
        self.assertNotEqual(result.returncode, 0)
        self.assertFalse((self.project / ".biucing/device-tests/result.json").exists())

    def test_bootstrap_checks_environment_before_component_mutation(self):
        self.script(self.project / "scripts/doctor", "#!/bin/sh\nexit 42\n")
        self.script(self.project / "scripts/components", "#!/bin/sh\ntouch changed\n")
        result = subprocess.run(
            [str(self.project / "scripts/bootstrap"), "--tools-ready"],
            cwd=self.project,
            env=self.env,
            capture_output=True,
            text=True,
        )
        self.assertEqual(result.returncode, 42)
        self.assertFalse((self.project / "changed").exists())
