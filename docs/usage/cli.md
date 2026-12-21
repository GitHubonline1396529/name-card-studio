# 命令行

下面的 `python` 是简写，指仓库虚拟环境里的解释器。没激活虚拟环境时，Windows 换成 `.\.venv\Scripts\python.exe`，macOS / Linux 换成 `./.venv/bin/python`；激活方法与原因见 [快速开始](quickstart.md#命令写法)。

启动 WebUI 是默认行为，不带子命令等同于 `serve`，端口等参数可以覆盖：

```powershell
python main.py                          # 启动 WebUI，默认行为
python main.py serve --port 8800        # 指定端口
```

`batch` 默认增量，只处理 `collecting`、`ocr_done`、`stale`、`failed`、`ocr_pending`、`ocr_failed` 的卡，已 `done` 的直接复用。单图卡也会处理，并在结尾提示单面数量；已复核的卡同样跳过，也会单独提示。

```powershell
python main.py batch                    # 对卡片库批量识别并导出，增量
python main.py batch --force            # 未复核卡全部重跑 LLM
python main.py batch --provider local   # 用指定 Provider 跑这一批
python main.py batch --no-export        # 只识别，不生成 Excel
python main.py export                   # 只导出 Excel
```

`serve` 启动前要先初始化管理员 `su`；创建、重置与解锁的规则见下面的 [用户与登录](#用户与登录)。

```powershell
python main.py user init-su               # 初始化管理员 su (首次启动前必须执行)
python main.py user create alice          # 创建普通用户，首次登录需改密
python main.py user create bob --role admin
python main.py user list                  # 查看所有用户
python main.py user reset-password bob    # 重置密码并强制下次改密
python main.py user unlock bob            # 解除 bob 的登录锁定
python main.py user unlock --ip 10.0.0.8  # 解除某个来源的登录锁定
python main.py user unlock --all          # 清空全部登录锁定
```

迁移脚本各跑一次即可，旧“一图一卡”数据先导入卡片库，再按需升级 schema 与合作业务员字段，细节见本页后面的迁移章节：

```powershell
python main.py migrate                            # 把 input/ 里的旧照片导入卡片库
python scripts/migrate_multiuser.py --dry-run     # 预览旧卡片升级
python scripts/migrate_multiuser.py               # 升级到 schema_version 2
python scripts/migrate_cooperator.py --dry-run    # 预览合作业务员字段补齐
python scripts/migrate_cooperator.py              # 补齐 cooperator 字段
```

## 参数说明

具体的参数说明可以通过 `python -u main.py --help` 查看帮助提示信息。

| 参数 | 说明 |
|---|---|
| `serve --mode local\|proxy` | 选择访问方式；默认取 `config/app.yaml` 的 `web.mode` |
| `serve --host 0.0.0.0` | 高级覆盖：直接指定监听地址，优先于 `--mode` |
| `serve --no-open` | 启动后不自动打开浏览器 |
| `batch --provider ID` | 指定 Provider；省略时按 `config/providers.yaml` 的优先级选择 |
| `batch --llm ID` | 旧别名，仍可用；`off` 表示只用规则 |
| `batch --no-llm` | 只用规则，不调用任何模型 |
| `batch --force` | 忽略已有结果，未复核卡全部重跑 |
| `export -o 路径` | 指定导出文件路径 |
| `migrate -i 目录` | 指定旧照片目录，子目录按一张卡处理 |

`serve` 固定单进程，后台任务、批量占用与导出占用都保存在进程内存里；登录失败计数保存在 `data/auth.db`。不要自行改用多 worker 或多实例，部署约束见 [部署与并发](deployment.md)。

## 用户与登录

账号存放在 `data/auth.db`，与卡片库一起备份。`serve` 启动前会检查 `su` 是否已初始化，未初始化直接拒绝启动并提示命令。

| 命令 | 说明 |
|---|---|
| `user init-su` | 交互输入两次密码，创建唯一的系统管理员 `su`；重复执行会报错 |
| `user create 登录名` | 创建普通用户；加 `--role admin` 创建管理员，加 `--display-name` 设置显示名 |
| `user list` | 列出用户名、角色、启用状态与是否需要首次改密 |
| `user reset-password 登录名` | 重置密码，并注销该用户全部会话 |
| `user unlock 登录名` | 解除该账号的账号锁与地址 + 用户名锁，不修改密码、不注销会话 |
| `user unlock --ip 地址` | 解除该来源的地址锁与地址 + 用户名锁；地址填服务端记录到的来源 |
| `user unlock --all` | 清空全部登录锁定，用于紧急恢复 |

`unlock` 的三种模式互斥，必须且只能指定一种。计数保存在 `data/auth.db`，服务运行中执行立即生效，服务未运行时下次启动同样生效。`--ip` 只按字符串精确匹配，因为服务端记录的来源可能是代理地址或 `unknown`；代理部署时先看服务端日志或 `data/auth.db` 确认实际值。

约定如下：

- 登录名创建后不可修改，是微信标记与卡片归属的稳定键。
- 密码至少 8 位；命令行通过 `getpass` 交互输入，不接受命令行参数。
- 通过 `user create` 与 `user reset-password` 设置的密码是一次性的，用户下次登录必须先改密。
- `user unlock` 只清除登录锁定，不修改密码、角色、启用状态或会话；它只提供本地命令行入口，没有对应的 HTTP 接口。
- 角色边界、禁用与软删除后的会话行为见 [账号与权限](auth.md#角色)。

## 从单用户数据升级

旧版本没有登录，微信联系状态写在卡片级 `wechat_contact`。升级到多用户版本后，先停止 WebUI，再运行一次卡片迁移：

```powershell
python scripts/migrate_multiuser.py --dry-run
python scripts/migrate_multiuser.py
```

真实运行前会把 `data/cards/` 与 `data/index.json` 复制到 `data/backups/multiuser-<时间>/`，加 `--no-backup` 可以跳过。迁移会给旧卡补 `schema_version: 2`、`created_by = "su"`，把旧微信状态写到 `wechat_marks["su"]`，已复核卡补 `reviewer = "su"`。脚本可以重复运行，已迁移的卡片不会再次修改；旧字段保留，便于回滚。

升级前先停掉 WebUI 并备份 `data/`。代码回滚、数据恢复与回滚期间的兼容行为见 [部署与并发](deployment.md#升级与回滚)。

## 补齐合作业务员字段

合作业务员是卡片级可选字段，旧卡缺失时按“未指派”处理。若要统一补齐 `meta.json` 的 `cooperator` 字段，先停止 WebUI，再运行：

```powershell
python scripts/migrate_cooperator.py --dry-run
python scripts/migrate_cooperator.py
```

脚本只把缺失或非字符串的 `cooperator` 写成空字符串，不改变已有指派，也不会自动把旧卡归给上传者；`schema_version` 与 `updated_at` 保持不变。真实运行前会把 `data/cards/` 与 `data/index.json` 复制到 `data/backups/cooperator-<时间>/`，加 `--no-backup` 可以跳过。已含字符串字段的卡片不会被修改，脚本可以重复运行。补齐本身不改变归属；需要实际指派时，在“数据视图”里操作。

如果旧数据还没有升级到 `schema_version: 2`，先运行上一节的 `migrate_multiuser.py`，再运行本脚本。两者都没有强制依赖，但按这个顺序更容易核对结果。

## 从旧版 `.env` 迁移

旧版把 Provider 配置写在 `.env`，目前已经不再使用。升级后只需运行一次：

```powershell
python scripts/migrate_env_to_yaml.py --dry-run
python scripts/migrate_env_to_yaml.py
```

脚本会生成 `config/app.yaml` 与 `config/providers.yaml`，备份并删除 `.env`。默认优先加密 API Key；加 `--plaintext` 可以强制明文，加 `--keep-env` 可以保留旧文件。

## 从旧版“一图一卡”迁移

```powershell
python main.py migrate
```

迁移分三步：

1. 读取 `output/ocr_raw/*.json`，按原文件名复用已有 OCR，不重新识别。
2. 为每张图建 `data/cards/<首图SHA256>/`，复制原图并写 `meta.json`。
3. 状态设为“未识别”，网页上立即有缩略图和猜测的姓名与公司。

然后打开网页，把每张卡的**背面照片拖到对应卡片**上，具体见 [名片归档](webui-archive.md)。
