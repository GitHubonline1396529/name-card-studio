"""Rule-extraction result container."""

from __future__ import annotations

from dataclasses import dataclass, field


@dataclass
class RuleResult:
    """Values, all candidates and layout hints produced by rule extraction."""

    values: dict[str, str] = field(
        default_factory=dict
    )  # 字段 -> 值（多值用 " / " 连接）
    candidates: dict[str, list[str]] = field(
        default_factory=dict
    )  # 所有命中项，供调试/提示
    hints: dict[str, list[str]] = field(
        default_factory=dict
    )  # 给 LLM 的版式提示
