# UX/UI designer

[English](README.md) · [Русский](README.ru.md) · [简体中文](README.zh.md)

[![License: MIT](https://img.shields.io/badge/License-MIT-blue.svg)](LICENSE) [![DSH >= 0.2.2-rc.1](https://img.shields.io/badge/DSH-%3E%3D0.2.2--rc.1-blue.svg)](package.json)

UX/UI designer 是一个 DeepSeek Harness 插件包，包含一个 agent 预设和一个委派工具。预设 `UX/UI дизайнер`（id `ux`，order 1.6）出现在会话预设列表中，把设计师人格与 DSH 自带的工具、Design Studio 的行以及人格中列出的设计技能组合在一起。工具 `subagent_ux` 可以从任意会话模式在该预设上启动子代理。插件包本身没有 Host 或 Client JavaScript：不添加侧边栏行、面板或设置页，也不安装技能、模型或 Design Studio，只在 `cordis.patch.yml` 中声明 Loader 行。

## 添加内容

| 行 | 作用 |
| --- | --- |
| agent 预设 `ux` — `UX/UI дизайнер`，order 1.6 | 会话模式：审计已有界面并设计新界面。设计师人格加上 DSH 的文件、搜索、任务、todo、询问用户、`present` 与网络工具，技能工具，压缩，以及 Design Studio 的行。 |
| `subagent_ux` | 一行 `@deepseek-ai/dsh-tool-subagent`，配置 `agentPreset: ux`：在任意模式下启动该预设的子代理。`agent_preset` 接受 `ux`。 |
| Loader 行 `preset-ux`、`tool-subagent-ux` | `cordis.patch.yml` 中插入的两行。没有 Host 入口，没有 `dsh.client`，没有侧边栏行或页面。 |

## 安装

DSH 0.2.2-rc.1 或更新版本。

**在 DSH 中。** 用 **Plugins → Add plugin**，安装规格为 `github:maxisoft-git/dsh-ux-designer`。插件管理器会为整个配置档案安装它；新会话会加载它。

**从本地检出。** 先 `git clone https://github.com/maxisoft-git/dsh-ux-designer.git`，然后用 **Plugins → Add plugin** 安装这个绝对目录。

## 使用

1. 按上面的方式安装插件包，并确认它已在 **Plugins** 中启用。
2. 新建会话，在会话预设列表中选择 `UX/UI дизайнер`。该预设提供自己的一套设计师工具；开始工作前人格会加载需要的技能：审计用 `ux-heuristics`、`accessibility` 和 `refactoring-ui`，新设计用 `ui-design` 加上 `ui-ux-pro-max` 或 `design-taste-frontend` 之一。
3. 做审计时，给出页面或 HTML 文件。agent 会检查真实页面——用配置档案里的浏览器工具，或对文件调用 `preview_page`、在 375、768、1440 下调用 `check_design`——并把每个问题报成 CSS 选择器、实测数字、用户损失什么以及修复方式，按严重程度排序。
4. 做新设计时，agent 只问两三个真正会改变结果的问题，给出一个关键屏的两三个明显不同的方向（各自的配色、字体和一句理由），然后把选中的方向做成由设计变量驱动的真实 HTML/CSS。写完第一个屏幕后调用 `preview_page`，每次改动后调用 `check_design` 和 `look_design`，最多进行三轮“测量—修复”。
5. 在任意模式下，都可以把一份自足的简报委派给同一个设计师：

   ```text
   subagent_ux(
     description="Audit the checkout form",
     prompt="Self-contained brief: the page URL, what to audit, what to return.",
     agent_preset="ux"
   )
   ```

6. 子代理看不到父会话的对话，因此简报必须自带全部信息。结果以完成通知返回：做了什么、文件路径、关键决定，以及仍未解决的部分。

## 配置

配置档案里没有配置键。两行 Loader 和预设的插件列表固定在本插件包的 `cordis.patch.yml` 中；要更换人格、工具或允许委派的预设，需要修改该文件并重新安装插件包。

| 键 | 默认值 | 含义 | 存放位置 |
| --- | --- | --- | --- |
| — | — | 没有配置键。 | `cordis.patch.yml` 的 `preset-ux` 与 `tool-subagent-ux` 行 |

## 数据与网络

插件包没有 runtime 代码：它自身不发起请求，也不保存任何内容。可能访问网络的都来自其预设组合进来的插件，各自有自己的数据流：

- 预设启用了 `@deepseek-ai/dsh-tool-web`，并设置 `fetch: true`。当模型在该预设下搜索或抓取页面时，DSH 会把查询发给配置的搜索提供方并请求该 URL——这是 DSH 自带的网络工具，由该预设启用。从预设中删掉 `tool-web` 行即可把它从设计师身上移除。
- `dsh-design-studio/tool` 和 `dsh-design-studio/skill` 在本地界面里渲染预览，并用本地无头浏览器测量页面；该插件包自身记录了它的数据流。
- 文件、搜索和任务工具在这台机器上、在 agent 工作的会话目录内生效。
- 插件包不写文件、不保留缓存，也没有遥测。

要整体关闭，在 **Plugins** 中停用该插件包：预设和 `subagent_ux` 会随这些行一起消失。

## 安全

[SECURITY.md](SECURITY.md) 说明如何报告漏洞、支持哪些版本以及处理流程。这个插件的专项报告——它读取什么、什么离开机器、使用哪些服务和路径——在 [SECURITY-AUDIT.md](SECURITY-AUDIT.md)。

预设以 DSH 进程的权限运行，因此它的工具可以在会话里读写文件；它不含 shell 工具。请通过 GitHub Security Advisories 私下报告：<https://github.com/maxisoft-git/dsh-ux-designer/security/advisories/new>。请不要为漏洞开公开 issue。

## 要求

- DSH 0.2.2-rc.1 或更新版本（`package.json` 里的 `engines.dsh`）。
- Node.js 22.19.0 或更新版本（`engines.node`）；插件包本身不含 JavaScript runtime 代码。
- 同一配置档案里安装了 `dsh-design-studio` 插件包：预设包含它的 `dsh-design-studio/tool` 与 `dsh-design-studio/skill` 行，提供 `preview_page`、`check_design`、`look_design`、`compare_design`、`handoff_design` 以及 `ui-design` 技能。
- 人格列出的技能存在于配置档案的技能目录中：`ux-heuristics`、`accessibility`、`refactoring-ui`、`ui-ux-pro-max`、`design-taste-frontend`、`ui-design`。

## 开发

```sh
npm run verify       # node scripts/verify-bundle.mjs
```

没有构建步骤、没有 `test` 脚本，也没有依赖。`scripts/verify-bundle.mjs` 是 CI 关卡：清单结构、`dsh.bundle.patch`、`locale/en.json`、`locale/ru.json` 和 `locale/zh.json`、README、`LICENSE`、`CHANGELOG.md`、`SECURITY.md`、`SECURITY-AUDIT.md`、Client 半边声明，以及绝对家目录路径检查。

唯一的 runtime 文件是 `cordis.patch.yml`。要在本地使用检出目录，用 **Plugins → Add plugin** 安装它的绝对路径；改动 patch 后需要重新安装该目录，配置档案才会读到新的行。仓库结构：

- `cordis.patch.yml` — `preset-ux` 与 `tool-subagent-ux` 两行，包括人格文本和预设的插件列表；
- `locale/` — 插件管理器使用的标题与描述；
- `icon.svg`、`assets/icon-180.png` — 图标素材；
- `scripts/verify-bundle.mjs` — CI 检查。

## 许可

MIT © 2026 maxisoft-git
