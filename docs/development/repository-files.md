# 仓库文件与配置

本页说明仓库根目录、`.github/` 与 `config/` 下的配置文件如何写文件头、使用什么注释语言、如何遵守 80 列规则，以及改动时应该同步哪些文档。业务代码规范见 [Python 规范](python-style.md) 与 [前端规范](frontend-style.md)，Markdown 排版见 [Markdown 文档规范](markdown-style.md)。

## 目标与范围

配置文件也是代码的一部分：它们决定 CI、编辑器、Git、文档站与运行时行为。缺少文件头时，维护者只能从文件名猜测用途；注释语言不统一时，同一批文件会出现两套阅读习惯；没有行宽约定时，长段落会在 review 中反复讨论。

本页覆盖以下范围：

| 范围 | 例子 |
|---|---|
| 仓库点文件 | `.editorconfig`、`.gitattributes`、`.gitignore`、`.gitmessage`、`.prettierignore` |
| 工具链 YAML | `.pre-commit-config.yaml`、`.yamllint.yaml`、`mkdocs.yml`、`.github/workflows/*.yml` |
| 工具链 TOML 与 TXT | `pyproject.toml`、`requirements.txt`、`requirements-dev.txt` |
| 前端工具链 | `eslint.config.js`、`vitest.config.js`、`package.json` |
| 运行时配置模板 | `config/app.default.yaml`、`config/providers.default.yaml`、`config/providers.example.yaml` |
| 生成、第三方与占位文件 | `package-lock.json`、`web/icons/LICENSE.txt`、`.nvmrc`、`input/.gitkeep` |

不覆盖 `src/`、`tests/`、`scripts/` 下的业务代码，也不覆盖 `docs/` 的 Markdown 正文。`config/prompts/**` 是提示词内容，不是工具链配置，按提示词语言维护。

## 文件分组

### 仓库工具与元数据

这些文件面向开发者和 CI，注释统一使用英文，并在开头写文件头。

| 文件 | 作用 | 维护方式 |
|---|---|---|
| `.editorconfig` | 编辑器默认编码、换行、缩进与行宽 | 修改缩进或行宽时同步本页与 [编码规范](coding-conventions.md) |
| `.gitattributes` | Git 换行与二进制文件规则 | 新增二进制扩展名时先改这里，再提交资源 |
| `.gitignore` | 忽略运行时数据、缓存、密钥与构建产物 | 新增项目路径时写英文注释，并用 `git check-ignore -v` 验证 |
| `.gitmessage` | 提交信息模板 | 跟随 [Git 与发布](git-workflow.md) 的 Conventional Commits 规则 |
| `.pre-commit-config.yaml` | 可选的本地 Git hook | `rev` 与 `requirements-dev.txt` 的版本区间保持一致 |
| `.prettierignore` | Prettier 跳过的路径 | 新增生成目录时同步这里，不要靠 Prettier 报错 |
| `.yamllint.yaml` | YAML 语法、行宽与注释检查 | 修改 80 列或忽略目录时同步本页与 CI |
| `mkdocs.yml` | 文档站导航、主题、插件与扩展 | 新增页面必须登记 `nav`，改完跑严格构建 |
| `pyproject.toml` | Python 项目元数据与 Ruff、pytest、coverage、commitizen 配置 | 版本只在 `[project].version` 修改；改工具配置后跑对应检查 |
| `requirements.txt` | 运行时 Python 依赖 | 新增依赖时写一句英文原因，并确认不需要放进开发依赖 |
| `requirements-dev.txt` | 测试、Lint、文档与可选 Git hook 依赖 | 与 `.pre-commit-config.yaml`、CI 安装步骤保持一致 |
| `.github/CODEOWNERS` | 默认 review 负责人 | 调整负责人或目录边界时同步这里 |
| `.github/dependabot.yml` | pip、npm 与 GitHub Actions 的自动更新 | 新增包管理器时增加对应 ecosystem |
| `.github/workflows/ci.yml` | Python、前端与 secret 检查 | 与 `pyproject.toml`、`.nvmrc`、`package.json` 的版本保持一致 |
| `.github/workflows/docs.yml` | GitHub Pages 文档发布 | 只从 `main` 发布，PR 检查交给 `ci.yml` |
| `eslint.config.js` | 前端 JavaScript Lint 与 JSDoc 规则 | 改规则后跑 `npm run check` |
| `vitest.config.js` | 前端单元测试环境与收集范围 | 改测试布局时同步 [测试](testing.md) |

### 运行时配置模板

这些文件由程序读取或复制，注释统一使用英文；字段级中文说明放在参考页，避免 YAML 注释与文档各写一套互相漂移的中文解释。

| 文件 | 作用 | 维护方式 |
|---|---|---|
| `config/app.default.yaml` | 全局配置默认值，首次运行复制为 `config/app.yaml` | 同步 `src/config.py`、WebUI 应用配置表单与 [全局配置](../reference/app-config.md) |
| `config/providers.default.yaml` | Provider 默认条目，首次运行复制为 `config/providers.yaml` | 同步 `src/providers/` 与 [Provider 配置](../reference/providers.md) |
| `config/providers.example.yaml` | Provider 完整模板与字段说明 | 新增或删除 Provider 字段时同步模板与参考页 |
| `config/prompts/zh/*.md` | 中文 LLM 提示词 | 按提示词内容维护，不套用配置文件的英文文件头 |

运行时文件 `config/app.yaml` 与 `config/providers.yaml` 可能含本地路径或密钥，不进入版本库，也不在本页登记为模板。

### 特殊文件处理

JSON 不允许注释，生成文件不应手改，第三方许可证必须保持原文。这些文件只在表格中登记用途。

| 文件 | 处理 |
|---|---|
| `.prettierrc.json` | Prettier 选项；修改后跑 `npm run format:check` |
| `.stylelintrc.json` | Stylelint 规则；修改后跑 `npm run lint:css` |
| `.htmlvalidate.json` | html-validate 规则；修改后跑 `npm run lint:html` |
| `package.json` | 前端工具链与脚本；用 `description` 与 `license` 字段表达用途，不写注释 |
| `package-lock.json` | npm 生成；只通过 `npm install` 更新，不手工编辑 |
| `.nvmrc` | Node 主版本；与 `package.json` 的 `engines` 和 CI 的 `node-version` 保持一致 |
| `input/.gitkeep` | 空目录占位；没有可写内容 |
| `web/icons/LICENSE.txt` | Lucide 图标许可证；保持原文，不改写 |
| `.github/ISSUE_TEMPLATE/*.yml` | 用户可见表单；字段标签保持中文，可加英文维护注释 |
| `LICENSE` | 仓库级 MIT 许可证；不添加第一方文件的重复许可证头 |

## 文件头 { #file-header }

可写注释的文件在开头使用同一结构：

```text
# <one-line purpose>
#
# <who reads it, when it is used, what breaks if changed>
#
# Maintenance:
# - <safe edit steps>
# - <checks to run>
#
# See also:
# - docs/development/repository-files.md
# - <topic page>
```

约定如下：

1. 第一行是一句话职责，使用祈使句或名词短语，句末不加句号。
2. 第二段说明谁读取这个文件、什么时候生效、改错会影响什么；控制在 1 到 3 句。
3. `Maintenance:` 写可执行的维护步骤，例如同步哪个源文件、跑哪条检查；不写“注意维护”这类空话。
4. `See also:` 只放站内相对链接或仓库路径，至少包含本页，再放对应主题页面。
5. 文件头不写作者、创建日期、版本号或许可证；作者与日期由 Git 记录，许可证由根目录 `LICENSE` 与 `pyproject.toml` 统一声明。
6. 示例集中在本页，文件头不重复大段示例；配置模板本身的内容就是示例。
7. `.gitmessage` 使用 72 列，并保持头部简短，因为它会出现在每次提交的编辑器里。
8. JSON 配置不写文件头，在本页表格中登记；不要把 JSON 改成 YAML 或 JS 只为写注释。

## 注释语言

| 位置 | 语言 | 说明 |
|---|---|---|
| 仓库工具与元数据注释 | 英文 | 面向开发者与 CI |
| `config/*.yaml` 注释 | 英文 | 面向开发者；字段中文说明见参考页 |
| `config/prompts/zh/` | 中文 | 提示词内容，不是注释 |
| `.github/ISSUE_TEMPLATE/*.yml` 字段标签 | 中文 | 面向 issue 提交者 |
| 配置文件中的显示名、`description`、`name` 值 | 中文可保留 | 用户可见值，不强制翻译 |
| `docs/`、`README.md`、`CONTRIBUTING.md` | 中文 | 面向用户与贡献者 |

原则：**开发者阅读的注释用英文，用户阅读的说明用中文。** 运行时 YAML 的注释改英文后，中文用户仍可通过 [全局配置](../reference/app-config.md)、[Provider 配置](../reference/providers.md) 与 WebUI 表单理解字段。

## 80 列与折行 { #line-length }

80 列按字符数计算，不按中文显示宽度计算。适用于上表中的仓库工具文件、运行时配置模板与 `requirements*.txt`。

| 类型 | 80 列 | 执行方式 |
|---|---|---|
| YAML 注释与文本 | 是 | `yamllint --strict .` |
| TOML 注释 | 是 | `.editorconfig` 与 review |
| `requirements*.txt` | 是 | `.editorconfig` 与 review |
| 点文件注释 | 是 | `.editorconfig` 与 review |
| JS 配置文件 | 是 | Prettier 现有检查 |
| JSON 配置 | 不适用 | 字符串不能折行 |
| Markdown | 否 | 一段一行，不硬折行 |

例外只包括无法在不改变语义的前提下折行的内容：

1. 长 URL，例如 `pyproject.toml` 的 Changelog 链接；
2. JSON 字符串、npm script 与 JS 长字符串字面量；
3. `.gitmessage` 的 72 列提交信息规则；
4. 第三方许可证原文。

YAML 检查命令：

```powershell
.\.venv\Scripts\python.exe -m yamllint --strict .
```

`yamllint` 配置在 `.yamllint.yaml`，忽略 `.venv/`、`node_modules/`、`site/` 与运行时数据目录。不要用 pre-commit 的 `check-yaml` 替代它：`mkdocs.yml` 使用 `!!python/object/apply` 自定义标签，`check-yaml` 无法构造该节点，而 `yamllint` 可以正常解析。

## 文件元数据与许可证

不在文件头罗列作者、日期、版本或许可证。原因与 [Git 与发布](git-workflow.md#文件头) 一致：

1. 作者与修改时间由 `git log`、`git blame` 与提交记录回答。
2. 版本只在 `pyproject.toml` 维护，文件头副本会过期。
3. 仓库级许可证是根目录 `LICENSE` 的 MIT，`pyproject.toml` 也声明了 `license` 与 `authors`。
4. 第一方文件逐文件加 SPDX 会产生大量重复；只有第三方或 vendored 资源保留自己的许可证文件，例如 `web/icons/LICENSE.txt`。
5. 生成文件可以在文件头写“由某脚本生成，请勿手改”，但同样不写版本号。

如果未来更换许可证，再按 [Git 与发布](git-workflow.md#文件头) 的例外规则统一处理，不在本次规范中预留逐文件头。

## 维护流程

1. 新增配置文件时，先写文件头，再在“文件分组”表格中登记作用与维护方式。
2. 新增或改名页面时，同步 `mkdocs.yml` 的 `nav` 与 [文档工作流](docs-workflow.md) 的目录表。
3. 修改 `config/*.yaml` 字段时，同步 `src/config.py` 或 `src/providers/`、WebUI 表单与对应参考页。
4. 修改工具版本时，同步 `requirements-dev.txt`、`.pre-commit-config.yaml` 的 `rev` 与 CI 安装步骤。
5. 删除配置文件时，删除本页表格行与所有引用，再跑 `mkdocs build --strict` 检查断链。
6. 提交前运行 `yamllint --strict .`、`ruff check`、`pytest`、`mkdocs build --strict`；改 `web/` 时再加 `npm run check`。

## 示例

### 依赖文件头示例

```text
# Development, test, lint and documentation dependencies.
#
# Installs the runtime set first, then adds pytest, Ruff, MkDocs, yamllint
# and optional Git hooks. CI installs this file.
#
# Maintenance:
# - Keep Ruff and yamllint versions aligned with .pre-commit-config.yaml.
# - Do not add Node packages here; use package.json.
#
# See also:
# - CONTRIBUTING.md
# - docs/development/repository-files.md
```

### YAML 配置头示例

```yaml
# GitHub Pages deployment for the MkDocs site.
#
# Builds with `mkdocs build --strict` and publishes only from `main`.
# Pull requests are validated by `ci.yml`, not this workflow.
#
# Maintenance:
# - Keep `requirements-dev.txt` as the single documentation dependency
#   source.
# - Do not add pull_request triggers; docs deployment is push-only.
#
# See also:
# - docs/development/docs-workflow.md
# - docs/development/repository-files.md
```

### 运行时配置头示例

```yaml
# Default global configuration.
#
# Copied to config/app.yaml on first run; edit the runtime file, not this
# default. The WebUI settings page writes app.yaml and preserves comments,
# key order and unknown fields.
#
# Maintenance:
# - Keep defaults aligned with src/config.py, the WebUI settings form and
#   docs/reference/app-config.md.
#
# See also:
# - docs/reference/app-config.md
# - docs/development/repository-files.md
```

### JSON 配置例外

`.prettierrc.json` 不能写注释。它的职责与维护方式登记在本页表格中，修改后运行 `npm run format:check`。不要为了加文件头把 JSON 改成 YAML 或 JS。

### 用户可见值例外

`config/providers.example.yaml` 的注释是英文，但 `name: 硅基流动`、`name: 智谱` 与 `name: 本地 llama.cpp` 是用户可见显示名，保留中文。`docs/` 与 `README.md` 的正文也保持中文。

### 堆叠文件头信息的反例

```text
# Author: ...
# Created: 2026-...
# Version: 0.2.0b1
# License: MIT
```

这段头信息会随重构过期，且与 Git、`pyproject.toml` 和 `LICENSE` 重复。文件头只保留职责、维护方式与 See also。

## 相关页面

- [编码规范](coding-conventions.md)：通用原则、语言边界与验证命令；
- [Markdown 文档规范](markdown-style.md)：段落、标题、链接与中文排版；
- [Git 与发布](git-workflow.md#文件头)：提交信息、版本、许可证与文件头政策；
- [文档工作流](docs-workflow.md)：新增页面、导航与严格构建；
- [前端规范](frontend-style.md)：JavaScript、HTML、CSS 与前端工具链；
- [Python 规范](python-style.md)：Python 风格与 docstring；
- [全局配置](../reference/app-config.md)：`config/app.yaml` 字段中文说明；
- [Provider 配置](../reference/providers.md)：`config/providers.yaml` 字段中文说明；
- [测试](testing.md)：测试命令、布局与手动走查。
