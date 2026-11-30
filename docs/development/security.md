# 安全与路径脱敏

本页面向开发者，说明代码与接口中的安全边界。漏洞报告流程、支持范围与部署边界见根目录 [SECURITY.md](https://github.com/GitHubonline1396529/name-card-studio/blob/main/SECURITY.md)，本页不重复维护那部分内容。

## 部署信息与路径脱敏

WebUI 与 HTTP 接口最终会作为网站服务运行，服务器本机的绝对路径、配置文件位置、日志位置和可执行文件位置都属于部署信息，不应出现在页面或接口响应中。

- 后端内部继续用 `pathlib.Path` 处理绝对路径，跨出接口边界前必须转换：项目内路径写成相对项目根目录的正斜杠形式，例如 `models/Qwen3-4B-Instruct-2507/Qwen3-4B-Instruct-2507-Q4_K_M.gguf`。
- 项目外路径只保留文件名，必要时带一级父目录，不带盘符和用户目录。统一使用 `src/core/fs.py` 的 `display_path`。
- 不返回 `config_path`、`log_path`、`exe` 的解析结果，也不返回 `BASE_DIR` 原文。
- 错误提示同样脱敏。`src/messages.py` 中带 `{path}` 的文案，调用方传入的必须是相对路径或文件名。
- 日志正文可能天然含绝对路径，回传前用 `redact_text` 替换项目根目录，其他绝对路径压成文件名。
- 配置里优先保存相对路径；只有确实需要外挂目录时才写绝对路径，并接受它在管理员视图中出现。
- 管理员功能上线后，敏感字段只放在管理员路由和管理员字段中，公开接口保持脱敏口径，不用前端隐藏代替后端过滤。

新增或修改接口时自查三项：响应体是否含盘符或以 `/` 开头的路径，错误分支是否直接回传异常原文，前端是否把路径塞进 `title`、`value` 或日志框。

## 前端输出

- 插入 `innerHTML` 的动态值必须经过 `web/shared.js` 的 `esc()`；能确定是纯文本时优先用 `textContent`。
- 不拼接未转义的 URL、属性值或服务端错误原文。
- 只接受服务端返回的图片地址；需要用户输入网址时，只允许 `http:` 与 `https:`，拒绝 `javascript:` 等协议。
- 禁止 `eval`、`new Function`、`document.write` 与内联事件处理器。
- 不使用 `target="_blank"` 而不带 `rel="noopener"` 的链接；需要新窗口时同时处理 `noopener`。

## 请求与会话

- 已登录页面统一通过 `web/shared.js` 的 `api()` 发起请求，由它附加 `X-CSRF-Token` 并处理 `401` 跳转。
- `web/login.js` 是唯一例外：登录页在会话建立之前运行，可以继续使用原生 `fetch`。
- 会话 Cookie 由后端设置，前端不读取、不写入 HttpOnly Cookie。
- `localStorage` 只保存主题、侧边栏与拍照质量等非敏感偏好，不保存令牌、密码、API Key 或卡片内容。
- 写请求的 CSRF 令牌只保存在内存中，刷新页面后重新从会话接口获取。

## 密钥与依赖

- Provider 密钥只在后端解密使用，接口与页面只返回 `key_mode` 与 `key_hint`。
- 不把 API Key、主密钥、真实名片数据写进前端代码、测试夹具或示例。
- 前端不引入 CDN 脚本、字体或运行时资源；图标等静态资源随仓库分发。
- 前端依赖只用于开发与 CI，提交 `package-lock.json`，用 `npm ci` 安装，依赖更新由 Dependabot 发起。
- 新增第三方依赖前先确认许可证、维护状态与体积，避免为了一个小功能引入整套框架。

## 自查清单

| 检查项 | 通过标准 |
|---|---|
| 路径 | 响应体与页面不出现盘符、`BASE_DIR`、配置或日志绝对路径 |
| 转义 | 所有动态 HTML 插值都经过 `esc()`，纯文本优先 `textContent` |
| 协议 | 用户输入网址只允许 `http` 与 `https` |
| 请求 | 已登录页面使用 `api()`，`login.js` 是唯一原生 `fetch` 例外 |
| 密钥 | 页面、日志、错误信息与测试夹具中都没有密钥原文 |
| 依赖 | `npm run check` 通过，锁文件已更新且没有新增 CDN 资源 |

## 相关页面

- [编码规范](coding-conventions.md)：通用原则与验证命令。
- [前端规范](frontend-style.md)：JavaScript、HTML 与 CSS 规则。
- [API 参考](api-reference.md)：接口字段与错误约定。
- [部署与并发](../usage/deployment.md)：监听地址、反向代理与单 worker 约束。
