# 多用户网页服务改造计划

本页是当前项目的多用户改造总计划。它记录已确认的产品决策、目标架构、分阶段任务、验收标准与回滚步骤。改造遵守[Git 与发布](git-workflow.md)的分支判定表：代码、文档与 `CHANGELOG.md` 在短分支上同批提交，squash 合并进 `main`。实施时以本页的 TODO 清单为准，完成一项勾选一项；[待办](todo.md) 只保留仍在进行的高层条目。

## 背景与目标

改造开始时项目是本机单用户 WebUI：没有登录，所有 API 公开，微信联系和性质都写在卡片级 `meta.json`，任务队列与 Excel 导出是全局单例。改造目标是把它变成一个可多人同时使用的网页服务，同时保留现有 OCR、LLM、二维码与导出管线。

本期目标：

1. 增加登录、退出、改密与会话管理。
2. 增加 `su`、`admin`、`user` 三级角色与用户管理。
3. 增加管理员专属的应用配置模块，并收紧模型配置权限。
4. 复核名片时记录最新复核员，取消复核时清空。
5. 微信联系状态按用户独立，替代卡片级单值。
6. 数据视图支持“我的 / 团队”两种筛选口径。
7. 记录卡片上传者，删除卡片与图片按归属限制，重复卡例外。
8. 迁移旧数据，并适配 Excel 导出与现有测试。

本期不做：

1. 不重写 OCR、预处理、LLM、二维码管线。
2. 不在项目内实现公网穿透，只在文档给出 Caddy 参考配置。
3. 第一版不做审计表和审计页面。
4. 不做逐图上传者追踪；补图不记录补图者，补图者也不获得删除权。
5. 不支持多 uvicorn worker。
6. 不引入外部数据库；认证使用 SQLite，卡片继续使用 `meta.json`。

## 已确认的产品决策

| 编号 | 决策 | 说明 |
|---|---|---|
| D1 | 默认用户 `su` | 通过命令行初始化密码，服务启动前必须完成 |
| D2 | 角色分为 `su`、`admin`、`user` | 只有 `su` 能任命管理员 |
| D3 | 管理员只管理普通用户 | 不能禁用、重置或修改其他管理员 |
| D4 | 普通用户权限从宽 | 除用户管理和配置外都能做；删除按卡片归属限制 |
| D5 | 删除按归属限制 | 卡主、管理员、非 canonical 重复卡可删；删除进回收站 |
| D6 | 微信联系按用户独立 | 存 `wechat_marks`，不再写卡片级单值 |
| D7 | 性质保持卡片级 | 继续使用 `nature` 单值 |
| D8 | 复核员记录最新操作者 | 取消复核时清空 `reviewer` |
| D9 | 筛选支持我的 / 团队 | 同一筛选面板切换口径 |
| D10 | 历史标记归到 `su` | 迁移前备份，旧字段保留可回滚 |
| D11 | Excel 移除旧微信列 | 改成四个销售员列，并新增复核员与上传者列 |
| D12 | 第一版不做审计 | 不做审计表，也不做审计页面 |
| D13 | 登录名不可改 | `display_name` 可改；用户软删除，用户名不复用 |
| D14 | 单进程部署 | 只跑一个 uvicorn worker，由 Caddy 反向代理 |
| D15 | 卡片记录上传者 | 创建时写入 `created_by`，补图不记录上传者 |
| D16 | 重复项动态判定 | 按手机号、邮箱、姓名+公司实时计算 canonical，不落盘 |

## 现状与影响面

下表记录改造开始时的状态，已完成项以各阶段的勾选与记录为准。

| 模块 | 现状 | 改造内容 |
|---|---|---|
| `src/web/app.py` | 没有鉴权，启动即公开 | 加认证依赖、保护业务路由、收紧 API 文档 |
| `src/web/deps.py` | 共享卡片、任务与 Provider | 增加当前用户、权限判断与卡片展示器 |
| `src/web/routes/cards.py` | 卡片级关系字段 | 拆分微信标记与性质，复核记录 reviewer，删除做归属检查 |
| `src/web/routes/providers.py` | 全部接口公开 | 读接口保留，写接口与本地服务控制限管理员 |
| `src/web/routes/batch.py` | 全局任务与全局 Excel | 任务加 owner，导出串行化 |
| `src/web/jobs.py` | 任务没有归属 | 任务记录创建者，查询做归属检查 |
| `src/storage/card_store.py` | 关系字段与复核都是卡片级 | 增加 `created_by`、`wechat_marks`、`reviewer`、`schema_version` |
| `src/config.py` | 微信与性质共用关系配置 | 拆分微信选项与性质选项，更新导出表头 |
| `src/export/duplicates.py` | 只在导出时临时计算重复 | 改为调用 `src/core/duplicates.py`，不保留第二套判定 |
| `src/export/rows.py` | 直接读卡片级关系值 | 改为聚合 `wechat_mark_summary`，写入上传者与重复状态 |
| `src/cli.py` | 只有 serve、batch、export、migrate | 增加 user 子命令 |
| `web/shared.js` | 没有 401 与 CSRF 处理 | 统一处理登录失效与写请求头 |
| `web/data-view.js` | 按卡片级微信状态筛选 | 支持我的 / 团队口径、上传者、重复徽标与删除按钮状态 |
| `web/app.js` | 归档详情没有归属与重复提示 | 展示上传者、复核员、重复徽标与删除按钮状态 |
| `web/index.html` | 只有三个模块入口 | 增加登录状态、退出、用户管理与配置入口 |
| `tests/` | 默认无鉴权调用 API | 增加登录夹具、权限矩阵与归属测试 |

## 目标架构

### 新增模块

| 路径 | 职责 |
|---|---|
| `src/auth/` | 用户、密码哈希、会话、角色与权限判断 |
| `src/auth/store.py` | SQLite 用户表、会话表与用户管理操作 |
| `src/auth/passwords.py` | scrypt 密码哈希与校验 |
| `src/auth/permissions.py` | `su`、`admin`、`user` 的权限常量与检查 |
| `src/core/marks.py` | 微信标记的纯函数，含设置、我的标记、团队汇总与未标记判断 |
| `src/core/duplicates.py` | 跨卡重复判定与 canonical 计算，导出与权限共用 |
| `src/core/ownership.py` | 卡片与图片的删除权限判断 |
| `src/web/presenters.py` | 带当前用户视角的卡片展示数据，避免路由里手拼 |
| `src/web/routes/auth.py` | 登录、退出、当前用户与改密 |
| `src/web/routes/users.py` | 用户管理 |
| `src/web/routes/settings.py` | 应用配置读写 |
| `web/login.html` | 独立登录页 |
| `web/login.js` | 登录、首次改密与错误提示 |
| `web/users.js` | 用户管理页面 |
| `web/settings.js` | 应用配置页面 |
| `data/auth.db` | 运行时认证数据库，不进版本库 |
| `scripts/migrate_multiuser.py` | 旧卡片数据迁移与回滚辅助 |

### 认证流程

1. 运维执行 `python main.py user init-su`，交互输入两次密码，创建唯一的 `su`。
2. `python main.py serve` 启动时检查 `su` 是否已初始化；未初始化直接拒绝启动并打印初始化命令。
3. 登录页提交用户名与密码，服务端用 scrypt 校验，成功后创建服务端 session。
4. 浏览器只保存随机的 session token，数据库保存它的 SHA-256；cookie 设置 `HttpOnly` 与 `SameSite=Lax`，HTTPS 下加 `Secure`。
5. 登录成功后生成 CSRF token，前端从 `/api/auth/me` 获取，并在所有写请求带 `X-CSRF-Token`。
6. 未登录访问页面重定向到 `/login`，未登录访问 API 返回 401 JSON。
7. 退出登录删除当前 session，清 cookie，前端跳回 `/login`。
8. 修改密码、重置密码、禁用用户或软删除用户时，删除该用户全部 session，实现立即下线。
9. 首次登录且 `must_change_password` 为真时，只允许访问改密、当前用户与退出接口，改密完成后再进入业务页面。
10. 登录失败按 IP 与用户名做内存限流，连续失败达到阈值后短暂锁定。

### 权限矩阵

| 能力 | su | admin | user |
|---|---|---|---|
| 登录、改密、退出 | 允许 | 允许 | 允许 |
| 名片归档上传、补图 | 允许 | 允许 | 允许 |
| 删除自己创建的卡片与图片 | 允许 | 允许 | 允许 |
| 删除他人创建的卡片与图片 | 允许 | 允许 | 仅非 canonical 重复卡 |
| 数据视图、微信标记、性质、复核 | 允许 | 允许 | 允许 |
| 查看上传者与重复标记 | 允许 | 允许 | 允许 |
| 批量识别、导出 Excel | 允许 | 允许 | 允许 |
| 使用模型 (只读 Provider 列表) | 允许 | 允许 | 允许 |
| 应用配置 | 允许 | 允许 | 禁止 |
| 模型与 Provider 编辑、本地服务控制 | 允许 | 允许 | 禁止 |
| 用户管理 | 允许 | 仅普通用户 | 禁止 |
| 任命管理员 | 允许 | 禁止 | 禁止 |

### 数据模型

每张卡的 `meta.json` 升级到 `schema_version: 2`，新增 `created_by`、`wechat_marks` 与 `reviewer`：

```json
{
  "schema_version": 2,
  "created_by": "alice",
  "reviewed": true,
  "reviewer": "alice",
  "reviewed_at": "2026-11-18T13:41:57+08:00",
  "nature": "潜在客户",
  "wechat_contact": "已加",
  "wechat_marks": {
    "alice": {
      "status": "已加",
      "updated_at": "2026-11-18T14:00:00+08:00"
    },
    "bob": {
      "status": "待通过",
      "updated_at": "2026-11-18T14:05:00+08:00"
    }
  }
}
```

约定如下：

1. `wechat_marks` 是微信联系状态的唯一事实来源，一个用户对一张卡只保留一条记录。
2. 用户选择“未标记”时删除 `wechat_marks[username]`，自然从四个状态中消失。
3. 不存储“已加销售员”等四个数组，四个列表在读取与导出时派生。
4. `wechat_contact` 保留为迁移前旧值，只读，不参与新逻辑。
5. `nature` 仍是卡片级单值，不按用户拆分。
6. `reviewer` 记录最新复核员，取消复核时清空。
7. 用户名作为 key 的前提是登录名不可改；用户只做软删除，用户名永不复用。
8. `created_by` 在创建时写入，之后不随补图改变；补图不记录上传者。
9. 旧卡迁移时 `created_by = "su"`，CLI `migrate` 创建的卡也归 `su`。
10. 图片结构不增加 `uploaded_by`，正反面保持对称。

API 返回时派生当前用户视角与团队汇总：

```json
{
  "my_wechat_contact": "已加",
  "wechat_mark_summary": {
    "已加": ["alice"],
    "待通过": ["bob"],
    "已拒绝": [],
    "未加": []
  },
  "nature": "潜在客户",
  "reviewer": "alice",
  "created_by": "alice",
  "is_duplicate": false,
  "duplicate_of": "",
  "can_delete": true
}
```

`can_delete` 由服务端按当前用户计算，前端只按它决定按钮状态，不在浏览器里重复实现权限逻辑。删除图片与删除整卡使用同一套归属判断，因此卡片的 `can_delete` 同时代表图片是否可删。

### 归属与重复判定

卡片在创建时写入 `created_by`，之后不随补图改变。补图允许所有登录用户，但不记录补图者，也不赋予补图者删除权。删除整卡和删除图片都由服务端检查归属。

删除规则：

1. 删除整卡：卡片创建者、`admin`、`su`、非 canonical 重复卡。
2. 删除单张图片：卡片创建者、`admin`、`su`、非 canonical 重复卡。
3. 补图者不是卡主时不能自行撤回，需要卡主或管理员处理。
4. 旧卡迁移时 `created_by = "su"`，CLI `migrate` 创建的卡也归 `su`。
5. 归属不满足时返回 403，前端只负责隐藏或禁用按钮，不能只靠 UI。

重复项判定由 `src/core/duplicates.py` 动态计算，不写入 `meta.json`：

1. 复用 `dup_keys`：手机号、邮箱、姓名+公司。
2. 每个共享 key 最早创建的卡是 canonical，时间相同按 ID 排序。
3. 一张卡只要在任意共享 key 上是 canonical，就受保护，不能走重复例外。
4. 完全不是任何一组 canonical 的卡，才标记为 `is_duplicate`，任何登录用户可以删除。
5. API 返回 `is_duplicate` 与 `duplicate_of`，前端显示“重复”徽标。
6. 删除后重新计算，下一张最早的卡自动成为 canonical，不留下悬空引用。

### API 契约

| 方法 | 路径 | 权限 | 说明 |
|---|---|---|---|
| POST | `/api/auth/login` | 公开 | 用户名密码登录，成功后写 session cookie |
| POST | `/api/auth/logout` | 登录用户 | 删除当前 session |
| GET | `/api/auth/me` | 登录用户 | 返回当前用户、角色、权限与 CSRF token |
| POST | `/api/auth/password` | 登录用户 | 修改自己的密码，注销其他 session |
| GET | `/api/users` | admin、su | 用户列表 |
| POST | `/api/users` | admin、su | 创建用户，设置一次性密码 |
| PATCH | `/api/users/{id}` | admin、su | 修改显示名或启用状态，管理员只能操作普通用户 |
| DELETE | `/api/users/{id}` | admin、su | 软删除，管理员只能操作普通用户 |
| POST | `/api/users/{id}/reset-password` | admin、su | 重置一次性密码 |
| POST | `/api/users/{id}/role` | su | 设置管理员或普通用户 |
| GET | `/api/settings/app` | admin、su | 读取应用配置 |
| PUT | `/api/settings/app` | admin、su | 写回应用配置 |
| GET | `/api/providers` | 登录用户 | 只读 Provider 列表，供归档页选择模型 |
| POST、PUT、DELETE | `/api/providers...` | admin、su | 编辑 Provider、测试与本地服务控制 |
| GET | `/api/cards` | 登录用户 | 返回卡片列表、`created_by`、`is_duplicate`、`duplicate_of` 与 `can_delete` |
| PATCH | `/api/cards/{id}/wechat-mark` | 登录用户 | 设置当前用户的微信联系状态 |
| PATCH | `/api/cards/{id}/nature` | 登录用户 | 设置卡片级性质 |
| PATCH | `/api/cards/{id}/review` | 登录用户 | 复核或取消复核，记录当前用户 |
| DELETE | `/api/cards/{id}/images/{sha}` | 卡主、admin、su、重复卡 | 删除单张图片，做归属校验 |
| DELETE | `/api/cards/{id}` | 卡主、admin、su、重复卡 | 删除整卡，做归属校验，移入回收站 |
| GET | `/api/jobs/{id}` | 创建者、admin | 查询任务状态 |
| POST | `/api/batch/extract` | 登录用户 | 批量识别 |
| POST | `/api/batch/export` | 登录用户 | 导出 Excel |

微信标记与复核的用户名必须来自 session，不能从请求体接收。删除接口在归属不满足时返回 403。

### 导出格式

`config.EXPORT_HEADERS` 调整如下：

```text
ID | 字段... | 性质 | 已加销售员 | 待通过销售员 | 已拒绝销售员 | 未加销售员 | 图片数 | 图片 | 置信度 | 需复核 | 复核员 | 上传者 | 复核原因 | 识别时间 | 模型 | 重复
```

具体规则：

1. 移除原来的卡片级“微信联系状态”列。
2. 四个销售员列由 `wechat_mark_summary` 生成，用户名用 `、` 连接。
3. 用户名按字典序排序，保证导出稳定。
4. 没有标记的卡片四列都为空。
5. 在“需复核”后增加“复核员”列。
6. 在“复核员”后增加“上传者”列，取卡片级 `created_by`。
7. “性质”仍为卡片级单值，保持不变。

### 筛选规则

1. “微信联系”筛选组增加“我的 / 团队”切换。
2. 我的口径读取 `my_wechat_contact`，没有值时视为“未标记”。
3. 团队口径读取 `wechat_mark_summary`，所有状态都没有人标记时才视为“未标记”。
4. 同一组内多选取“或”，不同组之间取“且”，沿用现有筛选语义。
5. 性质筛选继续使用卡片级 `nature`。
6. 第一版继续在浏览器内过滤；卡片量明显增长后再迁到服务端分页与查询。

## Git 分支与提交策略

仓库已于 2026-11-18 启用 Git，`main` 的首次提交为 `chore: initial import`，标签为 `v0.1.0a1`。本计划的工作全部命中[Git 与发布](git-workflow.md)中“必须先开分支”的类别，因此不在 `main` 上直接开发。

### 分支切分

| 分支 | 阶段 | 主要范围 |
|---|---|---|
| `feat/auth-core` | 1a | 认证库、scrypt、会话、CLI 与依赖 |
| `feat/auth-web` | 1b | 登录页、路由保护、401 处理、CSRF |
| `feat/users` | 2 | 用户 CRUD、角色、强制改密、权限矩阵测试 |
| `feat/card-marks` | 3a | `schema_version: 2`、`wechat_marks`、`reviewer`、迁移脚本 |
| `feat/card-ownership` | 3b | `created_by`、删除权限、canonical 与 `can_delete` |
| `feat/export-marks` | 4a | Excel 列、汇总聚合、上传者列 |
| `feat/data-view-scope` | 4b | 我的 / 团队筛选、重复徽标、按钮状态 |
| `feat/settings` | 5 | 应用配置接口与页面、Provider 权限拆分 |
| `chore/hardening` | 6 | 任务归属、导出串行化、限流、部署文档 |

阶段 1 与阶段 3 各拆成两半，因为两处都有“可以独立通过检查”的边界：认证库与 CLI 可以先合，登录页再合；标记与复核可以先合，归属与重复判定再合。整段压成一个提交会让回退连带丢掉已经验证过的部分。

### 合并与撤销

1. 分支内可以多次 WIP 提交，合并前 squash 成一个 `main` 提交。
2. 合并后 `main` 保持四项检查全绿，一个阶段对应一次 `git revert`。
3. 代码、文档、`CHANGELOG.md` 与本页勾选必须在同一次 squash 里，否则撤销代码后文档仍宣称功能存在。
4. 合并使用 `--ff-only` 或 `--squash`，不产生 merge commit。
5. 不在阶段边界打标签，标签只用于发版；阶段进度由 `git log --oneline` 与本页勾选体现。
6. 装了 commitizen 时，合并后在 `main` 上跑 `cz check --rev-range HEAD~1..HEAD`；未安装不阻塞合并。

### 版本与更新日志

1. 每个阶段往 `CHANGELOG.md` 的 `Unreleased` 写条目，条目用中文，标识符保留英文。
2. `schema_version: 2`、Excel 删除“微信联系状态”与新增四个销售员列都是破坏性变更，对应提交标题带 `!`，正文写 `BREAKING CHANGE:` 并指向 `scripts/migrate_multiuser.py`。
3. 阶段 6 结束后发 `0.2.0a1`：`Unreleased` 收口补日期、递增 `pyproject.toml`、提交 `chore(release): 0.2.0a1`、打 annotated tag。
4. 应用版本与 `schema_version` 独立演进，前者跟 `pyproject.toml`，后者只跟数据格式。
5. 把 `auth`、`settings` 补进 `git-workflow.md` 的 scope 建议列表，属于纯文档改动，可直接进 `main`。

### 每次合并的前置条件

| 项目 | 要求 |
|---|---|
| 质量 | `ruff format --check`、`ruff check`、`pytest`、`mkdocs build --strict` 全绿 |
| 前端 | 涉及 `web/` 的阶段手动走查上传、标记、筛选、删除 |
| 日志 | `CHANGELOG.md` 的 `Unreleased` 已写入对应条目 |
| 追溯 | 本页对应条目已勾选，相关文档已同步 |
| 提交 | 标题符合 Conventional Commits；破坏性变更带 `!` 与 `BREAKING CHANGE` |

## 开发计划

| 阶段 | 目标 | 分支 | 验收 |
|---|---|---|---|
| 0 | 准备与基线 | 无，直接进 `main` | 有可恢复备份与基线记录 |
| 1 | 认证底座 | `feat/auth-core`、`feat/auth-web` | 未登录全 401，`su` 能登录 |
| 2 | 用户管理与权限 | `feat/users` | 权限矩阵逐项通过 |
| 3 | 数据模型与迁移 | `feat/card-marks` | 迁移可回滚，标记、复核与归属正确 |
| 4 | 导出与筛选 | `feat/export-marks`、`feat/data-view-scope` | 导出与筛选符合约定 |
| 5 | 配置模块 | `feat/settings` | 普通用户不能改配置 |
| 6 | 加固与文档 | `chore/hardening` | 四项检查全绿，发布 `0.2.0a1` |

### 阶段 0：准备与基线

- [x] 完整备份 `data/` 与 `input/`，记录备份路径、压缩文件名与恢复步骤。
- [x] 记录四项检查结果（`ruff format --check`、`ruff check`、`pytest`、`mkdocs build --strict`），与 `git-workflow.md` 的基线表互相参照。
- [x] 确认 `main` 干净，`git ls-files` 不含 `data/`、真实照片与运行时配置。
- [ ] 确认代码归属与提交身份，避免托管前混用公司邮箱与个人邮箱。
- [x] 在 `git-workflow.md` 的 scope 建议列表中补充 `auth` 与 `settings`。

阶段 0 记录 (2026-11-19)：

| 项目 | 结果 |
|---|---|
| 备份 | 与项目同级的 `name_card_ocr-backups/2026-11-19-phase0/`，`data.zip` 219.1 MB、`input.zip` 22.7 MB |
| 格式 | `ruff format --check` 通过，109 个文件 |
| Lint | `ruff check` 输出 `All checks passed!` |
| 测试 | `pytest` 152 passed、1 deselected |
| 文档 | `mkdocs build --strict` 通过 |
| 仓库 | `main` 干净；`git ls-files` 不含 `data/`、`models/`、`site/`、真实照片与运行时配置，仅保留 `input/.gitkeep` 占位；`git check-ignore` 对上述路径均命中 |

验收标准：数据有可恢复备份；四项检查结果有记录；`main` 干净且敏感路径审计通过。代码归属仍待确认，但不阻塞本地开发。

### 阶段 1：认证底座

- [x] 新建 `src/auth/`，实现用户表、会话表与 scrypt 密码哈希。
- [x] 在 `src/config.py` 增加 `AUTH_DB_PATH` 与 `auth` 配置项。
- [x] 实现 `user init-su`、`user list`、`user reset-password` 命令行。
- [x] `serve` 启动时检查 `su` 是否已初始化，未初始化直接拒绝启动。
- [x] 实现 `require_user`、`require_admin`、`require_su` 依赖。
- [x] 实现 `/api/auth/login`、`/api/auth/logout`、`/api/auth/me`、`/api/auth/password`。
- [x] 新增 `/login` 页面，前端 `api()` 支持 401 跳转与 CSRF 头。
- [x] 给现有业务路由加登录保护，收紧 `/api/docs` 与 `/api/openapi.json`。
- [x] 增加登录失败限流、session 过期、Secure cookie 与反向代理头处理。
- [x] 补认证测试：未登录 401、登录成功、登出、会话失效、限流。
- [x] 往 `CHANGELOG.md` 的 `Unreleased` 写登录、退出与路由保护条目。

分支：`feat/auth-core` 负责认证库、CLI 与权限依赖，`feat/auth-web` 负责登录页、路由保护与 CSRF，分两次 squash 合并。

阶段 1b 记录 (2026-11-19)：登录保护放在 `src/web/app.py` 的单一中间件里，页面未登录跳转 `/login`，API 返回 401，写请求统一校验 `X-CSRF-Token`。首次登录强制改密由 `must_change_password` 在服务端拦截，前端在登录页完成改密后跳回原地址。业务测试统一改用 `tests/webclient.py` 的已登录客户端。

验收标准：未登录只能访问登录页与静态资源；`su` 能登录；现有测试统一加登录夹具后全部通过。

### 阶段 2：用户管理与权限

- [x] 实现用户管理 API 与页面。
- [x] 管理员只能管理普通用户，只有 `su` 能修改角色。
- [x] 创建用户与重置密码使用一次性密码，并设置 `must_change_password`。
- [x] 禁用、软删除、改密后立即失效该用户全部 session。
- [x] 侧边栏按角色显示用户管理入口，普通用户不可见也调不通。
- [x] 补权限矩阵测试。
- [x] 往 `CHANGELOG.md` 写用户管理与角色条目。

分支：`feat/users`，合并前手动走查用户管理与角色切换。

阶段 2 记录 (2026-11-19)：一次性密码由服务端 `secrets.token_urlsafe(12)` 生成，只在创建或重置的响应里返回一次。管理员不能新建管理员，也不能操作其他管理员；`su` 行对所有写操作返回 403。前端「用户管理」入口只在 `admin` 与 `su` 登录时出现，接口仍由服务端复核角色。

验收标准：权限矩阵逐项通过；普通用户访问用户管理 API 返回 403。

### 阶段 3：数据模型与迁移

- [x] 将 `meta.json` 升级到 `schema_version: 2`，新增 `created_by`、`wechat_marks` 与 `reviewer`。
- [x] 新增 `src/core/marks.py`，实现标记设置、我的标记、团队汇总与未标记判断。
- [x] 新增 `src/core/duplicates.py`，实现跨卡重复判定、canonical 选择与 `is_duplicate` / `duplicate_of` 计算。
- [x] 新增 `src/core/ownership.py`，实现卡片与图片的删除权限判断。
- [x] `CardStore` 增加 `set_wechat_mark`、`set_nature` 与带 reviewer 的 `set_reviewed`，并在创建卡时写入 `created_by`。
- [x] 新增 `PATCH /api/cards/{id}/wechat-mark`、`PATCH /api/cards/{id}/nature`、`PATCH /api/cards/{id}/review`。
- [x] `GET /api/cards` 返回 `created_by`、`my_wechat_contact`、`wechat_mark_summary`、`nature`、`reviewer`、`is_duplicate` 与 `duplicate_of`。
- [x] 删除卡片与图片的接口在归属不满足时返回 403，展示层统一输出 `can_delete`。
- [x] 卡片创建者从 session 取，CLI 与迁移创建的卡统一记为 `su`，不接受请求体传入的归属。
- [x] 新卡初始化 v2 字段，旧卡继续可读。
- [x] 新增 `scripts/migrate_multiuser.py`，支持 `--dry-run`、备份与幂等。
- [x] 迁移已复核卡时补 `reviewer = "su"`，迁移旧微信状态到 `wechat_marks["su"]`，旧卡补 `created_by = "su"`。
- [x] 补测试：A、B 两个用户独立标记、切换与未标记、复核员覆盖与清空、归属删除、重复例外、迁移幂等。
- [x] 往 `CHANGELOG.md` 写微信标记、复核员与归属条目，数据格式变更标 `BREAKING CHANGE`。

分支：`feat/card-marks`。标记、归属与重复判定同属数据模型阶段，合并为一个可回滚的提交；迁移脚本必须先跑 `--dry-run`。

阶段 3 记录 (2026-11-19)：`wechat_marks` 是四个销售员状态的唯一来源，选「未标记」直接删除该用户记录。`wechat_contact` 与 `/relationship` 路由保留为回滚兼容，后者把微信状态写入当前用户。重复判定与导出共用 `src/core/duplicates.py`，删除权限由 `src/core/ownership.py` 统一判断。迁移脚本复制 `data/cards/` 与 `data/index.json` 到 `data/backups/multiuser-<时间>/`，重复运行不会改动已迁移卡片。

验收标准：迁移 dry-run 可回滚；不同用户标记互不影响；取消复核后 `reviewer` 为空；非卡主删卡返回 403，非 canonical 重复卡可删。

### 阶段 4：导出与筛选

- [x] 更新 `config.EXPORT_HEADERS`，移除“微信联系状态”，增加四个销售员列、“复核员”与“上传者”。
- [x] `src/export/rows.py` 使用 `wechat_mark_summary` 聚合用户名，并按用户名排序；上传者取 `created_by`。
- [x] 数据视图增加“我的 / 团队”切换、标记按钮、团队摘要、上传者与复核员展示。
- [x] 数据视图与归档详情显示重复徽标，并按 `can_delete` 禁用或隐藏删除按钮。
- [x] 归档详情展示上传者、复核员与重复状态。
- [x] 筛选逻辑适配“未标记”的两种口径。
- [x] 补导出测试；微信口径筛选用 Node 断言走查，暂不引入 JS 测试框架。
- [x] 在 `CHANGELOG.md` 的 `Removed` 与 `Changed` 写 Excel 列变化，标题与正文标 `BREAKING CHANGE`。

分支：`feat/export-marks` 负责 Excel 列与聚合，`feat/data-view-scope` 负责筛选与前端状态，分两次 squash 合并；前端部分手动走查。

验收标准：Excel 列顺序符合约定；同一张卡在两种口径下筛选结果正确；无标记卡在团队口径为未标记；删除按钮与服务端权限一致。

阶段 4 记录 (2026-11-19)：导出改为四个销售员列，聚合来自 `wechat_mark_summary`，用户名排序后用 `、` 连接。数据视图的微信筛选增加「我的 / 团队」口径，团队口径任一用户命中即算命中，全部为空才算未标记。详情展示团队汇总、上传者、复核员与重复徽标，删除按钮按 `can_delete` 显示；`PATCH` 标记接口改为返回详情载荷，前端保存后可直接重绘。

### 阶段 5：配置模块

- [x] 实现 `GET /api/settings/app` 与 `PUT /api/settings/app`，用 ruamel 保留 YAML 注释。
- [x] 新增应用配置页面，覆盖 web、prompts、extraction 与 auth。
- [x] Provider 管理读写权限拆分，普通用户只读列表。
- [x] 侧边栏按角色显示配置入口。
- [x] 补配置权限与写回测试。
- [x] 往 `CHANGELOG.md` 写应用配置页与 Provider 权限拆分条目。

分支：`feat/settings`，合并前手动走查配置保存与普通用户只读状态。

验收标准：普通用户不能改配置；管理员保存后 YAML 注释与未知字段保留。

阶段 5 记录 (2026-11-19)：新增 `src/services/settings.py`，用 ruamel round-trip 读 `config/app.yaml`，只校验已知字段，其余内容原样写回；保存后刷新进程内的 `APP_CONFIG`、`PROMPT_LANG`、`PREFERRED_LANGUAGE` 与监听设置。`/api/settings/app` 的读写都需要 admin 或 `su`。Provider 路由按方法拆分：列表、本地目录与本地状态可读，新增、更新、删除、排序、密钥、测试、模型列表与本地服务控制需要管理员；`web/models.js` 以只读模式渲染普通用户的列表与详情。配置页、侧边栏入口与相关文档同批更新。

### 阶段 6：加固与文档

- [x] CSRF 覆盖所有写请求。
- [x] 任务增加 `owner`，`GET /api/jobs/{id}` 做归属检查。
- [x] 批量任务与导出串行化，给出明确的占用提示。
- [x] 文档补充单 worker、Caddy 反向代理与公网风险。
- [x] 更新架构、数据格式、配置、CLI、WebUI、测试与 API 文档。
- [x] 运行 `ruff format --check`、`ruff check`、`pytest`、`mkdocs build --strict`。
- [x] 装了 commitizen 时运行 `cz check --rev-range HEAD~1..HEAD`，未安装不阻塞。
- [x] 按发布流程发 `0.2.0a1`：收口 `Unreleased`、递增 `pyproject.toml`、提交 `chore(release): 0.2.0a1`、打 annotated tag。

分支：`chore/hardening`，合并后按发布流程在 `main` 上发版。

验收标准：四项检查全部通过；文档与实现一致；回滚步骤可用；`0.2.0a1` 标签指向通过检查的提交。

阶段 6 记录 (2026-11-19)：任务表新增 `owner`，单卡 OCR、批量识别与导出都会记录发起人；任务轮询只允许发起人与管理员，其他账号返回 404。批量与导出仍共用一个占用槽位，第二个请求返回 400。新增[部署与并发](../usage/deployment.md)，说明单 worker、局域网、Caddy HTTPS 与公网风险；架构、API、CLI、WebUI、测试与 `AGENTS.md` 同步更新。任务线程与新增测试通过四项检查后提交。

发版记录 (2026-11-19)：`0.2.0a1` 收口 `Unreleased`，四阶段与加固改动合入 `main`，打 annotated tag `v0.2.0a1`。后续问题按补丁号递增，数据格式仍由 `schema_version` 单独管理。

## 验收标准

| 维度 | 通过标准 |
|---|---|
| 认证 | 未登录 401；登录、退出、改密、会话失效正常 |
| 权限 | 角色矩阵逐项通过；删除归属与重复例外正确；服务端强制，不依赖前端隐藏 |
| 数据 | 微信标记按用户独立；性质仍为卡片级；复核员与 `created_by` 正确 |
| 导出 | 列顺序、聚合单元格、复核员与上传者列符合约定 |
| 迁移 | dry-run、备份、幂等与回滚均可用 |
| 并发 | 单 worker 下任务、导出与 OCR 不互相踩踏 |
| 分支 | 每个阶段对应一个 squash 提交，均可一次 `revert` 撤销；标签只用于发版 |
| 质量 | `ruff`、`pytest`、`mkdocs build --strict` 全部通过 |

## 迁移与回滚

迁移步骤：

1. 停止 WebUI，确认没有正在运行的批量任务或导出任务，并确认 `main` 处于已通过检查的提交。
2. 备份 `data/`，至少包含 `cards/`、`index.json` 与未来的 `auth.db`；`data/` 不进版本库，这份备份是唯一退路。
3. 运行 `python scripts/migrate_multiuser.py --dry-run`，核对将要迁移的卡片数量。
4. 运行迁移，确认每张卡写入 `schema_version: 2`、`created_by` 与 v2 标记字段。
5. 启动服务，用 `su` 登录，抽查已复核卡、旧微信状态、旧卡归属与新标记。
6. 保留备份直到新版本稳定。

### 代码回滚

1. 每个阶段在 `main` 上是一个 squash 提交，回滚使用 `git revert <sha>`；需要边改边验证时开 `fix/rollback-<sha>` 短分支，验证后再合并。
2. 撤销只影响代码，不改写工作区外的 `data/`，也不重写已经存在的历史。
3. 回滚到 `v0.1.0a1` 后旧代码仍能读写 v2 卡片：`CardStore.save()` 读取磁盘上的完整字典后整体写回，不做字段白名单，因此 `created_by`、`wechat_marks`、`reviewer` 与 `schema_version` 会被原样保留。
4. 例外有两点：回滚期间新建的卡片不带 `wechat_marks`，重新升级后需要补跑一次增量迁移；回滚期间产生的标记在旧版本不可见，升级后恢复可见。

### 数据回滚

1. `data/` 不进版本库，`git revert` 无法恢复卡片数据，必须依赖阶段 0 的备份。
2. 恢复顺序为：停止服务 → 备份现有 `data/` 作为现场 → 解压迁移前备份 → 校验 `index.json` 与卡片数量 → 启动服务。
3. `data/auth.db` 与卡片库一起恢复；回滚到旧代码后该文件可以保留，旧版本不会读取它。

## 风险与缓解

| 风险 | 影响 | 缓解 |
|---|---|---|
| 分支规则只能靠自查 | `main` 出现越界提交或 WIP | 合并前对照[判定表](git-workflow.md#分支与合并)；本地可选 hook；托管后补分支保护 |
| 阶段合并成多个提交 | 无法一次 `revert` | 每个阶段合并前 squash；`git log --oneline` 自查 |
| `data/` 备份未完成 | 迁移失败无法恢复 | 阶段 0 优先执行，迁移前复查备份存在且可解压 |
| 误解代码回滚的范围 | 以为 `revert` 能恢复卡片数据 | 回滚文档区分代码与数据两层；迁移前备份与恢复演练 |
| CHANGELOG 漏更新 | 用户不知道行为变化，下游表格突变 | 与代码、文档同批提交；阶段验收检查 `Unreleased` |
| 现有 API 测试全部依赖无鉴权 | 测试会大面积失败 | 先加统一登录夹具，不用测试模式跳过鉴权 |
| 单 worker 限制 | 无法横向扩容 | 第一版明确单进程；任务、锁与 session 都按单进程设计 |
| Excel 列顺序是兼容约定 | 下游表格可能失效 | 同步更新导出测试、数据格式文档与使用说明 |
| 公网穿透带来暴力破解风险 | 账号被撞库 | HTTPS、强密码、登录限流、必要时再加反向代理层限流 |
| 用户名作为标记 key | 改名或复用会产生脏数据 | 登录名不可改，用户软删除，用户名不复用 |
| 补图者不能自行撤回 | 补错图只能找卡主或管理员 | 允许补图但不记录补图者；由卡主处理，必要时后续增加逐图上传者 |
| 离职用户卡片无人能删 | 孤儿数据 | `admin` 与 `su` 可删除任意卡片；必要时后续增加归属转移 |
| 重复判定误判 | 非 canonical 重复卡被误删 | canonical 受保护，删除进回收站，可恢复 |
| 多用户并发写同一张卡 | 元数据互相覆盖 | 保留每卡锁，读改写都在锁内完成 |
| 配置写回破坏注释 | 运维配置难维护 | 使用 ruamel 保留注释，写回前做结构校验 |

## 待确认与后续

- [x] 发布节奏定为阶段 6 一次发 `0.2.0a1`，阶段 4 后不单独发版。
- [ ] 是否在未来增加逐图上传者与补图者撤回能力。
- [ ] 是否需要卡片归属转移功能，用于离职用户留下的卡片。
- [ ] 是否在后续版本增加审计表与只读审计页面。
- [ ] 卡片量增长后是否把筛选与分页迁到服务端。
- [ ] 是否需要“未标记销售员”导出列。
- [ ] 是否需要“退出所有设备”与“记住我”。

## 文档同步清单

| 文件 | 改动 |
|---|---|
| `docs/development/architecture.md` | 增加认证、权限、归属、重复判定与微信标记的数据流 |
| `docs/reference/data-format.md` | 记录 `schema_version: 2`、`created_by`、`wechat_marks` 与 `reviewer` |
| `docs/reference/app-config.md` | 增加 `auth` 配置项 |
| `docs/development/testing.md` | 增加登录夹具、归属与权限测试约定 |
| `docs/usage/cli.md` | 增加 `user` 子命令 |
| `docs/usage/webui.md` | 增加登录、退出、用户管理与配置入口 |
| `docs/usage/webui-data-view.md` | 增加我的 / 团队筛选、上传者与重复徽标说明 |
| `docs/usage/webui-archive.md` | 增加上传者、复核员、重复徽标与删除权限展示 |
| `docs/usage/troubleshooting.md` | 增加登录、密码、会话、应用配置与删除权限问题 |
| `docs/usage/auth.md` | 新增登录、退出、改密与用户管理页面 |
| `docs/reference/app-config.md` | 增加 WebUI 编辑、校验与生效范围 |
| `docs/usage/deployment.md` | 新增单 worker、Caddy 反向代理与公网风险说明 |
| `docs/development/api-reference.md` | 增加 `src.auth`、`src.core.duplicates` 与 `src.core.ownership` 等模块引用 |
| `docs/development/git-workflow.md` | scope 建议列表补充 `auth` 与 `settings` |
| `docs/development/todo.md` | 保留高层进行中条目并链接本页 |
| `CHANGELOG.md` | 每阶段写 `Unreleased` 条目，阶段 4 标 `BREAKING CHANGE` |
| `AGENTS.md` | 更新项目结构与快速索引 |
| `README.md` | 更新多用户启动步骤 |
| `mkdocs.yml` | 登记新增页面 |

## 相关页面

- [待办](todo.md)：当前未完成事项与维护约定。
- [Git 与发布](git-workflow.md)：分支判定、提交规范、版本、发布与回滚纪律。
- [架构与数据流](architecture.md)：现有分层与数据流。
- [数据格式](../reference/data-format.md)：`meta.json` 与 Excel 字段说明。
- [全局配置](../reference/app-config.md)：`config/app.yaml` 的现有配置项。
- [测试](testing.md)：现有测试夹具与运行方式。
- [编码规范](coding-conventions.md#markdown-文档规范)：文档排版规则。
- [文档工作流](docs-workflow.md)：新增页面与导航登记流程。
