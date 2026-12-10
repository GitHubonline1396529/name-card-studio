# 贡献指南

感谢你愿意改进 Name Card Studio。这个项目面向单机、小团队的名片归档，优先保证数据可控、行为可预测与文档同步，而不是堆功能。

## 先开 issue

请先搜索现有 issue，确认没有人提过同样的问题。功能建议与较大的重构请先开 issue 讨论方向，避免写完 PR 才发现设计不一致。以下改动可以直接提 PR：

1. 明确的 bug 修复，附复现步骤。
2. 文档错字、失效链接与示例修正。
3. 测试补充，不改变现有行为。

## 开发环境

需要 Python 3.11 及以上。Windows 是主要验证环境，Linux 与 macOS 欢迎尝试，但可能还需要补字体或 OCR 相关依赖。

```powershell
python -m venv .venv
.\.venv\Scripts\Activate.ps1
python -m pip install -r requirements-dev.txt
python main.py user init-su
```

`python` 指虚拟环境内的解释器；未激活时用 `.\.venv\Scripts\python.exe`。

### 前端开发环境

只有修改 `web/` 下的 JavaScript、HTML 或 CSS 时才需要 Node.js 24.15 及以上。部署 WebUI 不需要 Node；只改 Python、文档或配置时不需要安装。

```powershell
npm ci
npm run check
```

`npm ci` 按 `package-lock.json` 安装开发依赖，`npm run check` 依次运行 ESLint、Prettier、Stylelint、html-validate 与 Vitest。`node_modules/` 不提交，`package-lock.json` 需要随依赖变更一起提交。

## 提交前检查

Python 与文档检查必须通过：

```powershell
.\.venv\Scripts\python.exe -m ruff format --check .
.\.venv\Scripts\python.exe -m ruff check .
.\.venv\Scripts\python.exe -m yamllint --strict .
.\.venv\Scripts\python.exe -m pytest
.\.venv\Scripts\python.exe -m mkdocs build --strict
```

修改 `web/` 时再运行：

```powershell
npm ci
npm run check
```

改动涉及 OCR、渲染或样例名片时，再跑一次慢测试：

```powershell
.\.venv\Scripts\python.exe -m pytest -m slow
```

测试必须使用 `isolated_config` 等夹具，不能读写真实的 `data/`、`input/`、`output/` 或运行时 `config/*.yaml`。

## 代码与文档约定

1. 先读[编码规范](docs/development/coding-conventions.md)与[架构与数据流](docs/development/architecture.md)；改前端时再读[前端规范](docs/development/frontend-style.md)。
2. docstring 与 JSDoc 用英文；用户可见中文集中在 `src/messages.py`、CLI 输出与前端页面。
3. 改代码同时更新对应文档，对应关系见[关于开发文档](docs/development/about-docs.md)。
4. 不提交真实名片、真实联系人、密钥或运行时配置；示例统一使用合成数据。
5. 不新增 Emoji、ASCII art 或文件头版本号。
6. 改前端共享逻辑时补 Vitest 测试；只改样式或文案时按[测试](docs/development/testing.md#手动走查)走查。
7. 仓库级配置文件 (dotfiles、`*.yaml`、`*.toml`、`requirements*.txt`) 用英文注释，文件头写职责、维护方式与 See also；JSON 配置不写注释，说明见[仓库文件与配置](docs/development/repository-files.md)。

## 提交信息

使用 Conventional Commits，标题与正文用英文，例如：

```text
fix(ocr): retry QR decoding on the unrectified photo
feat(web): add per-user wechat marks
docs: clarify lan access boundary
```

用户可见变更写进 `CHANGELOG.md` 的 `Unreleased`。一个 PR 尽量只做一件事，便于 review 与回退。

## 分支与 PR

1. 从 `origin/main` 拉出短分支，例如 `fix/qr-retry`。
2. 保持 `main` 可发布；不要把多个不相关的改动混在同一个 PR。
3. PR 描述写清问题、方案、验证方式与对数据格式的影响。
4. 合并使用 squash merge，PR 标题就是最终提交标题。
5. 合并后删除分支。
6. 用户可见的改动由维护者合并前在生产机的验收实例上走查；外部贡献者不需要自建验收环境，按 PR 模板写清验证方式即可。

细节见[Git 与发布](docs/development/git-workflow.md)。

## 安全

漏洞不要公开提 issue，请按[安全策略](SECURITY.md)私下报告。
