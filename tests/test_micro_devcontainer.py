"""Microservice editor lifecycle, dependency boundaries and protocol failures."""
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


class MicroDevContainerTests(unittest.TestCase):
    def generate(self, root, database='none', cache='none'):
        with redirect_stdout(io.StringIO()):
            main(['create', 'micro-service', 'demo', '--output-dir', str(root),
                  '--module-name', 'example.com/demo', '--proto-package', 'demo.v1',
                  '--database', database, '--cache', cache, '--non-interactive'])
        return root / 'demo'

    def tools(self, root):
        binaries = root / 'bin'
        binaries.mkdir()
        for tool in ('docker', 'go', 'buf', 'rsync', 'flock'):
            p = binaries / tool
            p.write_text(f'''#!/bin/sh
printf '%s\\n' "{tool} $*" >> "$TEST_LOG"
if [ "{tool}" = docker ]; then
  [ "${{BIUCING_DEV_CONTAINER:-}}" != 1 ] || exit 98
  case "$*" in *"ps --status running --services"*) echo app-dev;; esac
fi
if [ "{tool}" = buf ] && [ "${{FAIL_PROTO:-}}" = 1 ]; then exit 42; fi
''')
            p.chmod(0o755)
        return dict(os.environ, PATH=f'{binaries}:/usr/bin:/bin', TEST_LOG=str(root / 'calls'))

    def test_shared_container_with_all_dependency_combinations(self):
        for database in ('none', 'postgres'):
            for cache in ('none', 'redis'):
                with self.subTest(database=database, cache=cache), tempfile.TemporaryDirectory() as tmp:
                    root = Path(tmp)
                    project = self.generate(root, database, cache)
                    env = self.tools(root)
                    cfg = json.loads((project / '.devcontainer/devcontainer.json').read_text())
                    self.assertEqual(cfg['remoteUser'], 'developer')
                    self.assertFalse(cfg['updateRemoteUserUID'])
                    self.assertEqual(cfg['shutdownAction'], 'none')
                    compose = yaml.safe_load((project / 'compose.dev.yaml').read_text())
                    app = compose['services']['app-dev']
                    self.assertEqual(app['command'], ['sleep', 'infinity'])
                    self.assertEqual(app['user'], 'developer')
                    self.assertNotIn('MIGRATION_DSN', app['environment'])
                    self.assertFalse(any('2345' in port for port in app['ports']))
                    self.assertEqual('postgres' in compose['services'], database == 'postgres')
                    self.assertEqual('redis' in compose['services'], cache == 'redis')
                    result = subprocess.run(['make', 'dev'], cwd=project, env=env,
                                            text=True, capture_output=True)
                    self.assertEqual(result.returncode, 0, result.stderr)
                    calls = (root / 'calls').read_text()
                    self.assertEqual('go run ./cmd/migrate' in calls, database == 'postgres')
                    self.assertEqual('up -d redis' in calls, cache == 'redis')
                    self.assertIn('up -d otel-collector', calls)
                    self.assertIn('app-dev ./scripts/dev-process start', calls)
                    self.assertNotIn('up -d --no-deps app-dev', calls)
                    if database == 'postgres':
                        self.assertLess(calls.index('go run ./cmd/migrate'), calls.index('./scripts/dev-process start'))

    def test_host_and_editor_use_same_commands_without_nested_docker(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            project = self.generate(root)
            env = self.tools(root)
            for inside in (False, True):
                (root / 'calls').write_text('')
                run_env = dict(env, BIUCING_DEV_CONTAINER='1') if inside else env
                result = subprocess.run(['make', 'test'], cwd=project, env=run_env,
                                        capture_output=True, text=True)
                self.assertEqual(result.returncode, 0, result.stderr)
                calls = (root / 'calls').read_text()
                if inside:
                    self.assertNotIn('docker', calls)
                    self.assertLess(calls.index('buf generate'), calls.index('go test'))
                    self.assertIn('flock 8', calls)
                else:
                    self.assertIn('exec -T app-dev ./scripts/check test', calls)
                    self.assertNotIn(' up ', calls)

    def test_failed_proto_generation_preserves_output_and_prevents_build(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            project = self.generate(root)
            env = dict(self.tools(root), FAIL_PROTO='1', BIUCING_DEV_CONTAINER='1')
            generated = project / 'api/gen/go/retained.go'
            generated.parent.mkdir(parents=True)
            generated.write_text('package retained\n')
            result = subprocess.run(['make', 'build'], cwd=project, env=env,
                                    capture_output=True, text=True)
            self.assertNotEqual(result.returncode, 0)
            self.assertEqual(generated.read_text(), 'package retained\n')
            calls = (root / 'calls').read_text()
            self.assertNotIn('rsync', calls)
            self.assertNotIn('go build', calls)
            self.assertFalse(any(p.is_dir() for p in (project / '.cache').glob('proto.*')))

    def test_overlay_preserves_port_and_user_overrides(self):
        with tempfile.TemporaryDirectory() as tmp:
            project = self.generate(Path(tmp))
            env = dict(os.environ, COMPOSE_PROJECT_NAME='micro-test', LOCAL_UID='1001',
                       LOCAL_GID='1002', HOST_HTTP_PORT='38080', HOST_GRPC_PORT='39090')
            result = subprocess.run(['make', 'devcontainer-config'], cwd=project, env=env,
                                    capture_output=True, text=True)
            self.assertEqual(result.returncode, 0, result.stderr)
            raw = (project / '.devcontainer/compose.local.yaml').read_text()
            cfg = yaml.safe_load(raw.replace('!override', ''))
            self.assertEqual(cfg['name'], 'micro-test')
            app = cfg['services']['app-dev']
            self.assertEqual(app['build']['args']['LOCAL_UID'], '1001')
            self.assertEqual(app['ports'], ['127.0.0.1:38080:8080', '127.0.0.1:39090:9090'])
            result = subprocess.run(['make', 'devcontainer-config'], cwd=project,
                                    env=dict(env, LOCAL_UID='0'), capture_output=True)
            self.assertNotEqual(result.returncode, 0)
