# Git 与发布

本页记录仓库初始化、提交规范、分支与合并、版本、更新日志、托管与发布流程。仓库已于 2026-11-18 初始化本地 Git，2026-11-30 以 MIT 许可证公开发布到 GitHub。

当前进度：`main` 已发布 `0.2.0b1`，远程为 <https://github.com/GitHubonline1396529/name-card-studio>；CI、文档站、issue 与 PR 模板、分支保护均已启用。`main` 是开发线，生产环境只跟随发布标签。

## 背景与目标

项目最初为一次大规模名片整理任务而开发，2026-11-30 以 MIT 许可证公开发布，后续由作者个人维护。仓库从本地实施升级为公开托管，但单机部署、可信团队与数据不出本机的边界没有变化。

当前目标：

1. 保持可回退的版本历史，让每次改动可以对比与撤销。
2. 统一提交信息、版本号与更新日志，减少“这次改了什么”的沟通成本。
3. 确保 `data/`、真实名片照片、Provider 配置与密钥不进入版本库。
4. 让 CI、PR 与分支保护承担准入检查，而不是依赖本地自觉。

当前不做：

1. 不承诺 1.0 之前的接口与数据格式稳定。
2. 不引入 Git LFS；当前没有需要跟踪的大文件。
3. 不在每个源码文件头记录版本号。
4. 不发布到 PyPI；本项目按应用而非库分发。
5. 不为尚未出现的协作场景提前增加流程。

## 已确认的决策

| 编号 | 决策 | 说明 |
|---|---|---|
| D1 | 采用 Conventional Commits 1.0.0 | 标题、正文与脚注按统一结构书写 |
| D2 | 提交信息用英文 | 与标识符、日志、docstring 的语言边界一致 |
| D3 | 采用 squash merge | PR 标题即最终提交标题，fork 中的 WIP 提交无需逐个合规 |
| D4 | 本地工具可选 | `pre-commit` 与 `commitizen` 自愿安装，不作为参与前提 |
| D5 | 版本遵循 PEP 440 | 从 `0.1.0a1` 起，发版时才递增 |
| D6 | `CHANGELOG.md` 是唯一正文源 | 文档站通过 snippet 展示，不维护第二份 |
| D7 | 不写文件头版本 | 版本由 `pyproject.toml`、Git 标签与 CHANGELOG 管理 |
| D8 | 公开发布到 GitHub | 仓库 `GitHubonline1396529/name-card-studio`，默认 public |
| D9 | 采用 MIT 许可证 | `LICENSE` 已添加，Copyright (c) 2026 GitHubonline1396529 |
| D10 | `.gitignore` 合并 GitHub 标准模板 | Python、Node/WebUI、操作系统与编辑器模板，再叠加项目条目 |

## 当前阶段与边界

| 事项 | 生产 checkout | 开发 worktree | 远程 |
|---|---|---|---|
| 位置 | 主目录，长期占用 `main` | 一个或多个独立目录，短分支 | GitHub `name-card-studio` |
| 操作 | 只 `git pull --ff-only` 或检出标签 | 开发、跑检查、push、开 PR | `main` 要求 PR 与线性历史；`v*` 受保护 |
| 检查 | 启动后抽查 | 本地检查加 CI；改 `web/` 时含 `npm run check` | 必需检查通过才可合并 |
| 数据 | 各自的 `data/`，不要共享 | 用合成数据与测试夹具 | 不存任何运行时数据 |
| 许可证 | MIT | MIT | MIT |

可选的并行开发参考见[并行开发与 worktree](worktrees.md)。业务验收在另一目录的验收实例上做，与生产 checkout 分开，规则见[验收实例](#验收实例)。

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

`scope` 建议限定在项目模块内：`web`、`api`、`auth`、`storage`、`pipeline`、`llm`、`providers`、`export`、`cli`、`config`、`settings`、`docs`、`deps`、`tests`、`repo`。跨模块改动可以不写 scope。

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

## 分支与合并

### 判定原则

默认开分支。只有同时满足以下四条，才允许直接提交到 `main`：

1. 只涉及一个提交，且能用一个 `git revert` 完整撤销。
2. 不改变运行时行为、数据格式、导出列、配置语义或隐私边界。
3. 提交前 `ruff format --check`、`ruff check`、`pytest`、`mkdocs build --strict` 全部通过；改 `web/` 时再加 `npm run check`。
4. 改动范围一目了然，不需要中途暂停或反复试错。

任何一条不满足就开分支。「不确定算不算」按开分支处理。

本地现状：

- `main` 始终可运行，任何时候检出它都能启动 WebUI 并跑通测试。
- 只在 `main` 上打标签，标签只标记已经通过检查的提交。
- 使用短分支，用完即删；`integration` 是本地与远程同名的临时镜像，只做组合验证与验收，规则见[集成分支](#集成分支)与[验收实例](#验收实例)；不设 `develop`、`release` 之类的长期集成分支。
- 短分支通过 PR 以 squash 合入 `main`，不产生 merge commit，保持线性历史。
- 用户可见的改动在合并前要有验收结论；验收只在验收实例上做，不在 `main` 上试。
- fork 与分支保护由托管平台承担；当前仓库已公开且 `main` 受保护，细则见[托管规则](#托管规则)。

### 可以直接提交到 `main`

| 范围 | 例子 | 附加要求 |
|---|---|---|
| 纯文档 | 措辞、链接、错别字、`docs/` 页面 | `mkdocs build --strict` 通过 |
| 导航与索引 | `mkdocs.yml` 的 `nav`、`AGENTS.md` 索引、目录表 | 同上 |
| 注释与 docstring | 只改说明，不改签名与逻辑 | `ruff check` 通过 |
| 更新日志 | `CHANGELOG.md` 的 `Unreleased` 条目 | 与对应改动同批提交 |
| 纯格式化 | `ruff format` 产生的空白与换行 | 单独一个提交，不夹带逻辑改动 |
| 回滚 | `git revert` 撤销一次已进入 `main` 的提交 | 回滚本身就是恢复到已知状态 |
| 发版 | 版本号递增、`CHANGELOG` 收口、打标签 | 检查全绿后执行 |
| 仓库基础设施 | `.gitignore`、`.gitattributes` | 必须附 `git check-ignore` 与 `git ls-files` 的检查结果 |

这张表是白名单，不在表里的改动一律走分支。新增类别前先确认它确实不改变运行时行为。

### 必须先开分支

| 范围 | 原因 |
|---|---|
| `src/` 下的行为变更 | `feat`、`fix`、`perf`、`refactor` 都可能破坏主流程 |
| 数据格式 | `meta.json` 字段、`schema_version`、卡片目录结构 |
| Excel 导出 | 列顺序、样式、重复检测，用户直接可见且难回退 |
| OCR、二维码、预处理 | 结果随图片变化，需要样张验证 |
| LLM 与提示词 | `config/prompts/`、Provider 选择、缓存键，改变输出质量 |
| 配置语义 | `src/config.py` 的默认值、`config/*.default.yaml` 的字段含义 |
| 依赖与 Python 版本 | 可能连带运行时与打包行为 |
| 前端交互 | `web/` 下的上传、复核、数据视图，需要手动点一遍 |
| 会修改用户数据的脚本 | `scripts/` 中的迁移、批量、评估工具，需要先 `--dry-run` |
| 需要多个提交的改动 | `main` 上不允许 WIP 提交 |
| 尚未想清楚的改动 | 分支就是用来试错的 |

### 任何情况下都不允许

- 在 `main` 上提交 `.env`、`data/`、真实名片照片或 Provider 密钥。
- 用 `git add -f` 绕过 `.gitignore` 加入敏感文件。
- 在 `main` 上留 WIP 提交，或提交明知检查不过的改动。
- 改写已经推送过的 `main` 历史，或对它执行 `push --force`。
- 在非 `main` 分支上打发布标签。
- 在 `integration` 上直接写业务代码、打标签、作为 PR 目标，或让它长期领先 `main`；唯一允许的额外用途是部署到验收实例，规则见[验收实例](#验收实例)。

### 操作方式

```powershell
git switch -c fix/ocr-lock        # 未提交的改动会一起带过去
# ... 修改、提交、跑检查 ...
git push -u origin fix/ocr-lock
# 在 GitHub 开 PR，必需检查通过后 squash 合并
git switch --detach origin/main
git branch -D fix/ocr-lock
git push origin --delete fix/ocr-lock
```

分支名用 `<type>/<短横线短语>`，`type` 与提交类型一致：`feat/upload-retry`、`fix/ocr-lock`、`docs/readme-status`。

分支上有多个 WIP 提交时不用手动压；squash merge 会把 PR 合成一个提交。需要整理历史时，在推送前用 `git rebase -i origin/main`。

已经在 `main` 上提交了才发现应该开分支，只要还没推送，可以这样纠正：

```powershell
git branch feat/upload-retry       # 先给当前提交留个名字
git reset --hard HEAD~3            # 把 main 退回三个提交之前
git switch feat/upload-retry
```

`HEAD~3` 要按实际提交数替换。推送过的提交不要这样处理，改用 `git revert`。

### 集成分支

单独一条短分支验证通过，不代表多条改动组合起来也没问题，也不代表这些改动在真实名片上顺手。`integration` 是本地与 `origin/integration` 同名的临时镜像，同时承载代码级组合验证与生产机上的业务验收；它不是长期分叉，也不替代正常的 PR 落地。

| 项目 | 规则 |
|---|---|
| 用途 | 组合验证与业务验收，不在上面直接写业务代码 |
| 起点 | 每轮从 `origin/main` 复位，允许改写上一轮的验证提交 |
| 合并方式 | 短分支以 `--squash` 合入，不产生 merge commit |
| 检查 | 每合入一条跑本地检查，全部合完按[组合验收清单](testing.md#组合验收清单)走查 |
| 远程 CI | `ci.yml` 的 `push.branches` 包含 `integration`；文档站仍只跟随 `main` |
| 收口 | 验收通过后逐条走 PR；不合并回 `main` |
| 复位 | 验收通过且全部 PR 落地后 `git reset --hard origin/main`，用 `--force-with-lease` 同步远程 |
| 禁止 | 打标签、作为 PR 目标、开启分支保护、长期存放未验证的 WIP |

「一轮」从复位开始，到验收结论出来为止；本地检查跑完不等于一轮结束。

`main` 已开启分支保护且要求 PR 与线性历史，因此不能把 `integration` 直接 ff 进 `main` 再推送。落地只有两种方式：

1. 逐条 PR：按集成顺序合并，每次合并后下一条 PR 重新 rebase 到最新 `main`，CI 重跑。
2. GitHub merge queue：平台在合并前把 PR 与队列头组合验证，然后 squash 合入，`main` 保持线性。

当前使用方式 1。平台允许 squash 与 rebase，团队约定使用 squash；仓库未开启合并后自动删除源分支，远程分支需要手动删除。

### 验收实例

组合验证只回答「代码能不能一起跑」，回答不了「这些改动在真实名片上顺不顺手」。用户可见的改动在合并前还要过一轮验收：把本轮 `integration` 部署到验收实例，用生产 `data/` 的一次性副本按[组合验收清单](testing.md#组合验收清单)走查，结论写进对应 PR。

| 项目 | 规则 |
|---|---|
| 位置 | 生产机上的独立目录，不复用生产 checkout，也不占用开发槽位 |
| 代码 | `git switch --detach origin/integration`，只读，不在验收目录提交 |
| 数据 | 生产 `data/` 与 `config/app.yaml`、`config/providers.yaml` 的快照副本，单向 |
| 端口 | 8789，只绑 `127.0.0.1`，用 `http://localhost:8789` 打开 |
| 结论 | 写进 PR 的「验收」小节：通过、待改或不合并 |
| 清理 | 一轮结束删除副本的 `data/`，不打包外传 |
| 禁止 | 开启局域网广播、指向生产 `data/`、把副本写回生产 |

需要业务验收的范围：

| 改动范围 | 合并门槛 |
|---|---|
| `web/` 交互、Excel 导出、OCR 与提示词效果、配置语义 | 验收通过才合并；不通过就不合 |
| 内部重构、测试、CI、依赖升级、纯文档 | 不需要业务验收，CI 通过即可 |

验收不通过时，问题回写到源分支，该分支不合并；其余分支若独立通过验收可以先落地，然后复位并重开一轮只包含未落地分支。验收发现的问题和组合冲突一样属于源分支的修改，不改 `integration` 上的验证提交。

准备验收目录、复制数据与启动命令见[部署与并发](../usage/deployment.md#验收实例与数据副本)。同机同用户自动共享 `%APPDATA%` 下的主密钥，只复制 `providers.yaml` 即可，不要复制或重建 `master.key`。

### 组合验证与验收的命令

维护者当前在 `ncs-verify` 中检出 `integration`，主目录始终留在 `main`；不采用多 worktree 的贡献者可以跳过这一节。一轮验证的命令：

```powershell
$WTROOT = 'E:\dev\worktrees'
Set-Location "$WTROOT\ncs-verify"
$PY = '.\.venv\Scripts\python.exe'

git fetch origin
git switch integration
git reset --hard origin/main

git merge --squash origin/feat/cards-<topic>
git commit -m "feat(cards): 该 PR 的最终标题"

# ... 本地检查；组合验收在生产机的验收实例上做 ...
& $PY -m ruff format --check .
& $PY -m ruff check .
& $PY -m pytest
& $PY -m mkdocs build --strict
npm run check

git push --force-with-lease origin integration
```

如果合入的分支改了依赖，先在 `ncs-verify` 执行 `& $PY -m pip install -r requirements-dev.txt` 与 `npm ci`，再跑检查。建槽位前还没有 `ncs-verify` 时，把 `Set-Location` 换成主目录，其余命令不变。

推送后在生产机的验收实例上走查，命令见[验收实例](#验收实例)。短分支以 `--squash` 合入后，Git 不认为原分支已合并，删除要用 `-D`。验收通过且全部 PR 落地后复位，本地 `integration` 回到 `origin/main`，验证提交不进 `main`。

### 冲突回写纪律

1. 记录这一轮在哪些文件、哪些行发生了冲突，以及最终保留了什么。
2. 按 `integration` 里的合入顺序落地 PR。
3. 后落地的分支需要同样的解法时，先在它自己的 worktree 里 `git rebase origin/main`，把解法回写进去，再推 PR。
4. 落地完成后重新跑该 PR 的 CI，不要假设组合分支绿了单条分支就一定绿。

`integration` 负责发现和记录冲突，源分支负责携带最终解法。可选的槽位与依赖布局见[并行开发与 worktree](worktrees.md)。

### Git 与平台各自能强制什么

| 规则 | Git 本身 | 托管平台 |
|---|---|---|
| 禁止直接向 `main` 提交 | 只能靠 `pre-commit`、`pre-push` 钩子，`--no-verify` 可绕过 | 分支保护可强制 |
| 要求 PR 与审查 | 无法表达 | 平台功能 |
| 约定 squash 合并 | 无法表达 | 平台可以限制合并方式；当前允许 squash 与 rebase，团队约定 squash |
| 业务验收 | 无法表达 | 维护者流程与 PR 描述中的验收结论 |
| 保护 `v*` 标签 | `pre-push` 只能拦截，可绕过 | 标签保护规则 |
| fork 工作流 | 不是 Git 的概念 | 平台权限模型 |

本地阶段的分支策略靠约定与自查；托管后同一张判定表变成 PR 的合并规则：白名单里的改动可以由维护者自己开 PR 并合并，其余也要走 PR 并通过检查。

### 托管规则

- 外部贡献者只给 `read` 权限，必须 fork 后提 PR。
- `main` 禁止直接 push，要求 PR、CI 通过、线性历史与对话解决。
- 团队约定 squash merge；平台也允许 rebase；合并后源分支需要手动删除，未开启自动删除。
- `v*` 标签只允许维护者创建。
- 业务验收由维护者在本机完成，结论写进 PR，不依赖平台功能。
- 维护者默认可以在 upstream 开短分支，但 `main` 仍然只接受 PR；如果要求所有人都在 fork 上工作，需要额外把维护者权限降为 `read`，由发布流程单独授权。

### 没有工具的用户

没有安装 `pre-commit` 或 `commitizen` 的贡献者仍然可以参与：

- 规范是纯文本，手写 `git commit -m "feat(web): ..."` 完全合法。
- PR 合并只保留最终 squash 提交的标题，fork 分支里的 WIP 提交不需要逐个合规。
- 维护者可以在合并前直接编辑 PR 标题。
- 本地 hook 只防手滑，不是准入条件。

## 提交身份

首次提交前确认 `user.name` 与 `user.email`：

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
- README 不写死具体版本，只说明当前处于 beta。

### 发布流程

1. 确认 `main` 上的 `ruff format --check`、`ruff check`、`pytest`、`mkdocs build --strict` 全部通过；改过 `web/` 时再加 `npm run check`。
2. 把 `CHANGELOG.md` 的 `Unreleased` 内容移到新版本标题下，补日期。
3. 递增 `pyproject.toml` 的版本号。
4. 提交 `chore(release): 0.1.0a2`。
5. 打 annotated tag，例如 `git tag -a v0.1.0a2 -m "0.1.0 Alpha 2"`。
6. 推送提交与标签；在 GitHub 创建 Release，alpha 与 beta 标记为 pre-release。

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

Release 说明直接取自对应版本段落，不另写一份。alpha 与 beta 版本标记为 pre-release，稳定版本再取消标记。

## 文件头

不在源码文件头写 `@version`、`@author`、`@date`。原因：

1. 版本一升级就要改大量文件，diff 与 merge 冲突会失控。
2. 文件头版本很快过期，读者无法判断它是否可信。
3. `git log`、`git blame`、标签与 CHANGELOG 已经能回答修改历史。
4. 版本号出现几十个副本，反而无法形成单一事实源。

例外只有两个：

1. 采用 Apache-2.0 时，可以加一行 `# SPDX-License-Identifier: Apache-2.0`，但不写版本号。
2. 生成文件可以写“由某脚本生成，请勿手改”，同样不写版本号。

同一原则适用于仓库配置文件：不写作者、日期、版本或许可证头，只写职责、维护方式与 See also。许可证由根目录 `LICENSE` 与 `pyproject.toml` 统一声明；只有第三方或 vendored 资源保留自己的许可证文件，例如 `web/icons/LICENSE.txt`。详见[仓库文件与配置](repository-files.md#file-header)。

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

`input/` 可能含真实名片照片。即使 `.gitignore` 生效，也不要使用 `git add -f` 强行加入。提交前逐项检查 `git status` 与 `git ls-files`；CI 会检查敏感路径，发现被跟踪就直接失败。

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

### 已完成：公开发布 (2026-11-30)

| 项目 | 结果 |
|---|---|
| 仓库 | GitHub public `GitHubonline1396529/name-card-studio`；`main` 保护，要求 PR 与线性历史；团队约定 squash merge |
| 许可证 | MIT，`Copyright (c) 2026 GitHubonline1396529` |
| 发布物 | 标签 `v0.2.0b1` 与 GitHub pre-release；README、CHANGELOG 与版本号一致 |
| 配套文件 | `LICENSE`、`CONTRIBUTING.md`、`SECURITY.md`、`CODEOWNERS`、issue 与 PR 模板、`dependabot.yml` |
| CI | Windows 上跑格式、Lint、测试、文档构建与敏感路径检查；gitleaks 扫描历史 |
| 文档站 | GitHub Pages 通过 Actions 发布，`mkdocs build --strict` 通过 |
| 隐私 | 示例与测试统一使用合成数据；`data/`、`input/*`、运行时配置与密钥继续忽略 |

提交身份沿用 `User1396529 <yyg249942899@163.com>`；代码归属已确认为作者个人。

### 已完成：本地基线 (2026-11-18)

| 项目 | 结果 |
|---|---|
| 版本 | `pyproject.toml` 为 `0.1.0a1`；`src/version.py` 读取；WebUI 与 OpenAPI 用同一版本；`tests/test_version.py` 断言一致 |
| 更新日志 | 根目录 `CHANGELOG.md` 是正文源，`docs/changelog.md` 通过 snippet 渲染并进入导航 |
| README | 增加项目状态、适用与不适用、当前限制、版本与更新、许可与贡献 |
| `.gitignore` | GitHub Python、Node/WebUI、Windows、macOS、Linux、VS Code 与 JetBrains 模板，再叠加项目条目；省略 `Icon?` |
| `.gitattributes` | 文本统一 LF，图片、Excel 与 GGUF 标记为二进制；12 个 CRLF 源码文件已归一化 |
| 首次提交 | `chore: initial import`，129 个文件；`git check-ignore` 与 `git ls-files` 审计通过 |
| 标签 | annotated tag `v0.1.0a1` 指向首次提交 |
| 体积 | `git count-objects -vH` 约 318 KiB，无大文件 |
| 可选工具 | `commitizen`、`pre-commit`、`.pre-commit-config.yaml`、`.gitmessage`；`cz check` 与 `pre-commit run --all-files` 通过 |

### 已完成：托管与发布

- [x] 仓库公开，许可证为 MIT，维护者为 `GitHubonline1396529`。
- [x] 添加 `LICENSE`、`CONTRIBUTING.md`、`SECURITY.md`。
- [x] 添加 PR 模板、issue 模板、`CODEOWNERS` 与 `dependabot.yml`。
- [x] 添加 CI：`ruff format --check`、`ruff check`、`pytest`、`mkdocs build --strict`、secret 扫描与敏感路径检查。
- [x] 配置 `main` 分支保护：禁止直接 push、要求 PR、要求 CI、线性历史、禁止 force push 与删除。
- [x] `integration` 是本地与远程同名的临时镜像，做组合验证与生产机验收，验收通过并落地后复位，不合并回 `main`。
- [x] 团队约定 squash merge；平台也允许 rebase；合并后源分支手动删除。
- [x] 保护 `v*` 标签。
- [x] 添加 Release 流程，alpha 与 beta 标记为 pre-release。
- [x] 更新 README 的许可证、贡献与安全入口。

验收标准：外部贡献者只能通过 fork 与 PR 修改；`main` 不能绕过检查；发布只由维护者触发；敏感路径检查在 CI 中生效。

### 阶段 5：公司采用前

- [x] 多用户登录与三级权限已于 `0.2.0a1` 落地，见[账号与权限](../usage/auth.md)。
- [ ] 审计日志与只读审计页面。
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
| 历史 | 首次提交信息符合规范；存在 `v0.2.0b1` 等发布标签；后续提交可读、可回退 |
| 分支 | `main` 上每个提交都能单独 `revert`；不在白名单的改动都有对应短分支；`integration` 验收通过并落地后即复位，不合并回 `main` |
| 验收 | 用户可见改动有 PR 描述中的验收结论；验收实例只监听 `127.0.0.1`，副本 `data/` 已删除 |
| 版本 | `pyproject.toml` 是唯一来源；WebUI 与 OpenAPI 显示同一版本；测试通过 |
| 更新日志 | `CHANGELOG.md` 可在文档站渲染；发版段落与标签一致 |
| 文档 | `mkdocs build --strict` 通过；新增页面已登记导航与索引 |
| 换行 | `git ls-files --eol` 显示文本文件为 LF；没有 CRLF 混入 |
| 工具 | 可选 `pre-commit` 与 `cz check` 可运行；不安装时不影响提交 |
| 前端 | 修改 `web/` 时 `npm run check` 通过，交互已按手动清单走查 |
| README | 项目状态、适用范围与当前限制清楚；不承诺未实现能力 |

## 风险与缓解

| 风险 | 影响 | 缓解 |
|---|---|---|
| 没有远程仓库与 CI | 规范只能靠自觉，无法强制 | CI 与分支保护已启用，本地 hook 仍可选 |
| 代码归属未定 | 许可证与公开时机可能出错 | 已确认为作者个人，采用 MIT |
| 真实名片照片误入库 | 隐私泄露，历史难以彻底清除 | 提交前审计；`git check-ignore`；CI 检查敏感路径；gitleaks 扫描 |
| 验收副本外流 | 真实名片多出一份副本 | 只放生产机本地磁盘；只绑 `127.0.0.1`；一轮结束删除副本 `data/` |
| 12 个 CRLF 文件 | 首次提交后产生整文件 diff | 先加 `.gitattributes`，再统一 LF，最后提交 |
| 版本号多处维护 | WebUI 与包元数据不一致 | `pyproject.toml` 单一来源；`src/version.py`；测试 |
| CHANGELOG 忘记更新 | 用户不知道改了什么 | 用户可见改动与代码同批提交；发版检查清单 |
| 宽泛 ignore 规则 | 误伤未来源码或资源目录 | 合并时逐条审查；新增顶层目录前检查 `.gitignore` |
| 分支规则无法由 Git 强制 | `main` 上可能出现越界改动 | 本地靠约定与自查；托管环境靠分支保护与 PR 检查 |
| 提交身份混用 | 归属证据混乱 | 首次提交前在仓库内单独设置 `user.name` 与 `user.email` |
| README 过度承诺 | 公司或外部用户预期落空 | 增加状态、适用范围与当前限制；避免“通用企业系统”表述 |
| 前端工具链增加 Node 依赖 | 只改 Python 的贡献者误以为也要安装 | 文档写明 Node 仅用于 `web/` 开发；CI 使用 Node 24 与 `npm ci`；`node_modules/` 不入库 |

## 文档同步清单

| 文件 | 改动 |
|---|---|
| `README.md` | 项目状态、适用与不适用、当前限制、版本与更新、许可与贡献、文档索引 |
| `AGENTS.md` | 快速索引、硬规则摘要与实施提醒 |
| `docs/index.md` | 项目状态说明 |
| `docs/development/coding-conventions.md` | 作为规范索引；提交规范由本页维护 |
| `docs/development/about-docs.md` | 增加 Git 流程与项目定位的文档对应关系 |
| `docs/development/worktrees.md` | 可选的并行开发参考：槽位、依赖、端口与集成验证命令 |
| `docs/development/testing.md` | 组合验收清单：场景、判定与结论去向 |
| `docs/usage/deployment.md` | 验收实例与数据副本：目录、端口、快照复制与清理 |
| `docs/development/docs-workflow.md` | 登记本页与更新日志页；注明 snippet 例外 |
| `docs/development/todo.md` | 把 Git 条目链接到本页 |
| `mkdocs.yml` | 登记本页与更新日志页；启用 `pymdownx.snippets` |
| `pyproject.toml` | 版本、许可证、作者、关键词、分类与项目链接；可选 commitizen 配置 |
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
| 公开发布新增 | `LICENSE`、`CONTRIBUTING.md`、`SECURITY.md`、`.github/` |
## 相关页面

- [编码规范](coding-conventions.md)：通用原则、语言边界与规范分页索引。
- [关于开发文档](about-docs.md)：代码改动与文档的对应关系。
- [文档工作流](docs-workflow.md)：新增页面、导航与构建检查。
- [并行开发与 worktree (可选)](worktrees.md)：槽位、独立依赖、端口与日常命令。
- [测试](testing.md)：pytest、前端测试、手动走查与组合验收清单。
- [待办](todo.md)：当前未完成事项与维护约定。
