# Name Card Studio

[![CI](https://github.com/GitHubonline1396529/name-card-studio/actions/workflows/ci.yml/badge.svg)](https://github.com/GitHubonline1396529/name-card-studio/actions/workflows/ci.yml)
[![Docs](https://github.com/GitHubonline1396529/name-card-studio/actions/workflows/docs.yml/badge.svg)](https://GitHubonline1396529.github.io/name-card-studio/)
[![License: MIT](https://img.shields.io/badge/license-MIT-blue.svg)](LICENSE)
[![Python 3.11+](https://img.shields.io/badge/python-3.11%2B-blue.svg)](pyproject.toml)

自托管的本地名片归档工具：WebUI 上传、本地 OCR、按需 LLM 字段抽取、人工复核与 Excel 导出。原图与二维码留在本机，数据以 `meta.json` 为准，不依赖厂商后台。

**本项目不是什么大学生的课程作业，而是一个作者自己真实在使用的工具，目前已经通过了部分实际使用场景的认证。**

## 项目状态

当前为 beta 阶段，面向几人到十几人的小团队、单机部署。登录、三级角色、用户管理、应用配置、按用户的销售标记与团队筛选均已就位，规则见 [账号与权限](docs/usage/auth.md)。

本项目按“可信团队、单机运行”设计，不是通用企业名片系统，暂不提供审计日志与细粒度数据权限。接口、数据格式与配置在 0.x 阶段仍可能变化。

## 为什么做这个

开发本项目的开端是老板扔给了我四千多张名片，让我把这些名片整理在一张表单上，并标注每个客户归属于哪个销售员。由于公司业务的急迫性我必须在一个星期之内完成这些工作。于是我自己开发了这个项目。

传统企业参加一次展会，常常能扫回来上千张名片。名片带回来以后大多堆在工位上、塞进抽屉里，真正需要时找不到，想整理又不知道从哪开始。

更常见的情况是流程本身就很低效：销售各自扫描手里的名片，扫完把原件转给下一个人，最后一位销售把剩下的直接扔进碎纸机。时间花了不少，重复劳动不少，很多名片从头到尾没人完整看过，客户性质也无从判断。

如果老板要求所有人把名片信息逐条录入 Excel，再从中挑出有价值的客户，工作量会成倍增加，登记质量还取决于每个人当天的耐心。

在网上搜索“名片管理系统”，结果大致是四类：

- 价格高昂的企业解决方案，常与客户沉淀系统、超重量级的上下游管理集成捆绑，中小团队既用不起也用不上。
- 大学课程作业，数量尤其多，但多数无法直接运行。
- 微信小程序，入口轻便，数据却留在平台侧，导出与迁移受限。
- 手机 App，数据导出困难，服务能维持多久也不确定。

Name Card Studio 面向的正是这些场景：一次展会回来的一千张名片，可以在一台普通电脑上完成归档、识别与筛选，数据始终由使用者掌握。

## 特性

- **完整闭环**：上传、批量识别、人工复核、筛选与 Excel 导出都在同一个 WebUI 里完成。
- **本地优先**：OCR 在本地运行；图片与二维码不出本机，只有 OCR 文本会在启用云端 Provider 时发给模型。
- **按需调用模型**：平时不调用 LLM；点“批量识别”或单卡“识别”时才抽取语义字段，没有 Provider 时降级为规则结果，`batch --no-llm` 可全程不出网。
- **规则优先**：手机、座机、传真、邮箱、网址、微信由正则确定性提取，LLM 不覆盖。
- **可校验的字段**：姓名、公司、部门、职位、地址必须在 OCR 原文中找到依据，找不到就丢弃并标记复核。
- **数据开放**：一个目录一张名片，`meta.json` 是唯一数据源；Excel 只是视图，可随时重新生成。
- **多种入口**：WebUI、命令行与 HTTP API 读写同一份数据，便于接进现有流程。
- **团队功能**：三级角色、按用户独立的微信联系状态、合作业务员、上传者与复核员记录、重复检测与删除归属。

## 工作流程

1. 拖入 1~2 张名片照片。系统按首图 SHA256 建卡片目录并保存图片，此时卡片显示“未识别”，不会立即调用模型。
2. 点“批量识别”。本地 OCR 合并多图文本并落盘，再按需调用 LLM 抽取语义字段；单张卡也可以在详情里点“识别”或“重新识别”。
3. 在“数据视图”复核、筛选并按公司、姓名或主营业务浏览，指派合作业务员，最后导出 Excel。

上传与识别互不阻塞。OCR 失败的卡片会保留文本与错误状态，下次批量识别自动重试。

## 隐私边界

- 原图、缩略图、二维码与 `auth.db` 都在本机 `data/` 下。
- 使用云端 Provider 时，只有 OCR 文本会发给该 Provider；图片不会上传。
- Provider 密钥加密后写入 `config/providers.yaml`，主密钥保存在系统钥匙串或本地 `master.key`。
- 微信二维码不保存解码结果，而是按链接在本地重新生成。
- `data/` 需要自行备份。不要把它提交到 Git，也不要与不可信的人共享。

## 快速开始

需要 Python 3.11 及以上；CPU、内存与磁盘要求见 [主机性能需求](docs/usage/deployment.md#主机性能需求)。

```powershell
python -m venv .venv
.\.venv\Scripts\Activate.ps1  # macOS / Linux 用 source .venv/bin/activate
python -m pip install -r requirements.txt
python main.py user init-su   # 首次启动前设置管理员 su 的密码
python main.py
```

首次启动会生成 `config/app.yaml` 与 `config/providers.yaml`。在“模型配置”里添加 Provider，或直接编辑 `config/providers.yaml`。模板注释为英文；字段中文说明见 [全局配置](docs/reference/app-config.md) 与 [Provider 配置](docs/reference/providers.md)。旧版本升级先运行一次 `python scripts/migrate_env_to_yaml.py`。

`python` 是简写，指 `.venv` 内的解释器；未激活虚拟环境时换成 `.\.venv\Scripts\python.exe`，细节见 [快速开始](docs/usage/quickstart.md)。

默认打开 <http://127.0.0.1:8765/>，未登录时先进入登录页；登录后的交互式 API 文档在 <http://127.0.0.1:8765/api/docs>。

## 常用命令

```powershell
python main.py                         # 启动 WebUI，默认拒绝局域网请求
python main.py serve --port 8800       # 指定端口
python main.py batch                   # 批量识别并导出，增量
python main.py batch --force           # 全部重跑 LLM
python main.py batch --no-llm          # 只用规则，不调用任何模型
python main.py batch --provider local  # 用指定 Provider 跑这一批
python main.py export                  # 只导出 Excel
python main.py migrate                 # 把 input/ 里的旧照片导入卡片库
python main.py user init-su            # 初始化管理员 su
python main.py user create alice       # 创建普通用户
python main.py user list               # 查看所有用户
python main.py user reset-password bob # 重置密码并强制下次改密
```

## 适用与不适用

| 场景 | 适合程度 | 说明 |
|---|---|---|
| 个人或小团队一次性整理大量名片 | 适合 | 本地 OCR、按需 LLM、人工复核、Excel 导出 |
| 数据必须留在本机 | 适合 | 图片与二维码不出本机 |
| 需要多用户登录、角色与归属 | 适合 | 已有三级角色、按用户标记与上传者记录 |
| 需要审计日志或细粒度数据权限 | 暂不适合 | 尚未实现 |
| 需要厂商 SLA、云端协作或公网多租户 | 不适合 | 自部署、单机、按需维护 |

## 当前限制

- “本机使用”模式会监听所有网卡，但局域网广播默认关闭；需要手机或同事访问时，在运行服务的电脑上以 `su` 登录，到“应用配置”里开启。跨机或公网访问需自行配置 HTTPS 反向代理，登录凭据不应走明文网络。
- 必须单 worker 运行；任务表、批量占用与登录限流都在进程内存里，部署约束见 [部署与并发](docs/usage/deployment.md)。
- `data/` 与 `data/auth.db` 需要自行备份；Excel 不能反向恢复原图。
- OCR 与字段抽取质量取决于图片质量、Provider 与提示词。
- Windows 是主要开发与验证环境；Linux 与 macOS 未充分验证。
- 0.x 阶段不承诺数据格式、HTTP 接口与配置的向后兼容，升级前先看 `CHANGELOG.md`。

## 部署与更新

生产环境建议直接从发布标签检出，并只执行 `git pull --ff-only`；开发在独立 worktree 的短分支上进行，通过 PR 合并回 `main`。完整步骤、依赖升级、数据迁移与回滚见 [部署与并发](docs/usage/deployment.md)。

## 文档

完整文档：[https://GitHubonline1396529.github.io/name-card-studio/](https://GitHubonline1396529.github.io/name-card-studio/)

本地预览：

```powershell
python -m mkdocs serve
```

| 主题 | 位置 |
|---|---|
| 快速开始 | [docs/usage/quickstart.md](docs/usage/quickstart.md) |
| 模块与工作流 | [docs/usage/modules.md](docs/usage/modules.md) |
| 账号与权限 | [docs/usage/auth.md](docs/usage/auth.md) |
| 名片归档 | [docs/usage/webui-archive.md](docs/usage/webui-archive.md) |
| 数据视图 | [docs/usage/webui-data-view.md](docs/usage/webui-data-view.md) |
| 模型配置 | [docs/usage/webui-models.md](docs/usage/webui-models.md) |
| 应用配置 | [docs/usage/webui-settings.md](docs/usage/webui-settings.md) |
| 命令行 | [docs/usage/cli.md](docs/usage/cli.md) |
| 部署与并发 | [docs/usage/deployment.md](docs/usage/deployment.md) |
| 数据格式 | [docs/reference/data-format.md](docs/reference/data-format.md) |
| Provider 配置 | [docs/reference/providers.md](docs/reference/providers.md) |
| 全局配置 | [docs/reference/app-config.md](docs/reference/app-config.md) |
| 常见问题 | [docs/usage/troubleshooting.md](docs/usage/troubleshooting.md) |
| 架构与数据流 | [docs/development/architecture.md](docs/development/architecture.md) |
| 编码规范 | [docs/development/coding-conventions.md](docs/development/coding-conventions.md) |
| Python 规范 | [docs/development/python-style.md](docs/development/python-style.md) |
| 前端规范 | [docs/development/frontend-style.md](docs/development/frontend-style.md) |
| Markdown 规范 | [docs/development/markdown-style.md](docs/development/markdown-style.md) |
| 仓库文件与配置 | [docs/development/repository-files.md](docs/development/repository-files.md) |
| 安全与路径脱敏 | [docs/development/security.md](docs/development/security.md) |
| Git 与发布 | [docs/development/git-workflow.md](docs/development/git-workflow.md) |
| 更新日志 | [CHANGELOG.md](CHANGELOG.md) |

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
| `src/web/` | FastAPI 应用、任务队列、路由与数据视图接口 |
| `web/` | 前端静态文件，含归档、数据视图、模型配置、用户管理与应用配置 |
| `tests/web/` | Vitest 前端单元测试 |
| `package.json` | 前端 lint、格式化与测试工具链，仅用于开发与 CI |
| `config/*.default.yaml` | 全局与 Provider 默认配置 |
| `config/providers.example.yaml` | Provider 完整注释模板 |
| `config/prompts/` | LLM 提示词，按语言分目录 |
| `tests/` | pytest 测试与合成名片生成器 |
| `docs/` | MkDocs 文档源 |
| `LICENSE` | MIT 许可证 |
| `SECURITY.md` | 漏洞报告与部署边界 |
| `CHANGELOG.md` | 用户可见变更与版本记录 |
| `data/` | 运行时卡片库，不进版本库 |

## 贡献与安全

欢迎提 issue 与 PR。开始前请读 [贡献指南](CONTRIBUTING.md) 与 [编码规范](docs/development/coding-conventions.md)；修改 WebUI 时再读 [前端规范](docs/development/frontend-style.md)。较大的改动请先开 issue 讨论方向。

安全问题不要公开提 issue，请按 [安全策略](SECURITY.md) 通过 GitHub Security Advisories 私下报告。

## 许可证

本项目使用 [MIT License](LICENSE)，Copyright (c) 2026 GitHubonline1396529。

## 第三方资源

| 资源 | 用途 | 许可证 |
|---|---|---|
| Lucide Icons | 侧边栏图标，内联在 `web/index.html` | ISC，见 [web/icons/LICENSE.txt](web/icons/LICENSE.txt) |
