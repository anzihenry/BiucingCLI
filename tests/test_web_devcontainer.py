"""Web editor/CLI environment contract and lifecycle routing."""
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


class WebDevContainerTests(unittest.TestCase):
    def generate(self, root, cache='none'):
        with redirect_stdout(io.StringIO()):
            main(['create', 'web-service', 'demo', '--output-dir', str(root),
                  '--module-name', 'example.com/demo', '--cache', cache,
                  '--non-interactive'])
        return root / 'demo'

    def test_shared_container_and_dependency_boundaries(self):
        for cache in ('none', 'redis'):
            with self.subTest(cache=cache), tempfile.TemporaryDirectory() as tmp:
                project = self.generate(Path(tmp), cache)
                config = json.loads((project / '.devcontainer/devcontainer.json').read_text())
                self.assertEqual(config['remoteUser'], 'developer')
                self.assertFalse(config['updateRemoteUserUID'])
                self.assertEqual(config['shutdownAction'], 'none')
                compose = yaml.safe_load((project / 'compose.dev.yaml').read_text())
                app = compose['services']['app-dev']
                self.assertEqual(app['user'], 'developer')
                self.assertEqual(app['command'], ['sleep', 'infinity'])
                self.assertTrue(app['init'])
                self.assertNotIn('MIGRATION_DSN', app['environment'])
                self.assertNotIn('ports', compose['services']['postgres'])
                self.assertFalse(any('2345' in p for p in app['ports']))
                self.assertEqual('redis' in compose['services'], cache == 'redis')
                self.assertTrue((project / '.devcontainer/compose.local.yaml').is_file())

    def test_host_reuses_editor_and_container_never_invokes_docker(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            project = self.generate(root)
            binaries = root / 'bin'
            binaries.mkdir()
            log = root / 'calls'
            for tool in ('docker', 'go'):
                script = binaries / tool
                script.write_text(f'''#!/bin/sh
printf '%s\\n' "{tool} $*" >> "$TEST_LOG"
if [ "{tool}" = docker ]; then
  [ "${{BIUCING_DEV_CONTAINER:-}}" != 1 ] || exit 98
  case "$*" in *"ps --status running --services"*) echo app-dev;; esac
fi
''')
                script.chmod(0o755)
            env = dict(os.environ, PATH=f'{binaries}:/usr/bin:/bin', TEST_LOG=str(log))
            result = subprocess.run(['make', 'test'], cwd=project, env=env,
                                    capture_output=True, text=True)
            self.assertEqual(result.returncode, 0, result.stderr)
            calls = log.read_text()
            self.assertIn('app-dev ./scripts/check test', calls)
            self.assertIn('exec -T', calls)
            self.assertNotIn(' up ', calls)
            self.assertNotIn(' run ', calls)
            log.write_text('')
            env['BIUCING_DEV_CONTAINER'] = '1'
            for command in ('test', 'bootstrap'):
                result = subprocess.run(['make', command], cwd=project, env=env,
                                        capture_output=True, text=True)
                self.assertEqual(result.returncode, 0, result.stderr)
            self.assertNotIn('docker', log.read_text())
            self.assertIn('go mod download', log.read_text())
            self.assertIn('go test -race ./...', log.read_text())
            result = subprocess.run(['make', 'migrate'], cwd=project, env=env,
                                    capture_output=True, text=True)
            self.assertNotEqual(result.returncode, 0)
            self.assertIn('on the host', result.stderr)

    def test_local_overlay_matches_host_identity_and_escapes_urls(self):
        with tempfile.TemporaryDirectory() as tmp:
            project = self.generate(Path(tmp))
            env = dict(os.environ, LOCAL_UID='1001', LOCAL_GID='1002',
                       HOST_PORT='38222', IDP_PORT='38223', COMPOSE_PROJECT_NAME='web-test',
                       OIDC_CALLBACK="http://localhost:38222/auth/callback?a=1&b=two")
            result = subprocess.run(['./scripts/task', 'devcontainer-config'], cwd=project,
                                    env=env, capture_output=True, text=True)
            self.assertEqual(result.returncode, 0, result.stderr)
            raw = (project / '.devcontainer/compose.local.yaml').read_text()
            overlay = yaml.safe_load(raw.replace('!override', ''))
            self.assertEqual(overlay['name'], 'web-test')
            app = overlay['services']['app-dev']
            self.assertEqual(app['build']['args']['LOCAL_UID'], '1001')
            self.assertEqual(app['ports'], ['127.0.0.1:38222:8080'])
            dex = yaml.safe_load((project / '.secrets/dex.yaml').read_text())
            self.assertEqual(dex['issuer'], 'http://localhost:38223/dex')
            self.assertIn(env['OIDC_CALLBACK'], dex['staticClients'][0]['redirectURIs'])
            result = subprocess.run(['./scripts/task', 'devcontainer-config'], cwd=project,
                                    env=dict(env, LOCAL_UID='0'), capture_output=True)
            self.assertNotEqual(result.returncode, 0)
