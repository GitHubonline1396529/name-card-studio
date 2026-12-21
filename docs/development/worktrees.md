# 并行开发与 worktree

本页旨在提供一个可选的方案。在对本项目进行并行开发时，可能会用到 Git Worktree 来提高开发效率。为方便协作开发者提高工作效率，项目维护者基于当前项目的架构设计了一个拆分不通模块的 Worktree 方案，以确保多个 agents 在不同工作目录下协作开发不同模块的功能时，对代码的修改在合并时的冲突可以最小化。本页记录维护者当前使用的多 worktree 布局、依赖安装、`integration` 组合验证与验收、常见故障。它适合需要同时推进多条短分支的场景。协助开发者可以直接照搬，不必再自己重新设计。

!!! note "关于本页"
    本页是可选的并行开发参考，不是参与前提。单个 checkout 同样可以提交 PR；无论采用哪种方式，只需遵守下面的“必须遵守的边界”。

!!! tip "普通流程可用"
    不必遵守本项目给出的全部方案和建议。只做一个改动时，按 `CONTRIBUTING.md` 的普通流程即可。

## 必须遵守的边界

这些与具体 Flow 无关：

1. `main` 走 PR、线性历史，团队约定 squash。
2. `integration` 只做组合验证与业务验收，每轮复位，不作为 PR 目标；验收实例在生产机的独立目录运行，不占用开发槽位。
3. 运行时 `data/`、`config/*.yaml` 与 `models/` 不跨 checkout 共享；`%APPDATA%` 的主密钥可以共享。
4. 一个分支同一时间只在一个 checkout 检出。
5. 同时运行多个实例时避开生产端口 8765；只跑一个实例时用默认端口即可。
6. 改 `web/` 时跑 `npm run check`，提交前跑 Python 与文档检查。

## 参考流程

1. 如果采用这套布局，主目录常驻 `main`，只做落地与发布；验收在生产机的验收实例上做。
2. 需要并行开发时，在对应槽位从 `origin/main` 拉一条短分支。
3. 槽位内使用自己的 `.venv` 与 `node_modules` 跑检查，不跨目录借用主目录依赖。
4. 推送分支、开 PR，等必需检查通过后 squash 合并，手动删除源分支。
5. 多条分支需要组合验证时，在 `ncs-verify` 里把它们 squash 到 `integration`，跑一遍本地检查，再推送。
6. 推送后在生产机的验收实例上按清单走查；验收通过并全部落地后，才把 `integration` 复位到 `origin/main`。

## 槽位与端口

如果采用这套布局，工作树放在同一个根目录下，与主仓库同级。下面的槽位、路径与端口都是维护者当前的示例，不是项目要求；命令用 `E:\dev\worktrees` 作示例，按本机实际路径替换 `$WTROOT`。

| 目录 | 端口 | 定位 |
|---|---|---|
| `name-card-studio` | 8780 | 主目录，常驻 `main`，只做落地、发布与集成验证 |
| `ncs-cards` | 8781 | 卡片库、归档、数据视图与前端归档逻辑 |
| `ncs-pipeline` | 8782 | 预处理、OCR、二维码、规则抽取与合并 |
| `ncs-models` | 8783 | Provider、LLM 调用、本地模型与模型配置页 |
| `ncs-auth` | 8784 | 账号、会话、角色、登录与用户管理 |
| `ncs-platform` | 8785 | CLI、配置、核心工具、批量、导出、Web 基础设施与构建配置 |
| `ncs-shell` | 8786 | 页面容器、全站样式、共享前端工具与静态资源 |
| `ncs-docs` | 8787 | 新文档页面、导航、README、AGENTS 与最终措辞 |
| `ncs-verify` | 8788 | 固定持有 `integration`，做组合验证；业务验收在生产机的验收实例上，不占用槽位 |

建议主写范围：

| 槽位 | 建议主写 |
|---|---|
| `ncs-cards` | `src/storage/**`、`src/services/card_service.py`、`src/web/routes/cards.py`、`web/app.js`、`web/archive-model.js`、`web/data-view.js`、`web/capture.js`、卡片与归档相关测试、`docs/usage/webui-archive.md`、`docs/usage/webui-data-view.md`、`docs/reference/data-format.md` |
| `ncs-pipeline` | `src/pipeline/**`、OCR、预处理、二维码、字段、合并与冒烟测试、`docs/business/index.md` |
| `ncs-models` | `src/llm/**`、`src/providers/**`、`config/providers*.yaml`、`config/prompts/**`、`src/web/routes/providers.py`、`web/models.js`、模型与 Provider 测试、`docs/usage/webui-models.md`、`docs/reference/providers.md` |
| `ncs-auth` | `src/auth/**`、`src/web/routes/auth.py`、`src/web/routes/users.py`、`web/login.js`、`web/login.html`、`web/users.js`、账号与用户测试、`docs/usage/auth.md`、`docs/usage/webui-users.md` |
| `ncs-platform` | `main.py`、`src/cli.py`、`src/config.py`、`src/messages.py`、`src/version.py`、`src/core/**`、`src/**/__init__.py`、`src/services/batch.py`、`src/services/settings.py`、`src/export/**`、`src/exporter.py`、`src/web/app.py`、`src/web/deps.py`、`src/web/jobs.py`、`src/web/runtime.py`、`src/web/security.py`、`src/web/routes/batch.py`、`src/web/routes/settings.py`、`web/settings.js`、`web/jobs.js`、`web/taskbar.js`、`config/app.default.yaml`、`scripts/**`、`.github/**`、依赖与工具链配置、平台与部署相关测试与文档 |
| `ncs-shell` | `web/index.html`、`web/style.css`、`web/shared.js`、`web/theme.js`、`web/boot-errors.js`、`web/icons/**`、`src/web/assets.py`、`src/web/routes/pages.py`、`tests/web/shared.test.js`、`docs/usage/webui.md` |
| `ncs-docs` | 新文档页面、`mkdocs.yml`、`AGENTS.md`、`README.md`、`CONTRIBUTING.md`、`SECURITY.md`、`LICENSE`、`CHANGELOG.md` 的最终措辞 |
| `ncs-verify` | 无业务主写，只解决 `integration` 上的组合冲突并提交验证结果 |

“建议主写”不是提交门槛。某个 checkout 需要改别的模块时，直接在 PR 描述里写清楚，不要因为归属表放弃必要的修改。所有 checkout 都可以修改 `docs/**`；功能 checkout 优先只动自己认领的页面，新页面与导航交给 `ncs-docs`。

下面这些文件跨领域，排期时尽量一次只让一个 checkout 改：

| 文件 | 原因 |
|---|---|
| `web/app.js` | 导入所有视图并负责初始化接线 |
| `web/index.html` | 所有页面容器与图标 |
| `web/style.css` | 单文件，按页面分节但无法按文件拆分 |
| `web/shared.js` | 全站工具函数 |
| `src/config.py` | 阈值、字段与默认值的唯一入口 |
| `src/messages.py` | 全站用户可见文本 |
| `src/web/app.py` | 路由注册与中间件接线 |
| `mkdocs.yml` | 导航只有一份 |
| `CHANGELOG.md` | 所有 checkout 都会追加 |
| `.github/workflows/*`、`pyproject.toml`、`requirements*.txt`、`package*.json` | 构建与 CI 配置 |

## 依赖与运行环境

采用这套布局时，每个 worktree 在自己的根目录有独立的 `.venv` 与 `node_modules`，不使用 junction，也不跨目录调用主目录的解释器。某个槽位升级依赖不会影响其他槽位，某条分支改了依赖也不会污染 `main`。只用一个 checkout 时，按 `CONTRIBUTING.md` 或 [快速开始](../usage/quickstart.md) 安装一份即可。

采用这套布局时，首次创建槽位后为 8 个槽位分别安装依赖；主目录的依赖单独安装一次：

```powershell
$WTROOT = 'E:\dev\worktrees'
$SLOTS = 'cards', 'pipeline', 'models', 'auth', 'platform', 'shell', 'docs', 'verify'
foreach ($slot in $SLOTS) {
  $dir = "$WTROOT\ncs-$slot"
  python -m venv "$dir\.venv"
  & "$dir\.venv\Scripts\python.exe" -m pip install --upgrade pip
  & "$dir\.venv\Scripts\python.exe" -m pip install -r "$dir\requirements-dev.txt"
  Push-Location $dir
  npm ci
  Pop-Location
}
```

`python` 用机器上的 3.11.9 即可，不要指向生产 venv。先升级 pip 是为了对齐 CI 的依赖解析行为；如果仍然失败，再设置 `PYTHONUTF8=1`。首次安装大约 20–40 分钟，之后只有改了依赖的分支需要重装。以上是 Windows PowerShell 示例；其他平台用对应的 `python -m venv`、`pip` 与 `npm ci` 命令。

约定：

1. 在槽位目录内用 `.\.venv\Scripts\python.exe`，不要写主目录的绝对解释器路径。
2. 某条分支改了 `requirements*.txt` 或 `package-lock.json`，就在该槽位重装；合入 `ncs-verify` 或 `main` 后，也要在对应目录再装一次。
3. 挂了 `node_modules` 的槽位只在自己的目录执行 `npm ci`、`npm install` 或 `npx`，不要把这些命令指向别的槽位。
4. `pre-commit` 的 hook 在公共 `.git/hooks` 下共享；如果安装，请从主目录的 `.venv` 安装，避免删除某个槽位后 hook 失效。
5. 每个 worktree 有自己的 `data/`、`config/*.yaml`、`output/` 与 `site/`；`%APPDATA%` 下的主密钥是共享的，同一份 Provider 密文在各槽位都能解开。
6. 本地 GGUF 模型不复制到每个槽位；在 `config/providers.yaml` 里用绝对路径指向同一份模型文件。
7. `git clean -xfd` 会连同槽位自己的 `.venv` 与 `node_modules` 一起删除；不要随便执行，只能清理明确的构建产物。
8. pip 与 npm 的默认缓存落在 `C:`；如果 C: 空间紧张，把 `PIP_CACHE_DIR` 与 `npm_config_cache` 指到 `E:` 上的共享缓存目录。

## 共享文件与写作约定

`CHANGELOG.md`：

1. 所有 checkout 都可以往 `Unreleased` 的对应小节追加条目。
2. 条目尽量一行说完，追加在本小节末尾，减少冲突区块。
3. `ncs-docs` 负责最终措辞、顺序与发版时的归档。

`src/messages.py`：

1. 所有 checkout 都可以按域分组在本域块内追加常量。
2. 不移动已有常量，不跨域重排。
3. `ncs-platform` 负责结构、命名与去重。

文档：

1. 功能 checkout 可以在现有页面追加或局部修改自己那部分。
2. 新页面、导航、跨页面重写、README 与 AGENTS 由 `ncs-docs` 负责。
3. 文档冲突优先在 PR 里解决，不留给集成阶段堆积。

## 分支生命周期

1. 如果采用这套布局，主目录常驻 `main`，只做 `git pull --ff-only`、落地 PR、发版。
2. 其他槽位空闲时 `git switch --detach origin/main`，保持干净。
3. 开始任务时在槽位目录内 `git switch -c feat/<domain>-<topic> origin/main`。
4. 任务结束后推送分支、开 PR、等必需检查；合并后在槽位上 `git switch --detach origin/main`，删除本地分支与远程分支。
5. 一个分支同一时间只能出现在一个 worktree；报 `already checked out` 时不要强删，先确认另一个槽位是否还在用。
6. 维护者当前让 `integration` 只在 `ncs-verify` 检出；不采用多 worktree 时不需要检出它。

分支名用 `<type>/<短横线短语>`，`type` 与提交类型一致：`feat/cards-upload-retry`、`fix/pipeline-ocr-lock`、`docs/worktree-page`。

## 创建与初始化

先确认仓库只有主工作树：

```powershell
$PROJECT = 'E:\dev\worktrees\name-card-studio'
$WTROOT = 'E:\dev\worktrees'
Set-Location $PROJECT
git worktree list
```

预期只看到主仓库路径。如果出现旧的 `C:` 路径或其他残留，先执行 `git worktree prune`，确认旧目录已不存在再继续。

创建槽位：

```powershell
git fetch origin
git worktree add --detach "$WTROOT\ncs-cards" origin/main
git worktree add --detach "$WTROOT\ncs-pipeline" origin/main
git worktree add --detach "$WTROOT\ncs-models" origin/main
git worktree add --detach "$WTROOT\ncs-auth" origin/main
git worktree add --detach "$WTROOT\ncs-platform" origin/main
git worktree add --detach "$WTROOT\ncs-shell" origin/main
git worktree add --detach "$WTROOT\ncs-docs" origin/main
git worktree add "$WTROOT\ncs-verify" integration
```

如果 `ncs-verify` 报 `integration is already checked out`，回到主目录执行 `git switch main`，再重试。

然后按“依赖与运行环境”的循环为 8 个槽位安装 `.venv` 与 `node_modules`。

## 检查命令

在任意 checkout 根目录内：

```powershell
$PY = '.\.venv\Scripts\python.exe'
& $PY -m ruff format --check .
& $PY -m ruff check .
& $PY -m pytest
& $PY -m mkdocs build --strict
```

改过 `web/`、`package.json` 或前端工具链的 checkout 额外执行：

```powershell
npm run check
```

测试约定见 [测试](testing.md)。`npm run check` 依赖当前 checkout 根目录下自己的 `node_modules`，不需要也不能借用其他 checkout。

## 维护者组合验证

`integration` 是临时镜像，用于组合验证与业务验收。完整规则、验收实例与冲突回写纪律见 [Git 与发布](git-workflow.md#集成分支)。

维护者当前在 `ncs-verify` 内执行下面的命令；不采用多 worktree 的贡献者可以跳过这一节。

```powershell
$WTROOT = 'E:\dev\worktrees'
Set-Location "$WTROOT\ncs-verify"
$PY = '.\.venv\Scripts\python.exe'

git fetch origin
git switch integration
git reset --hard origin/main

git merge --squash origin/feat/cards-<topic>
git commit -m "feat(cards): 该 PR 的最终标题"

# 本地检查与快速冒烟；业务验收在生产机的验收实例上做
& $PY -m ruff format --check .
& $PY -m ruff check .
& $PY -m pytest
& $PY -m mkdocs build --strict
npm run check
& $PY main.py serve --port 8788

git push --force-with-lease origin integration
```

如果这一轮合入的分支改了依赖，先在 `ncs-verify` 执行 `& $PY -m pip install -r requirements-dev.txt` 与 `npm ci`，再跑检查。`ncs-verify` 上的手动冒烟只做快速确认，业务验收按 [部署与并发](../usage/deployment.md#验收实例与数据副本) 在验收实例上完成，清单见 [测试](testing.md#组合验收清单)。

验收通过并全部 PR 落地后复位：

```powershell
git fetch origin
git reset --hard origin/main
git push --force-with-lease origin integration
```

`integration` 不合并回 `main`。落地按 `git-workflow.md` 的逐条 PR 流程，冲突解法回写到后落地的源分支；验收发现的问题同样回写源分支。

## 删除槽位

删除前先停止该槽位的 WebUI 与后台任务，避免 Windows 文件占用导致失败。槽位自己的 `.venv`、`node_modules` 与 `site/` 会随工作树一起删除；需要保留依赖时先把它们移到槽位外：

```powershell
$WTROOT = 'E:\dev\worktrees'
git worktree remove "$WTROOT\ncs-cards"
git worktree prune
```

工作树有未提交改动时才用 `--force`，它会丢弃这些改动。删除后如果要重建槽位，按“创建与初始化”重新安装依赖。

## 常见故障

| 现象 | 原因 | 处理 |
|---|---|---|
| `integration is already checked out` | 主目录或别的槽位还停在 `integration` | 在主目录执行 `git switch main`，或让 `ncs-verify` 单独持有它 |
| `already checked out at ...` | 同一分支被另一个 worktree 检出 | `git worktree list` 找到占用者，先切回 detached |
| `npm ci` 失败 | 网络、代理或锁文件与分支不一致 | 只在该槽位重试；确认 `package-lock.json` 与分支一致 |
| `pip install` 失败 | 网络、镜像或缓存问题 | 只在该槽位重试；必要时换镜像或清理缓存 |
| C: 空间吃紧 | pip/npm 缓存默认落在 C: | 设置 `PIP_CACHE_DIR` 与 `npm_config_cache` 到 E: |
| 端口被占用 | 生产实例或另一个槽位已启动 | 用 `Get-NetTCPConnection` 查占用；开发实例从 8780 起 |
| `git clean -xfd` 后测试失败 | 槽位依赖被删除 | 按“依赖与运行环境”重新安装 |
| 删除 worktree 失败 | WebUI、pytest 或编辑器仍占用文件 | 停进程后重试；确认没有未提交改动再用 `--force` |
| `mkdocs build --strict` 报缺页 | 新页面没有登记导航或链接写错 | 检查 `mkdocs.yml` 与相对链接 |
| 本地模型找不到 | `model_path` 写成了相对路径或指向别的槽位 | 在 `config/providers.yaml` 用绝对路径指向共享 GGUF |

## 如果你有自己的 Flow

只要满足“必须遵守的边界”，可以用单个 checkout、自己的 worktree 管理器、容器或 IDE 的多根工作区。日常提交 PR 不需要了解槽位布局；需要 `integration` 组合验证时再按维护者流程处理。

## 为什么不做 scope 硬隔离

worktree 已经隔离了工作区，脚本拦的不是“同时编辑”，而是“分支里出现职责外的文件”。路径 glob 无法区分追加、局部修改与整页重写，hook 未安装或 `--no-verify` 也会让拦截失效。真正兜底的是 PR 检查与 `integration` 组合验证，所以本仓库用建议归属、PR 描述与排期来减少冲突，不引入额外的写入拦截脚本。

如果以后出现多人协作或无人值守的 agent，再考虑加一个“仅警告”的自检。

## 相关页面

- [Git 与发布](git-workflow.md)：分支、提交、版本、发布与集成分支规则；
- [测试](testing.md)：pytest 与前端测试的约定；
- [部署与并发](../usage/deployment.md)：生产 checkout、端口与数据隔离；
- [关于开发文档](about-docs.md)：代码改动与文档的对应关系。
