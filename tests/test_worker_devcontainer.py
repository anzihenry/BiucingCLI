"""Worker development routing and explicit execution contract."""
from contextlib import redirect_stdout
import io
import json
import os
from pathlib import Path
import subprocess
import signal
import sys
import time
import tempfile
import unittest

import yaml
from biucingcli.cli import main


class WorkerDevContainerTests(unittest.TestCase):
    def generate(self, root, mode='scheduled'):
        with redirect_stdout(io.StringIO()):
            main(['create', 'worker', 'demo', '--module-name', 'example.com/demo',
                  '--run-mode', mode, '--output-dir', str(root), '--non-interactive'])
        return root / 'demo'

    def test_editor_initialization_never_runs_worker(self):
        for mode in ('scheduled', 'oneshot'):
            with self.subTest(mode=mode), tempfile.TemporaryDirectory() as tmp:
                root = Path(tmp)
                project = self.generate(root, mode)
                config = json.loads((project / '.devcontainer/devcontainer.json').read_text())
                self.assertEqual(config['remoteUser'], 'developer')
                self.assertEqual(config['postCreateCommand'], './scripts/task bootstrap')
                app = yaml.safe_load((project / 'compose.dev.yaml').read_text())['services']['app-dev']
                self.assertEqual(app['command'], ['sleep', 'infinity'])
                self.assertEqual(app['user'], 'developer')
                self.assertNotIn('ports', app)
                self.assertTrue(app['init'])
                self.assertIn('USER 65532:65532', (project / 'Dockerfile').read_text())
                binaries = root / 'bin'
                binaries.mkdir()
                log = root / 'calls'
                for tool in ('docker', 'go'):
                    p = binaries / tool
                    p.write_text(f'''#!/bin/sh
printf '%s\\n' "{tool} $*" >> "$TEST_LOG"
if [ "{tool}" = docker ]; then
  [ "${{BIUCING_DEV_CONTAINER:-}}" != 1 ] || exit 98
  case "$*" in *"ps --status running --services"*) echo app-dev;; esac
fi
''')
                    p.chmod(0o755)
                env = dict(os.environ, PATH=f'{binaries}:/usr/bin:/bin', TEST_LOG=str(log),
                           LOCAL_UID='1001', LOCAL_GID='1002')
                for command in ('editor-bootstrap', 'test'):
                    result = subprocess.run(['make', command], cwd=project, env=env,
                                            capture_output=True, text=True)
                    self.assertEqual(result.returncode, 0, result.stderr)
                calls = log.read_text()
                self.assertNotIn('worker-process', calls)
                self.assertNotIn(' up ', calls)
                self.assertIn('exec -T app-dev ./scripts/task test', calls)
                log.write_text('')
                for command in ('bootstrap', 'test'):
                    result = subprocess.run(['make', command], cwd=project,
                                            env=dict(env, BIUCING_DEV_CONTAINER='1'),
                                            capture_output=True, text=True)
                    self.assertEqual(result.returncode, 0, result.stderr)
                self.assertNotIn('docker', log.read_text())
                self.assertIn('go mod download', log.read_text())
                self.assertIn('go test -race ./...', log.read_text())
                result = subprocess.run(['make', 'clean-worktree'], cwd=project, env=env,
                                        capture_output=True, text=True)
                self.assertNotEqual(result.returncode, 0)
                self.assertIn('CONFIRM_DELETE_DATA', result.stderr)

    def test_debug_modes_use_managed_process_and_stop_after_debugging(self):
        with tempfile.TemporaryDirectory() as tmp:
            project = self.generate(Path(tmp))
            launch = json.loads((project / '.vscode/launch.json').read_text())
            tasks = json.loads((project / '.vscode/tasks.json').read_text())['tasks']
            modes = {t['options']['env']['WORKER_RUN_MODE'] for t in tasks if 'options' in t}
            self.assertEqual(modes, {'oneshot', 'scheduled'})
            for config in launch['configurations']:
                self.assertEqual(config['host'], '127.0.0.1')
                self.assertEqual(config['postDebugTask'], 'Stop worker')
                task = next(t for t in tasks if t['label'] == config['preLaunchTask'])
                self.assertEqual(task['args'], ['debug'])

    def test_foreground_signal_preserves_workers_final_exit_code(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            project = self.generate(root)
            binaries = root / 'bin'
            binaries.mkdir()
            fake = binaries / 'docker'
            fake.write_text('#!' + sys.executable + '\n' + """import os, sys, time
from pathlib import Path
root = Path(os.environ['SIGNAL_TEST_ROOT'])
args = ' '.join(sys.argv)
if 'ps --status running --services' in args:
    print('app-dev')
elif './scripts/task run' in args:
    (root / 'ready').touch()
    deadline = time.monotonic() + 10
    while not (root / 'stop').exists():
        if time.monotonic() > deadline: sys.exit(99)
        time.sleep(0.01)
    sys.exit(0)
elif './scripts/worker-process stop' in args:
    (root / 'stop').touch()
""")
            fake.chmod(0o755)
            env = dict(os.environ, PATH=f'{binaries}:/usr/bin:/bin', SIGNAL_TEST_ROOT=str(root))
            process = subprocess.Popen(['./scripts/task', 'run'], cwd=project, env=env,
                                       stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True)
            try:
                deadline = time.monotonic() + 5
                while not (root / 'ready').exists() and time.monotonic() < deadline:
                    time.sleep(0.01)
                self.assertTrue((root / 'ready').exists())
                process.send_signal(signal.SIGTERM)
                _, error = process.communicate(timeout=5)
                self.assertEqual(process.returncode, 0, error)
                self.assertTrue((root / 'stop').exists())
            finally:
                if process.poll() is None:
                    process.kill()
                process.communicate()
