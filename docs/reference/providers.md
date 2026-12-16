# Provider 配置

Provider 配置位于 `config/providers.yaml`。首次运行会把 `config/providers.default.yaml` 复制成运行时文件；完整模板见 `config/providers.example.yaml`。

`config/providers.default.yaml` 与 `config/providers.example.yaml` 的注释使用英文；字段含义、重复检查与迁移说明以本页中文说明为准。

数组顺序就是优先级：越靠前越优先，不可用时自动跳过。WebUI 的「模型配置」页可以增删改、排序、加密密钥和启停本地 llama.cpp。

## 通用字段

| 字段 | 必填 | 说明 |
|---|---|---|
| `id` | 是 | 稳定标识，创建后不要修改；用于缓存和 `meta.json` |
| `name` | 是 | 展示名称，可以随时修改 |
| `type` | 是 | `openai` 或 `llama_cpp` |
| `enabled` | 否 | 是否参与自动选择，默认 `true` |
| `model` | 云端必填 | 请求使用的模型名 |
| `concurrency` | 否 | 并发请求数 |
| `timeout` | 否 | 单请求超时秒数 |
| `max_retries` | 否 | 限流或临时错误的额外重试次数 |
| `min_interval` | 否 | 两次请求的最小间隔秒数 |
| `max_tokens` | 否 | 单次生成上限 |
| `json_schema` | 否 | 是否使用严格 JSON Schema，不支持时自动降级 |
| `extra_body` | 否 | 厂商特殊请求字段，400 时自动去掉后重试一次 |

## OpenAI 兼容条目

| 字段 | 说明 |
|---|---|
| `base_url` | 接口地址，通常以 `/v1` 结尾 |
| `api_key` | 明文 API Key |
| `api_key_enc` | 加密后的 API Key，与 `api_key` 二选一 |
| `key_hint` | 掩码提示，只用于展示 |
| `key_fingerprint` | API Key 的 SHA256 前缀，只用于查重，不对外返回 |

```yaml
version: 1
providers:
  - id: deepseek
    name: DeepSeek
    type: openai
    enabled: true
    base_url: https://api.deepseek.com/v1
    api_key: "sk-你的key"
    model: deepseek-chat
    concurrency: 2
    timeout: 90
    max_retries: 2
    min_interval: 0.2
    max_tokens: 800
    json_schema: false
    extra_body: {}
```

## 本地 llama.cpp 条目

| 字段 | 说明 |
|---|---|
| `exe` | `llama-server` 可执行文件名；未加入 PATH 时写绝对路径 |
| `model_path` | GGUF 文件路径，推荐相对项目根目录，例如 `models/xxx.gguf` |
| `host` / `port` | 本地服务监听地址 |
| `ctx` | 上下文长度 |
| `threads` | CPU 线程数 |
| `ngl` | GPU 层数，`0` 表示纯 CPU |
| `autostart` | 批量任务是否允许自动拉起 |
| `start_on_boot` | 应用启动时是否自动唤起本地服务，默认 `false` |
| `stop_on_exit` | 应用退出时是否停止本程序启动的进程 |
| `start_timeout` | 等待模型加载的超时秒数 |
| `extra_args` | 追加到命令行的参数列表 |

```yaml
  - id: local
    name: 本地 llama.cpp
    type: llama_cpp
    enabled: false
    exe: llama-server
    model_path: models/qwen3-4b.gguf
    host: 127.0.0.1
    port: 18080
    ctx: 4096
    threads: 8
    ngl: 99
    autostart: true
    start_on_boot: false
    stop_on_exit: true
    start_timeout: 180
    extra_args: []
```

没有安装 `llama-server` 或没有模型文件时，项目仍可正常启动、OCR、导出和跑规则批量。

模型放在项目 `models/` 下时，WebUI 列表、状态提示和接口响应都只显示相对路径，例如 `models/Qwen3-4B-Instruct-2507/xxx.gguf`。外挂目录仍可填写绝对路径，但会在管理员视图中出现，部署成网站服务前建议统一收进 `models/`。

## 优先级与探测

自动选择按数组顺序遍历启用的条目。云端条目检查 Key 后请求 `/models`；本地条目检查 `/health`、可执行文件和模型文件。全部不可用时批量任务降级为规则结果。

实际抽取时，HTTP 402，或 429/400/404/422 响应体表明余额不足、额度耗尽、鉴权失败、模型不存在时，会归类为 Provider 级致命错误，不按 `max_retries` 重试。自动模式停止当前 Provider 的后续派发并切换到下一候选，只重跑未成功的卡片；显式指定的 Provider 不切换，直接显示具体原因。普通 429 与临时错误仍按 `max_retries` 重试。

`/models` 不生成 Token，但部分服务会计入请求次数。批量自动选择只做这种免费探测；WebUI 的「测试连接」与 `/api/providers/test-all` 会额外发送一次 `max_tokens` 为 1 的最小对话请求，验证模型可调用并提前发现余额不足等问题。

## 加密

API Key 可以加密保存。主密钥优先来自系统钥匙串，其次来自用户配置目录的 `master.key`；也支持 `NAME_CARD_MASTER_KEY` 环境变量。

加密后 WebUI 和 API 都不会返回原文。配置复制到另一台机器通常无法解密，需要重新输入 Key。确认迁移成功后再删除旧 `.env` 备份。

## 重复检查

WebUI 保存时会检查三类冲突：

| 范围 | 判定 |
|---|---|
| 名称 | 忽略大小写必须唯一，任何类型都适用 |
| 云端 | 规范化后的 `base_url`、`model` 与 API Key 指纹全部相同 |
| 本地 | `host`、`port` 与 `model_path` 全部相同 |

`base_url` 规范化会统一大小写、去掉尾部 `/` 和默认端口。API Key 通过 SHA256 指纹比较，不会为了让用户确认而解密或展示原文。同一接口搭配不同模型、不同 Key 或不同参数都允许保存。

手工编辑 YAML 不受此检查约束，但 WebUI 下次保存该条目时会重新校验。

## 从旧 `.env` 迁移

```powershell
python scripts/migrate_env_to_yaml.py --dry-run
python scripts/migrate_env_to_yaml.py
```

脚本会生成 `config/app.yaml` 和 `config/providers.yaml`，备份并删除 `.env`。默认优先加密 API Key，加 `--plaintext` 可以强制明文。
