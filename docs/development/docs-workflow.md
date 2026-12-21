# 文档工作流

本页说明文档站的工具链、目录约定、写作流程与常见渲染问题。写作规范本身见 [Markdown 文档规范](markdown-style.md)，本页只讲“怎么落地”。

## 工具链

| 组件 | 用途 |
|---|---|
| MkDocs | 静态站点生成 |
| Material for MkDocs | 主题与提示块 |
| mkdocstrings | 从 Google 风格 docstring 生成 API 参考 |
| pymdownx | 代码高亮、提示块、Unicode 锚点、任务列表 |

依赖已包含在 `requirements-dev.txt`，安装方式如下。本页命令假定已激活虚拟环境，`python` 指 `.venv` 内的解释器，写法见 [快速开始](../usage/quickstart.md#命令写法)：

```powershell
python -m pip install -r requirements-dev.txt
```

## 目录与导航

| 路径 | 内容 |
|---|---|
| `docs/index.md` | 首页 |
| `docs/usage/quickstart.md` | 安装、虚拟环境与首次启动 |
| `docs/usage/modules.md` | 三个业务模块与两个管理模块的分工 |
| `docs/usage/auth.md` | 登录、角色与数据归属的概念 |
| `docs/usage/webui.md` | WebUI 概览、侧边栏与模块入口 |
| `docs/usage/webui-users.md` | 用户管理操作 |
| `docs/usage/webui-settings.md` | 应用配置操作 |
| `docs/usage/webui-archive.md` | 名片归档模块的拖拽、详情与状态 |
| `docs/usage/webui-data-view.md` | 数据视图模块的列表、详情与二维码 |
| `docs/usage/cli.md` | 命令行用法 |
| `docs/usage/deployment.md` | 主机性能、单 worker、反向代理与升级回滚 |
| `docs/usage/troubleshooting.md` | 常见问题 |
| `docs/business/index.md` | 公司业务规则与客户口径 |
| `docs/reference/` | 数据格式等参考信息 |
| `docs/development/` | 架构、规范、测试、文档与 API 参考 |
| `docs/development/python-style.md` | Python 风格与 docstring 规则 |
| `docs/development/frontend-style.md` | JavaScript、HTML、CSS 与前端测试规则 |
| `docs/development/markdown-style.md` | Markdown 段落、标题、链接与中文排版 |
| `docs/development/repository-files.md` | 仓库配置文件清单、文件头、注释语言与 80 列规则 |
| `docs/development/security.md` | 路径脱敏、XSS、CSRF、密钥与依赖 |
| `docs/development/git-workflow.md` | 提交、分支、版本、更新日志与发布流程 |
| `docs/development/worktrees.md` | 可选的并行开发参考：槽位、依赖与集成分支验证 |
| `docs/development/todo.md` | 未完成事项与维护约定 |
| `docs/changelog.md` | 更新日志聚合页，正文来自根目录 `CHANGELOG.md` |
| `mkdocs.yml` | 导航、主题、插件与扩展配置 |
| `site/` | 构建产物，不进版本库 |

`nav` 是唯一入口，所有页面都必须登记；`mkdocs build --strict` 会对未登记页面给出警告。

`docs/changelog.md` 是聚合页，源码只包含 snippet，H1 来自根目录 `CHANGELOG.md`；不要在这个页面重复写 H1。

## 新增页面

1. 在 `docs/` 下创建 `.md` 文件，页面第一行写唯一的 `#` 标题。
2. 在 `mkdocs.yml` 的 `nav` 中加入条目，路径不带 `docs/` 前缀。
3. 运行严格构建确认无警告。

```powershell
python -m mkdocs build --strict
```

## 写作流程

1. 先确定页面职责，避免与现有页面重复。
2. 正文先写结论与操作步骤，再补充背景与原理。
3. 对照 [Markdown 文档规范](markdown-style.md) 检查段落、标点与括号。
4. 本地预览确认渲染效果，尤其是表格、提示块与代码块。
5. 提交前执行严格构建。

本地预览：

```powershell
python -m mkdocs serve
```

默认地址是 <http://127.0.0.1:8000/>，支持热重载。

## 标题与锚点

锚点由 `mkdocs.yml` 中的 `pymdownx.slugs.slugify` 生成，规则是保留中文与字母数字、丢弃标点、空格转连字符、统一小写。例如：

| 标题 | 锚点 |
|---|---|
| `## 预览分支` | `#预览分支` |
| `## LLM 工具注册与参数类型解析` | `#llm-工具注册与参数类型解析` |
| `## Markdown 文档规范` | `#markdown-文档规范` |

跨页引用直接写中文锚点，例如 `[Markdown 文档规范](markdown-style.md#markdown-文档规范)`。

!!! warning "不要移除 toc 的 slugify 覆盖"
    Python-Markdown 默认的 slugify 会剥离非 ASCII 字符，纯中文标题会退化成 `_1`、`_2` 这类由顺序决定的锚点。一旦插入新标题，旧链接全部漂移。

标题文字可能变化时，改用显式锚点：

```markdown
## 常见问题 { #faq }
```

引用方写 `#faq`。注意 `attr_list` 的 `{ #... }` 是 Python-Markdown 扩展语法，GitHub 网页端不解析，仅在中文锚点确实不稳定时使用。

## API 参考

`docs/development/api-reference.md` 由 mkdocstrings 自动生成，采用“模块引言 + 逐符号引用”的写法：

```markdown
## 规则抽取

`src.pipeline.fields` 负责联系方式的正则提取与版式提示，联系方式字段不经过 LLM。

::: src.pipeline.fields
```

约定：

- 每个模块先写一段中文引言，说明职责、边界与调用方。
- 逐符号引用时使用完整路径，例如 `::: src.storage.card_store.CardStore`。
- 只引用稳定入口，不引用私有实现模块。
- docstring 保持英文，API 页面的说明文字使用中文。
- 符号新增或改名后重新构建，确认页面中出现对应标题。

!!! note "Web 模块采用工厂模式"
    `src.web.app` 只定义 `create_app()`，导入时不会构造 `CardStore()`，因此可以安全地在 API 参考中自动引用；需要运行中的应用时调用工厂，或访问 `src.web:app` 触发懒加载。

## 构建与预览

| 命令 | 用途 |
|---|---|
| `mkdocs serve` | 本地预览，热重载 |
| `mkdocs build` | 生成 `site/` |
| `mkdocs build --strict` | 有警告即失败，提交前必跑 |
| `mkdocs build --clean` | 清理缓存后重建，修改 `mkdocs.yml` 后使用 |

## 已知渲染局限

- **多行 `Returns:`**：griffe 会把 `Returns:` 中每一行解析成独立的 return entry，表现为多条表格行。规避方式是把 `Returns:` 写成单行，细节放正文。
- **中文锚点**：依赖 `pymdownx.slugs.slugify`，移除配置会导致锚点退化。
- **任务列表**：`- [ ]` 由 `pymdownx.tasklist` 渲染为静态复选框，点击不会保存状态，需要打勾时直接改源码为 `- [x]`。
- **`show_source`**：开启后 API 页面会附带源码，页面变长但便于核对；本项目保持与源码一致的展示方式。
- **表格宽度**：长表格在窄屏会横向滚动，属主题行为，不需要手工压缩列宽。

## 页面检查清单

| 检查项 | 通过标准 |
|---|---|
| 标题 | 唯一 H1，层级不跳级 |
| 段落 | 一段一行，无手工折行 |
| 标点 | 中文标点为主，括号为半角 |
| 空格 | 中文与英文、数字之间留 1 空格 |
| 列表 | 多级缩进 4 空格，标点符合规范 |
| 代码块 | 均标注语言 |
| 图形 | 无 ASCII art，流程用编号列表 |
| 链接 | 站内相对 `.md`，锚点可点击 |
| 构建 | `mkdocs build --strict` 通过 |
