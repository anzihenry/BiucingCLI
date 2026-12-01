---
title: "HarmonyOS 核心、字节码组件与壳验证"
status: active
owner: project-maintainers
updated: 2026-12-01
---

# HarmonyOS 核心、字节码组件与壳验证

[English](harmonyos-validation.en.md)

> 专题材料：记录对应阶段的背景、方案或验收；当前使用依据见[文档地图](../../../README.md)。

本轮共同契约变更的新增验证见[实现与验证记录](cross-platform-validation.md)；以下保留原阶段证据，不能自动视为新实现的复测结果。

更新：2026-09-24 基线，2026-12-01 新增 0.11.0 本地复验（含模拟器设备执行，见文末）。设计与决策见 [HarmonyOS 架构](../../../engineering/native/harmonyos.md)。

## 本地环境

macOS arm64；DevEco 内置 Node 18.20.1、ohpm 6.1.2.285、hvigor/plugin 6.24.4、
HarmonyOS SDK 6.1.1.125（API 24 工具）、Native Clang 15.0.4、CMake 3.28.2。
生成工程的兼容/目标声明为 `5.0.0(12)`。组件生产和消费使用同一受检工具链。

## 已执行的验收

| 检查 | 结果与边界 |
| --- | --- |
| 共享源码 | 同步脚本纳入 HarmonyOS；C++/C ABI 来源与 Apple、Android 一致 |
| C ABI | CMake Release 的 C 客户端测试通过，包含错误、输出不变、取消与会话隔离 |
| 宿主 Node-API | 使用生产 bridge.cpp 编译宿主插件；完整 int64、溢出、非法输入、类型标记、取消、重叠调用拒绝、关闭及 GC 保活通过 |
| ArkTS 包装与模型 | SDK TypeScript 编译器转译实际非 UI 源码，在宿主测试输入复制、串行队列、取消、关闭、会话隔离与 Fake 注入通过 |
| 字节码 HAR | contracts、sharedcore、homefeature 三个 SDK 真实编译并独立发布；下游使用预编译 contracts |
| 原生切片 | SharedCore 的 arm64-v8a 和 x86_64 ELF 库编译、打包通过；功能 HAR 不携带原生核心 |
| 原生符号 | 发布未剥离库；实际 readelf 检查包含 `.debug_info` 与 `.debug_line` |
| Hypium | 3 项通过：应用标识、已发布 HomeFactory 注入 Fake、取消订阅及幂等通知 |
| DI | 组件/壳构造图分别生成；缺失依赖与环路反例正确失败；真实 ArkTS 编译校验生成调用 |
| 直接构建门禁 | 壳描述人为引入缺失绑定时，直接 hvigor 构建失败；恢复后正常构建 |
| 产品 HAP | `make verify` 通过，产出无签名 HAP，包含五类设备声明、两个 ABI 的唯一核心库与 libc++ 运行库 |
| 设备测试包 | `make build-device-tests` 成功编译实际 SharedCore 调用/关闭/取消/隔离测试；未在设备执行 |
| 单组件升级 | HomeFeature 0.1.1 单独发布，仍消费 contracts 0.1.0，显式锁定安装后 HAP 构建通过 |
| 本地覆盖限制 | 实际设置覆盖后，直接 hvigor 的 Release 和 CI 构建均按预期拒绝；清除后恢复 |
| 无源码消费 | 移走 `components/` 和 `shared/`，执行 clean 后 Debug/Release HAP 均构建成功 |
| Python 分发 | wheel、sdist、从 sdist 重建 wheel 的 472 项资源字节/执行位一致，全部七类模版安装生成通过 |
| 初始化流程 | `make components-bootstrap`、`make bootstrap`、`make doctor`、冻结第三方锁校验通过 |
| Python 回归 | 新增 10 项组件测试；核心套件 199 项通过；平台套件 11 项通过（Swift 缓存受限单项改用临时缓存复测通过） |

宿主转译测试不等于 ArkTS VM/设备运行；native 交叉编译不等于对应设备运行。
Hypium 的 Fake 服务测试验证公共组件契约，不能代替真实 Node-API 在 HarmonyOS 上的执行。

## 可复现入口

配置工具链 PATH、DEVECO_SDK_HOME 与 HOS_SDK_HOME 后，全新生成工程：

```sh
make components-bootstrap
make bootstrap
make core-test
make test-native
make verify-di
make verify
make build-device-tests
```

源码移除验收应在可丢弃的生成工程中进行：把 `components/`、`shared/` 移到产品之外，
分别执行以下两条命令，再恢复源码目录：

```sh
hvigorw clean assembleHap --mode module -p module=entry@default --no-daemon
hvigorw clean assembleHap --mode module -p module=entry@default -p buildMode=release --no-daemon
```

产品与组件锁必须保留；不需要源代码来解析、安装或验证已发布 SDK。
原生设备测试位于 `entry/src/ohosTest/ets/test/List.test.ets`。连接受支持设备并配置
合法测试签名后，可通过 DevEco 执行该测试集；当前没有已连接设备或本次签名凭证。

本地临时日志位于 `/tmp/biucing-harmony-work/`，不随模版交付。
仓库提供手动触发的 `harmonyos-components.yml`，需要配置 `harmonyos-sdk611` runner；
本轮没有远端执行记录，不应将该工作流视为已经启用的合入门禁。

## 明确未完成的外部验收

- 真机 `hdc list targets` 仍为空；本地 DevEco 模拟器执行已由 2026-12-01 复验收录（见文末），真机运行结果仍缺。
- 当前 SDK 明确拒绝 armeabi-v7a；不声明支持该架构或其他应用模型的轻量手表。
- 手表旋钮/圆屏、电视遥控器焦点、大屏多窗口、无障碍与性能/功耗需产品级验收。
- 没有使用真实开发者签名、上传市场或配置远端产物/符号服务器。
- 当前核心是架构示例，没有真实业务数据库、格式迁移、跨设备同步或进度回调。

hvigor 在字节码 HAR 的资源合并阶段会输出同名资源重复声明警告；本次对应同一组件
资源在 SDK 与生成中间资源表中的重复来源，编译和打包通过。业务组件增加资源后仍需
检查命名冲突及最终设备显示，不能把本次结果扩展为任意资源组合的兼容保证。

<a id="2026-12-01-0110-工具链统一后本地复验"></a>
## 2026-12-01 0.11.0 工具链统一后本地复验

0.11.0（`ae24149` 统一本地开发环境与初始化）将工具链对齐到 DevEco 26.0.0.105（Node 24.14.1、Hvigor 插件 6.26.8、ohpm 26.0.0.630）并区分宿主测试、设备测试包构建与设备执行。本节记录同日在全新生成工程上的复验，并首次获得本地模拟器设备执行证据。环境：macOS arm64；biucingcli 0.11.0；DevEco Studio 26.0.0；本地模拟器实例 `Huawei_Phone`（HarmonyOS 5.0.0.150 emulator dev/log 版、API 16、aarch64，无头 `-noWindow` 冷启动，hdc 目标 `127.0.0.1:5555`）。

| 检查 | 命令 | 结果 |
| --- | --- | --- |
| 环境检查 | `make doctor` | 通过：工具链与 `dependencies/toolchain.json` 完全一致 |
| 组件初始化 | `./scripts/components bootstrap` | 字节码 HAR 发布并精确锁定 |
| 依赖安装 | `./scripts/harmony-env install` | ohpm 精确锁定，含 registry 与完整性校验 |
| 宿主测试 | `make test` | C++ 核心 1/1；Node-API 桥 int64/取消/关闭/隔离/GC 保活；宿主 ArkTS 与 DI 反例全部通过 |
| HAP 构建 | `make build` | `assembleHap` 成功，产出 `entry-default-unsigned.hap`（约 2.9MB） |
| 静态检查 | `make lint` | Lint guard 通过 |
| 产物指纹 | `make artifact-info` | 未签名 HAP 的 SHA-256 记录于证据目录 |
| 设备测试包 | `make build-device-tests` | `entry-ohosTest-unsigned.hap` 编译成功 |
| 模拟器启动 | DevEco `Emulator -start Huawei_Phone -noWindow` | 冷启动完成，hdc 目标 `127.0.0.1:5555` |
| HAP 安装 | `hdc install`（未签名） | 应用与 ohosTest 包安装成功（dev/log 模拟器版接受未签名包） |
| 设备执行 | `HDC_TARGET=127.0.0.1:5555 make test-device` | 3 项通过、0 失败：真实二进制调用与 int64 保留、会话隔离与取消/关闭拒绝、窗口模型保留与独立所有者关闭 |
| 应用启动 | `aa start -a EntryAbility` | 前台运行（FOREGROUND），进程存活 |

设备测试类为 `Published SharedCore on HarmonyOS`，通过生产 Node-API 桥在 ArkTS VM 中执行。验证会话的文件沙箱拦截了 mise 状态、npm 缓存、ohpm `.mtime` 与模拟器用户目录写入；复验用 `MISE_STATE_DIR`、`npm_config_cache`、运行期 `HOME` 指向 /tmp 副本以及模拟器实例路径重写完成，属验证环境绕过，不是模板行为，常规工作站按 README 直接运行。本轮 hvigor 仍输出 `core_description` 同名资源警告，编译与打包通过，与上文 2026-09 记录一致。

边界：模拟器为 5.0.4(16) 开发版，未签名安装仅在该版本可行；真机运行、正式签名、release/AppGallery 交付与 DevEco GUI 同步仍未验收。小体积证据（`result.json`、`output.log`、两个 HAP 的 SHA-256 与摘要）位于 `/tmp/biucing-harmony-verify-evidence/`，属开发机临时证据，不随模版交付。
