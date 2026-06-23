"""SynthFlow: A pluggable Yosys synthesis flow component.

可插拔的 Yosys 综合流程封装，支持不同 RTL 设计、工艺库和综合策略。
可集成到任何 RTL-to-GDS 流程中作为综合阶段组件。
"""

from synthflow.config import (
    DesignConfig,
    TechnologyConfig,
    ConstraintsConfig,
    FlowOptions,
    ClockConstraint,
    ResetConstraint,
)
from synthflow.result import SynthesisResult, TimingResult
from synthflow.flow import YosysSynthFlow, synthesize

__all__ = [
    "DesignConfig",
    "TechnologyConfig",
    "ConstraintsConfig",
    "FlowOptions",
    "ClockConstraint",
    "ResetConstraint",
    "SynthesisResult",
    "TimingResult",
    "YosysSynthFlow",
    "synthesize",
]

__version__ = "0.1.0"
