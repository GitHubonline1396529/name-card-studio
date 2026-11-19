# 更新日志

本文件记录用户可见的变更，格式参考 Keep a Changelog，版本号遵循 PEP 440。

## [Unreleased]

### Added

- 增加命令行账号管理：`user init-su`、`user create`、`user list` 与 `user reset-password`。
- 增加 `src/auth`：scrypt 密码哈希、SQLite 账号与会话存储、`su` / `admin` / `user` 三级角色判断。
- 增加 `auth.session_ttl_hours` 与 `auth.cookie_name` 配置项。

### Changed

- `python main.py serve` 在 `su` 未初始化时拒绝启动，并提示先运行 `user init-su`。
- `serve --host` 的提示改为提醒登录凭据经过网络，需要 HTTPS 或可信内网。

### Security

- 密码使用 scrypt 加盐哈希；会话令牌只保存 SHA-256 摘要，重置密码或禁用账号会立即注销该用户全部会话。

## [0.1.0a1] - 2026-11-18

### Added

- 首个 alpha 基线：WebUI 名片归档、本地 OCR、按需 LLM 字段抽取、复核与 Excel 导出。
- 数据视图支持按公司、姓名与主营业务浏览，并可导出工作簿。
- 模型配置支持云端 Provider 与本地 llama.cpp。
