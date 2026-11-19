# 应用配置

侧边栏的「应用配置」用于在页面里修改监听地址、主题、提示词语言与会话参数。只有 `admin` 与 `su` 能看到入口；普通用户直接调用 `/api/settings/app` 会得到 403。

本页只讲怎么改。每个字段的含义、默认值与完整 YAML 示例见[全局配置](../reference/app-config.md)。

## 可修改项

| 分组 | 字段 | 说明 |
|---|---|---|
| Web | `web.host` | 监听地址，`127.0.0.1` 只允许本机 |
| Web | `web.port` | 监听端口，1 到 65535 |
| Web | `web.auto_open` | 启动时是否自动打开浏览器 |
| Web | `web.theme` | 默认主题，`auto`、`light` 或 `dark` |
| 提示词 | `prompts.language` | 提示词目录名，对应 `config/prompts/<language>/` |
| 提示词 | `extraction.preferred_language` | 字段语言偏好，可留空跟随提示词语言 |
| 认证 | `auth.session_ttl_hours` | 登录有效期，1 到 720 小时 |
| 认证 | `auth.cookie_name` | 会话 cookie 名称 |

## 保存与校验

保存时通过 `PUT /api/settings/app` 写回 `config/app.yaml`，用 ruamel round-trip 保留文件里的注释、键顺序与未知字段。页面只提交上表中的已知字段，校验规则如下：

- `web.host` 不能为空，`web.port` 必须是 1 到 65535 的整数。
- `web.theme` 只能是 `auto`、`light` 或 `dark`。
- `prompts.language` 与 `extraction.preferred_language` 只允许小写字母、数字、下划线与连字符，后者可以留空。
- `auth.session_ttl_hours` 必须是 1 到 720 的整数。
- `auth.cookie_name` 只允许字母、数字、下划线、点与连字符，且不能为空。

任一字段不合法时整次保存失败，页面提示错误，磁盘上的配置不变。

## 生效时机

| 改动 | 生效时间 |
|---|---|
| 提示词语言、字段语言偏好 | 立即作用于新的识别任务；已有卡片需要重新识别或「全部重跑」 |
| 会话有效期 | 对之后创建的会话生效，已登录的会话保持原有过期时间 |
| 监听地址、端口、自动打开 | 需要重启服务 |
| Cookie 名称 | 改完当前浏览器立即失去会话，需要重新登录 |
| 默认主题 | 只影响没有手动切换过主题的浏览器 |

直接编辑 `config/app.yaml` 同样有效，但需要重启服务才会重新加载；修改前建议先停掉正在运行的批量任务。

## 与全局配置的分工

- 本页：在 WebUI 里怎么改、保存后什么时候生效。
- [全局配置](../reference/app-config.md)：每个字段的含义、默认值、加载顺序与 YAML 示例。

配置写坏导致服务起不来时，可以停掉服务，用 `config/app.default.yaml` 覆盖 `config/app.yaml`，再重新设置。

## 相关页面

- [账号与权限](auth.md)：会话、Cookie 与角色规则。
- [用户管理](webui-users.md)：账号创建与重置密码。
- [部署与并发](deployment.md)：监听地址、反向代理与重启方式。
- [常见问题](troubleshooting.md)：保存后端口没有变化、改名后被登出。
