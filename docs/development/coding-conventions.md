# 编码规范

本文件是项目规范的索引与跨语言原则。`AGENTS.md` 只保留摘要与索引，出现冲突时以本页与对应分页为准；Git、分支、版本与发布流程见 [Git 与发布](git-workflow.md)。

相关页面：[Python 规范](python-style.md)、[前端规范](frontend-style.md)、[Markdown 文档规范](markdown-style.md)、[安全与路径脱敏](security.md)、[测试](testing.md)、[Docstring 示例](docstring-guide.md)、[文档工作流](docs-workflow.md)、[架构与数据流](architecture.md)。

## 适用范围

- `src/`、`tests/`、`scripts/` 下的 Python 代码，规则见 [Python 规范](python-style.md)。
- `web/` 下的 JavaScript、HTML、CSS 与 `tests/web/` 下的前端测试，规则见 [前端规范](frontend-style.md)。
- `docs/`、`README.md`、`AGENTS.md` 等 Markdown 文档，规则见 [Markdown 文档规范](markdown-style.md)。
- `mkdocs.yml`、`pyproject.toml`、`package.json` 等工程配置。
- 仓库级配置文件，包括 dotfiles、`*.yaml`、`*.toml`、`requirements*.txt` 与 `.github/**`，规则见 [仓库文件与配置](repository-files.md)。
- 接口、页面与日志中的部署信息与路径，规则见 [安全与路径脱敏](security.md)。

## 通用原则

- 保持函数短小，遵循 KISS；优先删除分支与重复，而不是增加抽象。
- 只在逻辑不直观时写注释，注释解释“为什么”而不是“做了什么”。
- 不新增 Emoji、ASCII art 或文件头版本号；版本只写 `pyproject.toml`。
- 用户可见中文集中管理，开发者看到的内容保持英文语境。
- 新增行为先补测试或护栏，再改实现；兼容性约定不能只靠口头说明。
- 文档与代码在同一次改动内完成，不把“以后补文档”留到下一轮。

## 语言边界

| 位置 | 语言 | 说明 |
|---|---|---|
| 标识符、模块名、变量名 | 英文 | 不使用拼音缩写 |
| Python docstring | 英文 | 见 [Python 规范](python-style.md#docstring-规范) |
| JavaScript JSDoc 与注释 | 英文 | 导出函数必须写 JSDoc |
| `logging` 日志 | 英文 | 面向开发者 |
| 内部异常文本 | 英文 | 不含用户提示 |
| `src/messages.py` | 中文 | 所有用户可见后端口径的唯一来源 |
| CLI `print()` | 中文 | 面向用户，可引用 `messages` |
| 前端用户可见文本 | 中文 | 位于 HTML 或对应渲染函数 |
| Python 代码注释 | 中文可接受 | 说明业务原因，避免逐行翻译 |
| `config/*.yaml` | 英文注释 | 面向开发者；字段中文说明见 `docs/reference/` |
| `config/prompts/zh/` | 中文 | LLM 提示词内容 |
| `.github/ISSUE_TEMPLATE/*.yml` | 中文 | 面向 issue 提交者的表单标签 |
| 配置文件中的显示名与描述 | 中文可保留 | 用户可见值，不强制翻译 |
| `docs/`、`README.md` | 中文 | 排版规则见 [Markdown 文档规范](markdown-style.md) |

原则：**用户看到的中文集中在 `messages.py`、CLI 与前端页面，开发者看到的内容用英文。** 这样日志、异常栈、docstring 与 JSDoc 能保持一致的英文语境，同时不牺牲中文用户提示。

## 规范分页

| 主题 | 页面 |
|---|---|
| Python 风格与 docstring | [Python 规范](python-style.md) |
| JavaScript、HTML、CSS 与前端测试 | [前端规范](frontend-style.md) |
| Markdown 段落、标题、列表、链接与排版 | [Markdown 文档规范](markdown-style.md) |
| 路径脱敏、XSS、CSRF、密钥与依赖 | [安全与路径脱敏](security.md) |
| 测试命令、布局、命名与手动走查 | [测试](testing.md) |
| 提交信息、分支、版本与发布 | [Git 与发布](git-workflow.md) |
| docstring 正例与错误对照 | [Docstring 示例](docstring-guide.md) |

## 项目硬约束

- **OCR 引擎不是线程安全的**，所有 OCR 调用必须经过全局锁串行。
- **`meta.json` 字段与 Excel 列顺序是兼容性约定**，改动前先补测试并更新 `docs/reference/data-format.md`。
- **`data/` 是唯一数据源**，不提交、不手工改写、测试使用临时目录。
- **真实名片照片与运行时配置不入版本库**，包括 `input/`、`samples/`、`output/` 与 `config/*.yaml` 中的本地配置。
- **版本只写在 `pyproject.toml`**，不在源码文件头记录版本；WebUI 的版本读取方式按 [Git 与发布](git-workflow.md) 实施。
- **仓库内部配置文件用英文注释并写文件头**：文件头写职责、维护方式与 See also，不写作者、日期或版本；用户可见的显示名、提示词与中文参考页保持中文。规则见 [仓库文件与配置](repository-files.md)。
- **改 prompt 不需要手动升版本**，缓存键包含 prompt 内容摘要。
- **图片与二维码不出本机**，只有 OCR 文本可能发送给云端模型。
- **不向 WebUI 暴露部署路径**：绝对路径只在后端使用，接口返回项目相对路径或文件名。
- **新增用户可见提示**先加到 `src/messages.py`，不在业务代码里散落中文字符串。
- **前端不引入构建步骤**：`web/` 直接由 FastAPI 托管，Node 只用于 lint、格式化与测试。
- **所有动态 HTML 插值必须转义**：前端使用 `esc()` 或 `textContent`，不使用未转义的服务端数据。
- **改 `web/` 必须通过前端检查**：提交前运行 `npm run check`，CI 会重复执行。

## 验证

以下命令假定已激活虚拟环境，`python` 指 `.venv` 内的解释器：

```powershell
python -m ruff format --check .
python -m ruff check .
python -m yamllint --strict .
python -m pytest
python -m mkdocs build --strict
```

修改前端时增加：

```powershell
npm ci
npm run check
```

提交前检查：

| 项目 | 通过标准 |
|---|---|
| 格式 | `ruff format --check` 无输出；`npm run format:check` 通过 |
| Lint | `ruff check` 输出 `All checks passed!`；ESLint、Stylelint、html-validate 无错误 |
| 配置 | dotfiles、YAML、TOML 与 `requirements*.txt` 有英文文件头；`yamllint --strict .` 通过 |
| Docstring | Python 公开符号无缺失，`Args:` 与签名一致；JS 导出函数有 JSDoc |
| 测试 | `pytest` 与 `npm run test` 全部通过，且未触碰真实 `data/` |
| 文档 | `mkdocs build --strict` 通过，无折行、无 ASCII art、无全角括号 |
| 数据 | `data/`、`input/`、`output/` 与 `config/prompts/` 未被意外修改 |
| 前端 | 新增或修改的交互已按 [测试](testing.md#手动走查) 走查 |
