"""Automatic tool activation, scoped diagnostics, simulator choice and safe cleanup."""

from contextlib import redirect_stdout
import io
import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest

from biucingcli.cli import main


class AppleEnvironmentTests(unittest.TestCase):
    def generate(self, root):
        with redirect_stdout(io.StringIO()):
            main(
                [
                    "create",
                    "apple",
                    "demo",
                    "--platform",
                    "macos",
                    "--bundle-identifier",
                    "com.example.demo",
                    "--output-dir",
                    str(root),
                    "--non-interactive",
                ]
            )
        return root / "demo"

    def test_make_activates_tools_once_for_multiple_targets(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            project = self.generate(root)
            binary = root / "bin"
            binary.mkdir()
            mise = binary / "mise"
            mise.write_text("""#!/bin/sh
if [ "$1" = ls ]; then [ "${MISSING:-}" != yes ] || echo 'tuist missing'; exit 0; fi
printf '%s\\n' "$*" >> "$CALLS"
[ "$1" = exec ] || exit 9
shift; shift
export ACTIVATED=yes
exec "$@"
""")
            mise.chmod(0o755)
            for p in (project / "scripts/doctor", binary / "swiftlint"):
                p.write_text(
                    '#!/bin/sh\n[ "$ACTIVATED" = yes ] || exit 9\necho activated >> "$CALLS"\n'
                )
                p.chmod(0o755)
            calls = root / "calls"
            env = dict(os.environ, PATH=f"{binary}:/usr/bin:/bin", CALLS=str(calls))
            result = subprocess.run(
                ["make", "SHELL=/bin/sh", "doctor", "lint"],
                cwd=project,
                env=env,
                capture_output=True,
                text=True,
            )
            self.assertEqual(result.returncode, 0, result.stderr)
            self.assertEqual(calls.read_text().count("exec --"), 1)
            self.assertEqual(calls.read_text().count("activated"), 2)
            calls.write_text("")
            result = subprocess.run(
                ["make", "SHELL=/bin/sh", "doctor"],
                cwd=project,
                env=dict(env, MISSING="yes"),
                capture_output=True,
                text=True,
            )
            self.assertNotEqual(result.returncode, 0)
            self.assertIn("tools-install", result.stderr)
            self.assertEqual(calls.read_text(), "")

    def test_simulators_match_platform_minimum_version_and_explicit_override(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            project = self.generate(root)
            binary = root / "bin"
            binary.mkdir()
            fake = binary / "xcrun"
            fake.write_text(
                "#!" + sys.executable + '\nimport os\nprint(os.environ["SIMULATORS"])\n'
            )
            fake.chmod(0o755)
            old, good, wrong = ["00000000-0000-0000-0000-00000000000" + str(n) for n in range(3)]
            data = {
                "runtimes": [
                    {
                        "identifier": "old",
                        "name": "iOS 25.0",
                        "version": "25.0",
                        "isAvailable": True,
                    },
                    {
                        "identifier": "good",
                        "name": "iOS 27.0",
                        "version": "27.0",
                        "isAvailable": True,
                    },
                    {
                        "identifier": "wrong",
                        "name": "tvOS 27.0",
                        "version": "27.0",
                        "isAvailable": True,
                    },
                ],
                "devices": {
                    k: [{"udid": v, "isAvailable": True, "state": "Shutdown"}]
                    for k, v in [("old", old), ("good", good), ("wrong", wrong)]
                },
            }
            env = dict(
                os.environ,
                PATH=f"{binary}:/usr/bin:/bin",
                SIMULATORS=json.dumps(data),
                TEST_DESTINATION="",
            )
            script = project / "scripts/test-destination"
            result = subprocess.run([str(script), "ios"], env=env, capture_output=True, text=True)
            self.assertEqual(result.returncode, 0, result.stderr)
            self.assertEqual(result.stdout.strip(), "id=" + good)
            result = subprocess.run(
                [str(script), "watchos"], env=env, capture_output=True, text=True
            )
            self.assertNotEqual(result.returncode, 0)
            self.assertIn("deployment target 26.0", result.stderr)
            result = subprocess.run(
                [str(script), "ios"],
                env=dict(env, TEST_DESTINATION="id=explicit"),
                capture_output=True,
                text=True,
            )
            self.assertEqual(result.stdout.strip(), "id=explicit")

    def test_cleanup_validates_all_paths_before_deleting(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            project = self.generate(root)
            cache = project / ".build/test"
            cache.mkdir(parents=True)
            (cache / "keep").write_text("data")
            external = root / "external"
            external.mkdir()
            (project / ".build/escape").symlink_to(external, target_is_directory=True)
            script = project / "scripts/clean-worktree"
            result = subprocess.run(
                [str(script), str(cache), str(project / ".build/escape")], capture_output=True
            )
            self.assertNotEqual(result.returncode, 0)
            self.assertTrue((cache / "keep").exists())
            result = subprocess.run([str(script), str(project / "Components")], capture_output=True)
            self.assertNotEqual(result.returncode, 0)
            subprocess.run([str(script), str(cache)], check=True)
            self.assertFalse(cache.exists())

    def test_selected_platform_does_not_require_unrelated_sdks(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            project = self.generate(root)
            binary = root / "bin"
            binary.mkdir()
            responses = {
                "cmake": "cmake version 3.31.0",
                "tuist": "4.209.0",
                "swift": "Swift version 6.4",
                "swiftlint": "0.59.0",
                "swiftformat": "0.59.0",
            }
            for name, output in responses.items():
                p = binary / name
                p.write_text('#!/bin/sh\necho "' + output + '"\n')
                p.chmod(0o755)
            p = binary / "xcode-select"
            p.write_text('#!/bin/sh\necho "$FAKE_XCODE"\n')
            p.chmod(0o755)
            p = binary / "xcodebuild"
            p.write_text('#!/bin/sh\necho "Xcode 27.2"\n')
            p.chmod(0o755)
            p = binary / "xcrun"
            p.write_text("""#!/bin/sh
case "$*" in
  '--find clang++') exit 0;;
  'swift --version') echo 'Swift version 6.4';;
  '--sdk macosx --show-sdk-path') echo /sdk/macos;;
  *) exit 1;;
esac
""")
            p.chmod(0o755)
            env = dict(
                os.environ, PATH=f"{binary}:/usr/bin:/bin", FAKE_XCODE=str(root), PLATFORM="macos"
            )
            script = project / "scripts/doctor"
            result = subprocess.run(
                [str(script), "--sdk-only"], env=env, capture_output=True, text=True
            )
            self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
            result = subprocess.run(
                [str(script), "--all", "--sdk-only"], env=env, capture_output=True, text=True
            )
            self.assertNotEqual(result.returncode, 0)
            self.assertIn("Missing SDK: iphoneos", result.stdout)

    def test_project_lock_serializes_independent_terminals(self):
        import time

        with tempfile.TemporaryDirectory() as tmp:
            project = self.generate(Path(tmp))
            script = project / "scripts/project-lock"
            first = subprocess.Popen(
                [
                    str(script),
                    sys.executable,
                    "-c",
                    "from pathlib import Path; import time; Path('started').touch(); "
                    "exec(\"while not Path('release').exists(): time.sleep(0.01)\")",
                ],
                cwd=project,
            )
            second = None
            try:
                deadline = time.monotonic() + 5
                while not (project / "started").exists() and time.monotonic() < deadline:
                    time.sleep(0.01)
                self.assertTrue((project / "started").exists())
                second = subprocess.Popen(
                    [
                        str(script),
                        sys.executable,
                        "-c",
                        "from pathlib import Path; Path('second').touch()",
                    ],
                    cwd=project,
                )
                with self.assertRaises(subprocess.TimeoutExpired):
                    second.wait(timeout=0.2)
                self.assertFalse((project / "second").exists())
                (project / "release").touch()
                self.assertEqual(first.wait(timeout=5), 0)
                self.assertEqual(second.wait(timeout=5), 0)
                self.assertTrue((project / "second").exists())
            finally:
                (project / "release").touch()
                for process in (first, second):
                    if process is not None:
                        if process.poll() is None:
                            process.kill()
                        process.wait()
