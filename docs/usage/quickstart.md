# 快速开始

本页只做一件事：从零把项目跑起来。功能细节看 [模块](modules.md)、[WebUI 概览](webui.md) 与 [命令行](cli.md)。

## 前置条件

| 项目 | 要求 |
|---|---|
| Python | 3.11 或更高，可用 `python --version` 自查 |
| 硬件 | 2 核 CPU 与 2 GB 可用内存起，4 核 / 4 GB 更稳；详见 [主机性能需求](deployment.md#主机性能需求) |
| 网络 | 首次安装依赖需要联网，OCR 模型随 wheel 一起下载 |
| 磁盘 | 预留约 2 GB，用于依赖、模型与卡片库；本地模型与名片库另计 |

依赖分两份：`requirements.txt` 是运行时依赖，包含 RapidOCR 与 onnxruntime 做本地 OCR、FastAPI 与 uvicorn 提供 WebUI、openpyxl 生成 Excel、qrcode 在数据视图里按微信链接生成二维码；`requirements-dev.txt` 在其基础上追加 pytest、ruff 与 MkDocs，只在跑测试或构建文档时需要。

## 创建虚拟环境

在仓库根目录执行如下命令创建一个虚拟环境：

```powershell
python -m venv .venv
```

虚拟环境目录 `.venv/` 不进版本库，删掉重建即可。项目配置统一放在 `config/`，不需要创建 `.env`。

## 激活虚拟环境

激活后 `python` 与 `pip` 指向 `.venv` 内的解释器，命令可以写短形式。各平台命令不同：

| 平台 | 激活命令 |
|---|---|
| Windows PowerShell | `.\.venv\Scripts\Activate.ps1` |
| Windows CMD | `.venv\Scripts\activate.bat` |
| macOS / Linux | `source .venv/bin/activate` |

退出虚拟环境用 `deactivate`。

!!! tip "为什么要激活"
    激活的本质是把 `.venv` 的 `Scripts` 或 `bin` 目录放到 `PATH` 最前面。这样 `python`、`pip` 与后续安装的命令行工具都会命中虚拟环境，不必每条命令都写长路径。

    如果选择不激活虚拟环境直接用完整的解释器路径运行项目，则以下所有 `python` 都应写作 `.\.venv\Scripts\python`。

!!! warning "PowerShell 禁止运行脚本"
    首次执行可能被策略拦下，在当前窗口内临时放行即可：

    ```powershell
    Set-ExecutionPolicy -Scope Process -ExecutionPolicy Bypass
    ```

    该设置仅对当前会话生效，关闭窗口即失效，不会改动系统全局策略。

## 安装依赖

使用如下的命令安装依赖项。

```powershell
python -m pip install -r requirements.txt
```

路径写法同理：PowerShell 接受正斜杠，`config/prompts/zh` 这种写法在 Windows 上不必改成反斜杠。

需要跑测试或构建文档时，改装开发依赖：

```powershell
python -m pip install -r requirements-dev.txt
```

## 配置

首次启动会在 `config/` 下生成 `app.yaml` 和 `providers.yaml`。打开 WebUI 的“模型配置”，添加云端 Provider 或启用本地 llama.cpp。

也可以直接编辑 `config/providers.yaml`，字段说明见 [Provider 配置](../reference/providers.md)。全局端口、提示词语言等设置见 [全局配置](../reference/app-config.md)；管理员也可以在 WebUI 的“应用配置”里修改，操作见 [应用配置](webui-settings.md)。

从旧版本升级时，运行一次迁移脚本：

```powershell
python scripts/migrate_env_to_yaml.py --dry-run
python scripts/migrate_env_to_yaml.py
```

没有 Provider 也能启动，批量任务会降级为规则结果；只想用规则、全程不出网时加 `--no-llm`。

!!! tip "不同的迁移脚本"
    需要根据具体的迁移批次运行特定的迁移脚本，这主要取决于您的数据是从哪个版本迁移到哪个版本。对于特定的数据迁移需求请在项目的 [Issues](https://github.com/GitHubonline1396529/name-card-studio/issues) 页面中进行反馈。

## 初始化管理员

首次启动前必须先设置唯一的管理员 `su`，否则 `serve` 会拒绝启动：

```powershell
python main.py user init-su
```

按提示输入两次密码，至少 8 位。之后可以用 `python main.py user create 登录名` 添加普通用户，细节见 [命令行](cli.md#用户与登录)。

账号保存在 `data/auth.db`，与卡片库一起备份。忘记 `su` 密码时，用 `python main.py user reset-password su` 重置；重置会注销该用户全部会话，并要求下次登录改密。

## 启动

使用如下的命令启动项目：

```powershell
python main.py
```

默认是“本机使用”模式，监听所有网卡并自动打开 <http://127.0.0.1:8765/>，未登录时先进入登录页。未开启局域网广播前，非本机请求在进入登录页之前就会得到 403；需要手机或同事访问时，以 `su` 登录后在“应用配置”里点“开启广播”。登录后的 Swagger 文档在 <http://127.0.0.1:8765/api/docs>，同样需要会话。换端口用 `python main.py serve --port 8800`，不想自动开浏览器加 `--no-open`。

## 命令写法

本文档与 README 里的 `python`、`pip` 都是简写，指仓库虚拟环境中的解释器。完整路径太长，逐条写出反而难读：

| 平台 | 完整解释器路径 |
|---|---|
| Windows | `.\.venv\Scripts\python.exe` |
| macOS / Linux | `./.venv/bin/python` |

没有激活虚拟环境时，把命令里的 `python` 换成上表路径即可，例如 Windows 上是 `.\.venv\Scripts\python.exe main.py`。`AGENTS.md` 一律使用完整路径，因为自动化流程不保证先执行过激活。
