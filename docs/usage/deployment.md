# 部署与并发

本项目默认按“单进程、可信内网”设计。主机性能部分是部署规划的建议值，其余约束是当前实现能正确工作的前提。

## 主机性能需求

下面的数字来自一台参考机器，用于估算部署所需的 CPU、内存与磁盘。项目是单进程、OCR 串行的桌面级应用，瓶颈通常不是网络，而是单张图片的本地识别与可选的语言模型。

### 参考环境与测量方法

| 项目 | 值 |
|---|---|
| CPU | AMD Ryzen 7 4700U，8 核 8 线程 |
| 内存 | 16 GB |
| 系统 | Windows 10 x64 |
| Python | 3.11.9 |
| 关键依赖 | RapidOCR 3.10.0、onnxruntime 1.32.0、FastAPI 0.165.0 |
| 样本 | `tests/card_factory.py` 生成的合成名片，JPEG 质量 85 |
| 测量时间 | 2026-12 |

测量使用 1600×1200 与 6000×4000 两种合成照片，按 `preprocess.prepare` → `qr.scan` → `ocr.run` 的顺序执行，记录墙钟时间与进程峰值工作集。内存数字包含 Python 运行时与本地库，不包含浏览器和操作系统；不同 CPU、内存带宽、操作系统与图片内容会得到不同结果，表中的值用于量级判断，不是性能承诺。

### 配置建议

| 场景 | CPU | 可用内存 | 磁盘 | GPU |
|---|---|---|---|---|
| 仅 OCR + 规则或云端 LLM | 2 核，4 核更稳 | 2 GB 起，4 GB 推荐 | 2 GB 起，另加名片库 | 不需要 |
| 本地 llama.cpp 4B (Q4_K_M) | 4 核 | 8 GB 起，16 GB 推荐 | 10 GB 起 | 可选，6 GB 显存更流畅 |
| 本地 llama.cpp 8B (Q4_K_M) | 6 到 8 核 | 16 GB 起 | 15 GB 起 | 建议 8 GB 显存 |

“可用内存”指留给本项目的内存，不含操作系统与其他程序。Windows 桌面同时开浏览器时，整机内存应在此基础上再加 2 到 4 GB；2 GB 可用内存更适合专用小主机或 Linux 虚拟机。可用内存少于 1 GB 时，24 MP 照片的 OCR 峰值会触发换页，批量识别不适合运行。

### CPU

本地耗时几乎都花在 OCR。实测 1600×1200 名片图在预热后单次识别约 0.8 到 1.2 秒；6000×4000 照片的预处理约 0.4 秒、二维码解码约 0.03 秒、OCR 约 1.6 到 2.4 秒，单张合计约 2 到 3 秒。第一张卡还要加载 ONNX 会话，端到端通常需要 3 秒左右，之后回落到上述水平。

OCR 线程数由 onnxruntime 自动决定。测量时把 RapidOCR 的 `intra_op_num_threads` 限制为不同值，同一张 1600×1200 图片的平均耗时如下：

| 线程数 | 单次 OCR |
|---|---|
| 1 | 1.8 秒 |
| 2 | 1.2 秒 |
| 4 | 1.0 秒 |
| 8 | 1.2 秒 |

在这台 8 线程机器上，4 线程已经接近最优，继续增加线程不会更快。2 核可以正常使用，但批量任务会拉长；4 核是性价比更高的起点。OCR 在进程内全局串行，多个用户同时点识别只会排队，不会并行占用更多 CPU。

低质量照片会触发多角度与增强重试，最多 5 次推理；模糊、反光或竖拍的照片可能比正常卡片慢数倍。单 worker 下，CPU 规格决定的是批量队列的推进速度，而不是页面能否打开。

### 内存

实测进程在导入运行时依赖后约 70 到 120 MB；完成一次识别后常驻约 220 到 230 MB；处理 6000×4000 照片时峰值约 640 MB，处理 1600×1200 照片时峰值约 370 MB。峰值主要来自解码后的 RGB 数组、2400 长边的二维码副本与 ONNX 推理缓冲。

| 操作 | 峰值工作集 |
|---|---|
| 导入运行时依赖 | 70 到 120 MB |
| 1600×1200 名片识别 | 约 370 MB |
| 6000×4000 照片识别 | 约 640 MB |
| 导出 1 万行 Excel，合成数据 | 约 150 MB |

手机拍照默认在浏览器压缩到 2400 长边，桌面直接拖入的原图可能更大；上表用 24 MP 原图代表较坏情况。按 2 GB 可用内存部署有余量；4 GB 可以覆盖同时上传、预览与导出的叠加。OCR 锁保证同一时刻只有一次推理，内存不会随并发用户数线性增长。

如果同时运行本地 llama.cpp，内存要再加上模型与 KV 缓存。按 GGUF 文件大小加 1 到 2 GB 估算：4B Q4_K_M 约 3 到 4 GB，8B Q4_K_M 约 6 到 7 GB。模型与 WebUI 在同一台机器时，优先保证整机内存而不是 CPU 核数。

### 磁盘

实测 `.venv` 约 509 MB，其中 RapidOCR 的三个 ONNX 模型约 30 MB；加上仓库与运行时目录，空库部署约占 1 GB。名片库按卡片增长：

| 内容 | 估算 |
|---|---|
| 手机拍照上传，2400 长边、JPEG 质量 0.85 | 每张约 0.3 到 1 MB |
| 桌面原图上传，单张上限 20 MB | 每张最多 20 MB |
| 缩略图，480 长边、JPEG 质量 82 | 每张约 20 到 40 KB |
| OCR 文本、`ocr.json` 与 `meta.json` | 每张约几 KB 到几十 KB |

每张卡最多 2 张图。按平均每张卡 1 到 3 MB 估算，1000 张约 1 到 3 GB，1 万张约 10 到 30 GB；如果绕过手机压缩直接上传原图，单卡上限是 2 张图、每张最多 20 MB，容量要按实际文件大小重算。备份通常再占一份同等空间，回收站未清空时还要加上被删除卡片的体积。建议至少预留 2 GB 空余，再按名片库大小加一倍备份空间；使用本地 4B 模型时再加约 2.5 GB，8B 模型再加约 5 GB。

### GPU 与网络

OCR 使用 onnxruntime 的 CPU 后端，不依赖显卡；`requirements.txt` 也没有安装 CUDA 运行时。GPU 只对本地 llama.cpp 有意义，通过 `ngl` 把层数放到显卡：`0` 表示纯 CPU，`99` 表示尽量全部卸载。显存不足时 llama.cpp 会拆分到 CPU，速度反而下降；4B Q4_K_M 建议 6 GB 显存，8B 建议 8 GB。

网络方面，上传发生在浏览器与本机之间；用 `--lan` 启动时经过局域网，识别与导出不依赖外网。应用对较大的响应启用 gzip 压缩，局域网与反向代理访问时卡片列表传输体积更小。云端 Provider 只接收 OCR 文本，单个请求通常只有几 KB，带宽不是瓶颈，延迟与限流才是；本地 llama.cpp 与 Ollama 走回环地址，不经过网络。首次安装依赖需要联网，安装后依赖目录约 0.5 GB。

### 批量耗时与容量规划

批量识别先串行 OCR，再按 Provider 并发抽取字段。以本机为例，1000 张正常名片仅 OCR 约需 20 到 50 分钟；云端 Provider 默认并发 2 到 3，单张几秒，通常再增加 20 到 60 分钟。纯 CPU 跑本地 4B 模型时，单张可能需要几十秒，1000 张可能数小时，建议先用 10 到 20 张真实名片测速再排期；本地模型更适合隐私优先、吞吐要求不高的场景。

规划容量时按下面的顺序估算：

1. 统计名片总量与平均图片数，按每卡 1 到 3 MB 估算 `data/`。
2. 加上 1 GB 代码与依赖、模型文件与备份空间。
3. 按是否使用本地模型确定内存与显存，不要只看 CPU 核数。
4. 用 50 到 100 张真实名片做一次试跑，记录单张耗时与峰值内存，再放大到全量。

调优时优先保留默认上传压缩：`upload.max_side` 默认 2400，与二维码解码的 `QR_MAX_SIDE` 对齐，降得太低会影响二维码识别。本地模型的 `threads` 设为接近物理核数，`ngl` 按显存调整，项目拉起的 llama-server 使用 `--parallel 1`，把 Provider 的 `concurrency` 设得更大只会排队。批量前先用 10 到 20 张真实名片试跑，确认 OCR 吞吐与内存峰值后再决定是否需要 GPU 或云端 Provider。

## 单 worker

以下状态保存在进程内存中，只对当前进程有效：

- `JobManager` 的后台任务表与任务轮询接口；
- 批量识别与导出的占用槽位；
- Provider 健康检查缓存；
- `CardStore` 的卡片内存快照、重复索引与统计缓存。

登录失败计数与锁定时长保存在 `data/auth.db`，不随重启清空，但写入仍由当前进程串行化。

因此必须只运行一个 worker。`python main.py serve` 已经是单进程；如果直接用 uvicorn 启动，不要添加 `--workers`，也不要同时起多个实例指向同一份 `data/`。多 worker 下，任务会提交到其中一个进程，轮询请求落到另一个进程就会得到“任务不存在”；多个实例共享 `auth.db` 还会让登录限流与解锁行为难以预期。

卡片库同样假设由 WebUI 单进程写入。运行迁移脚本或手工编辑 `meta.json` 前先停止服务，改完再启动；如果确实需要在服务运行时修改，改完后必须重启服务让内存快照重新加载。

批量识别与导出共用同一个占用槽位。已有任务运行时，新的批量或导出请求会返回 400，并提示“已有批量任务在运行，请等它结束”。上传本身不触发 OCR；批量识别与详情页识别共用 OCR 全局锁，多个识别请求按队列串行执行。

## 访问方式与局域网广播

持久化配置只保留两种访问方式：

| 方式 | 监听地址 | 用途 |
|---|---|---|
| `local` | `0.0.0.0` | 默认；启动后仍拒绝局域网请求，可在页面开启广播 |
| `proxy` | `127.0.0.1` | Caddy 或隧道对外提供 HTTPS |

局域网广播不写进 `config/app.yaml`，每次启动默认关闭：

1. 用 `python main.py serve` 启动，`local` 模式监听所有网卡。
2. 在运行服务的电脑上以 `su` 登录，打开“应用配置”。
3. 点“开启广播”，局域网设备才能访问。

`su` 可以在“应用配置”里停止广播，局域网请求会立即得到 403；本机仍可访问并恢复广播。停止广播不会关闭端口，要完全释放端口请停止服务。`--host` 绑定具体网卡时不支持从页面关闭广播，只能停止服务。切换 `local` / `proxy` 会改变监听地址，需要重启服务。

局域网广播是明文 HTTP，登录密码与会话 cookie 会经过局域网。请只在公司可信 Wi-Fi 使用，并放行 Windows 防火墙的“专用网络”。公司网络若开启 AP 隔离，手机无法访问电脑，这与应用无关。

旧配置中的 `mode: lan` 与 `host: 0.0.0.0` 升级后不会自动开启广播，统一按 `local` 处理。

## 反向代理与 HTTPS

选择“反向代理/公网”访问方式后，应用仍只监听 `127.0.0.1`，推荐用 Caddy 终止 HTTPS，再把请求转发给本机的 uvicorn。Caddyfile 示例：

```caddyfile
cards.example.com {
    encode zstd gzip
    reverse_proxy 127.0.0.1:8765
}
```

应用只按请求实际到达的协议判断 HTTPS，`X-Forwarded-Proto` 只有在直接来源命中 `web.trusted_proxies` 时才会被 uvicorn 采用。同机 Caddy 保持默认 `127.0.0.1` 即可；代理在 Docker、WSL、另一台机器或容器网络时，要填代理的实际来源地址或网段：

```yaml
web:
  trusted_proxies: 172.18.0.0/16
```

`*` 只允许在“端口只能由受信代理访问”时使用。直接暴露 uvicorn 端口又信任 `*`，客户端就能伪造 `X-Forwarded-For`，来源级限流形同虚设；启动时检测到这种组合会打印警告。反向代理只应转发到 `127.0.0.1:8765`，不要额外暴露 uvicorn 端口。

来源地址解析错误时，所有客户端会被算成同一个代理地址，三层限流里的来源层会退化成全站共享阈值。排查时先看日志里记录的来源，再决定是否需要调整 `web.trusted_proxies`。

代理层不要缓存 `/api/` 响应，尤其是任务轮询与卡片详情；静态文件可以正常缓存。

## 公网风险

v1 没有审计表与审计页面，只有账号、角色与归属检查。把服务暴露到公网前至少确认：

1. 全站 HTTPS，且只通过反向代理访问。
2. `data/` 定期备份，包含卡片库、`index.json` 与 `auth.db`；`auth.db` 里除账号与会话外还有登录锁定状态。`master.key` 在用户配置目录，和备份分开保存。
3. 账号按最小权限分配，离职账号及时停用；停用会立即注销该用户的全部会话。
4. 登录限流会持久化到 `auth.db`，但仍只是尽力而为，不是 WAF；公网入口应在代理层再加速率限制与访问控制。
5. 单 worker 的并发有限，公网场景要为 OCR 与批量任务留出等待时间。

图片与二维码不会离开本机；只有 OCR 文本会发给已启用的云端 Provider。需要完全离线时，禁用云端 Provider 或让 `batch` 使用 `--no-llm`。

## 从远程更新

打包发布系统上线前，生产环境通过 Git 更新。关键是把生产 checkout 与开发 worktree 分开：**`main` 只能在一个 worktree 里检出**。

| 角色 | 目录 | 分支 | 规则 |
|---|---|---|---|
| 生产 | 主目录 | `main` 或发布标签 | 只 `git pull --ff-only`，不在上面改代码 |
| 开发 | 一个或多个独立目录 | `feat/xxx` 等短分支 | 从 `origin/main` 拉出，push 后走 PR |
| 远程 | GitHub | `main` 与 `v*` | 保护分支与标签；团队约定 squash merge，平台也允许 rebase |

`data/`、`config/app.yaml`、`config/providers.yaml`、`input/`、`output/`、`models/` 与 `samples/` 都在 `.gitignore` 里，更新不会覆盖这些内容。并行运行多个 checkout 时，每个各有一份运行时数据，不要共享 `data/`；依赖布局与端口见 [并行开发与 worktree](../development/worktrees.md) (可选)。

### 更新步骤

1. 停止 WebUI，确认没有正在运行的批量识别或导出任务。Windows 上运行中的 Python 可能锁住 `.pyc` 或 `.pyd`，导致 `git pull` 失败。
2. `git status` 必须干净。有本地改动先提交或还原，不要让更新产生冲突。
3. 执行 `git pull --ff-only`。需要固定版本时，改用 `git fetch --tags` 后 `git checkout v0.2.0b1`；`main` 是开发线，标签才是发布点。
4. 依赖有变化时执行 `python -m pip install -r requirements.txt`；Python 版本变化时重建 `.venv`。
5. 查看 `CHANGELOG.md`。`meta.json` 的 `schema_version` 变化时，先备份 `data/`，再按说明运行迁移脚本。
6. 对比 `config/*.default.yaml` 的 diff，必要时把新字段手工补进 `config/app.yaml` 与 `config/providers.yaml`。这两个运行时文件不会被 Git 自动合并。
7. 启动服务，抽查登录、卡片列表与一张已知名片的识别结果。

### 回滚

1. 代码：`git checkout <上一个发布标签>`，不要用 `git reset --hard` 改写历史。
2. 依赖：按回滚后的 `requirements.txt` 重新安装。
3. 数据：只有迁移过 `schema_version` 时才需要恢复备份；代码回滚本身不会修改 `data/`。

### 不要做的事

1. 不要在开发 worktree 里再检出 `main`；Git 不允许同一个分支出现在两个 worktree。
2. 不要让两个实例共用同一份 `data/`；单 worker 与任务表都假设独占。
3. 不要把生产目录的临时热修留在工作区；热修也要走短分支与 PR。
4. 不要在开发 worktree 里直接对着生产数据调试；统一使用合成样例与测试夹具。

## 验收实例与数据副本

多条短分支组合起来是否顺手，要在生产机的验收实例上判断。验收实例与生产 checkout 分开，代码只读，数据是生产 `data/` 的一次性快照；分支与合并门槛见 [Git 与发布](../development/git-workflow.md#验收实例)。

### 一次性准备

在生产机另建目录，例如 `D:\ncs-accept`，不要放在生产 checkout 下面，也不要在生产 checkout 里加 worktree：

```powershell
git clone https://github.com/GitHubonline1396529/name-card-studio D:\ncs-accept
Set-Location D:\ncs-accept
python -m venv .venv
& .\.venv\Scripts\python.exe -m pip install -r requirements.txt
```

验收不需要 Node：`web/` 是静态托管，不需要 `npm ci`。

### 每轮验收

1. 停止生产服务，确认没有正在运行的批量识别或导出任务。
2. 把生产 `data/`、`config/app.yaml` 与 `config/providers.yaml` 复制到验收目录，然后立刻重启生产服务。
3. 在验收目录拉取本轮 `integration` 的游离提交，只监听 `127.0.0.1:8789` 启动。
4. 用 `http://localhost:8789` 打开，按 [组合验收清单](../development/testing.md#组合验收清单) 走查，把结论写进对应 PR。

```powershell
# 生产目录：先停服务，再复制快照
robocopy D:\name-card-studio\data D:\ncs-accept\data /MIR
Copy-Item D:\name-card-studio\config\app.yaml D:\ncs-accept\config\
Copy-Item D:\name-card-studio\config\providers.yaml D:\ncs-accept\config\
# 回到生产目录启动服务

# 验收目录
Set-Location D:\ncs-accept
git fetch origin
git switch --detach origin/integration
& .\.venv\Scripts\python.exe main.py serve --host 127.0.0.1 --port 8789 --no-open
```

`robocopy` 返回 1 表示已复制文件，不算失败；2 及以上才是错误。副本是时间点快照，之后生产里的新写入不会出现在副本里，这对验收是预期行为。

用 `localhost` 而不是 `127.0.0.1` 打开：会话 cookie 只按 host 区分、不区分端口，两个地址分开才能保证验收登录不覆盖生产登录。同机同用户共用 `%APPDATA%` 下的 `master.key`，所以只复制 `providers.yaml`，不要复制或重建主密钥。

### 边界与清理

1. 副本只放在生产机本地磁盘；不打包、不上传、不同步到网盘。一轮结束删除 `D:\ncs-accept\data`。
2. `data/auth.db` 会一起复制，副本里的会话与生产相同；需要独立账号时在副本里清掉 `sessions` 表。
3. 验收实例不开局域网广播，也不改 `web.mode`；只用 `--host 127.0.0.1` 临时覆盖。
4. 每轮结束把验收目录切到 `git switch --detach origin/main` 或停掉进程，避免下次误用旧代码。
5. `requirements.txt` 变化时，本轮先重装依赖再启动；`web/` 的改动不需要重新构建。
6. 验收不通过时不要合并该分支，把问题回写到源分支后重开一轮；验收副本不写回生产 `data/`。

## 升级与回滚

从单用户版本升级、或从旧数据格式升级时，按下面的顺序操作。

### 升级步骤

1. 停止 WebUI，确认没有正在运行的批量识别或导出任务。
2. 备份 `data/`，至少包含 `cards/`、`index.json` 与 `auth.db`；记下备份路径并确认可以解压。
3. 运行 `python scripts/migrate_multiuser.py --dry-run`，核对将要迁移的卡片数量。
4. 正式运行迁移。每张旧卡会补 `schema_version: 2` 与 `created_by`，旧微信状态写入 `wechat_marks`，已复核卡补 `reviewer`。
5. 如需统一补齐合作业务员字段，运行 `python scripts/migrate_cooperator.py --dry-run`，再正式执行；它只补空值，不改变已有指派。
6. 启动服务，用 `su` 登录，抽查旧微信状态、已复核卡、旧卡归属与合作业务员字段是否正确。
7. 新版本稳定前保留备份；`auth.db` 与卡片库一起备份、一起恢复。

具体命令见 [命令行](cli.md#从单用户数据升级)。

### 代码回滚

1. 每次发布在 `main` 上对应一个可回退的提交，回滚使用 `git revert <sha>`。
2. 回滚只影响代码，不改写卡片目录与 `auth.db`。
3. 回滚到 `v0.1.0a1` 后，旧代码仍能读写 v2 卡片：`CardStore.save()` 会整体写回磁盘上的字典，不丢弃 `created_by`、`wechat_marks`、`cooperator`、`reviewer` 与 `schema_version`。
4. 有两处例外：回滚期间新建的卡片不带 `wechat_marks`，重新升级后需要补跑一次增量迁移；回滚期间产生的标记在旧版本界面不可见，升级后恢复。
5. 合作业务员字段在旧版本界面不可见，但会保留在 `meta.json`；重新升级后恢复显示。`scripts/migrate_cooperator.py` 只补空字段，不改变归属。
6. 登录锁定表 `login_failures` 会留在 `auth.db`；旧版本不读取它，回滚不需要删表或恢复备份。

### 数据恢复

1. `data/` 不进版本库，`git revert` 无法恢复卡片数据，必须依赖迁移前的备份。
2. 恢复顺序：停止服务 → 把当前 `data/` 另存为现场 → 解压迁移前备份 → 校验 `index.json` 与卡片数量 → 启动服务。
3. `auth.db` 与卡片库一起恢复；回滚到旧代码后该文件可以保留，旧版本不会读取它。恢复旧备份会带回当时的登录锁定，需要立即恢复时运行 `python main.py user unlock --all`。

## 相关页面

- [快速开始](quickstart.md)：安装、硬件前置与首次启动；
- [命令行](cli.md)：`serve` 参数、批量命令与迁移脚本；
- [全局配置](../reference/app-config.md)：访问方式、端口与会话参数；
- [账号与权限](auth.md)：角色、密码重置与会话失效；
- [数据格式](../reference/data-format.md)：`schema_version` 与 v2 字段；
- [模型配置](webui-models.md)：本地模型路径、启动与日志；
- [Provider 配置](../reference/providers.md)：`threads`、`ctx`、`ngl` 与 `concurrency`。
