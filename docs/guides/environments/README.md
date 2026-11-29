---
title: "团队环境指南"
status: current
owner: project-maintainers
updated: 2026-11-27
---

# 团队环境指南

[English](README.en.md)

各模板的可重复环境配置与工具职责。架构规则以工程文档为准。

| 文档 | 状态 |
| --- | --- |
| [Android 团队环境标准](android.md) | current |
| [Apple 团队环境标准](apple.md) | current |
| [HarmonyOS 团队环境标准](harmonyos.md) | current |
| [微服务团队环境标准](micro-service.md) | current |
| [Web 服务团队环境标准](web-service.md) | current |

[文档地图](../../README.md)。

## 开发环境职责

前端（CSR/SSG/SSR）、web-service、micro-service、worker 使用 Docker + Make：
`make bootstrap` 准备开发容器，`make verify` 在容器内执行检查。Dockerfile 管理运行时
和 CLI 版本，Make/Compose 默认值须与其一致。这些模板不提供 mise 配置、工具脚本或
本机任务别名；自定义本机开发不属于模板承诺支持的环境。需要运行中的 Docker 引擎和
Docker Compose；Brewfile 只声明可选的宿主机辅助工具，不安装项目运行时。

Apple、Android、HarmonyOS 保留 `.mise.toml` 和 `scripts/tools`。安装 mise、检查配置后使用：

```sh
make tools-install
make tools-doctor
mise run bootstrap
mise run verify
```

原生任务激活工具后调用现有 Makefile 与平台工具链；直接调用原生 bootstrap 也会激活 mise。
`./scripts/tools exec COMMAND` 支持非交互式执行。Xcode、SDK、模拟器和系统依赖继续
由各自的初始化与 doctor 流程管理。Apple 使用真实用户目录安装工具，Tuist 命令保留隔离
目录。Java 主版本是兼容约束，可用 `mise lock` 固定解析后的版本。容器镜像不安装 mise。

前端 CSR/SSG/SSR 同时提供 Dev Container 配置。编辑器与宿主机 Make 命令使用同一个
常驻的非 root 开发服务和依赖卷；bootstrap 安装依赖，容器内 Make 命令直接执行 pnpm。
UID/GID、端口与容器生命周期细节见生成项目的 README。
