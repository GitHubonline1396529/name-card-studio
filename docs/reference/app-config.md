# 全局配置

全局配置位于 `config/app.yaml`。首次运行会把 `config/app.default.yaml` 复制成 `config/app.yaml`，之后只修改运行时文件即可。

## 字段

| 字段 | 默认值 | 说明 |
|---|---|---|
| `web.host` | `127.0.0.1` | WebUI 监听地址 |
| `web.port` | `8765` | WebUI 端口 |
| `web.auto_open` | `true` | 启动时是否自动打开浏览器 |
| `web.theme` | `auto` | 默认主题，可选 `light`、`dark` 或 `auto`；浏览器里手动切换后以本地选择为准 |
| `prompts.language` | `zh` | 提示词目录名，对应 `config/prompts/<language>/` |
| `extraction.preferred_language` | `zh` | 字段语言偏好，同一字段有中英文写法时优先输出该语言；留空跟随 `prompts.language` |
| `auth.session_ttl_hours` | `12` | 登录有效期（小时），范围 1 到 720；过期后需要重新登录 |
| `auth.cookie_name` | `nco_session` | 浏览器保存 session 的 cookie 名称 |

示例：

```yaml
web:
  host: 127.0.0.1
  port: 8765
  auto_open: true
  theme: auto

prompts:
  language: zh

extraction:
  preferred_language: zh

auth:
  session_ttl_hours: 12
  cookie_name: nco_session
```

`auth.session_ttl_hours` 在读取时会被限制在 1 到 720 之间，非法值回落到 12。`auth.cookie_name` 为空时回落到 `nco_session`。登录相关配置只在启动时读取，修改后需要重启服务。

`extraction.preferred_language` 目前支持 `zh` 与 `en`。取值无法识别时会关闭字段语言校验，并在日志里提示一次。

`web.theme` 只提供安装级默认值：浏览器里手动切换主题后，选择会覆盖它并保存在 `localStorage`。取值无法识别时回落到 `auto`，即跟随操作系统。

语言偏好只在识别时生效：修改配置后，已有卡片需要重新识别或「全部重跑」才会应用新的偏好与复核结果。中英文写法同时出现时，能确定对应关系的字段会被替换成偏好语言并标为需复核；对应关系不唯一时保留原值，只追加复核原因。原文没有该字段的偏好语言写法时保持原值，也不会额外提示。

## 加载规则

1. 启动时优先读取 `config/app.yaml`。
2. 运行时文件不存在时读取 `config/app.default.yaml`。
3. 默认文件也不存在时使用代码内置默认值。
4. `python main.py serve --host` 与 `--port` 可以临时覆盖监听地址和端口。

程序不再读取 `.env`。旧版本升级请运行一次 `scripts/migrate_env_to_yaml.py`。

## 相关页面

- [Provider 配置](providers.md)
- [快速开始](../usage/quickstart.md)
- [模型配置](../usage/webui-models.md)
