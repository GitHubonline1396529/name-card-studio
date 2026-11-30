# 部署与并发

本项目默认按「单进程、可信内网」设计。下面的约束不是建议值，而是当前实现能正确工作的前提。

## 单 worker

以下状态保存在进程内存中，只对当前进程有效：

- 登录失败计数与锁定窗口。
- `JobManager` 的后台任务表与任务轮询接口。
- 批量识别与导出的占用槽位。
- Provider 健康检查缓存。

因此必须只运行一个 worker。`python main.py serve` 已经是单进程；如果直接用 uvicorn 启动，不要添加 `--workers`，也不要同时起多个实例指向同一份 `data/`。多 worker 下，任务会提交到其中一个进程，轮询请求落到另一个进程就会得到「任务不存在」。

批量识别与导出共用同一个占用槽位。已有任务运行时，新的批量或导出请求会返回 400，并提示「已有批量任务在运行，请等它结束」。上传本身不触发 OCR；批量识别与详情页识别共用 OCR 全局锁，多个识别请求按队列串行执行。

## 访问方式与局域网广播

持久化配置只保留两种访问方式，两者都只监听 `127.0.0.1`：

| 方式 | 监听地址 | 用途 |
|---|---|---|
| `local` | `127.0.0.1` | 默认，只有本机访问 |
| `proxy` | `127.0.0.1` | Caddy 或隧道对外提供 HTTPS |

局域网访问是每次启动的临时决定，不写进 `config/app.yaml`，默认关闭：

```powershell
python main.py serve --lan --port 8765
python main.py serve --host 0.0.0.0 --port 8765   # 高级覆盖，显式绑定网卡
```

用 `--lan` 启动后，`su` 可以在「应用配置」里停止广播，局域网请求会立即得到 403；本机仍可访问并恢复广播。停止广播不会关闭端口，要完全释放端口请停止服务。`--host` 绑定具体网卡时不支持从页面关闭广播，只能停止服务。

局域网广播是明文 HTTP，登录密码与会话 cookie 会经过局域网。请只在公司可信 Wi-Fi 使用，并放行 Windows 防火墙的「专用网络」。公司网络若开启 AP 隔离，手机无法访问电脑，这与应用无关。

旧配置中的 `mode: lan` 与 `host: 0.0.0.0` 升级后不会自动广播，统一按本机方式处理。

## 反向代理与 HTTPS

选择「反向代理/公网」访问方式后，应用仍只监听 `127.0.0.1`，推荐用 Caddy 终止 HTTPS，再把请求转发给本机的 uvicorn。Caddyfile 示例：

```caddyfile
cards.example.com {
    encode zstd gzip
    reverse_proxy 127.0.0.1:8765
}
```

应用读取 `X-Forwarded-Proto`，为 `https` 时会给会话 cookie 加 `Secure`。Caddy 默认会设置该请求头，uvicorn 默认信任代理头。反向代理只应转发到 `127.0.0.1:8765`，不要额外暴露 uvicorn 端口。

代理层不要缓存 `/api/` 响应，尤其是任务轮询与卡片详情；静态文件可以正常缓存。

## 公网风险

v1 没有审计表与审计页面，只有账号、角色与归属检查。把服务暴露到公网前至少确认：

1. 全站 HTTPS，且只通过反向代理访问。
2. `data/` 定期备份，包含卡片库、`index.json` 与 `auth.db`；`master.key` 在用户配置目录，和备份分开保存。
3. 账号按最小权限分配，离职账号及时停用；停用会立即注销该用户的全部会话。
4. 登录限流是进程内计数，重启后清空，不能当作唯一的暴力破解防护。
5. 单 worker 的并发有限，公网场景要为 OCR 与批量任务留出等待时间。

图片与二维码不会离开本机；只有 OCR 文本会发给已启用的云端 Provider。需要完全离线时，禁用云端 Provider 或让 `batch` 使用 `--no-llm`。

## 从远程更新

打包发布系统上线前，生产环境通过 Git 更新。关键是把生产 checkout 与开发 worktree 分开：**`main` 只能在一个 worktree 里检出**。

| 角色 | 目录 | 分支 | 规则 |
|---|---|---|---|
| 生产 | 主目录 | `main` 或发布标签 | 只 `git pull --ff-only`，不在上面改代码 |
| 开发 | 一个或多个独立目录 | `feat/xxx` 等短分支 | 从 `origin/main` 拉出，push 后走 PR |
| 远程 | GitHub | `main` 与 `v*` | 保护分支与标签；团队约定 squash merge，平台也允许 rebase |

`data/`、`config/app.yaml`、`config/providers.yaml`、`input/`、`output/`、`models/` 与 `samples/` 都在 `.gitignore` 里，更新不会覆盖这些内容。每个 worktree 各有一份运行时数据，也不要共享 `.venv` 或 `node_modules`；开发侧的槽位、依赖安装与端口约定见[并行开发与 worktree](../development/worktrees.md)。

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

## 升级与回滚

从单用户版本升级、或从旧数据格式升级时，按下面的顺序操作。

### 升级步骤

1. 停止 WebUI，确认没有正在运行的批量识别或导出任务。
2. 备份 `data/`，至少包含 `cards/`、`index.json` 与 `auth.db`；记下备份路径并确认可以解压。
3. 运行 `python scripts/migrate_multiuser.py --dry-run`，核对将要迁移的卡片数量。
4. 正式运行迁移。每张旧卡会补 `schema_version: 2` 与 `created_by`，旧微信状态写入 `wechat_marks`，已复核卡补 `reviewer`。
5. 启动服务，用 `su` 登录，抽查旧微信状态、已复核卡与旧卡归属是否正确。
6. 新版本稳定前保留备份；`auth.db` 与卡片库一起备份、一起恢复。

具体命令见[命令行](cli.md#从单用户数据升级)。

### 代码回滚

1. 每次发布在 `main` 上对应一个可回退的提交，回滚使用 `git revert <sha>`。
2. 回滚只影响代码，不改写卡片目录与 `auth.db`。
3. 回滚到 `v0.1.0a1` 后，旧代码仍能读写 v2 卡片：`CardStore.save()` 会整体写回磁盘上的字典，不丢弃 `created_by`、`wechat_marks`、`reviewer` 与 `schema_version`。
4. 有两处例外：回滚期间新建的卡片不带 `wechat_marks`，重新升级后需要补跑一次增量迁移；回滚期间产生的标记在旧版本界面不可见，升级后恢复。

### 数据恢复

1. `data/` 不进版本库，`git revert` 无法恢复卡片数据，必须依赖迁移前的备份。
2. 恢复顺序：停止服务 → 把当前 `data/` 另存为现场 → 解压迁移前备份 → 校验 `index.json` 与卡片数量 → 启动服务。
3. `auth.db` 与卡片库一起恢复；回滚到旧代码后该文件可以保留，旧版本不会读取它。

## 相关页面

- [命令行](cli.md)：`serve` 参数、批量命令与迁移脚本。
- [全局配置](../reference/app-config.md)：访问方式、端口与会话参数。
- [账号与权限](auth.md)：角色、密码重置与会话失效。
- [数据格式](../reference/data-format.md)：`schema_version` 与 v2 字段。
