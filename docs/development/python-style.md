# Python 规范

本页约束 `src/`、`tests/`、`scripts/` 下的 Python 代码。通用原则、语言边界与全量验证命令见 [编码规范](coding-conventions.md)，docstring 的完整样例见 [Docstring 示例](docstring-guide.md)。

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

## Docstring 规范

本项目的 docstring 注释非常重要，因为 MkDocs 会抽取 docstring，用于构建项目的 API 文档。

Docstring 不仅应当具有帮助性，同时应当具有指导性，告诉开发者应该怎么做；和文学性——不仅仅让 AI Agent 可以快速理解“此前开发的时候发生了什么”，也要让人类在审阅的时候有兴趣把代码继续读下去，而不仅仅是“我正确无误地理解这里没有任何潜在的问题”。

### 覆盖范围

必须写 docstring 的对象：

- 每个模块，即文件顶部第一段字符串；
- 每个公开类，即不以 `_` 开头的类；
- 每个公开方法，包括 `__init__`、property、`classmethod`、`staticmethod`；
- 每个公开的模块级函数。

可以豁免的对象：

- 以下划线开头的私有类、方法、函数；
- 定义在函数内部的闭包与回调，例如路由处理函数、线程池任务函数、进度回调；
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

## 相关页面

- [编码规范](coding-conventions.md)：语言边界、通用原则与验证命令；
- [前端规范](frontend-style.md)：JavaScript、HTML 与 CSS 规则；
- [Docstring 示例](docstring-guide.md)：五类对象的正例与错误对照；
- [测试](testing.md)：测试命名、夹具与前端测试。
