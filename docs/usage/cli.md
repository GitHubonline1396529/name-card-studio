# 命令行

下面的 `python` 是简写，指仓库虚拟环境里的解释器。没激活虚拟环境时，Windows 换成 `.\.venv\Scripts\python.exe`，macOS / Linux 换成 `./.venv/bin/python`；激活方法与原因见[快速开始](quickstart.md#命令写法)。

```powershell
python main.py                          # 启动 WebUI，默认行为
python main.py serve --port 8800        # 指定端口
python main.py batch                    # 对卡片库批量识别并导出，增量
python main.py batch --force            # 未复核卡全部重跑 LLM
python main.py batch --provider local   # 用指定 Provider 跑这一批
python main.py batch --no-export        # 只识别，不生成 Excel
python main.py export                   # 只导出 Excel
python main.py migrate                  # 把 input/ 里的旧照片导入卡片库
```

`batch` 默认只处理 `ocr_done`、`stale`、`failed`、`ocr_pending`、`ocr_failed` 的卡，已 `done` 的直接复用。`collecting` 即待补图的卡会跳过，并在结尾提示数量；已复核的卡同样跳过，也会单独提示。

## 参数说明

具体的参数说明可以通过 `python -u main.py --help` 查看帮助提示信息。

| 参数 | 说明 |
|---|---|
| `serve --host 0.0.0.0` | 允许局域网访问；当前没有鉴权，请确认网络可信 |
| `serve --no-open` | 启动后不自动打开浏览器 |
| `batch --provider ID` | 指定 Provider；省略时按 `config/providers.yaml` 的优先级选择 |
| `batch --llm ID` | 旧别名，仍可用；`off` 表示只用规则 |
| `batch --no-llm` | 只用规则，不调用任何模型 |
| `batch --force` | 忽略已有结果，未复核卡全部重跑 |
| `export -o 路径` | 指定导出文件路径 |
| `migrate -i 目录` | 指定旧照片目录，子目录按一张卡处理 |

## 从旧版 `.env` 迁移

旧版把 Provider 配置写在 `.env`，目前已经不再使用。升级后只需运行一次：

```powershell
python scripts/migrate_env_to_yaml.py --dry-run
python scripts/migrate_env_to_yaml.py
```

脚本会生成 `config/app.yaml` 与 `config/providers.yaml`，备份并删除 `.env`。默认优先加密 API Key；加 `--plaintext` 可以强制明文，加 `--keep-env` 可以保留旧文件。

## 从旧版「一图一卡」迁移

```powershell
python main.py migrate
```

迁移分三步：

1. 读取 `output/ocr_raw/*.json`，按原文件名复用已有 OCR，不重新识别。
2. 为每张图建 `data/cards/<首图SHA256>/`，复制原图并写 `meta.json`。
3. 状态设为「待识别」，网页上立即有缩略图和猜测的姓名与公司。

然后打开网页，把每张卡的**背面照片拖到对应卡片**上，具体见[名片归档](webui-archive.md)。
