# Git 与发布

本页约定提交信息、分支与合并、版本、更新日志与发布流程，所有贡献者遵循同一套规则。`main` 是开发线，生产环境只跟随发布标签；本地 `pre-commit` 与 `commitizen` 是可选工具，不安装也能提交。

提交前确认仓库内的 `user.name` 与 `user.email` 已配置好，同一仓库不要混用多个身份。

可选的并行开发参考见 [并行开发与 worktree](worktrees.md)；业务验收在验收实例上做，与生产 checkout 分开，规则见 [验收实例](#验收实例)。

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
docs(git): split branch and release rules

Move merge and tag rules closer to the commands that use them, so the
page can be read top to bottom during a PR review.
```

## 分支与合并

### 判定原则

默认开分支。只有同时满足以下四条，才允许直接提交到 `main`：

1. 只涉及一个提交，且能用一个 `git revert` 完整撤销。
2. 不改变运行时行为、数据格式、导出列、配置语义或隐私边界。
3. 提交前 `ruff format --check`、`ruff check`、`pytest`、`mkdocs build --strict` 全部通过；改 `web/` 时再加 `npm run check`。
4. 改动范围一目了然，不需要中途暂停或反复试错。

任何一条不满足就开分支。“不确定算不算”按开分支处理。

约定：

- `main` 始终可运行，任何时候检出它都能启动 WebUI 并跑通测试。
- 只在 `main` 上打标签，标签只标记已经通过检查的提交。
- 使用短分支，用完即删；`integration` 是本地与远程同名的临时镜像，只做组合验证与验收，规则见 [集成分支](#集成分支) 与 [验收实例](#验收实例)；不设 `develop`、`release` 之类的长期集成分支。
- 短分支通过 PR 以 squash 合入 `main`，不产生 merge commit，保持线性历史。
- 用户可见的改动在合并前要有验收结论；验收只在验收实例上做，不在 `main` 上试。
- `main` 受分支保护，细则见 [托管规则](#托管规则)。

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
- 在 `integration` 上直接写业务代码、打标签、作为 PR 目标，或让它长期领先 `main`；唯一允许的额外用途是部署到验收实例，规则见 [验收实例](#验收实例)。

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

考虑到单独一条短分支验证通过，不代表多条改动组合起来也没问题，也不代表这些改动在真实名片上顺手。`integration` 是本地与 `origin/integration` 同名的临时镜像，同时承载代码级组合验证与生产机上的业务验收，功能上类似于 `develop`，但它不是长期分叉，也不替代正常的 PR 落地。

!!! tip "通俗地来讲"
    每当一个批次的 Pull Requests 被提交，全部通过了 CI，在合并到 `main` 之前，开发者会先将这些 Pull Requests 集成到 `integration`，在生产环境下做扫名片测试，从而确认这些特性同时实装时：

    - 相互之间不冲突，且对实际的工作效率或系统功能有提升；
    - 适合实际的业务场景使用，操作人员没有怨言；
    - 数据能够被顺利迁移，没有断层性的更新；
    - 其他需要在集成阶段确认的事项。

    确认无误之后，PRs 才会被真正合并到 `main` 分支。如果存在任何问题，会在 PR 的下方评论反馈问题。

| 项目 | 规则 |
|---|---|
| 用途 | 组合验证与业务验收，不在上面直接写业务代码 |
| 起点 | 每轮从 `origin/main` 复位，允许改写上一轮的验证提交 |
| 合并方式 | 短分支以 `--squash` 合入，不产生 merge commit |
| 检查 | 每合入一条跑本地检查，全部合完按 [组合验收清单](testing.md#组合验收清单) 走查 |
| 远程 CI | `ci.yml` 的 `push.branches` 包含 `integration`；文档站仍只跟随 `main` |
| 收口 | 验收通过后逐条走 PR；不合并回 `main` |
| 复位 | 验收通过且全部 PR 落地后 `git reset --hard origin/main`，用 `--force-with-lease` 同步远程 |
| 禁止 | 打标签、作为 PR 目标、开启分支保护、长期存放未验证的 WIP |

“一轮”从复位开始，到验收结论出来为止；本地检查跑完不等于一轮结束。

`main` 已开启分支保护且要求 PR 与线性历史，因此不能把 `integration` 直接 ff 进 `main` 再推送。落地只有两种方式：

1. 逐条 PR：按集成顺序合并，每次合并后下一条 PR 重新 rebase 到最新 `main`，CI 重跑。
2. GitHub merge queue：平台在合并前把 PR 与队列头组合验证，然后 squash 合入，`main` 保持线性。

当前使用方式 1。平台允许 squash 与 rebase，团队约定使用 squash；仓库未开启合并后自动删除源分支，远程分支需要手动删除。

### 验收实例

组合验证只回答“代码能不能一起跑”，回答不了“这些改动在真实名片上顺不顺手”。用户可见的改动在合并前还要过一轮验收：把本轮 `integration` 部署到验收实例，用生产 `data/` 的一次性副本按 [组合验收清单](testing.md#组合验收清单) 走查，结论写进对应 PR。

| 项目 | 规则 |
|---|---|
| 位置 | 生产机上的独立目录，不复用生产 checkout，也不占用开发槽位 |
| 代码 | `git switch --detach origin/integration`，只读，不在验收目录提交 |
| 数据 | 生产 `data/` 与 `config/app.yaml`、`config/providers.yaml` 的快照副本，单向 |
| 端口 | 8789，只绑 `127.0.0.1`，用 `http://localhost:8789` 打开 |
| 结论 | 写进 PR 的“验收”小节：通过、待改或不合并 |
| 清理 | 一轮结束删除副本的 `data/`，不打包外传 |
| 禁止 | 开启局域网广播、指向生产 `data/`、把副本写回生产 |

需要业务验收的范围：

| 改动范围 | 合并门槛 |
|---|---|
| `web/` 交互、Excel 导出、OCR 与提示词效果、配置语义 | 验收通过才合并；不通过就不合 |
| 内部重构、测试、CI、依赖升级、纯文档 | 不需要业务验收，CI 通过即可 |

验收不通过时，问题回写到源分支，该分支不合并；其余分支若独立通过验收可以先落地，然后复位并重开一轮只包含未落地分支。验收发现的问题和组合冲突一样属于源分支的修改，不改 `integration` 上的验证提交。

准备验收目录、复制数据与启动命令见 [部署与并发](../usage/deployment.md#验收实例与数据副本)。同机同用户自动共享 `%APPDATA%` 下的主密钥，只复制 `providers.yaml` 即可，不要复制或重建 `master.key`。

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

推送后在生产机的验收实例上走查，命令见 [验收实例](#验收实例)。短分支以 `--squash` 合入后，Git 不认为原分支已合并，删除要用 `-D`。验收通过且全部 PR 落地后复位，本地 `integration` 回到 `origin/main`，验证提交不进 `main`。

验证命令、依赖安装与槽位布局另见 [并行开发与 worktree](worktrees.md#维护者组合验证)。

### 冲突回写纪律

1. 记录这一轮在哪些文件、哪些行发生了冲突，以及最终保留了什么。
2. 按 `integration` 里的合入顺序落地 PR。
3. 后落地的分支需要同样的解法时，先在它自己的 worktree 里 `git rebase origin/main`，把解法回写进去，再推 PR。
4. 落地完成后重新跑该 PR 的 CI，不要假设组合分支绿了单条分支就一定绿。

`integration` 负责发现和记录冲突，源分支负责携带最终解法。

### Git 与平台各自能强制什么

| 规则 | Git 本身 | 托管平台 |
|---|---|---|
| 禁止直接向 `main` 提交 | 只能靠 `pre-commit`、`pre-push` 钩子，`--no-verify` 可绕过 | 分支保护可强制 |
| 要求 PR 与审查 | 无法表达 | 平台功能 |
| 约定 squash 合并 | 无法表达 | 平台可以限制合并方式；当前允许 squash 与 rebase，团队约定 squash |
| 业务验收 | 无法表达 | 维护者流程与 PR 描述中的验收结论 |
| 保护 `v*` 标签 | `pre-push` 只能拦截，可绕过 | 标签保护规则 |
| fork 工作流 | 不是 Git 的概念 | 平台权限模型 |

约定本身靠自查，托管平台把同一张判定表变成 PR 的合并规则：白名单里的改动可以由维护者自己开 PR 并合并，其余也要走 PR 并通过检查。

### 托管规则

- 外部贡献者只给 `read` 权限，必须 fork 后提 PR。
- `main` 禁止直接 push，要求 PR、CI 通过、线性历史与对话解决。
- 团队约定 squash merge；平台也允许 rebase；合并后源分支需要手动删除，未开启自动删除。
- `v*` 标签只允许维护者创建。
- 业务验收由维护者在本机完成，结论写进 PR，不依赖平台功能。
- 维护者默认可以在 upstream 开短分支，但 `main` 仍然只接受 PR。

### 没有工具的用户

没有安装 `pre-commit` 或 `commitizen` 的贡献者仍然可以参与：

- 规范是纯文本，手写 `git commit -m "feat(web): ..."` 完全合法。
- PR 合并只保留最终 squash 提交的标题，fork 分支里的 WIP 提交不需要逐个合规。
- 维护者可以在合并前直接编辑 PR 标题。
- 本地 hook 只防手滑，不是准入条件。

## 版本与标签

### 版本形式

| 阶段 | 版本示例 | Git 标签 |
|---|---|---|
| Alpha | `0.1.0a1` | `v0.1.0a1` |
| Beta | `0.1.0b1` | `v0.1.0b1` |
| RC | `0.1.0rc1` | `v0.1.0rc1` |
| 稳定 | `0.1.0` | `v0.1.0` |

### 单一来源

`pyproject.toml` 的 `[project].version` 是唯一版本源，其余位置都从它派生：

- `src/version.py` 用 `tomllib` 读取 `pyproject.toml`，提供 `get_version()`。
- `src/web/app.py` 的 FastAPI `version` 调用 `get_version()`，不硬编码。
- `tests/test_version.py` 断言 `get_version()` 与 `pyproject.toml` 一致。
- README 不写死具体版本号。

### 发布流程

1. 确认 `main` 上的 `ruff format --check`、`ruff check`、`pytest`、`mkdocs build --strict` 全部通过；改过 `web/` 时再加 `npm run check`。
2. 把 `CHANGELOG.md` 的 `Unreleased` 内容移到新版本标题下，补日期。
3. 递增 `pyproject.toml` 的版本号。
4. 提交 `chore(release): <version>`。
5. 打 annotated tag，例如 `git tag -a v<version> -m "<version>"`。
6. 推送提交与标签；在 GitHub 创建 Release，alpha 与 beta 标记为 pre-release。

### 0.x 兼容策略

- `0.x` 阶段允许破坏性变更，但必须用 `!` 与 `BREAKING CHANGE` 标出，并在 CHANGELOG 写迁移方式。
- 发布 `0.1.0` 之后，破坏性变更递增次版本号到 `0.2.0`；修 bug 递增补丁号。
- 数据格式的版本用 `meta.json` 的 `schema_version` 单独管理，不与应用版本绑定。

## 更新日志

### 维护方式

- 根目录 `CHANGELOG.md` 是唯一正文源，结构参考 Keep a Changelog 1.1.0。
- 固定段落：`Unreleased`、`Added`、`Changed`、`Deprecated`、`Removed`、`Fixed`、`Security`。
- 段落标题保留英文标准名，条目用中文写，代码标识符保留英文。
- 用户可见改动在开发过程中就加到 `Unreleased`；纯重构、测试、CI 不必加。
- 发版时把 `Unreleased` 内容移到带版本号与日期的标题下，例如 `## [0.2.0b3] - 2026-12-20`，再保留一个空的 `Unreleased`。

### 文档展示

- `docs/changelog.md` 只放 snippet 引入根目录文件：`--8<-- "CHANGELOG.md"`。
- `mkdocs.yml` 启用 `pymdownx.snippets`，`base_path` 指向仓库根。
- 导航里登记“更新日志”。
- 根文件保留 H1，聚合页作为文档页不重复写 H1；这个例外记在 [文档工作流](docs-workflow.md)。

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

同一原则适用于仓库配置文件：不写作者、日期、版本或许可证头，只写职责、维护方式与 See also。许可证由根目录 `LICENSE` 与 `pyproject.toml` 统一声明；只有第三方或 vendored 资源保留自己的许可证文件，例如 `web/icons/LICENSE.txt`。详见 [仓库文件与配置](repository-files.md#file-header)。

数据格式的版本不是文件头，而是 `meta.json` 里的 `schema_version`。

## `.gitignore` 与 `.gitattributes`

### 忽略规则

`.gitignore` 以 GitHub 官方模板为基础 (Python、Node、Windows/macOS/Linux、VS Code 与 JetBrains)，再叠加项目条目；项目条目放最后，确保 `!` 例外仍然生效。模板来源统一为 <https://github.com/github/gitignore> 的 `main` 分支。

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

合并与维护时注意：

- `.env*` 用 `.env`、`.env.*` 与 `!.env.example` 三行，允许提交示例文件。
- 不要全局忽略 `*.jpg`、`*.png`、`*.xlsx`。项目通过 `input/`、`samples/`、`output/` 精确控制，全局规则会误伤未来需要入库的图标、测试样张或模板。
- Python 模板的 `lib/`、`var/`、`target/` 与 Node 模板的 `dist`、`out`、`coverage` 都是宽泛规则。新增同名顶层目录前先确认是否应该入库。
- macOS 模板的 `Icon?` 在大小写不敏感的文件系统上也会匹配 `icons`，因此本项目省略该条，避免隐藏 `web/icons/`。
- `*.log` 是刻意保留的宽泛规则；日志不应入库。

### `.gitattributes`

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

### 敏感路径

以下路径不得进入版本库：

- `data/`、`input/*`、`samples/`、`output/`、`models/`；
- `config/*.yaml`，但保留 `config/*.default.yaml` 与 `config/*.example.yaml`；
- `.env`、`.env.*`，但保留 `.env.example`；
- 真实名片照片、含个人信息的 Excel、Provider 密钥与主密钥。

`input/` 可能含真实名片照片。即使 `.gitignore` 生效，也不要使用 `git add -f` 强行加入。提交前逐项检查 `git status` 与 `git ls-files`；CI 会检查敏感路径，发现被跟踪就直接失败。

### 验证

```powershell
git check-ignore -v data input/example.jpg config/providers.yaml output/report.xlsx models/demo.gguf site/index.html
git ls-files
```

`config/providers.example.yaml` 与 `config/app.default.yaml` 不应被忽略；`git ls-files` 不应出现 `.env`、真实照片、`data/` 或运行时配置。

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

## 相关页面

- [编码规范](coding-conventions.md)：通用原则、语言边界与规范分页索引；
- [关于开发文档](about-docs.md)：代码改动与文档的对应关系；
- [文档工作流](docs-workflow.md)：新增页面、导航与构建检查；
- [并行开发与 worktree](worktrees.md)：槽位、独立依赖、端口与组合验证命令；
- [测试](testing.md)：pytest、前端测试、手动走查与组合验收清单；
- [待办](todo.md)：当前未完成事项与维护约定。
