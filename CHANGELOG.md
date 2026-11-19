# 更新日志

本文件记录用户可见的变更，格式参考 Keep a Changelog，版本号遵循 PEP 440。

## [Unreleased]

### Added

- 增加命令行账号管理：`user init-su`、`user create`、`user list` 与 `user reset-password`。
- 增加 `src/auth`：scrypt 密码哈希、SQLite 账号与会话存储、`su` / `admin` / `user` 三级角色判断。
- 增加 `auth.session_ttl_hours` 与 `auth.cookie_name` 配置项。
- 新增 `/login` 页面、侧边栏账号区与自助修改密码，支持首次登录强制改密。
- 新增 `/api/auth/login`、`/api/auth/logout`、`/api/auth/me` 与 `/api/auth/password`。
- 增加 CSRF 校验、登录失败限流与会话过期处理。
- 新增用户管理页面与 `/api/users` 接口：创建账号、一次性密码、重置、停用、删除与修改角色。
- 侧边栏按角色显示「用户管理」，管理员只能管理普通用户，`su` 才能任命管理员。

### Changed

- `python main.py serve` 在 `su` 未初始化时拒绝启动，并提示先运行 `user init-su`。
- `serve --host` 的提示改为提醒登录凭据经过网络，需要 HTTPS 或可信内网。
- 所有页面与 `/api/*` 默认需要登录；`/api/docs`、`/api/openapi.json` 与业务接口一样受保护。
- 前端 `api()` 在 401 时跳转登录页，并在写请求上自动附加 `X-CSRF-Token`。

### Security

- 密码使用 scrypt 加盐哈希；会话令牌只保存 SHA-256 摘要，重置密码或禁用账号会立即注销该用户全部会话。
- 会话 cookie 使用 `HttpOnly`、`SameSite=Lax`，HTTPS 或反向代理转发 `X-Forwarded-Proto: https` 时自动加 `Secure`。
- 同一地址与用户名连续登录失败 5 次后锁定 5 分钟，锁定窗口以内存计数为准。

## [0.1.0a1] - 2026-11-18

### Added

- 首个 alpha 基线：WebUI 名片归档、本地 OCR、按需 LLM 字段抽取、复核与 Excel 导出。
- 数据视图支持按公司、姓名与主营业务浏览，并可导出工作簿。
- 模型配置支持云端 Provider 与本地 llama.cpp。
