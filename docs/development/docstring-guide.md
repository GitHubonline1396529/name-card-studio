# Docstring 示例

本页给出五类对象的完整写法与常见错误对照。规则条文见[编码规范](coding-conventions.md#docstring-规范)，本页只提供可直接模仿的样例。

## 段落速查

| 顺序 | 段落 | 是否必需 |
|---|---|---|
| 1 | 一句话摘要 | 必需 |
| 2 | 正文说明 | 可选 |
| 3 | `Note:` | 可选 |
| 4 | `Args:` | 有参数时必需 |
| 5 | `Returns:` 或 `Yields:` | 返回非 `None` 时必需 |
| 6 | `Raises:` | 主动抛异常时必需 |
| 7 | `See Also:` | 可选 |
| 8 | `Example:` | 可选 |

## 模块

模块 docstring 放在文件最上方，`from __future__ import annotations` 之前。

```python
"""Rule-based field extraction for business cards.

Contact fields are extracted with regular expressions; the LLM only handles
semantic fields. This module is the stable entry point for `extract`,
`normalize_mobile` and the other normalizers.

See Also:
    `src.pipeline.merge`: validates and scores the extracted values.
"""
```

要点：

- 首行说明模块职责，不写“这个模块包含一些函数”。
- 正文说明边界与不变量。
- 模块级 `See Also:` 用来指向主要调用方或被调用方。

## 类与 Attributes

```python
@dataclass
class RuleResult:
    """Values, candidates and layout hints produced by rule extraction.

    Attributes:
        values: Final field values keyed by field name.
        candidates: Every matched value per field, used for debugging.
        hints: Layout hints passed to the LLM prompt.
    """

    values: dict[str, str] = field(default_factory=dict)
    candidates: dict[str, list[str]] = field(default_factory=dict)
    hints: dict[str, list[str]] = field(default_factory=dict)
```

要点：

- 类摘要说明“是什么”，不逐字段复述类型。
- 公开字段统一放进 `Attributes:`，字段本身不再写行尾注释。
- 有 `__init__` 且参数语义复杂时，`__init__` 单独写 `Args:`；`@dataclass` 自动生成的初始化不需要。

## 函数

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

    Raises:
        ValueError: If `raw` is empty after removing separators.

    See Also:
        `normalize_mobile`: mobile numbers follow a different digit rule.
    """
```

要点：

- 摘要用祈使句，直接写 `Normalize ...`。
- 参数说明写语义与格式，不重复 `str`。
- `Returns:` 单行，把 `None` 的含义写清。
- `Raises:` 写触发条件，不写“可能抛出”。
- 真正不会抛异常时不要保留空的 `Raises:` 段。

## Property

```python
@property
def mean_score(self) -> float:
    """Return the length-weighted mean confidence of all OCR lines.

    Returns:
        Mean confidence in the range 0.0 to 1.0, or `0.0` without lines.
    """
```

要点：

- property 也算公开方法，必须写 docstring。
- 摘要描述“返回什么”，不描述实现细节。
- 只读属性不需要 `Args:`。

## 异常

```python
class CardNotFound(CardError):
    """Raised when a requested card or image does not exist.

    Note:
        The web layer maps this exception to HTTP 404.
    """
```

要点：

- 异常类摘要以 `Raised when ...` 开头。
- 用 `Note:` 说明上层的处理方式，例如 HTTP 状态码映射。
- 不在异常 docstring 里写用户提示原文，提示统一放 `src/messages.py`。

## 回调与私有函数

以下对象可以豁免 docstring：

- 定义在函数内部的闭包，例如 FastAPI 路由处理函数、线程池任务函数。
- 以下划线开头的私有函数与私有类。
- 只做一行转发的 `__repr__`。

即便如此，私有函数在逻辑不直观时仍建议写一句摘要，说明它为什么存在。

## 常见错误对照

| 错误写法 | 问题 | 正确写法 |
|---|---|---|
| 用 `:class:` 这类 RST 角色引用类 | mkdocstrings 不解析 | 直接用 `CardStore` 加单反引号 |
| 用 RST 双反引号标记参数 | 渲染成多余的反引号 | 单反引号，例如 `raw` |
| `raw (str): 输入号码。` | 重复类型，且句末标点不统一 | `raw: Number as it appears in the OCR text.` |
| `Note:` 内容顶格 | griffe 不把内容关联到段落 | 内容缩进 4 空格 |
| 多行 `Returns:` | griffe 拆成多条 entry | 合并为单行，细节移到正文 |
| `This function returns ...` | 不是祈使句 | `Return ...` |
| 摘要没有句号 | `D400` 报错 | 摘要以句号结尾 |
| `Args:` 漏参数 | `D417` 报错，且文档与签名不一致 | 与签名逐项对应 |
| 中文 docstring | 与代码语境不一致 | 英文 docstring，中文只放 `messages.py` |
| 单行 docstring 写成三行 | `D200` 报错 | `"""Return ..."""` 保持单行 |

## 渲染验证

改完 docstring 后按以下顺序验证：

1. 运行 `ruff check`，确认 `D` 系列规则无报错。
2. 运行 `mkdocs build --strict`，确认 griffe 解析无警告。
3. 打开 API 参考页，检查摘要、段落头、`Args:` 列表与交叉引用是否正常。
4. 若出现多条 `Returns` 表格行，说明写法仍是多行，需要合并。

```powershell
.\.venv\Scripts\python.exe -m ruff check .
.\.venv\Scripts\python.exe -m mkdocs build --strict
```
