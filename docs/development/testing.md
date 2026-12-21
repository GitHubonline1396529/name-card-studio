# 测试

## 运行

以下 Python 命令在槽位或主目录根目录执行，`python` 指该 worktree 自己的 `.venv` 内的解释器：

```powershell
python -m pytest
python -m pytest --cov=src --cov-report=term-missing
```

`pyproject.toml` 已配置 `testpaths = ["tests"]`、`asyncio_mode = "auto"`、`asyncio_default_fixture_loop_scope = "function"`，覆盖率统计 `src/`。默认命令通过 `-m "not slow"` 跳过慢速测试，端到端 OCR 冒烟测试需要显式运行：

```powershell
python -m pytest -m slow
```

前端测试使用 Vitest，需要 Node.js 24.15 及以上：

```powershell
npm ci
npm run test
```

`vitest.config.js` 只收集 `tests/web/**/*.test.js`，使用 jsdom 环境。`pytest` 不会收集这些 `.js` 文件，两套测试可以并行运行。

## 多个 checkout 的检查 (可选)

如果你并行使用多个 checkout，可以在每个根目录使用独立的 `.venv` 与 `node_modules`；只用一个 checkout 时按本节开头即可。在 checkout 内直接用自己的解释器，不需要激活，也不需要写其他目录的绝对路径：

```powershell
$PY = '.\.venv\Scripts\python.exe'
& $PY -m ruff format --check .
& $PY -m ruff check .
& $PY -m pytest
& $PY -m mkdocs build --strict
npm run check
```

首次创建多个 checkout 后的依赖安装、分支依赖变化与常见故障见 [并行开发与 worktree](worktrees.md)。

## 测试布局

| 文件 | 覆盖内容 |
|---|---|
| `tests/conftest.py` | 临时 `data/`、`output/`、`config/`、`data/auth.db` 与密钥目录，图片夹具、样例名片文本 |
| `tests/webclient.py` | 已登录的 `TestClient` 辅助，自动初始化 `su` 并带上 CSRF 头 |
| `tests/card_factory.py` | 合成名片、透视拍照模拟、生成图片与标注 |
| `tests/test_card_factory.py` | 二维码生成与解码、卡片渲染、拍照确定性、数据集写出 |
| `scripts/generate_sample_cards.py` | 30 张虚构正反面示例名片：多版式、混合语种、奇怪案例 |
| `tests/test_sample_cards.py` | 示例名片目录、正反面内容拆分、虚构占位信息、渲染与写出 |
| `tests/test_qr.py` | 二维码分类、二值化回退、裁切放大重试、扫描汇总、写回字段 |
| `tests/test_rectify_fallback.py` | 透视矫正可疑时的原图 OCR 回退与保留条件 |
| `tests/test_preprocess.py` | 缩放、旋转、无矫正预处理、增强 |
| `tests/test_ocr.py` | OCR 输出归一化、阅读顺序 |
| `tests/test_pipeline_smoke.py` | 合成名片经 OCR 与规则抽取的端到端冒烟 |
| `tests/test_fields.py` | 电话、邮箱、网址、地址、版式提示 |
| `tests/test_merge.py` | grounding、地址选择、职位拆分、去重键 |
| `tests/test_card_store.py` | 建卡、补图、删图、索引重建、回收站、轻量列表字段、微信标记、性质、字段编辑与复核状态 |
| `tests/test_batch.py` | 批量目标选择，含已复核卡在 `force` 下仍跳过 |
| `tests/test_card_errors.py` | 卡片错误提示去重、最近顺序、数量上限与重复失败落盘 |
| `tests/test_exporter.py` | 工作表、列顺序、跟进状态列、合作业务员列、复核列、重复标记、占用回退与用户列显示名映射 |
| `tests/test_config.py` | `config/app.yaml` 读取、默认回退、限流字段截断、代理信任与首次生成 |
| `tests/test_providers.py` | Provider CRUD、名称与配置查重、密钥接口、模型预览、路径脱敏、选择与 HTTP 接口 |
| `tests/test_migration_script.py` | 旧 `.env` 一次性迁移、dry-run、备份与删除 |
| `tests/test_migrate_multiuser.py` | 卡片 `schema_version: 2` 迁移、dry-run、幂等与备份 |
| `tests/test_migrate_cooperator.py` | 合作业务员字段补齐、已有指派保留、异常值归一、dry-run、幂等与备份 |
| `tests/test_qr_image.py` | 微信链接生成二维码 PNG 并可解码 |
| `tests/test_web_api.py` | 数据视图列表字段、微信标记与性质 PATCH、复核员、上传者、重复与删除权限、统计选项、二维码接口与 404 分支、静态资源缓存头与版本化路径 |
| `tests/test_cooperators.py` | 合作业务员默认值、上传者指派与清除、非上传者边界、管理员改派、停用账号拒绝、列表与详情字段、合作业务员删除权与按卡片受控的可指派用户接口 |
| `tests/test_marks.py` | 微信标记独立、未标记删除记录、汇总排序与坏数据容错 |
| `tests/test_duplicates.py` | canonical 选择、同时间按 ID、canonical 保护、删除后重算、删除权限矩阵与合作业务员指派矩阵 |
| `tests/test_auth.py` | 密码哈希、账号与会话存储、登录限流持久化与淘汰、用户名不存在时的时序抹平、角色权限矩阵、禁用与改密后的会话失效 |
| `tests/test_cli_user.py` | `user init-su`、`create`、`list`、`reset-password`、`unlock` 与 `serve` 启动检查 |
| `tests/test_cli_serve.py` | `serve` 的监听地址、广播闸门、代理信任参数与 `*` 警告 |
| `tests/test_web_auth.py` | 登录页、会话 cookie、401/403、CSRF、登出、改密轮换、首次改密、三层限流、重启后仍锁定、CLI 解锁与代理头信任 |
| `tests/test_users_api.py` | 用户目录接口、登录与敏感字段边界、显示名更新、一次性密码、软删除、角色矩阵与管理员边界 |
| `tests/test_web_settings.py` | 应用配置读写、YAML 注释与未知字段保留、非法值、配置权限与 Provider 读写拆分 |
| `tests/test_web_jobs.py` | 任务归属检查、管理员可见性、批量与导出占用、未知任务 404 |
| `tests/test_web_security.py` | 三层限流的阈值、跨地址与跨用户名、成功清零、锁定过期与窗口重置、状态跨实例保留 |
| `tests/web/shared.test.js` | HTML 转义、短 ID、时间格式、错误提示去重与前端共享工具 |
| `tests/web/archive-model.test.js` | 归档筛选、搜索、标题与卡片合并逻辑 |
| `tests/web/data-view-model.test.js` | 合作业务员搜索过滤、显示名回退与角色操作状态 |
| `tests/web/user-directory-model.test.js` | 用户目录显示名映射、登录名回退与搜索文本 |

## 手动走查

前端已有 Vitest 单元测试，但真实浏览器交互仍需要手动走查。改动交互后至少走一遍这些路径：

1. 数据视图把微信口径切到“我的”与“团队”，确认团队口径按整卡汇总命中，全部为空时才算未标记。
2. 打开一张卡片的详情，确认合作业务员、上传者、复核员、团队标记汇总与重复徽标可见；普通用户在自己上传的卡片上可指派任意启用用户或清除，别人上传的卡片没有操作按钮，即使当前合作业务员指向自己；`admin` 与 `su` 可在弹窗中搜索并改派或清除任意卡片。合作业务员应看到删除按钮，不是合作业务员的普通用户在他人卡片上只看到可删除的重复卡按钮。
3. 用 `admin` 登录打开“应用配置”，保存端口与语言，确认 `config/app.yaml` 里注释还在，语言类改动立即生效，端口重启后生效。
4. 用普通用户登录，确认侧边栏没有“应用配置”，模型配置只能查看；直接调用 `/api/settings/app` 与 Provider 写接口应返回 403。
5. 在 390×844 的窄屏下打开左上角菜单，确认抽屉从左侧滑入、遮罩覆盖页面、模块切换后自动关闭；按 Esc 与点遮罩也能关闭，键盘 Tab 不会进入遮罩后的页面，页面没有横向滚动。切回桌面宽度后，侧边栏仍按 `localStorage` 恢复收起状态。
6. 在 390×844 下打开数据视图，确认默认是整页列表且没有横向滚动；点一张主营业务很长的卡，详情占满页面，顶部出现“返回列表”；点返回或按 Esc 回到列表，原卡片仍高亮并获得焦点。切到桌面宽度后恢复左右分栏，“返回列表”隐藏。
7. 在窄屏下打开首页，确认没有红色启动错误横幅；在开发者工具里把某个 `/static/*.js` 请求改为失败后刷新，确认横幅显示文件名与 UA。
8. 刷新首页，确认 `<script>` 与 `<link>` 的地址带 `/static/<10 位构建号>/`；改动任一前端文件后刷新，构建号变化，旧地址返回 404。
9. 在 390×844 下打开一张卡片的详情，确认标题与右上角关闭按钮在顶部品牌栏下方完整可见、可以点击；正文滚动正常，关闭按钮、遮罩与 Esc 都能关闭详情。

## 组合验收清单

`integration` 把多条短分支组合之后，要在生产机的验收实例上按本清单走一遍。环境与数据副本的准备见 [部署与并发](../usage/deployment.md#验收实例与数据副本)，分支与合并门槛见 [Git 与发布](git-workflow.md#验收实例)。验收结论写进 PR 描述，不写进本页。

1. 用 `su` 登录，确认验收实例只监听 `127.0.0.1`，页面显示的版本是上个发布标签。
2. 上传 3 到 5 张本轮改动会碰到的真实名片，确认 OCR、二维码与字段抽取结果符合预期；涉及提示词或 Provider 的改动再换一家 Provider 试一次。
3. 在归档里复核其中一张，确认复核状态、复核员与修改时间保存正确。
4. 打开数据视图，按本轮改动的维度筛选、搜索与批量操作，确认列表计数与详情一致。
5. 打开一张卡片详情，检查合作业务员、上传者、复核员与团队微信标记的可见性；换普通用户登录一次，确认权限边界没有变化。
6. 导出一份 Excel，确认列顺序、重复标记与新增字段符合本轮预期。
7. 保存一次“应用配置”，确认 `config/app.yaml` 的注释还在；需要重启的项按提示重启后复查。
8. 本轮改到的其它入口各点一次；窄屏下的抽屉与详情按 [手动走查](#手动走查) 再走一遍。

手机上传与局域网分享依赖真实局域网，验收实例只绑 `127.0.0.1`，覆盖不到这两条路径；相关改动在维护窗口里用临时实例单独验证，并在 PR 里写明验证方式。

验收结论有三种：通过、待改、不合并。待改与不合并都要写清复现场景与期望行为，并把问题回写到源分支；该分支不合并，其余分支通过后可先落地，再复位重开一轮。

## 前端测试

完整规则见 [前端规范](frontend-style.md#测试)。要点如下：

- 测试文件放在 `tests/web/`，文件名以 `.test.js` 结尾，避免进入 `web/` 静态目录与构建号。
- 使用 Vitest 与 jsdom，描述用英文，例如 `it("escapes HTML special characters")`。
- 优先测试 `web/*-model.js` 中的纯函数与 `web/shared.js` 的工具函数，不启动真实后端。
- 需要网络时模拟 `fetch`，需要计时器时使用 fake timers；不连接真实 `data/`、`input/` 或 `output/`。
- 新增共享逻辑必须补测试；只改样式或文案时，按下节手动走查。
- 不写整页快照，避免样式小改动产生无关 diff。

## 命名

- 测试文件以 `test_` 开头，放在 `tests/` 下。
- 测试函数命名为 `test_<被测对象>_<场景>`，例如 `test_normalize_landline_hotline`。
- 共享数据放 `tests/conftest.py`，用 fixture 管理；边界值与异常输入在测试函数内现场构造。
- 异步测试不需要手动加 `@pytest.mark.asyncio`，`asyncio_mode = "auto"` 已生效。
- 涉及本地路径的接口测试要断言响应中不含盘符、`BASE_DIR` 或临时目录原文。

## Docstring

测试代码与业务代码同标准，规则见 [Python 规范](python-style.md#docstring-规范)。

- 每个测试模块写一句英文摘要，说明该文件覆盖的行为范围。
- 每个 `test_*` 函数写一句祈使句摘要，例如 `Verify hotline numbers keep their leading zero.`。
- 每个 fixture 写一句摘要，说明产出物与作用域；`isolated_config` 要写明它把 `data/`、`output/`、`config/` 与密钥目录重定向到临时目录。
- 测试函数内部的辅助闭包可以豁免 docstring。

当前测试的 docstring 已全部补齐，新增测试按下节规则执行。

## 合成名片

`tests/card_factory.py` 是原来的合成名片生成器，测试直接 import 其中的函数，也可以在命令行生成一份数据集：

```powershell
python tests/card_factory.py --out samples --count 4
```

命令写出带透视、阴影和噪点的名片照片，并在同目录生成 `labels.json`。字体按 Windows、macOS、Linux 的候选路径查找，可用环境变量 `NAME_CARD_TEST_FONT` 指定字体文件，找不到时退回 Pillow 内置字体。生成的 `samples/` 已被 `.gitignore` 排除，可随时删除重建。

需要多版式、混合语种和正反面齐全的示例素材时，使用 `scripts/generate_sample_cards.py`：

```powershell
python scripts/generate_sample_cards.py --out samples
```

脚本生成 30 张完全虚构的名片，每张都有正面与背面，文件名按 `card_<编号>_<英文标识>_front.jpg`、`card_<编号>_<英文标识>_back.jpg` 成对命名。样式包含 8 套版式、中文/英文/日文/韩文/西班牙文等混合语种，以及「周一」「夏天」、复姓、生僻字、重音姓名、中英混排姓名、无公司自由职业者、竖版和超长公司名等约 10 个奇怪案例；信息按卡片有意识地分布在正面、背面或两侧互补。`labels.json` 为顶层列表，每项包含 `front`、`back`、`files` 与合并后的 `expected` 字段，可直接用于人工导入或后续多图评估。所有邮箱、网址、电话与二维码均为 `example.com` 等占位内容。

二维码相关测试依赖 `qrcode`，它已随 `requirements.txt` 安装，运行时用同一份依赖生成数据视图二维码，测试用 `zxing-cpp` 解码校验。`tests/test_qr.py` 用打桩结果锁定二值化回退与裁切重试：默认自适应二值化失败时依次改用全局直方图与固定阈值，成功时只跑一遍；已定位但解码失败的符号会按检测框裁切放大后再试。

## 离线评估

字段准确率评估工具在 `scripts/run_eval.py`，默认读取 `samples/labels.json`：

```powershell
python scripts/run_eval.py --no-llm
python scripts/run_eval.py --labels input/labels.json --no-llm
```

不传 `--dir` 时图片目录与标注文件同目录。真实名片的标注属于私人数据，放在 `input/labels.json`，由 `.gitignore` 排除。评估会跑完整 OCR 与二维码链路，结果受字体、拍摄模拟和模型版本影响，只用于人工对比，不作为 CI 断言。

## 矫正回退复核

`scripts/recheck_rectify.py` 用于在真实库上只读复核透视矫正的回退逻辑，逐张重跑识别但不写 `data/`，输出回退次数、原因分布与字数变化。`--suspect-only` 用库内几何信息预筛，省掉不必要的 OCR：

```powershell
python scripts/recheck_rectify.py --suspect-only --json output/rectify-audit.json
```

脚本依赖 `CardService._recognize`，它是被审计的代码路径本身；输出属于私人数据，`output/` 已被 `.gitignore` 排除。

## 原则

- 测试使用 `isolated_config`，不要碰真实 `data/`。
- 改动 `meta.json` 或 Excel 结构时，先补行为护栏测试。
- 新增模块时优先测公开行为，不测私有实现细节。
- OCR 冒烟测试使用 `slow` 标记并默认跳过；LLM 外部调用在测试中仍应避免。
- 覆盖率不是目标，关键路径与兼容性约定必须有护栏。
- 改 `web/` 时先跑 `npm run check`，再按手动走查覆盖真实交互；只跑单元测试不能替代浏览器检查。
- 用户可见改动合并前要有验收结论；验收只在 `integration` 的验收实例上做，不在生产 checkout 上试。
