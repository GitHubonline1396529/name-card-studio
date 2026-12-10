# AGENTS.md

`name-card-studio` 的开发者索引。人和 AI 助手都从这里开始。

> **改代码前**先读 `docs/development/coding-conventions.md`；改 Python 读 `python-style.md`，改前端读 `frontend-style.md`。
> **改结构前**先读 `docs/development/architecture.md`。
> **加页面或改 docstring 前**读 `docs/development/docs-workflow.md` 与 `docs/development/docstring-guide.md`。
> **改完代码**同步更新对应文档，对应关系见 `docs/development/about-docs.md`。

## 硬规则摘要

完整条文见[编码规范](docs/development/coding-conventions.md)，这里只列最容易被忽略的几条：

- docstring 用英文，Google 风格，公开模块、类、方法、函数都要有；`Args:` 不重复类型。
- 改代码同时更新对应文档，别把“以后补文档”留到下一轮。
- 用户可见中文集中在 `src/messages.py`、CLI 的 `print()` 与前端页面，业务代码里不散落中文字符串。
- 日志用 `logging` 且写英文，不用 `print`；CLI 输出是例外。
- 前端 `.js`、`.html`、`.css` 用 Prettier：2 空格、双引号、分号、80 列；注释与 JSDoc 用英文，用户可见文本用中文。
- 改 `web/` 后运行 `npm run check`；Node 24+ 只用于前端开发与 CI，不是运行时依赖。
- 前端共享逻辑放 `web/*-model.js` 并补 `tests/web/` 测试；`web/boot-errors.js` 与 HTML 内联启动脚本保留 ES5 豁免。
- 提交信息用 Conventional Commits，标题与正文用英文；用户可见变更写 `CHANGELOG.md`。
- 默认开短分支；`main` 只接受能一次 `revert` 的白名单改动；多条改动同时落地时先在 `integration` 组合验证，用户可见改动还要在生产机的验收实例上按清单走查，验收通过后逐条 PR，最后复位，不合并回 `main`。判定表见[Git 与发布](docs/development/git-workflow.md#分支与合并)。
- 多 worktree 并行开发是可选的，参考[并行开发与 worktree](docs/development/worktrees.md)；无论采用哪种方式，都不要共享 `data/`、运行时配置或模型，开发实例避开 8765，`integration` 只做组合验证与验收，验收通过后复位。
- 不要在源码文件头写版本号；版本以 `pyproject.toml` 为准，发版后补 Git 标签。
- 发布或改分支流程前先读[Git 与发布](docs/development/git-workflow.md)。
- `.py` 行宽 80 列；`.md` 一段一行，不硬折行。
- 仓库内部配置文件用英文注释并写文件头，不写作者、日期或许可证；`config/*.yaml` 注释也使用英文，用户可见显示名、提示词与字段中文说明保持中文，详见[仓库文件与配置](docs/development/repository-files.md)。
- 80 列覆盖配置文件注释与文本；长 URL、JSON 值与 `.gitmessage` 的 72 列是例外。
- `.md` 中文与英文、数字之间留 1 空格，中文内括号用半角 `()` 并加空格。
- 禁止 ASCII art，目录树用表格替代，流程与数据流用编号列表。
- 站内链接用相对 `.md`，跨页锚点用中文锚点。
- 接口与 WebUI 不暴露绝对路径，统一用 `src/core/fs.py` 的 `display_path` 与 `redact_text`。

## 项目结构

| 路径 | 职责 |
|---|---|
| `main.py` | CLI 入口，分发 serve、batch、export、migrate |
| `src/config.py` | 路径、字段、阈值与 `config/app.yaml` 加载 |
| `src/messages.py` | 后端用户可见提示，集中管理 |
| `src/cli.py` | 子命令实现 |
| `src/auth/` | 账号、scrypt 密码哈希、SQLite 会话与角色判断 |
| `src/core/` | 异常、状态、复核状态、微信标记、重复判定、删除归属、时间、文件与路径脱敏、内网地址检测、文本与二维码生成工具 |
| `src/storage/` | 卡片库，含 `meta.json`、索引、回收站 |
| `src/pipeline/` | 预处理、OCR、二维码、规则抽取、合并 |
| `src/llm/` | Provider 调用、缓存与本地 llama.cpp 管理 |
| `src/providers/` | YAML 配置、加密、优先级选择与模板 |
| `src/services/` | 业务编排，含 OCR、批量抽取、迁移与应用配置读写 |
| `src/export/` | Excel 样式、重复检测、行写入 |
| `src/exporter.py` | Excel 导出入口 |
| `src/web/` | FastAPI 应用、任务队列、路由与数据视图接口 |
| `web/` | 前端静态文件，含归档、数据视图、模型配置、用户管理与应用配置；含纯逻辑 `*-model.js` |
| `tests/web/` | Vitest + jsdom 前端单元测试 |
| `package.json` | 前端 ESLint、Prettier、Stylelint、html-validate 与 Vitest 工具链 |
| `eslint.config.js`、`.htmlvalidate.json`、`vitest.config.js` | 前端检查与测试配置 |
| `config/*.default.yaml` | 全局与 Provider 默认配置，入库 |
| `config/providers.example.yaml` | Provider 完整注释模板，入库 |
| `config/prompts/` | LLM 提示词，按语言分目录 |
| `tests/` | pytest 测试，含合成名片生成器 `card_factory.py` |
| `scripts/` | 人工运行的工具，含离线评估与一次性迁移脚本 |
| `.github/` | CI、文档部署、issue 与 PR 模板、依赖更新 |
| `docs/` | MkDocs 文档源 |
| `README.md` | 面向使用者的介绍、快速开始与限制 |
| `CONTRIBUTING.md` | 贡献流程与提交前检查 |
| `SECURITY.md` | 漏洞报告与部署边界 |
| `CHANGELOG.md` | 用户可见变更与版本记录 |
| `LICENSE` | MIT 许可证 |
| `mkdocs.yml` | 导航、主题、插件与扩展配置 |
| `pyproject.toml` | ruff、pytest、覆盖率配置 |
| `requirements.txt` | 运行时依赖 |
| `requirements-dev.txt` | 开发依赖 |
| `data/` | 运行时卡片库，不进版本库 |

## 快速索引

| 主题 | 位置 |
|---|---|
| 关于开发文档 | `docs/development/about-docs.md` |
| 架构与数据流 | `docs/development/architecture.md` |
| 编码规范 | `docs/development/coding-conventions.md` |
| Python 规范 | `docs/development/python-style.md` |
| 前端规范 | `docs/development/frontend-style.md` |
| Markdown 规范 | `docs/development/markdown-style.md` |
| 仓库文件与配置 | `docs/development/repository-files.md` |
| 安全与路径脱敏 | `docs/development/security.md` |
| Git 与发布 | `docs/development/git-workflow.md` |
| 并行开发与 worktree (可选) | `docs/development/worktrees.md` |
| Docstring 示例 | `docs/development/docstring-guide.md` |
| 文档工作流 | `docs/development/docs-workflow.md` |
| 待办 | `docs/development/todo.md` |
| 测试 | `docs/development/testing.md` |
| API 参考 | `docs/development/api-reference.md` |
| 数据格式 | `docs/reference/data-format.md` |
| Provider 配置 | `docs/reference/providers.md` |
| 全局配置 | `docs/reference/app-config.md` |
| CLI 用法 | `docs/usage/cli.md` |
| 部署与并发 | `docs/usage/deployment.md` |
| 模块 | `docs/usage/modules.md` |
| 账号与权限 | `docs/usage/auth.md` |
| WebUI 概览 | `docs/usage/webui.md` |
| 名片归档 | `docs/usage/webui-archive.md` |
| 数据视图 | `docs/usage/webui-data-view.md` |
| 模型配置 | `docs/usage/webui-models.md` |
| 用户管理 | `docs/usage/webui-users.md` |
| 应用配置 | `docs/usage/webui-settings.md` |
| 业务逻辑 | `docs/business/index.md` |
| 常见问题 | `docs/usage/troubleshooting.md` |

## 常用命令

这里用当前 checkout 根目录的 `.\.venv\Scripts\python.exe`，不依赖虚拟环境是否已激活；多 worktree 的依赖安装与端口约定见[并行开发与 worktree](docs/development/worktrees.md)。面向用户的文档则用 `python` 简写并就地说明，区别见[快速开始](docs/usage/quickstart.md#命令写法)。

```powershell
.\.venv\Scripts\python.exe main.py            # 启动 WebUI
.\.venv\Scripts\python.exe main.py export     # 只导出 Excel
.\.venv\Scripts\python.exe scripts\migrate_env_to_yaml.py --dry-run  # 预览旧配置迁移
.\.venv\Scripts\python.exe scripts\migrate_cooperator.py --dry-run  # 预览旧卡补齐合作业务员字段
.\.venv\Scripts\python.exe -m ruff format .   # 格式化
.\.venv\Scripts\python.exe -m ruff check .    # Lint
.\.venv\Scripts\python.exe -m yamllint --strict .   # YAML 配置检查
.\.venv\Scripts\python.exe -m pytest          # 测试
.\.venv\Scripts\python.exe -m mkdocs serve    # 预览文档
.\.venv\Scripts\python.exe -m mkdocs build --strict   # 严格构建，提交前必跑
npm ci                                        # 安装前端开发依赖
npm run check                                 # 前端 lint、格式检查与测试
npm run format                                # 前端格式化
```

可选的提交检查 (未安装不影响提交)：

```powershell
.\.venv\Scripts\python.exe -m pre_commit install --hook-type commit-msg
.\.venv\Scripts\python.exe -m pre_commit install
.\.venv\Scripts\python.exe -m commitizen check --rev-range HEAD~1..HEAD
```

## 关键约束

- **用户数据优先**：`data/` 是唯一数据源，`meta.json` 字段与 Excel 列顺序不能随意改。
- **配置统一放 `config/`**：运行时读取 `app.yaml` 与 `providers.yaml`，不再读取 `.env`。
- **中文用户提示**：不追求全英文；标识符、docstring 与 JSDoc 用英文，提示与文档用中文。
- **公开 API 必须有 docstring**：MkDocs 用 mkdocstrings 从 docstring 生成 API 参考。
- **Provider 密钥不外泄**：API 与 WebUI 只返回 `key_mode` 和 `key_hint`，不返回原文或密文。
- **图片和二维码不出本机**：只有 OCR 文本会发给云端 LLM。
- **验收副本也是用户数据**：只放生产机本地磁盘，只绑 `127.0.0.1`，一轮结束删除，不写回生产 `data/`。
- **改 prompt 不需要手动升版本**：缓存键包含 prompt 内容摘要，内容变即失效。
- **OCR 引擎不是线程安全的**：所有 OCR 调用必须经过全局锁串行。
- **只跑单 worker**：任务表、批量占用与登录限流都在进程内存里，多 worker 会分叉状态。
- **测试不碰真实数据**：统一使用 `isolated_config` 夹具。
- **前端不引入构建步骤**：`web/` 直接由 FastAPI 托管，Node 只用于开发检查。
- **动态 HTML 必须转义**：前端所有插值走 `esc()` 或 `textContent`。
- **前端测试放 `tests/web/`**：不要放进 `web/`，否则会被静态托管并影响构建号。

## 提交前检查

| 项目 | 通过标准 |
|---|---|
| 格式 | `ruff format --check` 无输出；`npm run format:check` 通过 |
| Lint | `ruff check` 输出 `All checks passed!`；ESLint、Stylelint、html-validate 无错误 |
| 配置 | 仓库配置文件有英文文件头；`yamllint --strict .` 通过 |
| 测试 | `pytest` 与 `npm run test` 全绿，且未触碰真实 `data/` |
| 前端 | 改 `web/` 时 `npm run check` 通过，导出函数有 JSDoc |
| 依赖 | 不共享 `data/` 与运行时配置；多 checkout 时依赖与端口按需隔离 |
| 验收 | 用户可见改动有 PR 描述中的验收结论；验收实例只绑 `127.0.0.1`，副本 `data/` 已删除 |
| 文档 | `mkdocs build --strict` 通过 |
| 提交信息 | 安装可选工具后，`cz check --rev-range HEAD~1..HEAD` 通过 |
| 排版 | 树形字符、全角括号、单独 `---` 行为 0 |
