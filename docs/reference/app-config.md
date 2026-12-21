# 全局配置

全局配置位于 `config/app.yaml`。首次运行会把 `config/app.default.yaml` 复制成 `config/app.yaml`，之后只修改运行时文件即可。

`config/app.default.yaml` 的注释使用英文；字段含义、默认值、取值范围与生效时机以本页中文说明为准。

## 字段

| 字段 | 默认值 | 说明 |
|---|---|---|
| `web.mode` | `local` | 访问方式，`local` 或 `proxy`；两者都监听 `127.0.0.1` |
| `web.port` | `8765` | WebUI 端口 |
| `web.auto_open` | `true` | 启动时是否自动打开浏览器 |
| `web.theme` | `auto` | 默认主题，可选 `light`、`dark` 或 `auto`；浏览器里手动切换后以本地选择为准 |
| `web.trusted_proxies` | `127.0.0.1` | 允许携带 `X-Forwarded-*` 的来源，逗号分隔的 IP、CIDR 或 `*` |
| `prompts.language` | `zh` | 提示词目录名，对应 `config/prompts/<language>/` |
| `extraction.preferred_language` | `zh` | 字段语言偏好，同一字段有中英文写法时优先输出该语言；留空跟随 `prompts.language` |
| `auth.session_ttl_hours` | `12` | 登录有效期 (小时)，范围 1 到 720；过期后需要重新登录 |
| `auth.cookie_name` | `ncs_session` | 浏览器保存 session 的 cookie 名称 |
| `auth.login_pair_limit` | `5` | 同一来源地址与登录名的失败次数上限，范围 1 到 1000 |
| `auth.login_pair_window_seconds` | `300` | 地址与登录名维度的统计窗口，单位秒，范围 10 到 604800 |
| `auth.login_pair_lock_seconds` | `300` | 地址与登录名维度达到上限后的锁定时长，单位秒 |
| `auth.login_account_limit` | `20` | 同一登录名跨地址的失败次数上限，范围 1 到 1000 |
| `auth.login_account_window_seconds` | `1800` | 账号维度的统计窗口，单位秒 |
| `auth.login_account_lock_seconds` | `900` | 账号维度达到上限后的锁定时长，单位秒 |
| `auth.login_ip_limit` | `100` | 同一来源地址跨登录名的失败次数上限，范围 1 到 10000 |
| `auth.login_ip_window_seconds` | `600` | 来源地址维度的统计窗口，单位秒 |
| `auth.login_ip_lock_seconds` | `600` | 来源地址维度达到上限后的锁定时长，单位秒 |
| `upload.max_side` | `2400` | 手机上传压缩后的最长边，`0` 表示不缩放 |
| `upload.jpeg_quality` | `0.85` | 手机上传 JPEG 质量，范围 0.4 到 1.0 |

示例：

```yaml
web:
  mode: local
  port: 8765
  auto_open: true
  theme: auto
  trusted_proxies: 127.0.0.1

prompts:
  language: zh

extraction:
  preferred_language: zh

auth:
  session_ttl_hours: 12
  cookie_name: ncs_session
  login_pair_limit: 5
  login_pair_window_seconds: 300
  login_pair_lock_seconds: 300
  login_account_limit: 20
  login_account_window_seconds: 1800
  login_account_lock_seconds: 900
  login_ip_limit: 100
  login_ip_window_seconds: 600
  login_ip_lock_seconds: 600

upload:
  max_side: 2400
  jpeg_quality: 0.85
```

`web.mode` 的 `local` 监听所有网卡，但非本机请求默认被拒绝；`proxy` 只监听 `127.0.0.1`，由外部反向代理负责对外入口。局域网广播不是配置项，每次启动默认关闭，由 `su` 在“应用配置”里开启。

旧配置里的 `mode: lan`、`host: 0.0.0.0` 或具体网卡地址都不会自动开启广播，统一按 `local` 处理；需要精确绑定某块网卡时用 `serve --host` 显式覆盖。

`auth.session_ttl_hours` 在读取时会被限制在 1 到 720 之间，非法值回落到 12。`auth.cookie_name` 为空时回落到 `ncs_session`。`upload.max_side` 会被限制在 0 到 6000，`upload.jpeg_quality` 会被限制在 0.4 到 1.0。保存后，`session_ttl_hours` 立即作用于新登录的会话；修改 `cookie_name` 会让当前浏览器立即失去会话，需要重新登录。`web.mode` 与 `web.port` 需要重启服务；局域网广播可立即开启或停止，但每次启动都默认关闭。

### 登录限流

`auth.login_*` 控制三层登录限流，三层同时生效，登录前取最大剩余锁定时长：

| 维度 | 含义 | 默认值 |
|---|---|---|
| `pair` | 来源地址 + 登录名 | 5 次失败 / 300 秒窗口，锁定 300 秒 |
| `account` | 登录名跨地址 | 20 次失败 / 1800 秒窗口，锁定 900 秒 |
| `ip` | 来源地址跨登录名 | 100 次失败 / 600 秒窗口，锁定 600 秒 |

`limit` 非法值回落到默认值，`window_seconds` 与 `lock_seconds` 限制在 10 到 604800 秒。计数保存在 `data/auth.db`，重启不会清空；成功登录会清除当前来源与账号的记录。锁定期结束后重新计数。达到上限时接口返回 429 与 `Retry-After`，立即恢复用 `python main.py user unlock`，见 [命令行](../usage/cli.md#用户与登录)。这些字段只能改 YAML，页面不提供编辑，修改后需要重启服务。

### 代理信任

`web.trusted_proxies` 接受逗号分隔的 IP、CIDR 或 `*`。只有直接来源命中该列表时，uvicorn 才会采用 `X-Forwarded-For` 与 `X-Forwarded-Proto`；应用只按重写后的 scheme 判断 HTTPS。同机 Caddy 保持默认 `127.0.0.1`；Docker、WSL、异机代理或容器网络需要填入代理的实际来源地址或网段。`*` 只允许在端口仅由受信代理访问时使用，否则客户端可以伪造来源地址，绕过来源级限流。

`extraction.preferred_language` 目前支持 `zh` 与 `en`。取值无法识别时会关闭字段语言校验，并在日志里提示一次。

`web.theme` 只提供安装级默认值：浏览器里手动切换主题后，选择会覆盖它并保存在 `localStorage`。取值无法识别时回落到 `auto`，即跟随操作系统。

语言偏好只在识别时生效：修改配置后，已有卡片需要重新识别或“全部重跑”才会应用新的偏好与复核结果。中英文写法同时出现时，能确定对应关系的字段会被替换成偏好语言并标为需复核；对应关系不唯一时保留原值，只追加复核原因。原文没有该字段的偏好语言写法时保持原值，也不会额外提示。

## WebUI 编辑

管理员与 `su` 可以在侧边栏的“应用配置”页面修改上表中的字段，操作步骤与生效时机见 [应用配置](../usage/webui-settings.md)。`su` 还可以修改 `web.mode`、`web.port` 与局域网广播，`admin` 对这些项只读。保存时直接写回 `config/app.yaml`，保留文件里的注释、键顺序与未知字段；局域网广播只存在于进程内存，不写入配置。`auth.login_*` 与 `web.trusted_proxies` 不在页面中，保存其他字段不会覆盖它们。

校验规则：

- `web.mode` 只能是 `local` 或 `proxy`。
- `web.port` 必须是 1 到 65535 的整数。
- `web.theme` 只能是 `light`、`dark` 或 `auto`。
- `prompts.language` 与 `extraction.preferred_language` 只能使用小写字母、数字、下划线与连字符，后者可以留空。
- `auth.session_ttl_hours` 必须是 1 到 720 的整数，`auth.cookie_name` 只能包含字母、数字、下划线、点与连字符。
- `upload.max_side` 必须是 0 到 6000 的整数，`upload.jpeg_quality` 必须在 0.4 到 1.0 之间。

保存成功后，提示词语言、字段语言偏好、上传压缩与新会话有效期立即生效；访问方式与端口需要重启服务。普通用户看不到配置入口，直接调用接口会返回 403。

## 加载规则

1. 启动时优先读取 `config/app.yaml`。
2. 运行时文件不存在时读取 `config/app.default.yaml`。
3. 默认文件也不存在时使用代码内置默认值。
4. `serve` 的 `--host` 与 `--port` 可以临时覆盖监听地址和端口；局域网广播在启动后由 `su` 在“应用配置”里开启。

程序不再读取 `.env`。旧版本升级请运行一次 `scripts/migrate_env_to_yaml.py`。

## 相关页面

- [Provider 配置](providers.md)；
- [应用配置](../usage/webui-settings.md)；
- [快速开始](../usage/quickstart.md)；
- [模型配置](../usage/webui-models.md)。
