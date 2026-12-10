# 安全策略

## 支持范围

安全修复只针对 `main` 上的最新代码与最近一个发布版本。更早的版本不再单独维护，升级方式见[部署与并发](docs/usage/deployment.md)。

## 报告漏洞

请不要在公开 issue 里写漏洞细节、利用步骤或真实数据。请通过 GitHub 的 [Security Advisories](https://github.com/GitHubonline1396529/name-card-studio/security/advisories/new) 私下报告。

报告里尽量包含：

1. 受影响版本或提交号。
2. 复现步骤与预期行为。
3. 影响范围，例如能否读取 `data/`、能否绕过登录、能否取得 Provider 密钥。
4. 你建议的修复方式，可选。

我会在 7 天内确认收到，并在修复可用后同步说明。涉及真实名片数据时，请先用合成数据复现，不要上传 `data/`、`input/` 或 `config/*.yaml`。

## 开发安全

前端 XSS、CSRF、路径脱敏与依赖管理规则见[docs/development/security.md](docs/development/security.md)。

## 部署边界

本项目按单机、可信团队使用设计。`local` 模式监听所有网卡，但局域网广播默认关闭，非本机请求会被拒绝；`proxy` 模式只监听 `127.0.0.1`。以下配置不属于漏洞：

1. `su` 在页面开启广播后，在明文 HTTP 上传输登录凭据。
2. 多个实例共用同一份 `data/`，或使用多个 worker。
3. 把 `config/`、`data/` 或主密钥交给不受信任的人。
4. 在未配置 HTTPS 反向代理的情况下暴露到公网。
5. 直接暴露 uvicorn 端口却把 `web.trusted_proxies` 设为 `*`，允许客户端伪造来源地址。

登录限流会持久化到 `auth.db`，但仍只是尽力而为，不是 WAF；公网入口应在代理层再加速率限制与访问控制。`user unlock` 只提供本地命令行入口，依赖本机文件系统权限，没有对应的 HTTP 接口。

如果你需要跨机或公网访问，请自行配置 HTTPS 反向代理、访问控制与备份，参见[部署与并发](docs/usage/deployment.md)。

## 密钥与数据

- Provider 密钥加密后保存在 `config/providers.yaml`，主密钥在系统钥匙串或 `master.key`。
- `data/` 内含原图、`meta.json` 与 `auth.db`，属于私人数据，不要提交到版本库。
- 图片与二维码只在本机处理；启用云端 Provider 后，只有 OCR 文本会离开本机。
