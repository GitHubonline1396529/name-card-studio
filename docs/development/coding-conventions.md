# 编码规范

本文件是项目代码与文档的规范源。`AGENTS.md` 只保留摘要与索引，出现冲突时以本文件为准；Git、分支、版本与发布流程见[Git 与发布](git-workflow.md)。

相关页面：[关于开发文档](about-docs.md)、[Docstring 示例](docstring-guide.md)、[文档工作流](docs-workflow.md)、[测试](testing.md)、[架构与数据流](architecture.md)。

## 适用范围

- `src/`、`tests/`、`scripts/` 下的 Python 代码。
- `docs/`、`README.md`、`AGENTS.md` 等 Markdown 文档。
- `mkdocs.yml`、`pyproject.toml` 等工程配置。

## Python 风格

- 使用 Python 3.11 及以上版本。
- 使用 `ruff format` 格式化，行宽 80 列，配置在 `pyproject.toml`。
- 每个模块顶部写 `from __future__ import annotations`，位于模块 docstring 之后。
- 所有函数签名必须有类型注解，返回 `None` 也要写。
- 路径统一用 `pathlib.Path`，不拼接裸字符串。
- 纯数据容器优先用 `@dataclass(slots=True)`；需要额外行为的类才用普通类。
- 保持函数短小，遵循 KISS；只在逻辑不直观时写注释，注释解释“为什么”而不是“做了什么”。
- 日志用 `logging`，不要用 `print`；CLI 的用户输出是例外，允许使用 `print`。
- 如非软件功能需要，源码不使用任何的 Emoji。
- 用户可见异常使用 `src/core/errors.py` 的领域异常，便于 Web 层映射 4xx。

## 语言边界

| 位置 | 语言 | 说明 |
|---|---|---|
| 标识符、模块名、变量名 | 英文 | 不使用拼音缩写 |
| docstring | 英文 | 见下文 Docstring 规范 |
| `logging` 日志 | 英文 | 面向开发者 |
| 内部异常文本 | 英文 | 不含用户提示 |
| `src/messages.py` | 中文 | 所有用户可见后端口径的唯一来源 |
| CLI `print()` | 中文 | 面向用户，可引用 `messages` |
| 代码注释 | 中文可接受 | 说明业务原因，避免逐行翻译 |
| `config/*.yaml` | 中文注释 | 面向用户的配置说明 |
| `config/prompts/zh/` | 中文 | LLM 提示词 |
| `docs/`、`README.md` | 中文 | 排版规则见下文 Markdown 文档规范 |

原则：**用户看到的中文集中在 `messages.py` 与 CLI，开发者看到的内容用英文。** 这样日志、异常栈与 docstring 能保持一致的英文语境，同时不牺牲中文用户提示。

## Docstring 规范

本项目的 docstring 注释非常重要，因为 MkDocs 会抽取 docstring，用于构建项目的 API 文档。

Docstring 不仅应当具有帮助性，同时应当具有指导性，告诉开发者应该怎么做；和文学性——不仅仅让 AI Agent 可以快速理解“此前开发的时候发生了什么”，也要让人类在审阅的时候有兴趣把代码继续读下去，而不仅仅是“我正确无误地理解这里没有任何潜在的问题”。

### 覆盖范围

必须写 docstring 的对象：

- 每个模块，即文件顶部第一段字符串。
- 每个公开类，即不以 `_` 开头的类。
- 每个公开方法，包括 `__init__`、property、`classmethod`、`staticmethod`。
- 每个公开的模块级函数。

可以豁免的对象：

- 以下划线开头的私有类、方法、函数。
- 定义在函数内部的闭包与回调，例如路由处理函数、线程池任务函数、进度回调。
- `__repr__` 等实现显而易见且只有一行的 dunder 方法。

!!! caution "豁免只针对 docstring 要求"
    注意：豁免只针对 docstring 要求，命名与类型注解要求不变。

!!! note "当前强制力"
    ruff 已启用 `D` 规则并采用 Google 约定，缺 docstring、摘要标点不规范、`Args:` 与签名不一致都会直接报错；段落内容是否写得准确仍需人工审。

### 基本结构

遵循 Google Python Style Guide 文档字符串格式 (`Args:`、`Returns:`、`Raises:`)，

```python
def normalize_landline(raw: str) -> str | None:
    """Normalize a mainland landline or hotline number.

    The `+86` prefix is dropped and a missing leading zero is restored for
    numbers written as `+86 21 6677 5102`.

    Note:
        Hotlines such as `400` and `800` share this function, so callers do
        not need to try both normalizers.

    Args:
        raw: Number as it appears in the OCR text.

    Returns:
        Hyphenated number, or `None` when the digits do not fit.

    See Also:
        `normalize_mobile`: mobile numbers follow a different digit rule.
    """
```

硬性要求：

- 首行是一句话摘要，使用祈使句，以句号结尾，不超过一行。
- 摘要与正文之间空一行。
- 正文可选，用于说明边界、前提、算法或兼容性原因。其长度和详细程度取决于所实现功能的复杂程度。
- 段落顺序固定：正文、`Note:`、`Args:`、`Returns:` 或 `Yields:`、`Raises:`、`See Also:`、`Example:`。
- 段落头单独一行，内容相对段落头缩进 4 空格。
- docstring 内的折行仍遵守 80 列；续行相对内容起点再缩进 4 空格。

### 段落清单

| 段落 | 何时使用 | 写法 |
|---|---|---|
| `Args:` | 有参数且语义需要说明 | 每行 `name: description.`，不写类型 |
| `Returns:` | 返回值不是 `None` | 单行描述，写清 `None` 的含义 |
| `Yields:` | 生成器函数 | 与 `Returns:` 写法一致 |
| `Raises:` | 函数体显式 `raise` 异常 | `ExceptionType: 触发条件。` |
| `Attributes:` | 类的公开字段 | 每行 `name: description.`，放在类 docstring |
| `Note:` | 需要提醒的关键约束 | 内容缩进 4 空格，可多段 |
| `See Also:` | 关联函数或调用位置 | 每行 `symbol`: 为什么相关 |
| `Example:` | 用法不直观 | 代码块前空一行，代码块标语言 |

补充约定：

- 类型只写在签名注解里，不在 `Args:` 中重复，例如不写 `raw (str): ...`。
- `Args:` 的参数列表必须与签名一一对应，顺序一致，包括仅关键字参数。
- `Returns:` 保持单行，避免 griffe 把多行解析成多条 entry。
- 函数返回 `None` 时可以省略 `Returns:`，除非 `None` 本身有特殊语义。
- `Raises:` 只列函数体主动抛出的异常，不列可能透传的第三方异常。
- 类字段用 `Attributes:` 统一说明，不用逐字段行尾注释。
- 摘要不使用 `This function ...`、`This method ...` 这类主语，直接写动作。

### Markdown 内联规则

docstring 会由 mkdocstrings 渲染为 API 文档，内联标记必须使用 Markdown：

- 代码与符号引用用单反引号 `` `code` ``，不用 RST 双反引号。
- 交叉引用直接写 `` `ClassName` ``、`` `method_name` ``，不用 `:class:`、`:meth:`、`:func:` 等 Sphinx 角色。
- 正文提到参数名时用 `` `param_name` ``，不用斜体。
- 强调可用 `**bold**` 或 `*italic*`。
- 段落内不要使用 `---` 分隔线。
- 代码块必须标语言，例如 ```python，不要留空。

### 已知渲染局限

griffe 会把 `Returns:` 段落中的每一行文本解析成独立的 return entry，多行描述在 API 文档里会呈现为多条表格行。因此 `Returns:` 必须写成单行；确实需要展开说明时，把细节写进正文或 `Note:`。

## Markdown 文档规范

适用于 `docs/` 下所有页面、`README.md`、`AGENTS.md`。

### 段落

- 一个自然段写成一行，段内不硬折行，由编辑器自动换行。
- 段落之间空一行。
- 不在文档中手工折行到 80 列；80 列规则只约束 `.py` 文件。
- 每个 Markdown 文件的末尾应当保留一个换行。

### 标题

- 每个页面只有一个一级标题 `#`。
- 正文从二级标题 `##` 开始，层级不跳级。
- 标题使用名词短语，不使用句号结尾。
- 标题文字保持稳定，避免频繁改名导致外链锚点失效。

### 列表

- 无序列表用于并列项，有序列表用于步骤或优先级。
- 条目是完整句子时，以句号、感叹号或问号结尾。
- 条目不是完整句子时，以分号结尾；最后一项可以省略标点。
- 多级列表统一用 4 空格缩进，否则 MkDocs 渲染层级会错乱。
- 不在列表项之间插入空行，除非该项包含多段内容。
- 待办清单用 `- [ ]` 与 `- [x]`，站点渲染为静态复选框；勾选状态以源码为准，点击不会保存。

### 表格

- 参数、接口、状态码、文件职责等对照信息优先用表格。
- 表头必须明确，避免出现空白表头。
- 表格行内不写换行，长内容移到表格外的说明段落。

### 代码块

- 代码块必须标注语言，例如 `powershell`、`python`、`json`、`yaml`、`markdown`。
- 不使用代码块绘制目录树、流程图或箭头图。
- 命令示例优先写成跨平台可用的形式：解释器写 `python`、`pip`，复制用 `cp`，路径用正斜杠，因为 PowerShell 都接受这些写法。
- 用简写时，必须在页面内说明 `python` 指仓库虚拟环境中的解释器，写法见[快速开始](../usage/quickstart.md#命令写法)。
- 需要脱离虚拟环境直接运行时，例如给 AI 助手的命令、CI 与排障步骤，写完整路径 `.\.venv\Scripts\python.exe`，避免因未激活而用错解释器。

### 链接与锚点

- 站内链接使用相对路径加 `.md` 后缀，例如 `[测试](testing.md)`。
- 跨页锚点使用标题文字对应的中文锚点，例如 `[排版](#markdown-文档规范)`。
- 标题文字可能变动时，用显式锚点 `## 标题 { #some-id }`，并在引用方使用 `#some-id`。
- 不依赖 `_1`、`_2` 这类由重复标题自动派生的锚点。

### 提示块

- 提示使用 Material 的 `!!! note`、`!!! warning`、`!!! tip` 语法。
- 提示内容缩进 4 空格。
- 不使用 RST 的 `.. note::` 指令。

### 中文排版

- 中文与英文、数字之间留 1 个空格，例如 `Python 3.11`、`80 列`、`ruff 检查`。
- 中文文本中的括号使用半角 `()`，并在括号前留 1 个空格，例如 `默认端口 (8765)`。
- 括号与中文标点相邻时不再额外加空格，例如 `看这里 (推荐)。`。
- 括号内是纯中文时也使用半角括号，保持全文一致。
- 中文句子使用中文标点，英文句子使用英文标点，不混用。
- 专有名词保留官方写法，例如 `WebUI`、`MkDocs`、`FastAPI`、`meta.json`。

### 禁止项

- 禁止 ASCII art，包括目录树、箭头流程图、方框示意图。
- 禁止无意义的 `---` 分隔线。
- 禁止在正文中硬折行。
- 禁止把完整段落塞进表格单元格。
- 禁止在文档里粘贴大段与当前任务无关的源码。

## 测试规范

- 测试文件放在 `tests/`，文件名以 `test_` 开头。
- 测试函数命名格式为 `test_<被测对象>_<场景>`，例如 `test_normalize_landline_hotline`。
- 共享数据放在 `tests/conftest.py`，用 pytest fixture 管理。
- 边界值与异常数据在测试函数内现场构造，不放进共享 fixture。
- 异步测试不需要手动加 `@pytest.mark.asyncio`，`asyncio_mode = "auto"` 已生效。
- 测试代码遵守与业务代码相同的风格：80 列、Google 风格 docstring、英文注释与 docstring。
- 测试不得读写真实 `data/`，统一使用 `isolated_config`。

## 提交规范

仓库初始化计划与完整流程见[Git 与发布](git-workflow.md)。初始化 Git 后，提交信息遵循 Conventional Commits：

- 格式为 `type(scope): short description`。
- 标题与正文用英文，标题全小写，末尾不加句号，不使用 emoji。
- 默认开短分支，`main` 只接受白名单内的单提交改动，见[Git 与发布](git-workflow.md#分支与合并)。
- 用户可见变更同步写入根目录 `CHANGELOG.md` 的 `Unreleased` 段落。
- 类型、scope、正文与脚注的完整规则见[Git 与发布](git-workflow.md#提交信息规范)。

## 部署信息与路径脱敏

WebUI 与 HTTP 接口最终会作为网站服务运行，服务器本机的绝对路径、配置文件位置、日志位置和可执行文件位置都属于部署信息，不应出现在页面或接口响应中。

- 后端内部继续用 `pathlib.Path` 处理绝对路径，跨出接口边界前必须转换：项目内路径写成相对项目根目录的正斜杠形式，例如 `models/Qwen3-4B-Instruct-2507/Qwen3-4B-Instruct-2507-Q4_K_M.gguf`。
- 项目外路径只保留文件名，必要时带一级父目录，不带盘符和用户目录。统一使用 `src/core/fs.py` 的 `display_path`。
- 不返回 `config_path`、`log_path`、`exe` 的解析结果，也不返回 `BASE_DIR` 原文。
- 错误提示同样脱敏。`src/messages.py` 中带 `{path}` 的文案，调用方传入的必须是相对路径或文件名。
- 日志正文可能天然含绝对路径，回传前用 `redact_text` 替换项目根目录，其他绝对路径压成文件名。
- 配置里优先保存相对路径；只有确实需要外挂目录时才写绝对路径，并接受它在管理员视图中出现。
- 管理员功能上线后，敏感字段只放在管理员路由和管理员字段中，公开接口保持脱敏口径，不用前端隐藏代替后端过滤。

新增或修改接口时自查三项：响应体是否含盘符或以 `/` 开头的路径，错误分支是否直接回传异常原文，前端是否把路径塞进 `title`、`value` 或日志框。

## 项目硬约束

- **OCR 引擎不是线程安全的**，所有 OCR 调用必须经过全局锁串行。
- **`meta.json` 字段与 Excel 列顺序是兼容性约定**，改动前先补测试并更新 `docs/reference/data-format.md`。
- **`data/` 是唯一数据源**，不提交、不手工改写、测试使用临时目录。
- **真实名片照片与运行时配置不入版本库**，包括 `input/`、`samples/`、`output/` 与 `config/*.yaml` 中的本地配置。
- **版本只写在 `pyproject.toml`**，不在源码文件头记录版本；WebUI 的版本读取方式按[Git 与发布](git-workflow.md)实施。
- **改 prompt 不需要手动升版本**，缓存键包含 prompt 内容摘要。
- **图片与二维码不出本机**，只有 OCR 文本可能发送给云端模型。
- **不向 WebUI 暴露部署路径**：绝对路径只在后端使用，接口返回项目相对路径或文件名。
- **新增用户可见提示**先加到 `src/messages.py`，不在业务代码里散落中文字符串。

## 验证

以下命令假定已激活虚拟环境，`python` 指 `.venv` 内的解释器：

```powershell
python -m ruff format --check .
python -m ruff check .
python -m pytest
python -m mkdocs build --strict
```

提交前检查：

| 项目 | 通过标准 |
|---|---|
| 格式 | `ruff format --check` 无输出 |
| Lint | `ruff check` 输出 `All checks passed!` |
| Docstring | 公开符号无缺失，`Args:` 与签名一致 |
| 测试 | 全部通过，且未触碰真实 `data/` |
| 文档 | `mkdocs build --strict` 通过，无折行、无 ASCII art、无全角括号 |
| 数据 | `data/` 与 `config/prompts/` 未被意外修改 |
