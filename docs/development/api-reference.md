# API 参考

系统有两套对外接口：浏览器调用的 HTTP JSON API，以及可被其他 Python 代码复用的模块 API。前者由 FastAPI 自动生成 OpenAPI 文档，后者由 mkdocstrings 从 Google 风格 docstring 生成。

## HTTP API

启动 `python main.py` 后，交互式文档在：

- Swagger UI：<http://127.0.0.1:8765/api/docs>；
- OpenAPI JSON：<http://127.0.0.1:8765/api/openapi.json>。

文档路径也需要登录；未登录访问会先跳转到 `/login`。

!!! note "运行时端口号可配置"
    这里的端口号以 `8765` 为例，这是本项目默认的端口号，这是一个可配置项。具体的端口号以运行时配置为准。

### 认证

| 方法 | 路径 | 说明 |
|---|---|---|
| `POST` | `/api/auth/login` | 用用户名与密码登录，成功后在响应里设置会话 cookie 并返回 CSRF token |
| `POST` | `/api/auth/logout` | 注销当前会话并清除 cookie |
| `GET` | `/api/auth/me` | 返回当前用户、CSRF token 与会话过期时间 |
| `POST` | `/api/auth/password` | 凭当前密码修改密码，成功后轮换会话 |

除登录接口外，所有 `/api/*` 请求都需要有效的会话 cookie；页面请求未登录时会 302 到 `/login`，API 请求返回 401。所有改变状态的请求 (`POST`、`PATCH`、`PUT`、`DELETE`) 必须带 `X-CSRF-Token` 头，值与 `/api/auth/me` 返回的 `csrf_token` 一致，否则返回 403。首次登录且 `must_change_password` 为真时，只能访问 `/api/auth/me`、`/api/auth/password` 与 `/api/auth/logout`。

### 用户管理

| 方法 | 路径 | 权限 | 说明 |
|---|---|---|---|
| `GET` | `/api/users` | admin、su | 账号列表，含角色、启用状态与最近登录时间 |
| `GET` | `/api/users/directory` | 登录用户 | 返回 `username`、`label`、`is_active`，供展示历史归属与标记的显示名，不含密码哈希、会话等敏感字段 |
| `GET` | `/api/users/assignable?card_id={card_id}` | 登录用户 | 该卡的可指派用户；上传者、admin、su 返回所有启用用户，非上传者的普通用户返回 403；不传 `card_id` 时普通用户只返回自己 |
| `POST` | `/api/users` | admin、su | 创建账号并返回一次性密码；只有 su 能指定 `role=admin` |
| `PATCH` | `/api/users/{id}` | admin、su | 修改 `display_name` 或 `is_active`，管理员只能操作普通用户 |
| `DELETE` | `/api/users/{id}` | admin、su | 软删除，效果是停用且登录名不能复用 |
| `POST` | `/api/users/{id}/reset-password` | admin、su | 生成新的一次性密码并注销该用户全部会话 |
| `POST` | `/api/users/{id}/role` | su | 在 `user` 与 `admin` 之间切换，`su` 自身受保护 |

创建与重置接口返回的 `temporary_password` 只出现一次，对应账号会被标记 `must_change_password`。管理员不能操作其他管理员，`su` 不能被禁用、删除或降级。`GET /api/users/directory` 每个账号的 `label` 优先取显示名；未设置显示名时，`su` 显示「系统管理员」，其他账号回退登录名。`metadata` 中的归属、合作业务员与微信标记仍保存登录名。

### 卡片

| 方法 | 路径 | 说明 |
|---|---|---|
| `GET` | `/api/cards` | 列出卡片，支持 `q`、`status` 过滤与 `view=archive|data` 精简视图，返回快照 `revision` |
| `POST` | `/api/cards` | 上传 1~2 张图片建卡，只保存图片，不触发识别 |
| `GET` | `/api/cards/{card_id}` | 卡片详情，含每图 OCR 原文与二维码 |
| `PATCH` | `/api/cards/{card_id}/wechat-mark` | 设置当前用户的微信联系状态 |
| `PATCH` | `/api/cards/{card_id}/nature` | 更新卡片级性质 |
| `PATCH` | `/api/cards/{card_id}/cooperator` | 指派或清除合作业务员 |
| `PATCH` | `/api/cards/{card_id}/relationship` | 兼容旧客户端，微信状态写入当前用户，性质写卡片 |
| `PATCH` | `/api/cards/{card_id}/fields` | 保存卡片的“已知字段” |
| `PATCH` | `/api/cards/{card_id}/review` | 切换已复核 / 未复核，并记录复核员 |
| `GET` | `/api/cards/{card_id}/qr/{entry_pos}/{qr_pos}` | 按 `qr_wx` 第 `qr_pos` 行链接实时生成二维码 PNG |
| `DELETE` | `/api/cards/{card_id}` | 删除卡片，移入 `data/trash/` |
| `POST` | `/api/cards/{card_id}/images` | 给已有卡片补图，只保存图片，不触发识别 |
| `DELETE` | `/api/cards/{card_id}/images/{sha}` | 删除单张图片 |
| `POST` | `/api/cards/{card_id}/ocr` | 对单张卡触发 OCR 与字段抽取 |
| `POST` | `/api/cards/{card_id}/reprocess` | 强制重识别 OCR 文字并重新抽取字段 |
| `GET` | `/api/cards/{card_id}/thumb/{sha}` | 缩略图，JPEG 且可缓存 |
| `GET` | `/api/cards/{card_id}/image/{sha}` | 原图 |

`GET /api/cards` 默认返回完整列表字段，并兼容旧前端保留 `wechat_contact` (值等于当前用户自己的标记)；轻量 `entries` 为数据视图准备，包含 `entry_index`、`name`、`company`、`main_business`、`mobile`、`wechat` 与 `has_qr`；卡片顶层同时返回 `created_by`、`my_wechat_contact`、`wechat_mark_summary`、`nature`、`cooperator`、`cooperator_label`、`reviewer`、`is_duplicate`、`duplicate_of` 与 `can_delete`。前端用 `view=archive` 只取归档网格需要的字段，用 `view=data` 取数据视图列表字段并省略图片与复核原因等详情字段；未知 `view` 按默认完整载荷返回。响应里的 `revision` 是卡片快照版本号，`POST /api/cards` 与补图接口也会返回更新后的 `revision`。完整字段仍由 `GET /api/cards/{card_id}` 返回。

`PATCH /api/cards/{card_id}/wechat-mark` 接受 `{"status": "已加"}`，合法取值为 `已加`、`待通过`、`已拒绝`、`未加` 与 `未标记`。标记按登录名写在 `meta.json` 的 `wechat_marks` 中；选择 `未标记` 会删除该用户的记录。`PATCH /api/cards/{card_id}/nature` 接受 `{"nature": "潜在客户"}`，性质仍是卡片级单值。`PATCH /api/cards/{card_id}/relationship` 保留为兼容入口，把 `wechat_contact` 映射到当前用户的标记。`GET /api/stats` 额外返回 `wechat_mark_options`、`nature_options` 与旧的 `relationship_options`。

`PATCH /api/cards/{card_id}/cooperator` 接受 `{"username": "alice"}` 或 `{"username": ""}`。空字符串表示清除指派；非空值必须是启用中的账号，服务端会保存该账号的规范登录名。只有上传者或 `admin`/`su` 可以修改：普通用户只能改自己上传的卡片，可指派任意启用用户 (包括自己) 或清除；`admin` 与 `su` 可以修改任意卡片。写入在卡片锁内完成，避免并发覆盖。列表中额外返回 `cooperator_label`，用于在没有用户管理权限时也能显示合作业务员的显示名。

`can_delete` 由服务端按上传者、合作业务员、`admin`、`su` 与非 canonical 重复卡计算。重复卡由 `src.core.duplicates` 实时计算，不写入 `meta.json`；`duplicate_of` 指向该组最早创建的卡片。删除整卡与删除图片使用同一套判断，失败返回 403。

`PATCH /api/cards/{card_id}/fields` 接受 `{"entries": [{"name": "张三", "company": "..."}]}`。每项只需带要修改的字段，数组长度必须与现有 `entries` 一致，只接受 `config.FIELDS` 中的字段。内部键 `entry_index`、`confidence` 与复核元数据会保留。已复核卡返回 400，更新成功后返回完整详情。

`PATCH /api/cards/{card_id}/review` 接受 `{"reviewed": true}` 或 `{"reviewed": false}`。卡片没有 `entries` 时不能标记为已复核。标记已复核会记录当前用户为 `reviewer`，切回未复核会清空。已复核后，`needs_review` 与 `review_reasons` 在 API 中按空处理，原始原因仍保存在 `meta.json`；切回未复核后自动恢复。已复核卡的 `/ocr` 与 `/reprocess` 返回 400。

`POST /api/cards/{card_id}/ocr` 与 `/reprocess` 都返回 `{"job": "<id>"}`，任务结果包含 `card_id`、最终 `status`、`llm`、`rules_only` 与 `ocr_saved`。两者都先完成 OCR 再抽取字段；`/reprocess` 会忽略 OCR 缓存重新识别图片，`/ocr` 优先复用缓存。OCR 文本在抽取开始前写入 `combined.txt`，字段抽取失败时不会丢失。body 可带 `{"provider": "<id>"}`，`auto` 或留空按优先级选择，`off` 只用规则抽取。

二维码接口的 `entry_pos` 是 `entries` 数组下标，从 0 开始；`qr_pos` 是 `qr_wx` 按行拆分后的下标。下标越界或卡片没有二维码时返回 404。

### 批量与导出

| 方法 | 路径 | 说明 |
|---|---|---|
| `POST` | `/api/batch/extract` | 批量识别字段，body 可带 `force`、`use_llm`、`provider` 与 `export` |
| `POST` | `/api/batch/export` | 只按现有 `meta.json` 导出 Excel |
| `GET` | `/api/jobs` | 当前用户的任务列表；`active=1` 只返回排队与运行中的任务 |
| `GET` | `/api/jobs/{job_id}` | 轮询后台任务状态与进度 |
| `GET` | `/api/export/download` | 下载最近一次导出的 Excel |
| `GET` | `/api/stats` | 各状态卡片数量与 Excel 是否存在 |
| `GET` | `/api/stats/summary` | 任务栏用的 `pending`、`duplicates`、`needs_review`、`total` 与快照 `revision` |

`/api/batch/extract` 的 `export` 默认 `true`，保持旧调用方的行为；WebUI 的“批量识别”传 `false`，只把字段写回 `meta.json`。已复核卡在普通批量与 `force=true` 下都会跳过，汇总里的 `skipped_reviewed` 记录跳过数量。`single_image` 记录本次目标里只有一张图的卡片数。

批量与导出共用同一个占用槽位，已有任务运行时新请求返回 400。任务记录的 `owner` 是发起人的登录名；`GET /api/jobs/{job_id}` 只允许发起人或 `admin` / `su` 读取，其余账号得到 404，避免泄露任务是否存在。单卡片的 OCR 与字段抽取任务也记录发起人。

`GET /api/jobs?active=1` 只返回当前登录用户排队与运行中的任务，运行中排在排队前，页面刷新后任务栏据此恢复。`GET /api/stats/summary` 返回关键计数与快照 `revision`：`pending` 是 `collecting`、`ocr_pending`、`ocr_done` 与 `stale` 之和，`duplicates` 是实时重复判定的卡片数，`needs_review` 是状态为 `done` 且 `needs_review` 为真的卡片数。前端 6 秒轮询只比较 `revision`，卡片未变化时不重新请求完整列表。

`POST /api/cards` 与 `POST /api/cards/{id}/images` 只保存图片，不排队 OCR，也不调用 LLM。识别入口只有两个：`POST /api/batch/extract` 批量处理，以及详情页按钮调用 `/api/cards/{id}/ocr` 或 `/api/cards/{id}/reprocess`。

### 模型配置

| 方法 | 路径 | 说明 |
|---|---|---|
| `GET` | `/api/providers` | Provider 列表、密钥状态与加密能力 |
| `POST` | `/api/providers` | 新建 Provider |
| `PUT` | `/api/providers/{provider_id}` | 更新 Provider，支持 keep/set/clear 密钥 |
| `DELETE` | `/api/providers/{provider_id}` | 删除 Provider |
| `POST` | `/api/providers/order` | 保存优先级顺序 |
| `POST` | `/api/providers/{provider_id}/key` | 设置或替换 API Key，默认立即加密 |
| `DELETE` | `/api/providers/{provider_id}/key` | 清除 API Key |
| `POST` | `/api/providers/{provider_id}/encrypt-key` | 加密现有明文密钥 |
| `POST` | `/api/providers/{provider_id}/test` | 测试连接，请求 `/models` 后再发一次最小对话请求 |
| `POST` | `/api/providers/test-all` | 批量检测可用性 (含最小对话请求) |
| `POST` | `/api/providers/models/preview` | 未保存的 Provider 也能预览模型列表 |
| `GET` | `/api/providers/{provider_id}/models` | 获取远程或本地服务模型列表 |
| `GET` | `/api/providers/local/catalog` | 扫描 GGUF、检测 llama-server |
| `POST` | `/api/providers/{provider_id}/local/start` | 启动本地服务 |
| `POST` | `/api/providers/{provider_id}/local/stop` | 停止本地服务 |
| `POST` | `/api/providers/{provider_id}/local/restart` | 重启本地服务 |
| `GET` | `/api/providers/{provider_id}/local/status` | 本地服务状态 |
| `GET` | `/api/providers/{provider_id}/local/logs` | 本地服务日志尾部 |

Provider 响应只返回 `key_mode` 与 `key_hint`，不返回 `api_key` 或 `api_key_enc`。

只有 `GET /api/providers`、`GET /api/providers/local/catalog` 与 `GET /api/providers/{provider_id}/local/status` 对普通用户开放；其余 Provider 接口都需要 `admin` 或 `su`，普通用户调用返回 403。

路径字段统一脱敏：`model_path` 与 `exe` 保留可编辑原值，列表展示用 `model_path_display` 和 `exe_display`；接口不返回 `config_path`、`log_path` 或 `exe` 的解析结果，本地日志回传前也会去掉项目根目录。规则见 [部署信息与路径脱敏](security.md#部署信息与路径脱敏)。

### 应用配置

| 方法 | 路径 | 说明 |
|---|---|---|
| `GET` | `/api/settings/app` | 读取配置，返回 `settings`、`network`、`runtime`、`broadcast` 与 `secure`，需要 admin 或 su |
| `PUT` | `/api/settings/app` | 校验并写回非网络配置，返回 `settings` |
| `PUT` | `/api/settings/network` | 写 `web.mode` 与 `web.port`，仅 su，返回 `restart_required` |
| `PUT` | `/api/settings/broadcast` | 开启或停止本次运行的局域网广播，仅 su |
| `GET` | `/api/settings/network/share` | 返回端口、私有 IPv4、候选访问 URL 与广播状态，需要 admin 或 su |
| `GET` | `/api/settings/network/qr` | 为当前检测到的候选 URL 生成二维码 PNG，需要 admin 或 su |

`PUT /api/settings/app` 接受 `web`、`prompts`、`extraction`、`auth` 与 `upload` 的任意子集，未提交的字段保持原值；`web.mode`、`web.host` 与 `web.port` 会被忽略，避免 `admin` 绕过网络权限。写入使用 ruamel round-trip，保留注释、键顺序与未知字段；非法值返回 400，提示文案在 `src/messages.py`。保存后进程内的 `APP_CONFIG`、`PROMPT_LANG`、`PREFERRED_LANGUAGE` 与上传参数立即刷新；访问方式与端口要重启才生效。

`GET /api/settings/app` 的 `network` 包含 `mode`、推导出的 `host`、`port` 与 `can_edit`；`runtime` 是当前进程实际绑定的地址、端口与来源；`broadcast` 包含 `available`、`enabled`、`can_toggle`、`host` 与 `port`。

`PUT /api/settings/broadcast` 接受 `{"enabled": true|false}`。当前进程只监听回环地址时返回 400；使用自定义 `--host` 绑定具体网卡时返回 400，因为无法保证本机回环地址仍可访问。广播关闭后，中间件在任何登录或静态资源处理之前拒绝非回环请求，返回 403。`/api/settings/network/qr` 只接受 `/api/settings/network/share` 返回的 URL，不接受任意地址。

### 错误约定

领域异常由 `src/web/app.py` 统一转换成 JSON：

| 异常 | 状态码 | 场景 |
|---|---|---|
| `CardNotFound` | 404 | 卡片、图片或任务不存在 |
| `CardError` | 400 | 用户输入或当前状态不允许，例如图片超限、OCR 进行中删除 |
| `ProviderValidationError` / `ProviderConfigError` / `ProviderUnavailable` | 400 | Provider 配置无效或没有可用模型 |
| `ProviderNotFound` | 404 | Provider ID 不存在 |
| `AuthUnauthorized` | 401 | 没有有效会话，需要重新登录 |
| `AuthForbidden` | 403 | 已登录但无权执行，或 CSRF token 不匹配 |
| `AuthError` | 400 | 账号、密码或角色参数不合法 |
| 其他异常 | 500 | 未预期错误，返回 `{"detail": "服务器错误：..."}` |

响应体统一为 `{"detail": "中文提示"}`，提示文案集中在 `src/messages.py`。

## Python API

以下模块是稳定入口。内部实现可以调整，但这里列出的名称应保持可用。

### 配置

`src.config` 负责路径、字段顺序、阈值与 `config/app.yaml` 加载。字段顺序与 Excel 列顺序是兼容性约定，不要随意改动。

::: src.config.AppConfig

::: src.config.load_app_config

::: src.config.ensure_config_files

::: src.config.ensure_dirs

### 认证

`src.auth` 负责账号、密码哈希、服务端会话与角色判断。账号、会话与登录限流状态保存在 SQLite 的 `data/auth.db`，卡片数据仍只存 `meta.json`。

::: src.auth.store.AuthStore

::: src.auth.store.LoginFailure

::: src.auth.store.User

::: src.auth.store.SessionInfo

::: src.auth.passwords.hash_password

::: src.auth.passwords.verify_password

::: src.auth.permissions.can_manage_target

::: src.auth.permissions.can_access_settings

### Web 安全

`src.web.security` 负责解析会话 cookie、校验 CSRF、写 hardened cookie 与三层登录限流；`src.web.app` 的中间件在进入业务路由之前完成这些检查。登录限流状态保存在 `auth.db`，本地 `user unlock` 与运行中的服务共用同一份数据。

::: src.web.security.LoginLimiter

::: src.web.security.current_user

::: src.web.security.require_admin

::: src.web.security.require_su

### Provider

`src.providers` 负责 `config/providers.yaml`、API Key 加密、优先级选择与厂商模板。

::: src.providers.models.LLMConfig

::: src.providers.models.LocalServerConfig

::: src.providers.store.ProviderStore

::: src.providers.secrets.SecretBox

::: src.providers.selection.select_llm_config

::: src.providers.errors.ProviderFatalError

::: src.providers.errors.classify_provider_response

### 领域异常

`src.core.errors` 定义可映射为 HTTP 4xx 的领域异常，Web 层根据类型决定状态码。

::: src.core.errors.CardError

::: src.core.errors.CardNotFound

::: src.core.errors.TooManyImages

::: src.core.errors.UnsupportedImage

### 卡片错误提示

`src.core.card_errors` 维护 `meta.json` 的 `errors` 列表，重复文案只保留最新一条。

::: src.core.card_errors.append_card_error

### 状态常量

`src.core.status` 定义卡片生命周期状态，`READY_STATUSES` 表示仍需要 LLM 处理的状态集合，`UNRECOGNIZED_STATUSES` 是界面统一显示“未识别”的状态集合。

| 常量 | 值 | 含义 |
|---|---|---|
| `STATUS_COLLECTING` | `collecting` | 未识别，只有一张图 |
| `STATUS_OCR_PENDING` | `ocr_pending` | 未识别，等待批量 OCR |
| `STATUS_OCR_RUNNING` | `ocr_running` | 正在识别文字 |
| `STATUS_OCR_DONE` | `ocr_done` | 文本已落盘，等待批量 LLM |
| `STATUS_PROCESSING` | `processing` | 正在跑 LLM |
| `STATUS_DONE` | `done` | 已完成 |
| `STATUS_STALE` | `stale` | 图片或文本变更，需要重跑 |
| `STATUS_FAILED` | `failed` | LLM 失败，下次批量重试 |
| `STATUS_OCR_FAILED` | `ocr_failed` | OCR 未识别出文字 |

### 微信标记

`src.core.marks` 读写卡片内的 `wechat_marks`。用户名是键，`未标记` 表示删除记录，四个状态列表在读取时派生。

::: src.core.marks.user_mark

::: src.core.marks.set_user_mark

::: src.core.marks.mark_summary

::: src.core.marks.clear_user

### 重复判定

`src.core.duplicates` 在每次请求时按手机号、邮箱与姓名+公司计算重复图，不落盘。每组最早创建的卡片是 canonical，时间相同按卡片 ID 排序。

::: src.core.duplicates.dup_keys

::: src.core.duplicates.build_owners

::: src.core.duplicates.canonical_cards

::: src.core.duplicates.duplicate_index

### 归属与删除

`src.core.ownership` 统一判断合作业务员的指派权限，以及整卡与图片的删除权限，管理端与展示层不得各写一套。

::: src.core.ownership.can_assign_cooperator

::: src.core.ownership.can_delete

### 二维码生成

`src.core.qr_image` 把已提取的链接渲染成 PNG，供数据视图展示微信二维码。它只负责编码，不解码，也不访问网络。

::: src.core.qr_image.render_qr_png

### 卡片存储

`src.storage.card_store` 管理卡片目录、`meta.json`、内存快照、索引、缩略图与回收站。所有写入使用临时文件加原子替换，写入成功后同步快照并失效受影响的派生缓存。

::: src.storage.card_store.CardStore

### 规则抽取

`src.pipeline.fields` 负责联系方式的正则提取、归一化与版式提示。联系方式字段不经过 LLM。

::: src.pipeline.fields.RuleResult

::: src.pipeline.fields.extract

::: src.pipeline.fields.guess_fields

::: src.pipeline.fields.address_candidates

::: src.pipeline.fields.normalize_mobile

::: src.pipeline.fields.normalize_landline

::: src.pipeline.fields.normalize_hotline

::: src.pipeline.fields.fix_email

::: src.pipeline.fields.normalize_url

::: src.pipeline.fields.clean_qr_wx

### 结果合并

`src.pipeline.merge` 把规则结果与 LLM 结果合并，做 grounding 校验、地址校正、职位清理与置信度计算。

::: src.pipeline.merge.MergeResult

::: src.pipeline.merge.merge

::: src.pipeline.merge.ground

::: src.pipeline.merge.has_overlap

::: src.pipeline.merge.clean_summary

::: src.pipeline.merge.dedupe_keys

::: src.pipeline.merge.business_from_company

::: src.pipeline.merge.norm

::: src.pipeline.merge.split_values

### 业务编排

`src.services.card_service` 编排 OCR、批量 LLM、导出与旧照片迁移。批量流程的阶段实现位于 `src/services/batch.py`；`src/services/settings.py` 负责应用配置的校验与写回。

::: src.services.card_service.CardService

::: src.services.settings.load_settings

::: src.services.settings.save_settings

::: src.services.settings.save_network

### 网络工具

`src.core.network` 只用标准库检测私有 IPv4 地址，供局域网分享面板与二维码使用。

::: src.core.network.local_ipv4_addresses

::: src.core.network.share_urls

### Excel 导出

`src.exporter` 以 `meta.json` 为唯一数据源生成 Excel，样式、重复检测与行写入拆分在 `src/export/`。

::: src.exporter.export_cards

## Web 应用

`src.web` 使用工厂模式：导入模块不会构造卡片库，`create_app()` 才创建 `CardStore` 并挂载路由，因此文档构建可以安全引用。路由按资源拆分在 `src/web/routes/`，后台任务表由 `JobManager` 管理。

::: src.web.app.create_app

::: src.web.jobs.JobManager

::: src.web.runtime.RuntimeState

!!! note "为什么不在模块顶层创建应用"
    早期版本在 `src.web.app` 顶层写 `app = create_app()`，任何 `import src.web` 都会读写真实 `data/`。现在改为懒加载：模块只暴露工厂，`src.web:app` 在首次访问时才创建实例。
