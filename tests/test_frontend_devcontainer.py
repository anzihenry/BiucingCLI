"""Shared editor/CLI lifecycle and scoped development permissions."""
from contextlib import redirect_stdout
import io
import json
import os
from pathlib import Path
import subprocess
import tempfile
import unittest

import yaml
from biucingcli.cli import main


class FrontendDevContainerTests(unittest.TestCase):
    def generate(self, root, mode):
        with redirect_stdout(io.StringIO()):
            main(['create', 'frontend', 'demo', '--output-dir', str(root),
                  '--set', f'rendering={mode}', '--non-interactive'])
        return root / 'demo'

    def environment(self, root):
        binaries = root / 'bin'
        binaries.mkdir()
        log = root / 'calls'
        for tool in ('docker', 'pnpm', 'chown', 'mkdir'):
            path = binaries / tool
            path.write_text(f'''#!/bin/sh
printf '%s\\n' "{tool} $*" >> "$DEV_TEST_LOG"
if [ "{tool}" = docker ]; then
  [ "${{BIUCING_DEV_CONTAINER:-}}" != 1 ] || exit 98
  if [ "${{ENGINE_DOWN:-}}" = 1 ] && [ "$1" = info ]; then exit 1; fi
  if [ "${{EDITOR_RUNNING:-}}" = 1 ]; then
    case "$*" in *"ps --status running --services"*) echo frontend-dev;; esac
  fi
fi
''')
            path.chmod(0o755)
        return dict(os.environ, PATH=f'{binaries}:/usr/bin:/bin', DEV_TEST_LOG=str(log),
                    DEV_UID='1001', DEV_GID='1001'), log

    def test_shared_lifecycle_for_all_modes(self):
        for mode in ('csr', 'ssg', 'ssr'):
            with self.subTest(mode=mode), tempfile.TemporaryDirectory() as tmp:
                root = Path(tmp)
                project = self.generate(root, mode)
                env, log = self.environment(root)
                config = json.loads((project / '.devcontainer/devcontainer.json').read_text())
                self.assertEqual(config['remoteUser'], 'node')
                self.assertFalse(config['updateRemoteUserUID'])
                self.assertEqual(config['postCreateCommand'], 'make install')
                compose = yaml.safe_load((project / 'compose.dev.yaml').read_text())
                app = compose['services']['frontend-dev']
                init = compose['services']['frontend-init']
                self.assertEqual(app['user'], 'node')
                self.assertEqual(app['depends_on']['frontend-init']['condition'],
                                 'service_completed_successfully')
                self.assertEqual(app['volumes'], init['volumes'])
                self.assertEqual(init['user'], 'root')
                for dockerfile in ('Dockerfile.dev', 'Dockerfile.dev.full'):
                    self.assertIn('USER node', (project / dockerfile).read_text())
                result = subprocess.run(['make', 'bootstrap'], cwd=project, env=env,
                                        text=True, capture_output=True)
                self.assertEqual(result.returncode, 0, result.stderr)
                calls = log.read_text().splitlines()
                build = next(i for i, s in enumerate(calls) if ' build frontend-dev frontend-init' in s)
                up = next(i for i, s in enumerate(calls) if ' up -d frontend-dev' in s)
                install = next(i for i, s in enumerate(calls)
                               if 'exec -T frontend-dev pnpm install --frozen-lockfile' in s)
                self.assertLess(build, up)
                self.assertLess(up, install)
                log.write_text('')
                result = subprocess.run(['make', 'test'], cwd=project,
                                        env=dict(env, EDITOR_RUNNING='1'),
                                        text=True, capture_output=True)
                self.assertEqual(result.returncode, 0, result.stderr)
                self.assertNotIn(' up ', log.read_text())
                self.assertIn('exec -T frontend-dev pnpm test', log.read_text())
                if mode in ('ssg', 'ssr'):
                    key = 'SITE_URL' if mode == 'ssg' else 'SSR_PRIVATE_TOKEN'
                    log.write_text('')
                    changed = subprocess.run(['make', 'test', f'{key}=changed-value'],
                                             cwd=project, env=dict(env, EDITOR_RUNNING='1'),
                                             text=True, capture_output=True)
                    self.assertEqual(changed.returncode, 0, changed.stderr)
                    self.assertIn(f'--env {key} frontend-dev pnpm test', log.read_text())
                log.write_text('')
                result = subprocess.run(['make', 'install', 'test', 'build'], cwd=project,
                                        env=dict(env, BIUCING_DEV_CONTAINER='1'),
                                        text=True, capture_output=True)
                self.assertEqual(result.returncode, 0, result.stderr)
                self.assertNotIn('docker', log.read_text())
                self.assertIn('pnpm install --frozen-lockfile', log.read_text())

    def test_editor_identity_uses_make_overrides_and_rejects_root(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            project = self.generate(root, 'csr')
            result = subprocess.run(['make', 'devcontainer-config', 'DEV_UID=1001', 'DEV_GID=1002',
                                     'DEV_HOST_PORT=5188', 'COMPOSE_PROJECT_NAME=custom-editor-test'], cwd=project,
                                    text=True, capture_output=True)
            self.assertEqual(result.returncode, 0, result.stderr)
            content = (project / '.devcontainer/compose.local.yaml').read_text()
            self.assertIn("name: 'custom-editor-test'", content)
            self.assertIn("DEV_UID: '1001'", content)
            self.assertIn("DEV_GID: '1002'", content)
            self.assertIn('127.0.0.1:5188:5173', content)
            before = content
            result = subprocess.run(['make', 'devcontainer-config', 'DEV_UID=0'], cwd=project,
                                    text=True, capture_output=True)
            self.assertNotEqual(result.returncode, 0)
            self.assertEqual((project / '.devcontainer/compose.local.yaml').read_text(), before)

    def test_volume_initialization_never_chowns_source(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            project = self.generate(root, 'csr')
            env, log = self.environment(root)
            result = subprocess.run(['sh', './scripts/init-dev-volumes'], cwd=project, env=env,
                                    text=True, capture_output=True)
            self.assertEqual(result.returncode, 0, result.stderr)
            self.assertEqual([s for s in log.read_text().splitlines() if s.startswith('chown')],
                             [f'chown -R 1001:1001 {path}' for path in
                              ['/workspace/node_modules', '/pnpm-store', '/ms-playwright']])
            log.write_text('')
            result = subprocess.run(['sh', './scripts/init-dev-volumes'], cwd=project,
                                    env=dict(env, DEV_UID='0'), capture_output=True)
            self.assertNotEqual(result.returncode, 0)
            self.assertEqual(log.read_text(), '')

    def test_doctor_rejects_unreachable_engine(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            project = self.generate(root, 'csr')
            env, _ = self.environment(root)
            result = subprocess.run(['make', 'doctor'], cwd=project,
                                    env=dict(env, ENGINE_DOWN='1'), text=True, capture_output=True)
            self.assertNotEqual(result.returncode, 0)
            self.assertIn('Docker engine is not reachable', result.stderr)
