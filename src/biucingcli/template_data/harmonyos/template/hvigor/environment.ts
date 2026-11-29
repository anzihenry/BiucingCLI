import fs from 'fs';
import path from 'path';

// Runs inside the actual IDE/CLI Hvigor process; no reliance on an activated shell.
export function configureEnvironment(root: string): void {
  const file = path.join(root, '.biucing/environment.json');
  if (!fs.existsSync(file)) throw new Error('Run make bootstrap or make ide-setup before DevEco sync.');
  const config = JSON.parse(fs.readFileSync(file, 'utf8'));
  if (config.schema !== 1 || fs.realpathSync(root) !== config.root) {
    throw new Error('Local tool configuration is stale; run make ide-setup after moving the project.');
  }
  const expected = JSON.parse(fs.readFileSync(path.join(root, 'dependencies/toolchain.json'), 'utf8'));
  const pluginVersion = require('@ohos/hvigor-ohos-plugin/package.json').version;
  if (process.versions.node !== expected.node || pluginVersion !== expected.hvigorPlugin) {
    throw new Error(`DevEco/CLI runtime mismatch: Node ${process.versions.node}, Hvigor plugin ${pluginVersion}. Select the reviewed toolchain.`);
  }
  Object.assign(process.env, config.env);
  process.env.PATH = config.paths.join(path.delimiter) + path.delimiter + (process.env.PATH || '');
}
