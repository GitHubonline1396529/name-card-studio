# 架构与数据流

## 分层

| 路径 | 职责 |
|---|---|
| `main.py` | 入口，分发 serve、batch、export、migrate |
| `src/config.py` | 路径、字段、阈值与 `config/app.yaml` 加载 |
| `src/messages.py` | 后端用户可见提示的唯一来源 |
| `src/cli.py` | 子命令实现 |
| `src/auth/` | 账号、密码哈希、服务端会话与角色判断 |
| `src/core/` | 异常、状态、微信标记、重复判定、删除归属、ID、时间、文件、文本与二维码生成工具 |
| `src/storage/` | 卡片库，含 `meta.json`、索引、缩略图、回收站 |
| `src/pipeline/` | 预处理、OCR、二维码、规则抽取、合并 |
| `src/providers/` | YAML 配置、加密、优先级选择与模板 |
| `src/llm/` | Provider 调用、限流、缓存与本地 llama.cpp 管理 |
| `src/services/` | 业务编排，含 OCR、批量抽取、迁移与应用配置读写 |
| `src/export/` | Excel 样式、重复检测、行写入 |
| `src/exporter.py` | Excel 导出入口 |
| `src/web/` | FastAPI 应用、任务队列、路由与数据视图接口 |
| `web/` | 前端静态文件，含登录页、归档、数据视图、模型配置、用户管理与应用配置 |

依赖方向是 `web → services → pipeline/llm/storage → core`，`providers` 被 `llm`、`services` 与 `web` 共享。`pipeline` 与 `storage` 互不依赖，`core` 不依赖任何业务包。

## 归档数据流

1. Web 上传图片，调用 `CardStore.create_card()`。
2. 图片按 SHA256 命名，首图摘要作为卡片目录名。
3. 首张图使状态变为 `collecting`，第二张图使状态变为 `ocr_pending`。
4. `JobManager` 排队 OCR，调用 `CardService.run_ocr_for_card()`。
5. `pipeline.preprocess` 摆正并拉平图片，`pipeline.ocr` 串行识别，`pipeline.qr` 本地解码。
6. 每图 OCR 结果写入 `ocr/<sha>.json`，合并文本写入 `ocr/combined.txt`。
7. 状态变为 `ocr_done`，等待批量 LLM。
8. 用户可在详情里编辑「已知字段」，或标记「已复核」；复核状态写在 `meta.json` 顶层，已复核卡不参与后续批量。

## 批量识别与导出

1. `CardService.batch_extract()` 选出待处理卡片，筛选逻辑在 `services/batch.py`。已复核卡无论是否 `force` 都跳过。
2. OCR 阶段补齐缺失文本。
3. LLM 阶段按 Provider 优先级选择模型，按并发配置抽取语义字段，失败时标记 `failed` 或降级为规则。
4. `pipeline.merge` 做 grounding、地址校正、职位清理、字段语言偏好校正与置信度计算。
5. 结果写回 `meta.json`。
6. `exporter.export_cards()` 生成 Excel。

## 数据视图数据流

1. 前端进入数据视图，调用 `GET /api/cards` 获取全部卡片与轻量 `entries`。
2. 列表使用姓名、公司、主营业务、手机、微信、`has_qr`、`my_wechat_contact`、`nature`、上传者与重复徽标渲染，未识别卡片显示空状态。
3. 搜索与筛选面板都在浏览器内完成；筛选按分组多选，组内取「或」，组间取「且」。
4. 点击列表项，调用 `GET /api/cards/{id}` 获取完整字段、二维码链接与复核原因。
5. 详情页的微信标记调用 `PATCH /api/cards/{id}/wechat-mark`，只写当前用户的 `wechat_marks`；性质调用 `PATCH /api/cards/{id}/nature`，仍是卡片级字段。重跑识别不会覆盖这些手工标记。
6. 服务端用 `core.duplicates` 实时计算重复卡，用 `core.ownership` 计算 `can_delete`；前端只按返回值显示徽标与按钮。
7. 二维码块按 `qr_wx` 的每一行调用 `GET /api/cards/{id}/qr/{entry_pos}/{qr_pos}`。
8. 路由调用 `core.qr_image.render_qr_png()` 生成 PNG，浏览器只负责展示，不跳转微信链接。
9. 详情页的「在名片归档中查看」切回 `#archive`，复用原有卡片详情抽屉。
10. 顶部「导出 Excel」调用 `POST /api/batch/export`，生成完成后浏览器下载 `/api/export/download`。

## 模型配置数据流

1. 前端进入 `#models`，调用 `GET /api/providers` 读取 `config/providers.yaml`，只返回密钥状态，不返回原文，也不返回配置文件路径。
2. 新建或编辑 Provider 时，`src/providers/store.py` 先检查名称唯一性，再按「接口 + 模型 + API Key 指纹」或「监听地址 + 模型文件」判重，然后用 `ruamel.yaml` 保留注释并原子写入。模型路径按 `models/` 相对路径保存，展示前经 `src/core/fs.py` 的 `display_path` 脱敏。
3. 设置或修改 API Key 时，前端打开小对话框，`POST /api/providers/{id}/key` 调用 `src/providers/secrets.py` 用 Fernet 加密后立即落盘；主密钥优先来自系统钥匙串，其次来自用户配置目录。本地服务日志回传前用 `redact_text` 去掉绝对路径。
4. 自动选择按数组顺序遍历启用的 Provider，云端请求 `/models`，本地检查 `/health` 与文件。
5. 本地 llama.cpp 由 `LocalServerManager` 独立管理，WebUI 可以随时启动、停止、重启和查看日志。
6. 应用启动不拉起本地服务；应用退出按 `stop_on_exit` 停止本程序启动的进程。
7. 普通用户只能读 Provider 列表、本地目录与本地状态；其余接口在服务端要求 admin 或 `su`。

## 应用配置数据流

1. 管理员进入 `#settings`，`GET /api/settings/app` 返回 `config/app.yaml` 合并默认值后的 `web`、`prompts`、`extraction` 与 `auth`。
2. 保存时 `PUT /api/settings/app` 校验已知字段，再用 ruamel round-trip 写回运行时文件，注释、键顺序与未知键原样保留。
3. 写盘成功后刷新进程内的 `APP_CONFIG`、`PROMPT_LANG`、`PREFERRED_LANGUAGE` 与 WebUI 绑定值；监听地址与端口在下次启动时生效。
4. 提示词语言与字段语言偏好立即作用于新的识别任务，已有卡片仍需重新识别或「全部重跑」。

## 认证与权限数据流

1. `POST /api/auth/login` 校验登录名与密码，密码用 scrypt 校验；成功后写入 `data/auth.db` 的 session 表，浏览器只保存随机会话 token，数据库保存它的 SHA-256。
2. 认证中间件统一处理所有请求：页面未登录跳转 `/login`，API 未登录返回 401 JSON；写请求校验 `X-CSRF-Token`。
3. 路由使用 `require_user`、`require_admin`、`require_su` 依赖做授权。界面隐藏按钮只是体验，服务端始终复核角色。
4. 微信标记、复核员与卡片上传者都从 session 取登录名，不接受请求体传入的归属。
5. `GET /api/cards` 由展示层统一组装 `my_wechat_contact`、`wechat_mark_summary`、`can_delete`、`is_duplicate` 与 `duplicate_of`，前端不重复实现权限与汇总逻辑。
6. 删除整卡与删除图片都经过 `core.ownership` 判断；重复卡由 `core.duplicates` 实时计算 canonical，删除后自动重算。
7. 修改密码、重置密码、停用与软删除会删除该用户的全部 session，实现立即下线。
8. 首次登录且 `must_change_password` 为真时，中间件只放行当前用户、改密与退出接口。

## 设计取舍

- **微信标记按用户、性质按卡片**：同一张名片由多名销售跟进时，各自的微信进度不同；客户性质是公司层面的判断，保持单值。
- **重复关系实时计算**：canonical 不落盘，删除或新增卡片后自动重算，避免维护悬空引用与迁移。
- **认证用 SQLite、卡片用 JSON**：认证需要唯一约束与会话表，卡片继续用 `meta.json` 便于备份、导出与手工修复。
- **登录名作为存储键**：登录名不可修改，账号只软删除，保证 `wechat_marks`、`created_by` 与 `reviewer` 不会指向复用后的新用户。
- **单进程运行**：任务表、批量占用、登录限流与 Provider 健康缓存都在内存里，多 worker 会分叉状态。

## 关键约束

- OCR 引擎不是线程安全的，所有 OCR 调用都经过全局锁串行。
- 后台任务表、批量占用、登录限流与 Provider 健康缓存都在进程内存中，必须单 worker，见[部署与并发](../usage/deployment.md)。
- 云端只发送 OCR 文本，图片与二维码解码始终在本机。
- `meta.json` 字段与 Excel 列顺序是兼容性约定，改动前先补测试。
- Prompt 缓存键包含 prompt 内容摘要，改文案不需要手动升版本。
