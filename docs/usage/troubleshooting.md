# 常见问题

## 启动与环境

**网页打不开，或端口被占**

改 `config/app.yaml` 的 `web.port`，或临时换端口：

```powershell
python main.py serve --port 8800
```

默认只监听 `127.0.0.1`。改成 `0.0.0.0` 后，登录凭据会以明文经过网络，请配合 HTTPS 反向代理，或只在可信内网使用。

**启动时提示还没有初始化 su**

首次启动前执行一次：

```powershell
python main.py user init-su
```

按提示输入两次密码。初始化后 `data/auth.db` 会一直保留这个账号，后续启动不再需要执行。

**忘记密码，或登录被锁定**

用管理员账号重置：

```powershell
python main.py user reset-password 登录名
```

重置会注销该用户全部会话，并要求下次登录改密。连续输错 5 次会锁定该地址与用户名的组合，等待提示的秒数结束即可；重启服务也会清空内存里的锁定计数。

**依赖装完仍提示找不到模块**

确认用的是仓库内的虚拟环境：

```powershell
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
.\.venv\Scripts\python.exe main.py
```

**第一次 OCR 很慢**

OCR 模型在后台预热，第一张卡会慢几秒，之后恢复正常。

## 建卡与图片

**拖入第 3 张报错**

设计如此。一次只归档一张名片，最多 2 张图，多出来的请分两次拖。卡片已有 1 张图时，也只能再补 1 张。

**同一张图传两次会怎样**

图片按 SHA256 去重，命中 `data/index.json` 后不会新建卡片，会把已有卡片返回。

**传错图了**

打开卡片详情，点图片右上角的 **×** 删除，图片会移入 `data/trash/`，再补正确的图。只剩一张图时不能单独删，请删整张卡片后重建。

**删除的数据还能找回吗**

能。卡片与图片都移到 `data/trash/<sha前16>_<时间戳>/`，需要时手工搬回。程序不做物理删除。

## OCR 与识别

**OCR 认不出字**

- 换更清晰、无反光的照片。
- 在卡片详情点「重新识别」。
- 想对比关闭透视矫正的效果，可临时把 `config.ENABLE_RECTIFY` 设为 `False` 再重跑。

**识别结果不对**

多数是 prompt 或规则问题：

- 抽取规则与示例在 `config/prompts/zh/name_card.system.md`，用户消息模板在同目录的 `name_card.user.md`。
- 改 prompt 不需要手动升版本，缓存键包含 prompt 内容摘要，内容一变缓存自动失效。
- 改完重启服务即可生效。

**联系方式字段被模型改坏了**

不会。手机、座机、传真、邮箱、网址、微信全部由正则提取，LLM 不参与。LLM 只负责姓名、公司、部门、职位、地址和公司主营业务。

**语义字段为什么会被丢弃**

LLM 给出的语义字段必须能在 OCR 原文中找到依据，也就是 grounding。找不到依据的值会丢弃，并写进「复核原因」。地址判断更严，宣传语、航线、仓库地址等都会被排除或降级。

**想重跑某一张卡**

卡片详情里的「重新识别」会重识别图片并标记 `stale`，下次「识别字段」会重新调用 LLM。若这张卡已复核，需要先切回未复核。

## 批量与导出

**为什么有些卡没跑 LLM**

`batch` 默认增量，已 `done` 的卡直接复用。`collecting` 即待补图的卡会跳过，并在结尾提示数量。已复核的卡同样跳过。想让全部重跑用 `--force`，它也不会动已复核卡。

**新增字段后旧卡会重跑吗**

会。旧卡的 `entries` 缺少新字段时，会自动补跑一次。

**Excel 被占用**

程序会改写到带时间戳的文件，例如 `名片库_20261117_153000.xlsx`，并给出提示，不丢数据。关闭占用该文件的 Excel 后重新导出即可。

**旧 Excel 会丢吗**

每天第一次导出前会备份到 `output/archive/`，文件名带日期。

**「重复」列是什么意思**

跨卡片检测手机、邮箱、姓名加公司重复，只标记不删数据。座机不参与，因为同公司同事常共用总机。

## 模型与网络

**云端 429 限流**

在「模型配置」里降低该 Provider 的并发，或把最小间隔调大。持续 429 可以调整优先级，改用另一个 Provider 或本地模型：

```powershell
python main.py batch --provider local
```

**本地模型起不来**

看「模型配置」里本地条目的日志，或直接打开 `output/llama_server_<provider_id>.log`。常见原因：

- `llama-server` 路径不对，或没有加入 `PATH`。
- `model_path` 指向的 GGUF 不存在。
- 端口被占用，换一个端口。
- 模型加载超过 `start_timeout`。

项目启动时不会自动拉起 `llama-server`。可以在「模型配置」里手动启动，批量任务也会在 `autostart` 为真时按需启动。批量结束后服务继续运行，直到手动停止或应用退出。

**没有 Provider 时会怎样**

程序仍可启动、OCR、导出和跑规则批量。只会跳过 LLM 抽取。显式只用规则：

```powershell
python main.py batch --no-llm     # 全程不出网
```

**隐私边界**

图片与二维码解码始终在本机。只有点「识别字段」且使用云端 Provider 时，才会把 **OCR 文本**发给模型。`--no-llm` 或数据视图的「导出 Excel」全程不联网。

敏感名片建议把本地 llama.cpp 放在优先级第一位，或禁用所有云端 Provider。

## 应用配置

**保存后端口没有变化**

`web.host` 与 `web.port` 只在启动时读取，保存后需要重启服务。提示词语言、字段语言偏好与新登录会话的有效期立即生效。

**普通用户看不到「应用配置」**

这是预期行为。配置读写需要 `admin` 或 `su`；普通用户直接调用 `/api/settings/app` 会得到 403。管理员与 `su` 的侧边栏才会有入口。

**修改 Cookie 名称后被登出**

会话 cookie 按名称读取，改名后旧 cookie 不再匹配，所有浏览器都需要重新登录。

## 开发相关

**改了代码但行为没变**

WebUI 由 uvicorn 启动，改 Python 代码后需要重启进程；前端静态文件刷新浏览器即可。

**测试会不会动真实数据**

不会。`tests/conftest.py` 会把 `data/` 与 `output/` 重定向到临时目录。详见[测试](../development/testing.md)。

**格式化或 Lint 报错**

```powershell
python -m ruff format .
python -m ruff check .
```

规则与约定见[编码规范](../development/coding-conventions.md)。
