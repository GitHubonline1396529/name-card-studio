# Git 与发布

本页记录仓库初始化、提交规范、分支与合并、版本、更新日志、托管与发布流程，以及当前阶段的实施计划。仓库已于 2026-11-18 初始化本地 Git；文中“现在”指本地实施阶段，“托管后”指远程仓库与可见性确定之后。实施时按“实施计划”逐项勾选，完成后删除计划段落，保留规范条文。

当前进度：本地 `main` 已有首次提交 `chore: initial import` 与标签 `v0.1.0a1`；版本、CHANGELOG、README 与 `.gitignore` 已按本页收口；阶段 4 与阶段 5 需要托管或公司决策后再做。

## 背景与目标

当前仓库没有 `.git`，也没有远程地址。项目最初为一次大规模名片整理任务而开发，后续可能由公司留用、停止维护，或由作者继续个人开发。因此本轮只做无论开源还是闭源都成立的事情，把依赖归属、许可证与托管平台的决策留到之后。

本轮目标：

1. 建立本地版本历史，让每次改动可以回退与对比。
2. 统一提交信息、版本号与更新日志，减少“这次改了什么”的沟通成本。
3. 确保 `data/`、真实名片照片、Provider 配置与密钥不进入版本库。
4. 让规范在本地可用，并在未来托管时平滑升级为 PR、CI 与分支保护。

本轮不做：

1. 不决定开源还是闭源。
2. 不添加 `LICENSE`、`CONTRIBUTING.md`、CI 或 fork 流程。
3. 不引入 Git LFS；当前没有需要跟踪的大文件。
4. 不在每个源码文件头记录版本号。
5. 不为尚未存在的协作场景提前增加模板文件。

## 已确认的决策

| 编号 | 决策 | 说明 |
|---|---|---|
| D1 | 采用 Conventional Commits 1.0.0 | 标题、正文与脚注按统一结构书写 |
| D2 | 提交信息用英文 | 与标识符、日志、docstring 的语言边界一致 |
| D3 | 托管后采用 squash merge | PR 标题即最终提交标题，fork 中的 WIP 提交无需逐个合规 |
| D4 | 本地工具可选 | `pre-commit` 与 `commitizen` 自愿安装，不作为参与前提 |
| D5 | 版本遵循 PEP 440 | 从 `0.1.0a1` 起，发版时才递增 |
| D6 | `CHANGELOG.md` 是唯一正文源 | 文档站通过 snippet 展示，不维护第二份 |
| D7 | 不写文件头版本 | 版本由 `pyproject.toml`、Git 标签与 CHANGELOG 管理 |
| D8 | 暂不托管 | fork、CI、分支保护与许可证延后 |
| D9 | 开源候选为 MIT | 代码归属确认后再落 `LICENSE` |
| D10 | `.gitignore` 合并 GitHub 标准模板 | Python、Node/WebUI、操作系统与编辑器模板，再叠加项目条目 |

## 当前阶段与边界

| 事项 | 现在 | 托管后 | 公司采用前 |
|---|---|---|---|
| 仓库 | 本地 `main` | 远程 `main` 加 PR | 私有部署仓库 |
| 提交 | 本地提交，遵循 Conventional Commits | PR 标题 squash 成提交 | 同左 |
| 检查 | 可选 `pre-commit` | CI 强制 | CI 加审计 |
| fork | 不适用 | 外部贡献者 fork | 通常不需要 |
| 许可证 | 暂不添加 | 按决策添加 | 公司决定 |
| 数据 | 本地 `data/` | 同左 | 备份与保留策略 |

## 提交信息规范

提交信息采用 Conventional Commits 1.0.0。提交是给开发者看的，标题与正文用英文；面向用户的说明写进 `CHANGELOG.md` 与 PR 描述。

### 标题

格式：

```text
type(scope): short description
```

- `type` 必填，小写；`scope` 可选，小写；冒号后空一格。
- 描述用祈使句，全小写，末尾不加句号，不使用 emoji。
- 整个标题建议不超过 72 字符，理想在 50 字符以内。
- 描述写行为变化，不写“改了哪个文件”。

类型：

| 类型 | 用途 |
|---|---|
| `feat` | 新功能 |
| `fix` | 缺陷修复 |
| `docs` | 仅文档 |
| `refactor` | 重构，不改变外部行为 |
| `perf` | 性能优化 |
| `test` | 新增或修改测试 |
| `build` | 构建、依赖、打包 |
| `ci` | CI/CD 配置 |
| `chore` | 仓库维护、工具链、杂项 |
| `style` | 仅格式调整，不改变逻辑 |
| `revert` | 回滚某次提交 |

`scope` 建议限定在项目模块内：`web`、`api`、`storage`、`pipeline`、`llm`、`providers`、`export`、`cli`、`config`、`docs`、`deps`、`tests`、`repo`。跨模块改动可以不写 scope。

### 正文

- 标题与正文之间空一行。
- 正文回答“为什么改、影响是什么、有什么取舍”，不逐文件复述 diff。
- 正文每行不超过 72 列，多点说明用 `-` 列表。
- 破坏性变更在标题加 `!`，并在脚注写 `BREAKING CHANGE: 说明与迁移方式`。
- 关联 issue 放脚注，例如 `Closes #42`、`Refs #17`。
- 多人协作可用 `Co-authored-by: Name <email>`。

### 示例

```text
feat(web): add retry for failed uploads

Retry keeps the original SHA256 directory, so OCR output is reused instead
of creating a duplicate card. Large imports previously lost batch progress
when one file failed.

Closes #42
```

```text
feat(config)!: rename provider order field

BREAKING CHANGE: `order` is now `priority`. Run
`scripts/migrate_env_to_yaml.py --dry-run` before upgrading.
```

```text
chore: initial import

Import the pre-Git snapshot and add the repository baseline: commit
conventions, changelog, line-ending rules and a single version source.
No unrelated behavior changes are intended.
```

## 分支、合并与 fork

### 现在

- 本地只保留 `main`，并保持可运行。
- 非平凡改动使用短分支，例如 `feat/upload-retry`、`fix/ocr-lock`，完成后合回 `main`。
- 本地不启用 fork 与分支保护；没有远程仓库时它们没有意义。
- 首次提交完成后再打标签，避免把半成品当成基线。

### 托管后

- 外部贡献者只给 `read` 权限，必须 fork 后提 PR。
- `main` 禁止直接 push，要求 PR、CI 通过、线性历史与对话解决。
- 只开 squash merge，合并后自动删除分支。
- `v*` 标签只允许维护者创建。
- 维护者默认可以在 upstream 开短分支，但 `main` 仍然只接受 PR；如果要求所有人都在 fork 上工作，需要额外把维护者权限降为 `read`，由发布流程单独授权。

### 没有工具的用户

没有安装 `pre-commit` 或 `commitizen` 的贡献者仍然可以参与：

- 规范是纯文本，手写 `git commit -m "feat(web): ..."` 完全合法。
- 托管后 CI 只检查 PR 标题，fork 分支里的 WIP 提交不需要逐个合规。
- 维护者可以在合并前直接编辑 PR 标题。
- 本地 hook 只防手滑，不是准入条件。

### fork 无法由 Git 强制

fork 是托管平台的概念，不是 Git 的功能。真正起作用的是仓库权限、分支保护、标签保护与 CI。Git 侧只能提供可选的 `pre-push` 防手滑脚本，而且可以被 `--no-verify` 绕过，因此不要把它当成强制手段。

### 提交身份

初始化前确认 `user.name` 与 `user.email`：

```powershell
git config user.name "..."
git config user.email "..."
```

如果公司可能主张代码归属，提交身份是证据链的一部分。不要在同一个仓库里混用公司邮箱与个人邮箱；先在仓库内单独配置，再决定是否公开。

## 版本与标签

### 版本形式

| 阶段 | 版本示例 | Git 标签 |
|---|---|---|
| Alpha | `0.1.0a1` | `v0.1.0a1` |
| Beta | `0.1.0b1` | `v0.1.0b1` |
| RC | `0.1.0rc1` | `v0.1.0rc1` |
| 稳定 | `0.1.0` | `v0.1.0` |

### 单一来源

- `pyproject.toml` 的 `[project].version` 是唯一版本源。
- 新增 `src/version.py`，用 `tomllib` 读取 `pyproject.toml`，提供 `get_version()`。
- `src/web/app.py` 的 FastAPI `version` 改为调用 `get_version()`，删除硬编码。
- 增加测试，断言 `get_version()` 与 `pyproject.toml` 一致。
- README 不写死具体版本，只说明当前处于 `0.x` alpha。

### 发布流程

1. 确认 `main` 上的 `ruff format --check`、`ruff check`、`pytest`、`mkdocs build --strict` 全部通过。
2. 把 `CHANGELOG.md` 的 `Unreleased` 内容移到新版本标题下，补日期。
3. 递增 `pyproject.toml` 的版本号。
4. 提交 `chore(release): 0.1.0a2`。
5. 打 annotated tag，例如 `git tag -a v0.1.0a2 -m "0.1.0 Alpha 2"`。
6. 推送提交与标签；托管后创建 GitHub Release，alpha 与 beta 标记为 pre-release。

### 0.x 兼容策略

- `0.x` 阶段允许破坏性变更，但必须用 `!` 与 `BREAKING CHANGE` 标出，并在 CHANGELOG 写迁移方式。
- 已发布 `0.1.0` 后，破坏性变更递增次版本号到 `0.2.0`；修 bug 递增补丁号。
- 数据格式的版本用 `meta.json` 的 `schema_version` 单独管理，不与应用版本绑定。

## 更新日志

### 维护方式

- 根目录 `CHANGELOG.md` 是唯一正文源，结构参考 Keep a Changelog 1.1.0。
- 固定段落：`Unreleased`、`Added`、`Changed`、`Deprecated`、`Removed`、`Fixed`、`Security`。
- 段落标题保留英文标准名，条目用中文写，代码标识符保留英文。
- 用户可见改动在开发过程中就加到 `Unreleased`；纯重构、测试、CI 不必加。
- 发版时把 `Unreleased` 内容移到 `## [0.1.0a2] - 2026-11-18` 这类标题下，再保留一个空的 `Unreleased`。

### 文档展示

- 新增 `docs/changelog.md`，内容只放 snippet 引入根目录文件，例如 `--8<-- "CHANGELOG.md"`。
- 在 `mkdocs.yml` 启用 `pymdownx.snippets`，设置 `base_path: ["."]`。
- 在导航里加“更新日志”。
- 根文件保留 H1，文档页作为聚合页不重复写 H1；在 `docs-workflow.md` 注明这个例外。
- 实施后用 `mkdocs build --strict` 验证 snippet 路径与渲染结果。

### GitHub Release

托管后，Release 说明直接取自对应版本段落，不另写一份。alpha 与 beta 版本标记为 pre-release，稳定版本再取消标记。

## 文件头

不在源码文件头写 `@version`、`@author`、`@date`。原因：

1. 版本一升级就要改大量文件，diff 与 merge 冲突会失控。
2. 文件头版本很快过期，读者无法判断它是否可信。
3. `git log`、`git blame`、标签与 CHANGELOG 已经能回答修改历史。
4. 版本号出现几十个副本，反而无法形成单一事实源。

例外只有两个：

1. 采用 Apache-2.0 时，可以加一行 `# SPDX-License-Identifier: Apache-2.0`，但不写版本号。
2. 生成文件可以写“由某脚本生成，请勿手改”，同样不写版本号。

数据格式的版本不是文件头，而是 `meta.json` 里的 `schema_version`。

## `.gitignore` 与 `.gitattributes`

### 合并 GitHub 标准模板

`.gitignore` 不直接照搬单个模板，而是按以下顺序合并，项目条目放在最后，确保 `!` 例外仍然生效：

1. GitHub `Python.gitignore`。
2. GitHub `Node.gitignore`，对应 WebUI 可能引入的 npm、Vite、TypeScript 构建产物。
3. GitHub `Global/Windows.gitignore`、`Global/macOS.gitignore`、`Global/Linux.gitignore`。
4. GitHub `Global/VisualStudioCode.gitignore`、`Global/JetBrains.gitignore`。
5. 本项目条目。

来源统一为 `https://github.com/github/gitignore` 的 `main` 分支。

保留的本项目条目：

| 条目 | 原因 |
|---|---|
| `.venv/` | 虚拟环境 |
| `config/*.yaml` 与 `!config/*.default.yaml`、`!config/*.example.yaml` | 运行时配置可能含密钥，默认与示例模板入库 |
| `input/*` 与 `!input/.gitkeep` | 待导入照片，可能含真实名片 |
| `output/` | Excel 与评估报告 |
| `models/` | 本地 GGUF 模型 |
| `samples/` | 样张，可能含真实名片 |
| `data/` | 卡片库，含原图与 `meta.json` |
| `site/` | MkDocs 构建产物 |

合并时需要调整的条目：

- `.env*` 改为 `.env`、`.env.*`、`!.env.example`，允许提交示例文件。
- 保留 Node 模板的 `logs`、`*.log`、`node_modules/`、`npm-debug.log*`、`yarn-*`、`pnpm-debug.log*`、`.npm`、`.yarn/*` 例外、`.pnp.*`、`coverage`、`.nyc_output`、`.eslintcache`、`.stylelintcache`、`*.tsbuildinfo`、`.vite/`。
- 保留 Python 模板的 `__pycache__/`、`*.py[codz]`、`.pytest_cache/`、`.ruff_cache/`、`.mypy_cache/`、`.hypothesis/`、`.coverage*`、`htmlcov/`、`build/`、`dist/`、`*.egg-info/` 等。
- 保留 Windows 的 `Thumbs.db`、`Desktop.ini`、`$RECYCLE.BIN/`；macOS 的 `.DS_Store`、`._*`、`.Spotlight-V100`；Linux 的 `*~`、`.Trash-*`、`.nfs*`。
- 编辑器模板保留 VS Code 的 `.vscode/*` 与 `!.vscode/settings.json` 等例外；JetBrains 若不想维护细粒度规则，可整体忽略 `.idea/`，但要在文档中说明。

不要全局忽略 `*.jpg`、`*.png`、`*.xlsx`。项目需要通过 `input/`、`samples/`、`output/` 精确控制，全局规则会误伤未来需要入库的图标、测试样张或模板。

需要检查的宽泛条目：

- Python 模板的 `lib/`、`var/`、`target/` 与 Node 模板的 `dist`、`out`、`coverage` 都是宽泛规则。当前项目没有同名顶层目录；未来新增前先确认是否应该入库。
- Python 模板的 `/site` 只匹配仓库根目录，项目继续使用 `site/`，两者不冲突。
- macOS 模板的 `Icon?` 在大小写不敏感的文件系统上也会匹配 `icons`，因此本项目省略该条，避免隐藏 `web/icons/`。
- `*.log` 是刻意保留的宽泛规则；日志不应入库。

验证：

```powershell
git check-ignore -v data input/example.jpg config/providers.yaml output/report.xlsx models/demo.gguf site/index.html
git ls-files
```

`config/providers.example.yaml` 与 `config/app.default.yaml` 不应被忽略；`git ls-files` 不应出现 `.env`、真实照片、`data/` 或运行时配置。

### `.gitattributes`

首次提交前添加：

```gitattributes
* text=auto eol=lf
*.py text eol=lf
*.md text eol=lf
*.yml text eol=lf
*.yaml text eol=lf
*.js text eol=lf
*.css text eol=lf
*.html text eol=lf
*.png binary
*.jpg binary
*.jpeg binary
*.webp binary
*.xlsx binary
*.gguf binary
```

Windows 上建议设置 `git config --global core.autocrlf false`。`.editorconfig` 已经要求 LF，`.gitattributes` 负责让 Git 真正执行。

当前有 12 个待跟踪源码文件是 CRLF，必须在首次提交前统一为 LF；否则第一次提交记录 CRLF，之后再归一化会产生整文件 diff。

### 敏感路径

以下路径不得进入版本库：

- `data/`、`input/*`、`samples/`、`output/`、`models/`。
- `config/*.yaml`，但保留 `config/*.default.yaml` 与 `config/*.example.yaml`。
- `.env`、`.env.*`，但保留 `.env.example`。
- 真实名片照片、含个人信息的 Excel、Provider 密钥与主密钥。

`input/` 当前有真实名片照片。即使 `.gitignore` 生效，也不要使用 `git add -f` 强行加入。首次提交前逐项检查 `git status` 与 `git ls-files`；托管后增加 CI 检查，发现敏感路径被跟踪就直接失败。

## 本地工具

以下工具都是可选的，不安装也能提交。首次安装需要联网，`pre-commit` 会把 hook 环境缓存在用户目录，不会写入仓库。

```powershell
.\.venv\Scripts\python.exe -m pip install -r requirements-dev.txt
.\.venv\Scripts\python.exe -m pre_commit install --hook-type commit-msg
.\.venv\Scripts\python.exe -m pre_commit install
git config commit.template .gitmessage
```

常用命令：

| 命令 | 用途 |
|---|---|
| `cz check --commit-msg-file <file>` | 检查单条提交信息 |
| `cz check --rev-range <range>` | 批量检查已有提交 |
| `cz version` | 显示当前版本 |
| `pre-commit run --all-files` | 手动跑一遍全部 hook |
| `pre-commit run --files <paths>` | 只检查指定文件 |

注意：

- `pre-commit` 的 `commit-msg` 与 `pre-commit` 两种 hook 要分别安装，只装一个不会覆盖另一个阶段。
- 所有 hook 都可以用 `git commit --no-verify` 绕过，因此它只防手滑，不是准入条件。
- `cz bump` 会按 Conventional Commits 递增版本并打标签；本项目的 `update_changelog_on_bump = false`，发版仍需按“发布流程”手工整理 `CHANGELOG.md`。
- 修改 `.pre-commit-config.yaml` 的 `rev` 时，让它与 `requirements-dev.txt` 的版本区间保持一致。

## 实施计划

### 阶段 0：决策与准备

- [ ] 确认代码归属，决定提交使用个人邮箱还是公司邮箱。
- [x] 在仓库内设置 `user.name` 与 `user.email`。
- [x] 记录当前 `ruff format --check`、`ruff check`、`pytest`、`mkdocs build --strict` 结果，作为基线。
- [ ] 备份 `data/` 与 `input/`；初始化本身不删除数据，但备份能避免误操作。
- [x] 确认本轮只初始化本地仓库，暂不添加许可证、CI 与 fork 流程。

验收标准：归属与提交身份明确；基线检查结果有记录；敏感数据有备份。

### 阶段 1：文档与版本收口

- [x] 新增本页，并在 `mkdocs.yml` 导航、`AGENTS.md`、`about-docs.md`、`docs-workflow.md` 登记。
- [x] 更新 `coding-conventions.md` 的提交规范段落，改为摘要加本页链接。
- [x] 在 `pyproject.toml` 把版本改为 `0.1.0a1`。
- [x] 新增 `src/version.py`，读取 `pyproject.toml` 的版本。
- [x] `src/web/app.py` 改用 `get_version()`，删除硬编码版本。
- [x] 新增 `tests/test_version.py`，断言版本一致。
- [x] 新增根目录 `CHANGELOG.md` 与 `docs/changelog.md`。
- [x] `mkdocs.yml` 启用 `pymdownx.snippets`，导航增加“更新日志”。
- [x] 更新 README 的项目状态、适用与不适用、当前限制、版本与更新、许可与贡献，并把“完整可用”改为“在作者的工作流中完整可用”。
- [x] 更新 `todo.md`，把 Git 条目链接到本页。
- [x] 运行四项检查并修复。

验收标准：版本只有一个来源；`CHANGELOG.md` 能在文档站渲染；README 不把自用工具说成通用企业系统；四项检查通过。

### 阶段 2：仓库基线

- [x] 从 GitHub `github/gitignore` 拉取 Python、Node/WebUI、Windows、macOS、Linux、VS Code 与 JetBrains 模板。
- [x] 按“合并 GitHub 标准模板”的顺序合并 `.gitignore`，项目条目放最后。
- [x] 把 `.env*` 调整为 `.env`、`.env.*`、`!.env.example`。
- [x] 添加 `.gitattributes`，固定 LF 与二进制文件。
- [x] 把 12 个 CRLF 源码文件统一为 LF。
- [x] 初始化空仓库：`git init -b main`。
- [x] 执行 `git add .`，逐项检查 `git status --short` 与 `git ls-files`。
- [x] 用 `git check-ignore -v` 验证 `data/`、`input/*`、`config/providers.yaml`、`output/`、`models/`、`site/` 被忽略。
- [x] 用 `git check-ignore -v` 验证 `config/providers.example.yaml` 与 `config/app.default.yaml` 未被忽略。
- [x] 确认 `input/` 中的真实名片照片没有出现在 `git ls-files`。
- [x] 用 `git ls-files --eol` 确认待提交文本文件使用 LF。
- [x] 首次提交：`chore: initial import`。
- [x] 打 annotated tag：`v0.1.0a1`。
- [x] 记录 `git count-objects -vH`，确认仓库体积正常。

验收标准：首次提交只包含应入库的文件；敏感路径全部被忽略；文本文件为 LF；标签存在；仓库体积没有异常增长。

### 阶段 3：可选本地工具

- [x] 在 `requirements-dev.txt` 增加 `commitizen` 与 `pre-commit`，标注为可选开发工具。
- [x] 在 `pyproject.toml` 增加 `[tool.commitizen]`，使用 `version_provider = "pep621"`。
- [x] 新增 `.pre-commit-config.yaml`，挂 `commitizen`、`ruff`、`ruff-format`、行尾空白、文件末尾换行、大文件检查与私钥检测。
- [x] 新增 `.gitmessage` 模板，并在文档说明如何启用。
- [x] 用 `cz check` 验证首次提交。
- [x] 确认不安装 hook 的贡献者仍可正常提交。

验收标准：可选工具能跑通；未安装工具不影响本地提交；文档明确 hook 不是准入条件。

### 阶段 4：托管后启用

- [ ] 决定仓库可见性、许可证与维护者名单。
- [ ] 确认代码归属；个人开源使用 MIT，公司项目由公司决定。
- [ ] 添加 `LICENSE`、`CONTRIBUTING.md`、`SECURITY.md`。
- [ ] 添加 PR 模板、issue 模板与 `CODEOWNERS`。
- [ ] 添加 CI：`ruff format --check`、`ruff check`、`pytest`、`mkdocs build --strict`、提交信息检查、secret 扫描、敏感路径检查。
- [ ] 配置 `main` 分支保护：禁止直接 push、要求 PR、要求 CI、线性历史、禁止 force push 与删除。
- [ ] 只开 squash merge，开启合并后自动删除分支。
- [ ] 保护 `v*` 标签。
- [ ] 添加 Release 流程，alpha 与 beta 标记为 pre-release。
- [ ] 更新 README 的许可证与贡献入口。

验收标准：外部贡献者只能通过 fork 与 PR 修改；`main` 不能绕过检查；发布只由维护者触发；敏感路径检查在 CI 中生效。

### 阶段 5：公司采用前

- [ ] 多用户登录、权限与审计，按[多用户改造计划](multiuser-plan.md)实施。
- [ ] 制定 `data/` 的备份、保留与恢复策略。
- [ ] 完成 Windows 服务化部署、端口、防火墙、HTTPS 与反向代理。
- [ ] 确认 Provider 密钥的主密钥备份与轮换方式。
- [ ] 明确代码归属、许可证、维护人与支持边界。
- [ ] 制定真实名片数据的删除与留存规则。

验收标准：公司可以长期运行、备份、恢复与交接；权限与审计满足内部要求；数据保留规则可执行。

## 验收标准

| 维度 | 通过标准 |
|---|---|
| 数据 | `git ls-files` 不含 `data/`、真实照片、运行时配置与密钥；`git check-ignore` 结果符合预期 |
| 历史 | 首次提交信息符合规范；存在 `v0.1.0a1` 标签；后续提交可读、可回退 |
| 版本 | `pyproject.toml` 是唯一来源；WebUI 与 OpenAPI 显示同一版本；测试通过 |
| 更新日志 | `CHANGELOG.md` 可在文档站渲染；发版段落与标签一致 |
| 文档 | `mkdocs build --strict` 通过；新增页面已登记导航与索引 |
| 换行 | `git ls-files --eol` 显示文本文件为 LF；没有 CRLF 混入 |
| 工具 | 可选 `pre-commit` 与 `cz check` 可运行；不安装时不影响提交 |
| README | 项目状态、适用范围与当前限制清楚；不承诺未实现能力 |

## 风险与缓解

| 风险 | 影响 | 缓解 |
|---|---|---|
| 没有远程仓库与 CI | 规范只能靠自觉，无法强制 | 本地可选 hook；托管后立即补 CI 与分支保护 |
| 代码归属未定 | 许可证与公开时机可能出错 | 先确认归属；暂不添加 `LICENSE`，不公开仓库 |
| 真实名片照片误入库 | 隐私泄露，历史难以彻底清除 | 首次提交前逐项审计；`git check-ignore`；托管后 CI 检查 |
| 12 个 CRLF 文件 | 首次提交后产生整文件 diff | 先加 `.gitattributes`，再统一 LF，最后提交 |
| 版本号多处维护 | WebUI 与包元数据不一致 | `pyproject.toml` 单一来源；`src/version.py`；测试 |
| CHANGELOG 忘记更新 | 用户不知道改了什么 | 用户可见改动与代码同批提交；发版检查清单 |
| 宽泛 ignore 规则 | 误伤未来源码或资源目录 | 合并时逐条审查；新增顶层目录前检查 `.gitignore` |
| fork 无法强制 | 仍可能有人直接推 upstream | 托管后靠权限与分支保护；本地 hook 只防手滑 |
| 提交身份混用 | 归属证据混乱 | 初始化前在仓库内单独设置 `user.name` 与 `user.email` |
| README 过度承诺 | 公司或外部用户预期落空 | 增加状态、适用范围与当前限制；避免“通用企业系统”表述 |

## 文档同步清单

| 文件 | 改动 |
|---|---|
| `README.md` | 项目状态、适用与不适用、当前限制、版本与更新、许可与贡献、文档索引 |
| `AGENTS.md` | 快速索引、硬规则摘要与实施提醒 |
| `docs/index.md` | 项目状态说明 |
| `docs/development/coding-conventions.md` | 提交规范改为摘要加本页链接；补文件头与敏感数据约束 |
| `docs/development/about-docs.md` | 增加 Git 流程与项目定位的文档对应关系 |
| `docs/development/docs-workflow.md` | 登记本页与更新日志页；注明 snippet 例外 |
| `docs/development/todo.md` | 把 Git 条目链接到本页 |
| `docs/development/multiuser-plan.md` | 风险表中的 Git 前置条件链接到本页 |
| `mkdocs.yml` | 登记本页与更新日志页；启用 `pymdownx.snippets` |
| `pyproject.toml` | 版本改为 `0.1.0a1`；可选 commitizen 配置 |
| `requirements-dev.txt` | 可选 `commitizen` 与 `pre-commit` |
| `.gitignore` | 合并 GitHub Python、Node/WebUI、操作系统与编辑器模板，再叠加项目条目 |
| `.gitattributes` | 固定 LF 与二进制文件 |
| `.gitmessage` | 可选的提交信息模板 |
| `.pre-commit-config.yaml` | 可选的本地检查 |
| `src/version.py` | 从 `pyproject.toml` 读取版本 |
| `src/web/app.py` | 使用 `get_version()` |
| `tests/test_version.py` | 版本一致性测试 |
| `CHANGELOG.md` | 唯一更新日志正文源 |
| `docs/changelog.md` | 文档站聚合页 |
| 托管后新增 | `LICENSE`、`CONTRIBUTING.md`、`SECURITY.md`、`.github/` |

## 相关页面

- [编码规范](coding-conventions.md)：代码、docstring 与 Markdown 的规范条文。
- [关于开发文档](about-docs.md)：代码改动与文档的对应关系。
- [文档工作流](docs-workflow.md)：新增页面、导航与构建检查。
- [待办](todo.md)：当前未完成事项与维护约定。
- [多用户改造计划](multiuser-plan.md)：公司采用前的认证、权限与审计改造。
