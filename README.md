# Name Card Studio 名片管理系统 (WebUI + OCR + 按需 LLM)

## 项目状态

本项目目前是 alpha 阶段的内部自用工具，最初为一次大规模名片整理任务而开发。当前面向几人到十几人的小团队、单机部署；登录、三级角色、用户管理、应用配置、按用户的销售标记与团队筛选均已就位，规则见[账号与权限](docs/usage/auth.md)。

本项目不是通用企业名片系统，暂不提供审计日志与细粒度数据权限。

## 项目背景

传统企业参加一次展会，常常能扫回来上千张名片。名片带回来以后大多堆在工位上、塞进抽屉里，真正需要时找不到，想整理又不知道从哪开始。

更常见的情况是流程本身就很低效：销售各自扫描手里的名片，扫完把原件转给下一个人，最后一位销售把剩下的直接扔进碎纸机。时间花了不少，重复劳动不少，很多名片从头到尾没人完整看过，客户性质也无从判断。

如果老板要求所有人把名片信息逐条录入 Excel，再从中挑出有价值的客户，工作量会成倍增加，登记质量还取决于每个人当天的耐心。

在网上搜索「名片管理系统」，结果大致是四类：

- 价格高昂的企业解决方案，常与客户沉淀系统、超重量级的上下游管理集成捆绑，中小团队既用不起也用不上。
- 大学课程作业，数量尤其多，但多数无法直接运行。
- 微信小程序，入口轻便，数据却留在平台侧，导出与迁移受限。
- 手机 App，数据导出困难，服务能维持多久也不确定。

## 本项目的优势

本项目面向的正是这些场景：一次展会回来的一千张名片，可以在一台普通电脑上完成归档、识别与筛选，数据始终由使用者掌握。

- **在作者的工作流中完整可用**：上传、本地 OCR、字段抽取、复核与导出 Excel 构成闭环，不是只做演示的代码。
- **自部署自托管**：服务跑在自己的机器上，不依赖厂商后台。
- **数据开放**：`meta.json` 是唯一数据源，Excel 只是视图，随时可以导出、迁移或二次开发。
- **不封闭 AI 资源**：云端 Provider 可自由增删与排序，也可以只用本地 llama.cpp 或纯规则；没有 Provider 时降级为规则结果，`--no-llm` 可全程不出网。
- **多重接口**：WebUI、命令行与 HTTP API 读写同一份数据，方便接进现有流程。

图片与二维码默认留在本机；只有启用云端 Provider 并主动点「识别字段」或详情页「重新识别」时，才会把 OCR 文本发给模型。

## 适用与不适用

| 场景 | 适合程度 | 说明 |
|---|---|---|
| 个人或小团队一次性整理大量名片 | 适合 | 本地 OCR、按需 LLM、Excel 导出 |
| 数据必须留在本机 | 适合 | 图片与二维码不出本机 |
| 需要多用户登录、权限与审计 | 部分适合 | 已有登录、三级角色与按用户的销售标记；暂不提供审计日志 |
| 需要厂商 SLA 或云端协作 | 不适合 | 自部署、按需维护 |

## 当前限制

- 默认「本机使用」模式只监听 `127.0.0.1`；局域网广播用 `python main.py serve --lan` 临时开启，跨机或公网访问需要自己配置 HTTPS 反向代理，登录凭据不应走明文网络。
- 必须单 worker 运行；任务表、批量占用与登录限流都在进程内存里，部署约束见[部署与并发](docs/usage/deployment.md)。
- 用户管理可通过命令行或 WebUI 完成；应用配置可由管理员在 WebUI 修改，也可直接编辑 `config/app.yaml`。
- `data/` 需要自行备份，`data/auth.db` 也在其中；Excel 不能反向恢复原图。
- OCR 与字段抽取质量取决于图片质量、Provider 与提示词。
- 0.x 阶段不承诺数据格式、HTTP 接口与配置的向后兼容。
- Windows 是主要开发与验证环境，Linux 与 macOS 未充分验证。

## 项目简介

以**网页归档**为核心入口：拖入 1~2 张名片照片，按首图 SHA256 建卡片目录，立即在本地做 OCR 并把文本落盘；平时不调用 LLM，只有点「识别字段」或在详情里重新识别时才抽取语义字段。内置左侧边栏与三个业务模块：「名片归档」负责上传、识别、字段编辑与复核，「数据视图」按公司、姓名与主营业务浏览数据并导出 Excel，「模型配置」管理云端 Provider 与本地 llama.cpp。管理员与 `su` 还会看到「用户管理」与「应用配置」。侧边栏导航带图标，默认收起为窄图标栏，点击左下角按钮展开。

整个流程分两条路径，互不阻塞：

1. 上传或补图后立即建目录 `data/cards/<首图SHA256>/`，对每张图做本地 OCR，再把多图文本去重合并。
2. 点「识别字段」时，对待识别的卡片批量调用 LLM，做 grounding 校验；单张卡也可以在详情里重新识别。再到数据视图点「导出 Excel」生成工作簿。

## 设计原则

- **一个目录 = 一张名片**，不区分正反，1~2 张图统一 OCR 后合并。
- **`meta.json` 是唯一数据源**，Excel 只是视图，随时可以重新生成。
- **联系方式用正则**：手机、座机、传真、邮箱、网址、微信由规则确定性提取，LLM 不覆盖。
- **语义字段要 grounding**：姓名、公司、部门、职位、地址必须能在 OCR 原文找到依据，找不到就丢弃并标记复核。
- **图片和二维码不出本机**：只有 OCR 文本会发给云端模型，微信二维码在本地按链接重新生成。
- **跟进状态与识别结果分离**：性质是卡片级单值，微信联系状态按用户独立，重跑识别不会覆盖。

## 快速开始

```powershell
python -m venv .venv
.\.venv\Scripts\Activate.ps1  # macOS / Linux 用 source .venv/bin/activate
python -m pip install -r requirements.txt
python main.py user init-su   # 首次启动前设置管理员 su 的密码
python main.py
```

首次启动会生成 `config/app.yaml` 与 `config/providers.yaml`。在「模型配置」里添加 Provider，或直接编辑 `config/providers.yaml`。旧版本升级运行一次 `python scripts/migrate_env_to_yaml.py`。

`python main.py user create 登录名` 可以添加普通用户，`python main.py user list` 查看全部账号，细节见[命令行](docs/usage/cli.md#用户与登录)。

`python` 是简写，指 `.venv` 内的解释器；没激活虚拟环境时换成 `.\.venv\Scripts\python.exe`，细节见[快速开始](docs/usage/quickstart.md)。

默认打开 <http://127.0.0.1:8765/>，未登录时先进入登录页；登录后的交互式 API 文档在 <http://127.0.0.1:8765/api/docs>。

## 常用命令

```powershell
python main.py                         # 启动 WebUI，默认行为
python main.py serve --port 8800       # 指定端口
python main.py batch                   # 批量识别并导出，增量
python main.py batch --force           # 全部重跑 LLM
python main.py batch --provider local  # 用指定 Provider 跑这一批
python main.py export                  # 只导出 Excel
python main.py migrate                 # 把 input/ 里的旧照片导入卡片库
python main.py user init-su            # 初始化管理员 su
python main.py user create alice       # 创建普通用户
python main.py user list               # 查看所有用户
python main.py user reset-password bob # 重置密码并强制下次改密
```

## 版本与更新

当前处于 `0.x` alpha 阶段，版本号遵循 PEP 440；用户可见变更记录在 [CHANGELOG.md](CHANGELOG.md)，提交与发布流程见[Git 与发布](docs/development/git-workflow.md)。

## 许可与贡献

许可证与贡献方式尚未确定；在确定前，本项目不接受外部 PR。确定后会补充 `LICENSE` 与 `CONTRIBUTING.md`。

## 第三方资源

| 资源 | 用途 | 许可证 |
|---|---|---|
| Lucide Icons | 侧边栏图标，内联在 `web/index.html` | ISC，见 [web/icons/LICENSE.txt](web/icons/LICENSE.txt) |

## 文档

完整文档见 `docs/`，本地预览：

```powershell
python -m mkdocs serve
```

| 主题 | 位置 |
|---|---|
| 快速开始 | [docs/usage/quickstart.md](docs/usage/quickstart.md) |
| 模块 | [docs/usage/modules.md](docs/usage/modules.md) |
| 账号与权限 | [docs/usage/auth.md](docs/usage/auth.md) |
| WebUI 概览 | [docs/usage/webui.md](docs/usage/webui.md) |
| 名片归档 | [docs/usage/webui-archive.md](docs/usage/webui-archive.md) |
| 数据视图 | [docs/usage/webui-data-view.md](docs/usage/webui-data-view.md) |
| 模型配置 | [docs/usage/webui-models.md](docs/usage/webui-models.md) |
| 用户管理 | [docs/usage/webui-users.md](docs/usage/webui-users.md) |
| 应用配置 | [docs/usage/webui-settings.md](docs/usage/webui-settings.md) |
| 命令行 | [docs/usage/cli.md](docs/usage/cli.md) |
| 部署与并发 | [docs/usage/deployment.md](docs/usage/deployment.md) |
| 业务逻辑 | [docs/business/index.md](docs/business/index.md) |
| 数据格式 | [docs/reference/data-format.md](docs/reference/data-format.md) |
| Provider 配置 | [docs/reference/providers.md](docs/reference/providers.md) |
| 全局配置 | [docs/reference/app-config.md](docs/reference/app-config.md) |
| 关于开发文档 | [docs/development/about-docs.md](docs/development/about-docs.md) |
| 架构与数据流 | [docs/development/architecture.md](docs/development/architecture.md) |
| 编码规范 | [docs/development/coding-conventions.md](docs/development/coding-conventions.md) |
| Git 与发布 | [docs/development/git-workflow.md](docs/development/git-workflow.md) |
| 更新日志 | [CHANGELOG.md](CHANGELOG.md) |
| Docstring 示例 | [docs/development/docstring-guide.md](docs/development/docstring-guide.md) |
| 文档工作流 | [docs/development/docs-workflow.md](docs/development/docs-workflow.md) |
| 待办 | [docs/development/todo.md](docs/development/todo.md) |
| 测试 | [docs/development/testing.md](docs/development/testing.md) |
| API 参考 | [docs/development/api-reference.md](docs/development/api-reference.md) |
| 常见问题 | [docs/usage/troubleshooting.md](docs/usage/troubleshooting.md) |

## 目录

| 路径 | 职责 |
|---|---|
| `main.py` | 入口，分发 serve、batch、export、migrate |
| `src/config.py` | 路径、字段、阈值与 `config/app.yaml` 加载 |
| `src/version.py` | 从 `pyproject.toml` 读取版本 |
| `src/messages.py` | 后端用户可见提示 |
| `src/cli.py` | 子命令实现 |
| `src/auth/` | 账号、scrypt 密码哈希、SQLite 会话与角色判断 |
| `src/core/` | 异常、状态、ID、时间、文件、文本与二维码生成工具 |
| `src/storage/` | 卡片库，含 `meta.json`、索引、缩略图、回收站 |
| `src/pipeline/` | 预处理、OCR、二维码、规则抽取、合并 |
| `src/providers/` | YAML 配置、加密、优先级选择与模板 |
| `src/llm/` | Provider 调用、缓存与本地 llama.cpp 管理 |
| `src/services/` | 业务编排，含 OCR、批量抽取、迁移与应用配置读写 |
| `src/export/` | Excel 样式、重复检测、行写入 |
| `src/exporter.py` | Excel 导出入口 |
| `src/web/` | FastAPI 应用、任务队列、路由、任务归属与数据视图接口 |
| `web/` | 前端静态文件，含归档、数据视图、模型配置、用户管理与应用配置 |
| `config/*.default.yaml` | 全局与 Provider 默认配置 |
| `config/providers.example.yaml` | Provider 完整注释模板 |
| `config/prompts/` | LLM 提示词，按语言分目录 |
| `tests/` | pytest 测试 |
| `docs/` | MkDocs 文档源 |
| `docs/development/git-workflow.md` | Git 初始化、版本与发布流程 |
| `CHANGELOG.md` | 用户可见变更与版本记录 |
| `data/` | 运行时卡片库，不进版本库 |

开发约定见 [AGENTS.md](AGENTS.md)，规范正文见[编码规范](docs/development/coding-conventions.md)，Git 流程见[Git 与发布](docs/development/git-workflow.md)。
