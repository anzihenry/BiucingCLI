"""Host tool execution must work without an activated interactive shell."""

from contextlib import redirect_stdout
import io
import json
import os
from pathlib import Path
import re
import subprocess
import tempfile
import tomllib
import unittest

from biucingcli.cli import main
from biucingcli.catalog import templates_root
from generation_baseline import CASES


class MiseToolsTests(unittest.TestCase):
    def generate(self, directory, case):
        template, *options = CASES[case]
        with redirect_stdout(io.StringIO()):
            main(['create', template, 'demo', '--output-dir', str(directory),
                  '--non-interactive', *options])
        return directory / 'demo'

    def test_generated_variants_have_working_tool_dispatch(self):
        for case in CASES:
            if CASES[case][0] not in ('apple', 'android', 'harmonyos'):
                continue
            with self.subTest(case=case), tempfile.TemporaryDirectory() as tmp:
                root = Path(tmp)
                project = self.generate(root, case)
                config = tomllib.loads((project / '.mise.toml').read_text())
                self.assertTrue(config['tools'])
                for name in ('bootstrap', 'doctor', 'lint', 'test', 'build', 'verify'):
                    self.assertEqual(config['tasks'][name]['run'], f'make {name}')
                # Probe argument boundaries, project cwd and failure propagation.
                binaries = root / 'bin'
                binaries.mkdir()
                mise = binaries / 'mise'
                mise.write_text('''#!/bin/sh
case "$1" in
  install) echo installed ;;
  ls) if [ "${MISSING:-}" = yes ]; then echo 'node missing'; fi ;;
  exec) shift; [ "$1" = -- ] || exit 98; shift; exec "$@" ;;
  *) exit 99 ;;
esac
''')
                mise.chmod(0o755)
                env = dict(os.environ, PATH=f'{binaries}:/usr/bin:/bin')
                script = str(project / 'scripts/tools')
                result = subprocess.run([script, 'exec', '/bin/sh', '-c',
                                         'printf "%s\\n%s\\n" "$PWD" "$1"; exit 23',
                                         'probe', 'space $literal; value'],
                                        cwd=root, env=env, text=True, capture_output=True)
                self.assertEqual(result.returncode, 23, result.stderr)
                self.assertEqual(Path(result.stdout.splitlines()[0]).resolve(), project.resolve())
                self.assertEqual(result.stdout.splitlines()[1], 'space $literal; value')
                result = subprocess.run([script, 'doctor'], env=env, text=True,
                                        capture_output=True)
                self.assertEqual(result.returncode, 0, result.stderr)
                result = subprocess.run([script, 'exec', '/bin/echo', 'MUST NOT RUN'],
                                        env=dict(env, MISSING='yes'), text=True,
                                        capture_output=True)
                self.assertNotEqual(result.returncode, 0)
                self.assertNotIn('MUST NOT RUN', result.stdout)
                self.assertIn('make tools-install', result.stderr)
                result = subprocess.run([script, 'exec'], env=env, capture_output=True)
                self.assertEqual(result.returncode, 2)
                result = subprocess.run(['make', 'SHELL=/bin/sh', 'tools-install'], cwd=project,
                                        env=env, text=True, capture_output=True)
                self.assertEqual(result.returncode, 0, result.stderr)
                self.assertIn('installed', result.stdout)

    def test_runtime_versions_match_container_and_language_contracts(self):
        root = templates_root()
        frontend = root / 'frontend'
        package = json.loads((frontend / 'template/package.json').read_text())
        tools = {'node': package['engines']['node'].split()[0].removeprefix('>='),
                 'pnpm': package['packageManager'].split('@')[1]}
        for dockerfile in [*frontend.glob('variants/*/template/Dockerfile*'),
                           *frontend.glob('variants/*/template/Makefile'),
                           *frontend.glob('variants/*/template/compose*.yaml')]:
            text = dockerfile.read_text()
            for version in re.findall(r'node:(\d+\.\d+\.\d+)', text):
                self.assertEqual(version, tools['node'], str(dockerfile))
            for version in re.findall(r'pnpm@(\d+\.\d+\.\d+)', text):
                self.assertEqual(version, tools['pnpm'], str(dockerfile))
        for kind in ('web-service', 'micro-service', 'worker'):
            base = root / kind / 'template'
            development = (base / 'Dockerfile.dev').read_text()
            tools = {'go': re.search(r'golang:([\d.]+)', development)[1]}
            for name, arg in [('air', 'AIR'), ('buf', 'BUF'),
                              ('golangci-lint', 'GOLANGCI_LINT')]:
                match = re.search(rf'ARG {arg}_VERSION=([\d.]+)', development)
                if match:
                    tools[name] = match[1]
            minimum = re.search(r'^go ([\d.]+)$', (base / 'go.mod').read_text(), re.M)[1]
            self.assertGreaterEqual(tuple(map(int, (tools['go'].split('.') + ['0', '0'])[:3])),
                                    tuple(map(int, minimum.split('.'))))
            for dockerfile in [*base.glob('Dockerfile*'), *base.glob('compose*.yaml'),
                               base / 'Makefile', *base.glob('scripts/task')]:
                text = dockerfile.read_text()
                for version in re.findall(r'golang:(\d+\.\d+(?:\.\d+)?)', text):
                    self.assertEqual(version, tools['go'], str(dockerfile))
                for name, arg in [('air', 'AIR'), ('buf', 'BUF'),
                                  ('golangci-lint', 'GOLANGCI_LINT')]:
                    for version in re.findall(rf'ARG {arg}_VERSION=([\d.]+)', text):
                        self.assertEqual(version, tools[name], str(dockerfile))
        harmony = root / 'harmonyos/template'
        tools = tomllib.loads((harmony / '.mise.toml').read_text())['tools']
        expected = json.loads((harmony / 'dependencies/toolchain.json').read_text())
        self.assertEqual(tools['node'], expected['node'])

    def test_missing_mise_is_actionable(self):
        with tempfile.TemporaryDirectory() as tmp:
            project = self.generate(Path(tmp), 'android')
            result = subprocess.run([str(project / 'scripts/tools'), 'doctor'],
                                    env=dict(os.environ, PATH='/usr/bin:/bin'),
                                    text=True, capture_output=True)
            self.assertEqual(result.returncode, 127)
            self.assertIn('mise is required', result.stderr)

    def test_native_bootstrap_reenters_tool_environment_once(self):
        for case in ('apple-ios', 'android', 'harmonyos'):
            with self.subTest(case=case), tempfile.TemporaryDirectory() as tmp:
                root = Path(tmp)
                project = self.generate(root, case)
                binaries = root / 'bin'
                binaries.mkdir()
                log = root / 'calls'
                mise = binaries / 'mise'
                mise.write_text('''#!/bin/sh
case "$1" in
  install) echo install >> "$TOOL_TEST_LOG" ;;
  ls) : ;;
  exec) echo exec >> "$TOOL_TEST_LOG"; shift; shift
    export TOOL_TEST_ACTIVE=yes
    exec "$@" ;;
  *) exit 99 ;;
esac
''')
                mise.chmod(0o755)
                # SDK/build work is stubbed: this test checks activation and dispatch,
                # without installing tools, modifying SDKs or compiling native apps.
                required = ['scripts/doctor']
                if case == 'android':
                    required += ['scripts/setup-android-sdk']
                elif case == 'harmonyos':
                    required += ['scripts/verify-supply-chain', 'scripts/components']
                for name in required:
                    (project / name).write_text('#!/bin/sh\n[ "$TOOL_TEST_ACTIVE" = yes ]\n')
                if case == 'harmonyos':
                    (project / 'scripts/harmony-env').write_text('#!/bin/sh\nif [ "$1" = exec ]; then shift; exec "$@"; fi\n[ "$TOOL_TEST_ACTIVE" = yes ]\n')
                for name in ('make', 'ohpm'):
                    path = binaries / name
                    path.write_text('#!/bin/sh\n[ "$TOOL_TEST_ACTIVE" = yes ]\n')
                    path.chmod(0o755)
                (binaries / 'brew').write_text('#!/bin/sh\nexit 0\n')
                (binaries / 'brew').chmod(0o755)
                if case == 'apple-ios':
                    (project / 'scripts/setup-xcode').write_text('#!/bin/sh\nexit 0\n')
                result = subprocess.run([str(project / 'scripts/bootstrap')], cwd=root,
                                        env=dict(os.environ, PATH=f'{binaries}:/usr/bin:/bin',
                                                 TOOL_TEST_LOG=str(log)),
                                        text=True, capture_output=True)
                self.assertEqual(result.returncode, 0, result.stderr)
                self.assertEqual(log.read_text().splitlines(), ['install', 'exec'])

    def test_container_templates_have_no_host_toolchain_contract(self):
        for case, (kind, *_) in CASES.items():
            if kind not in ('frontend', 'web-service', 'micro-service', 'worker'):
                continue
            with self.subTest(case=case), tempfile.TemporaryDirectory() as tmp:
                root = Path(tmp)
                project = self.generate(root, case)
                self.assertFalse((project / '.mise.toml').exists())
                self.assertFalse((project / 'scripts/tools').exists())
                self.assertNotIn('project-tools',
                                 json.loads((templates_root() / kind / 'template.json').read_text())['contracts'])
                for name in ('Makefile', 'README.md', 'Brewfile'):
                    path = project / name
                    if path.exists():
                        self.assertNotRegex(path.read_text(),
                                            r'\bmise\b|host-verify|host-bootstrap|tools-install|tools-doctor')
                binaries = root / 'bin'
                binaries.mkdir()
                log = root / 'calls'
                for tool in ('go', 'pnpm', 'node', 'buf', 'mise', 'docker'):
                    path = binaries / tool
                    path.write_text(f'''#!/bin/sh
echo {tool} >> "$TOOL_TEST_LOG"
[ {tool} = docker ] || exit 98
''')
                    path.chmod(0o755)
                env = dict(os.environ, PATH=f'{binaries}:/usr/bin:/bin',
                           TOOL_TEST_LOG=str(log))
                for target in ('test', 'build', 'lint'):
                    result = subprocess.run(['make', target], cwd=project,
                                            env=env, capture_output=True, text=True)
                    self.assertEqual(result.returncode, 0, result.stderr)
                self.assertEqual(set(log.read_text().splitlines()), {'docker'})

    def test_images_do_not_install_mise(self):
        for dockerfile in templates_root().glob('**/Dockerfile*'):
            self.assertNotRegex(dockerfile.read_text(), r'\bmise\b', str(dockerfile))
