# 架构与数据流

## 分层

| 路径 | 职责 |
|---|---|
| `main.py` | 入口，分发 serve、batch、export、migrate |
| `src/config.py` | 路径、字段、阈值与 `config/app.yaml` 加载 |
| `src/messages.py` | 后端用户可见提示的唯一来源 |
| `src/cli.py` | 子命令实现 |
| `src/auth/` | 账号、密码哈希、服务端会话与角色判断 |
| `src/core/` | 异常、状态、微信标记、重复判定、删除归属、ID、时间、文件、内网地址检测、文本与二维码生成工具 |
| `src/storage/` | 卡片库，含 `meta.json`、索引、缩略图、回收站 |
| `src/pipeline/` | 预处理、OCR、二维码、规则抽取、合并 |
| `src/providers/` | YAML 配置、加密、优先级选择与模板 |
| `src/llm/` | Provider 调用、限流、缓存与本地 llama.cpp 管理 |
| `src/services/` | 业务编排，含 OCR、批量抽取、迁移与应用配置读写 |
| `src/export/` | Excel 样式、重复检测、行写入 |
| `src/exporter.py` | Excel 导出入口 |
| `src/web/` | FastAPI 应用、运行状态与局域网闸门、任务队列、路由、数据视图接口与静态资源构建号 |
| `web/` | 前端静态文件，含登录页、归档、手机拍照、底部任务栏、数据视图、模型配置、用户管理、应用配置与启动错误横幅 |

依赖方向是 `web → services → pipeline/llm/storage → core`，`providers` 被 `llm`、`services` 与 `web` 共享。`pipeline` 与 `storage` 互不依赖，`core` 不依赖任何业务包。

前端是无构建步骤的 ES module，按职责拆成以下文件。纯数据变换放在 `*-model.js`，便于 Vitest 直接测试；DOM 渲染与事件绑定留在视图模块。

| 文件 | 职责 |
|---|---|
| `web/app.js` | 启动流程、归档视图、详情抽屉、上传与批量入口 |
| `web/archive-model.js` | 归档状态筛选、搜索、标题与卡片合并的纯函数 |
| `web/list-window-model.js` | 归档与数据视图的列表窗口切片与翻页步长 |
| `web/shared.js` | `$`、`esc`、`api`、`toast` 等共享工具 |
| `web/data-view.js` | 数据视图列表、详情、筛选与二维码 |
| `web/models.js` | Provider 列表、编辑面板、模型选择与本地服务控制 |
| `web/settings.js` | 应用配置读写、网络与广播面板 |
| `web/users.js` | 用户列表、创建、角色与密码重置 |
| `web/capture.js` | 手机拍照、压缩与上传 |
| `web/taskbar.js` | 底部任务栏与任务弹窗 |
| `web/jobs.js` | 任务表轮询与订阅 |
| `web/theme.js` | 主题切换与持久化 |
| `web/boot-errors.js` | 启动错误横幅，保留 ES5 兼容旧内核 |

## 归档数据流

1. Web 上传图片，调用 `CardStore.create_card()`。
2. 图片按 SHA256 命名，首图摘要作为卡片目录名。
3. 首张图使状态变为 `collecting`，第二张图使状态变为 `ocr_pending`；两者在界面都显示“未识别”。
4. 上传只保存图片，不排队 OCR，也不调用 LLM。
5. 用户点“批量识别”或详情页识别按钮后，`JobManager` 才排队识别，调用 `CardService.run_ocr_for_card()` 与字段抽取。
6. `pipeline.preprocess` 摆正并拉平图片；如果检测到的四边形拉平后长宽比明显不像名片，说明只框到卡片内部色块，会放弃裁切并回退原图。`pipeline.ocr` 串行识别；矫正结果面积偏小、长宽比偏大或行框贴到裁切边界时，`CardService` 会再用未矫正原图识别一次，保留文字更完整的结果，并把原因写入 OCR 记录的 `preprocess.fallback`。`pipeline.qr` 本地解码。
7. 每图 OCR 结果写入 `ocr/<sha>.json`，合并文本写入 `ocr/combined.txt`。
8. 状态变为 `ocr_done`，等待字段抽取。
9. 用户可在详情里编辑“已知字段”，或标记“已复核”；复核状态写在 `meta.json` 顶层，已复核卡不参与后续批量。

## 卡片库内存快照

1. `CardStore` 启动时把有效 `meta.json` 读取为内存快照；`get()` 与 `iter_cards()` 返回深拷贝，调用方修改返回对象不会污染缓存。
2. `save()`、建卡、补图、删图与删卡在磁盘原子写入成功后同步快照；卡片集合或状态变化时失效统计缓存，带 `entries` 的卡片增删或 `created_at`、`entries` 变化时失效重复索引缓存，任何写入都会失效任务栏汇总缓存并递增 `revision`。
3. `GET /api/cards`、`GET /api/stats`、`GET /api/stats/summary`、单卡详情与删除权限判断都复用快照和派生缓存，不再逐请求重读全部 `meta.json` 或重算重复关系；`GET /api/cards` 支持 `view=archive` 与 `view=data` 返回前端列表所需字段的精简载荷，默认无 `view` 时保持完整响应兼容。
4. `get()` 会检查单卡文件时间戳，直接改 `meta.json` 仍能读到新内容；同进程内多个 `CardStore` 实例通过目录级版本号同步。进程外脚本修改卡片库后应重启服务，或调用 `CardStore.reload()` 重新加载快照与派生缓存。
5. 归档与数据视图只在内存中筛选全部卡片，默认渲染前 60 张并通过“加载更多”继续展开；6 秒自动刷新只轮询带 `revision` 的 `/api/stats/summary`，版本变化时才重新拉取列表，大响应由 `GZipMiddleware` 压缩。

## 批量识别与导出

1. `CardService.batch_extract()` 选出待处理卡片，筛选逻辑在 `services/batch.py`。单图卡与已上传但未识别的卡都会入选；已复核卡无论是否 `force` 都跳过。
2. OCR 阶段补齐缺失文本。
3. LLM 阶段按 Provider 优先级选择模型，按并发配置抽取语义字段。遇到余额不足、鉴权失败或模型不可用等 Provider 级致命错误时不再按 `max_retries` 重试：自动模式停止当前 Provider 的后续派发，只对未成功卡片切换到下一个候选；显式指定 Provider 时直接显示原因。全部候选失败或临时错误重试耗尽后，卡片标记 `failed` 并降级为规则结果，错误里保留真实原因。
4. `pipeline.merge` 做 grounding、地址校正、职位清理、字段语言偏好校正与置信度计算。
5. 结果写回 `meta.json`。
6. `exporter.export_cards()` 生成 Excel。

## 数据视图数据流

1. 前端进入数据视图，调用 `GET /api/cards?view=data` 获取卡片数据视图列表字段与轻量 `entries`。
2. 列表使用姓名、公司、主营业务、手机、微信、`has_qr`、`my_wechat_contact`、`nature`、`cooperator`、上传者与重复徽标渲染，未识别卡片显示空状态。公司、主营业务与姓名使用省略号截断，列表列设置 `min-width: 0`，避免长文本把窄屏页面撑宽。
3. 搜索与筛选面板都在浏览器内对完整数据完成，默认只渲染前 60 条并由“加载更多”继续追加；筛选按分组多选，组内取“或”，组间取“且”。
4. 点击列表项，调用 `GET /api/cards/{id}` 获取完整字段、二维码链接与复核原因。
5. 详情页的微信标记调用 `PATCH /api/cards/{id}/wechat-mark`，只写当前用户的 `wechat_marks`；性质调用 `PATCH /api/cards/{id}/nature`，仍是卡片级字段。重跑识别不会覆盖这些手工标记。
6. 合作业务员通过 `PATCH /api/cards/{id}/cooperator` 写入卡片级 `cooperator`。前端从 `GET /api/users/assignable?card_id=...` 取该卡候选用户；只有上传者或 `admin`/`su` 能修改，上传者可指派任意启用用户或清除。服务端在卡片锁内复核权限与目标账号，避免并发覆盖。
7. 服务端用 `core.duplicates` 实时计算重复卡，用 `core.ownership` 计算 `can_delete`；合作业务员与上传者一样可以通过删除判断。前端只按返回值显示徽标与按钮。
8. 二维码块按 `qr_wx` 的每一行调用 `GET /api/cards/{id}/qr/{entry_pos}/{qr_pos}`。
9. 路由调用 `core.qr_image.render_qr_png()` 生成 PNG，浏览器只负责展示，不跳转微信链接。
10. 详情页的“在名片归档中查看”切回 `#archive`，复用原有卡片详情抽屉。
11. 顶部“导出 Excel”调用 `POST /api/batch/export`，生成完成后浏览器下载 `/api/export/download`。

## 模型配置数据流

1. 前端进入 `#models`，调用 `GET /api/providers` 读取 `config/providers.yaml`，只返回密钥状态，不返回原文，也不返回配置文件路径。
2. 新建或编辑 Provider 时，`src/providers/store.py` 先检查名称唯一性，再按“接口 + 模型 + API Key 指纹”或“监听地址 + 模型文件”判重，然后用 `ruamel.yaml` 保留注释并原子写入。模型路径按 `models/` 相对路径保存，展示前经 `src/core/fs.py` 的 `display_path` 脱敏。
3. 设置或修改 API Key 时，前端打开小对话框，`POST /api/providers/{id}/key` 调用 `src/providers/secrets.py` 用 Fernet 加密后立即落盘；主密钥优先来自系统钥匙串，其次来自用户配置目录。本地服务日志回传前用 `redact_text` 去掉绝对路径。
4. 自动选择按数组顺序遍历启用的 Provider，云端请求 `/models`，本地检查 `/health` 与文件。运行时由 `src/providers/errors.py` 解析错误响应并分类；致命错误触发上述候选切换。
5. WebUI 的「测试连接」与批量检测在 `/models` 后额外发送一次最小对话请求，确认模型可调用并提前发现余额、鉴权与模型问题。
6. 本地 llama.cpp 由 `LocalServerManager` 独立管理，WebUI 可以随时启动、停止、重启和查看日志。
7. 应用启动在后台线程中拉起启用了 `start_on_boot` 的本地服务，失败只写日志；应用退出按 `stop_on_exit` 停止本程序启动的进程。
8. 普通用户只能读 Provider 列表、本地目录与本地状态；其余接口在服务端要求 admin 或 `su`。

## 应用配置与局域网广播数据流

1. 管理员进入 `#settings`，`GET /api/settings/app` 返回 `config/app.yaml` 合并默认值后的 `web`、`prompts`、`extraction`、`auth` 与 `upload`，同时返回 `network`、`runtime`、`broadcast` 与 `secure`。
2. 保存非网络字段时 `PUT /api/settings/app` 校验已知字段，再用 ruamel round-trip 写回运行时文件，注释、键顺序与未知键原样保留；`web.mode`、`web.host` 与 `web.port` 会被忽略。
3. `su` 通过 `PUT /api/settings/network` 单独写 `web.mode` 与 `web.port`，`admin` 调用返回 403。`local` 监听 `0.0.0.0`，`proxy` 监听 `127.0.0.1`，切换访问方式与修改端口都需要重启。
4. LAN 监听能力由绑定地址决定：绑定通配地址时 `RUNTIME.lan_available` 为真，但 `lan_enabled` 初始为假；具体网卡地址强制开启且不可切换。该状态保存在 `src/web/runtime.py` 的 `RUNTIME`，不写入配置；旧配置里的 `mode: lan` 或非回环 `host` 都按 `local` 处理。
5. `su` 通过 `PUT /api/settings/broadcast` 开启或停止广播。中间件 `_lan_guard` 在认证之前检查 `RUNTIME.accepts_client()`，关闭时直接对非回环请求返回 403。
6. `GET /api/settings/network/share` 调用 `core.network.local_ipv4_addresses()` 检测私有地址，`GET /api/settings/network/qr` 复用 `core.qr_image.render_qr_png()` 生成分享二维码。
7. 提示词语言、字段语言偏好、上传压缩与局域网广播立即生效，访问方式与端口需要重启。

## 任务栏数据流

1. 页面启动时 `web/jobs.js` 请求 `GET /api/jobs?active=1`，恢复当前用户未完成的任务；`web/taskbar.js` 订阅任务表并渲染右侧当前任务。
2. 有活动任务时约 1 秒轮询一次，空闲时降到 5 秒，页面隐藏时暂停。任务完成后按 `job.id` 唤醒 `watchJob()` 的调用方。
3. 左侧计数来自 `GET /api/stats/summary`：`pending` 为未识别状态之和，`duplicates` 来自 `core.duplicates.duplicate_index()`，`needs_review` 统计已完成的需复核卡；同一响应携带卡片快照 `revision`。
4. 统计在页面初始化、切换模块、上传、识别、复核、删除、批量与导出后立即刷新，空闲时每 25 秒轮询一次；归档页与数据视图每 6 秒只检查 `revision`，卡片没有变化时不会重新拉取或重绘列表。
5. 底部任务栏使用 `position: fixed` 覆盖在应用外壳上，工作区底部预留等高内边距；移动端为 `env(safe-area-inset-bottom)` 留出安全区。

## WebUI 外壳布局

1. 桌面端 `.app-shell` 横向排列：左侧 `.sidebar` 固定宽 228px，收起后 64px；右侧 `.workspace` 承载当前模块与顶部工具栏。
2. `≤960px` 时 `.sidebar` 改为 sticky 顶部工具栏，只保留品牌、主题按钮与菜单按钮；模块导航与账号操作收进 `#sidebar-panel`。
3. `#sidebar-panel` 在窄屏下是固定定位的左侧抽屉，从顶部栏下方滑入；`html.sidebar-open` 同时控制抽屉、遮罩与背景滚动锁，打开时工作区与任务栏设为 `inert`，键盘焦点留在抽屉内。
4. 抽屉与遮罩位于 `.sidebar` 的层叠上下文中，层级高于任务栏、低于弹窗；`.topbar` 的 sticky 偏移等于顶部栏高度，滚动时不会被盖住。
5. 桌面端收起状态写入 `localStorage`，移动端抽屉状态只存在于当前页面，不持久化。
6. 数据视图在 `≤960px` 时只显示一个面板：默认整页列表，选中卡片后切换为整页详情，顶部显示“返回列表”；桌面端保持左右分栏。切换模块时通过 `resetDataView()` 回到列表。
7. 两个页面都在 `<head>` 里先加载普通脚本 `boot-errors.js`，监听资源加载失败、`error` 与 `unhandledrejection`，在页面顶部显示错误横幅；`app.js` 的启动异常也会写入同一横幅，避免手机端静默空白。
8. 页面引用带构建号的静态路径 `/static/<build>/...`。构建号由 `src/web/assets.py` 按前端文件的相对路径、大小与修改时间生成，前端一改 URL 就变，手机不会把新旧模块拼在一起；版本化路径返回一年期 `immutable` 缓存，旧 `/static` 路径保留给测试与过渡并带 `no-cache`。

## 认证与权限数据流

1. `POST /api/auth/login` 校验登录名与密码，密码用 scrypt 校验；成功后写入 `data/auth.db` 的 session 表，浏览器只保存随机会话 token，数据库保存它的 SHA-256。失败尝试写入同库的 `login_failures`，按地址 + 登录名、账号、来源地址三层计数，取最大剩余锁定时间。
2. 中间件顺序是“局域网闸门 → 认证 → 路由”：广播关闭时，非回环请求在读取 session、返回登录页或静态文件之前就会被拒绝。
3. 认证中间件统一处理所有请求：页面未登录跳转 `/login`，API 未登录返回 401 JSON；写请求校验 `X-CSRF-Token`。
4. 路由使用 `require_user`、`require_admin`、`require_su` 依赖做授权。界面隐藏按钮只是体验，服务端始终复核角色。
5. 微信标记、复核员与卡片上传者都从 session 取登录名，不接受请求体传入的归属。合作业务员由请求体指定目标账号，但服务端校验目标是否存在、是否启用，以及调用者是否有权改派。
6. `GET /api/cards` 由展示层统一组装 `my_wechat_contact`、`wechat_mark_summary`、`cooperator_label`、`can_delete`、`is_duplicate` 与 `duplicate_of`，前端不重复实现权限与汇总逻辑。
7. 删除整卡与删除图片都经过 `core.ownership` 判断，合作业务员与上传者同权；重复卡由 `core.duplicates` 实时计算 canonical，删除后自动重算。
8. 修改密码、重置密码、停用与软删除会删除该用户的全部 session，实现立即下线。
9. 首次登录且 `must_change_password` 为真时，中间件只放行当前用户、改密与退出接口。

## 设计取舍

- **微信标记按用户、性质与合作业务员按卡片**：同一张名片由多名销售跟进时，各自的微信进度不同；客户性质是公司层面的判断，保持单值。合作业务员表示客户最终归属并授予删除权限，只有上传者或管理员可以改派；`created_by` 继续保留上传者，两者不互相覆盖。
- **重复关系实时计算**：canonical 不落盘，从内存快照计算并缓存重复索引，新增、删除或修改卡片条目后自动重算，避免维护悬空引用与迁移。
- **认证用 SQLite、卡片用 JSON**：认证需要唯一约束与会话表，卡片继续用 `meta.json` 便于备份、导出与手工修复。
- **登录名作为存储键**：登录名不可修改，账号只软删除，保证 `wechat_marks`、`created_by`、`cooperator` 与 `reviewer` 不会指向复用后的新用户。
- **单进程运行**：任务表、批量占用与 Provider 健康缓存都在内存里，多 worker 会分叉状态；登录限流虽然持久化到 `auth.db`，但读改写仍由单个进程串行化。

## 关键约束

- OCR 引擎不是线程安全的，所有 OCR 调用都经过全局锁串行。
- 后台任务表、批量占用与 Provider 健康缓存都在进程内存中，必须单 worker；登录限流状态在 `auth.db`，同样不适合多实例共享，见 [部署与并发](../usage/deployment.md)。
- 云端只发送 OCR 文本，图片与二维码解码始终在本机。
- `meta.json` 字段与 Excel 列顺序是兼容性约定，改动前先补测试。
- Prompt 缓存键包含 prompt 内容摘要，改文案不需要手动升版本。
