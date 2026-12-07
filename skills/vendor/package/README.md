# Desktop Taste Skills

Desktop Taste Skills 是一个 **DSH（DeepSeek Harness）技能套件**：帮助 coding Agent 设计、实现、重设计、审计或文档化 macOS / Windows 桌面应用 UI，产出有品味的桌面界面，而不是网页壳或模板化 SaaS 仪表盘。

![npm version](https://img.shields.io/npm/v/desktop-taste-skills)
![license](https://img.shields.io/npm/l/desktop-taste-skills)
![GitHub release](https://img.shields.io/github/v/release/Practice019/desktop-taste-skills)

## 包含的技能

套件以 `desktop-router` 为唯一路由入口，13 个专项技能全部内嵌在路由文件夹内，由路由表按需调度：

| 子技能 | 职责 |
| --- | --- |
| `desktop-taste` | 原套件入口：边界定义与原始流程 |
| `desktop-design-read` | 编码前 brief gate，产出 Desktop Read |
| `desktop-art-direction` | 提出并推荐 2-3 个明确 Art Direction |
| `desktop-visual-draft` | ImageGen 生成可评审的桌面窗口设计稿 |
| `desktop-native-feel` | 判断并改进原生感，避免网页壳 |
| `desktop-layout-composition` | 布局类型、窗口构图与区域边界 |
| `desktop-typography-density` | 排版层级、间距与信息密度 |
| `desktop-motion-interaction` | 动效、状态反馈与交互手感 |
| `desktop-brand-system` | 克制可用的产品品牌表达 |
| `desktop-audit` | 审计已有桌面 UI 并给出诊断 |
| `desktop-redesign` | 审计诊断转可实施方案 |
| `desktop-qa` | 交付前 QA 检查 |
| `desktop-design-md` | 生成/更新桌面版 DESIGN.md |

## 安装

### DSH（DeepSeek Harness）

把 `skills/desktop-router/` 整个目录复制到用户级技能目录：

```bash
# 项目内或用户级任选其一
cp -r skills/desktop-router ~/.dsh/skills/desktop-router
# Windows PowerShell
Copy-Item -Path skills\desktop-router -Destination "$env:USERPROFILE\.dsh\skills\desktop-router" -Recurse
```

DSH 会自动扫描到 `desktop-router` 技能。桌面 UI 任务命中路由后，路由表会指示 `read ~/.dsh/skills/desktop-router/<子技能>/SKILL.md` 获取完整指令。

### 其他支持 SKILL.md 的 Agent 环境

同样将 `skills/desktop-router/` 复制到环境的技能目录即可。

## 使用

桌面 UI/UX 任务（设计、实现、重设计、审计、QA、设计稿、DESIGN.md）会命中 `desktop-router`，由其路由到具体子技能。Web/移动端/纯工程任务不属于本套件范围。

## 开发与校验

```bash
npm run validate   # 校验所有 SKILL.md 的 frontmatter 与行尾
```

## License

MIT
