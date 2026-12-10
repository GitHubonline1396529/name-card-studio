# 更新日志

本文件记录用户可见的变更，格式参考 Keep a Changelog，版本号遵循 PEP 440。

## [Unreleased]

### Added

- 登录限流扩展为三层：来源地址 + 登录名、账号跨地址、来源地址跨登录名，三层同时生效并取最大剩余锁定时长。
- `auth.login_*` 新增 9 个配置字段，可在 `config/app.yaml` 中调整次数、窗口与锁定时长。
- 新增 `web.trusted_proxies`，显式声明哪些来源可以携带 `X-Forwarded-*`；启动时会提示 `*` 与公开监听组合的风险。
- 新增 `python main.py user unlock 登录名|--ip 地址|--all`，可在服务运行中解除登录锁定。
- 数据视图筛选支持「包含」与「排除」两种状态：组内包含项取「或」、排除项取「非」，组间取「且」；同一个值不能同时包含和排除。
- 数据视图筛选新增「重复」分组，可以只看重复卡或排除重复卡。

### Changed

- 登录失败计数与锁定状态改为保存在 `data/auth.db`，重启服务不再清空；成功登录仍会清除当前来源与账号的记录。
- 用户名不存在时也会执行一次 scrypt 派生，降低通过响应时间枚举账号的可能。
- 登录名超过 32 字符只累计来源级失败，密码超过 256 字符直接拒绝，避免超长输入带来无界键与额外 CPU 开销。
- 会话 cookie 只有在请求确实以 HTTPS 到达时才带 `Secure`；反向代理需要在 `web.trusted_proxies` 中登记，客户端自带的 `X-Forwarded-Proto` 不再被直接信任。

### Fixed

- 数据视图筛选面板新增右上角关闭按钮；点选筛选项后面板保持展开，可以继续勾选多个条件，同时保留面板滚动位置。

## [0.2.0b2] - 2026-12-10

### Added

- 新增主机性能需求说明：记录参考环境、CPU、内存与磁盘实测数据，以及本地模型的附加开销和批量耗时估算。
- 新增卡片级「合作业务员」字段：数据视图可用带搜索的弹窗指派；普通用户只能修改自己上传的卡片，并可指派任意启用用户或清除，`admin` 与 `su` 可修改任意卡片。
- 合作业务员与上传者一样可以删除该卡及图片；`created_by` 仍保留上传者。
- 新增 `GET /api/users/assignable` 与 `PATCH /api/cards/{card_id}/cooperator`。
- 新增 `scripts/migrate_cooperator.py`，为旧卡补齐空的 `cooperator` 字段；不改变已有指派，支持 dry-run 与备份。

### Removed

- 移除 `serve --lan`；局域网广播改为启动后由 `su` 在「应用配置」里开启，每次启动默认关闭。

### Changed

- 「本机使用」模式改为监听所有网卡，但未开启广播前仍拒绝非本机请求；「反向代理/公网」继续只监听 `127.0.0.1`。由于两者绑定地址不同，切换访问方式现在需要重启服务。
- Excel 在「性质」之后新增「合作业务员」列，后续列整体右移；依赖旧列号的下游脚本需要同步调整。
- WebUI 前端纳入统一质量检查：ESLint、Prettier、Stylelint、html-validate 与 Vitest，Node 仅作为开发依赖，不影响运行时部署。
- 归档页的筛选、搜索、标题与卡片合并逻辑抽到 `web/archive-model.js`，并补充 `tests/web/` 单元测试。
- 开发文档拆分为编码规范索引、Python 规范、前端规范、Markdown 规范与安全页，提交规范继续由 Git 与发布页维护。
- 统一仓库级配置文件与工具链文件的英文注释、文件头与 80 列规则；新增 `docs/development/repository-files.md`，运行时配置模板的字段中文说明继续保留在参考页。

## [0.2.0b1] - 2026-11-30

### Added

- 新增两种访问方式：`local` 与 `proxy` 都只监听回环地址；切换立即生效，仅 `su` 可改。
- 局域网访问改为本次启动参数 `--lan`，默认关闭且不写入配置；`su` 可在页面停止并恢复广播。
- 应用配置新增局域网分享面板，可检测私有 IPv4、复制访问地址并生成二维码。
- 新增手机拍照上传：调用系统相机、浏览器内压缩、拍完立即上传、最后统一识别。
- 新增 `upload.max_side` 与 `upload.jpeg_quality` 配置，默认最长边 2400、JPEG 质量 0.85。
- 新增全局底部任务栏：左侧显示未识别、重复与需复核计数，右侧显示当前任务，点击打开任务弹窗。
- 新增多任务轮询：多个 OCR、批量与导出任务独立显示，不再互相覆盖，刷新页面后可恢复当前用户未完成任务。
- 新增 `GET /api/jobs?active=1` 与 `GET /api/stats/summary`。
- 新增 `LICENSE`（MIT）、`CONTRIBUTING.md`、`SECURITY.md`、issue 与 PR 模板及 `dependabot.yml`。
- 新增 GitHub Actions：Windows 上的格式、Lint、测试、文档构建与敏感路径检查，gitleaks 历史扫描，以及 GitHub Pages 文档部署。

### Changed

- `web.mode` 只保留 `local` 与 `proxy`；旧配置里的 `mode: lan`、非回环 `host` 一律按本机方式处理，不会在启动时自动广播。
- `serve` 新增 `--lan`；`--mode` 只接受 `local` / `proxy`，`--host` 保留为高级覆盖。
- 「应用配置」页面把监听地址输入框换成访问方式卡片与局域网广播开关；端口变化时提供复制重启命令。
- 名片详情里的「重新识别」改为一次完成 OCR 与字段抽取，不再需要再点顶部按钮。
- 上传、拖拽、文件选择与拍照现在只保存图片，不再触发 OCR 或 LLM；识别入口只剩「批量识别」和详情页识别按钮。
- `collecting`、`ocr_pending`、`ocr_done` 与 `stale` 统一显示为「未识别」；批量识别会处理单图卡。
- OCR 文本在字段抽取前落盘，模型不可用或抽取失败时仍会保留；失败卡片标记为 `failed`，下次批量自动重试。
- 单卡识别任务与批量抽取共用同一把 LLM 锁，避免并发关闭 Provider 客户端。
- 窄屏下侧边栏改为顶部工具栏加左侧抽屉：模块入口与账号操作默认收起，点菜单按钮或遮罩打开/关闭；桌面端收起状态仍保存在 `localStorage`。
- 数据视图在 `≤960px` 时改为整页列表与整页详情切换，详情顶部提供「返回列表」；桌面端仍保持左右分栏。
- 项目改名为 Name Card Studio：包名与 CLI 名改为 `name-card-studio`，用户配置目录与系统钥匙串服务同步改名，并保留旧 `name_card_ocr` / `name-card-ocr` 的回退读取。
- 登录 Cookie 默认名改为 `ncs_session`，浏览器本地存储键改为 `name-card-studio.*`；升级后现有登录会失效一次。
- 示例、测试与文档中的联系人统一替换为合成数据，避免公开仓库包含真实名片信息。

### Fixed

- 修复数据视图在窄屏下被长公司名或主营业务撑宽、页面出现横向滚动的问题。
- 修复部分手机浏览器打开 WebUI 后按钮无反应、卡片不显示：去掉对 `String.prototype.replaceAll` 与 `MediaQueryList.addEventListener` 的依赖，兼容旧版 WebView。
- 新增页面启动错误横幅，脚本加载或初始化失败时直接显示原因、文件位置与浏览器 UA。
- `/static` 下的前端资源改为 `Cache-Control: no-cache`，浏览器每次重新校验，避免手机长期使用旧脚本。
- 页面改为引用带构建号的 `/static/<build>/...`，同一构建的模块不会再和手机缓存里的旧文件混用；版本化路径使用一年期 `immutable` 缓存。
- 修复窄屏下打开名片详情时，标题与右上角关闭按钮被顶部工具栏遮挡、无法点击的问题。
- 修复两人同时上传上百张名片时页面卡死：上传接口不再阻塞事件循环，上传响应不再扫描全库，列表统计只读一次目录，连续上传会合并前端刷新请求。
- 修复卡片边缘与背景对比低时，预处理误把卡片内部白色色块当成整张卡裁切，导致大号姓名或边缘联系方式漏识别；裁切长宽比异常时自动回退原图。
- 修复透视矫正裁掉二维码定位角后无法解码的问题：矫正图没有解出有效微信码时，会回退到未矫正的高清原图再扫一次。
- 修复部分偏灰、光照不均或印刷偏小的名片二维码只解出半截链接、被误判为「检测到二维码但无法解码」的问题：自适应二值化失败时依次改用全局直方图与固定阈值，并对已定位但解码失败的二维码裁切放大后重试。

### Security

- 启动时不再读取持久化的局域网监听配置；没有 `--lan` 或显式 `--host` 时只绑定回环地址。
- 暂停局域网广播后，非回环请求在认证之前得到 403，不会传输登录页、静态资源或会话数据。
- 示例与测试改用合成名片数据；CI 增加敏感路径检查与 gitleaks 扫描，防止 `data/`、运行时配置与密钥进入版本库。

## [0.2.0a1] - 2026-11-19

### Added

- 增加命令行账号管理：`user init-su`、`user create`、`user list` 与 `user reset-password`。
- 增加 `src/auth`：scrypt 密码哈希、SQLite 账号与会话存储、`su` / `admin` / `user` 三级角色判断。
- 增加 `auth.session_ttl_hours` 与 `auth.cookie_name` 配置项。
- 新增 `/login` 页面、侧边栏账号区与自助修改密码，支持首次登录强制改密。
- 新增 `/api/auth/login`、`/api/auth/logout`、`/api/auth/me` 与 `/api/auth/password`。
- 增加 CSRF 校验、登录失败限流与会话过期处理。
- 新增用户管理页面与 `/api/users` 接口：创建账号、一次性密码、重置、停用、删除与修改角色。
- 侧边栏按角色显示「用户管理」，管理员只能管理普通用户，`su` 才能任命管理员。
- `meta.json` 升级到 `schema_version: 2`，新增 `created_by`、`wechat_marks` 与 `reviewer`。
- 微信联系状态改为按用户独立的 `wechat_marks`，数据视图与 API 返回本人标记和团队汇总。
- 复核记录最新复核员，取消复核后清空；新卡记录建卡人，补图不改变归属。
- 新增 `PATCH /api/cards/{id}/wechat-mark`、`PATCH /api/cards/{id}/nature` 与带复核员的 `PATCH /api/cards/{id}/review`。
- 新增 `scripts/migrate_multiuser.py`，支持 `--dry-run`、自动备份与幂等迁移。
- 新增动态重复判定与删除归属判断：API 返回 `is_duplicate`、`duplicate_of` 与 `can_delete`，删除整卡与图片在越权时返回 403。
- Excel 新增 `复核员`、`上传者` 与四个销售员列：`已加销售员`、`待通过销售员`、`已拒绝销售员`、`未加销售员`。
- 数据视图的微信筛选支持「我的 / 团队」口径，团队口径按整张卡的标记汇总匹配。
- 数据视图显示团队标记汇总、上传者、复核员与重复徽标，并按 `can_delete` 显示删除按钮。
- 名片归档详情增加「归属」区块，展示上传者、复核员与重复提示。
- 新增「应用配置」页面与 `GET` / `PUT /api/settings/app`，管理员可修改 `web`、`prompts`、`extraction` 与 `auth`，写回 `config/app.yaml` 时保留注释与未知字段。
- 应用配置保存后立即刷新提示词语言、字段语言偏好与新会话有效期，监听地址与端口在重启后生效。
- 模型配置对普通用户改为只读：保留 Provider 列表与状态查看，新增、编辑、排序、密钥与本地服务控制只对管理员开放。

### Changed

- `python main.py serve` 在 `su` 未初始化时拒绝启动，并提示先运行 `user init-su`。
- `serve --host` 的提示改为提醒登录凭据经过网络，需要 HTTPS 或可信内网。
- 所有页面与 `/api/*` 默认需要登录；`/api/docs`、`/api/openapi.json` 与业务接口一样受保护。
- 前端 `api()` 在 401 时跳转登录页，并在写请求上自动附加 `X-CSRF-Token`。
- 卡片创建者从登录会话获取；命令行导入与迁移创建的卡统一记为 `su`。
- 重复检测统一由 `src.core.duplicates` 提供，导出不再维护第二套判定。
- **BREAKING**：`meta.json` 升级到 `schema_version: 2`，旧数据必须先运行 `python scripts/migrate_multiuser.py`；旧代码回滚后仍能读取新卡片。
- 旧的 `wechat_contact` 字段与 `/api/cards/{id}/relationship` 保留为回滚兼容入口。
- 普通用户的「模型配置」页面隐藏写操作按钮，直接调用 Provider 写接口返回 403。
- 全局配置增加页面入口，仍可直接编辑 `config/app.yaml`；页面保存与手工编辑使用同一份文件。
- 后台任务记录发起人 `owner`，`GET /api/jobs/{id}` 只允许发起人或管理员读取，其他账号返回 404。
- 批量识别与导出共用一个占用槽位，已有任务运行时新请求返回 400 并提示等待。
- Excel 的「微信联系状态」列被四个销售员列取代，用户名为空时留空；旧字段不再导出。
- **BREAKING**：Excel 列位置与表头变化，依赖旧列序的脚本或模板需要同步调整。

### Removed

- 移除 Excel 的「微信联系状态」列。

### Security

- 密码使用 scrypt 加盐哈希；会话令牌只保存 SHA-256 摘要，重置密码或禁用账号会立即注销该用户全部会话。
- 会话 cookie 使用 `HttpOnly`、`SameSite=Lax`，HTTPS 或反向代理转发 `X-Forwarded-Proto: https` 时自动加 `Secure`。
- 同一地址与用户名连续登录失败 5 次后锁定 5 分钟，锁定窗口以内存计数为准。

## [0.1.0a1] - 2026-11-18

### Added

- 首个 alpha 基线：WebUI 名片归档、本地 OCR、按需 LLM 字段抽取、复核与 Excel 导出。
- 数据视图支持按公司、姓名与主营业务浏览，并可导出工作簿。
- 模型配置支持云端 Provider 与本地 llama.cpp。
