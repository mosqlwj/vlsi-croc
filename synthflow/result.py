"""综合结果数据结构。"""

from __future__ import annotations

from dataclasses import dataclass, field
from pathlib import Path
from typing import Optional


@dataclass
class SynthesisResult:
    """Yosys 综合结果。

    包含综合是否成功、输出文件路径、面积/单元统计等信息。
    """

    success: bool
    top: str
    output_dir: Path

    # 输出文件路径
    netlist_path: Optional[Path] = None
    json_path: Optional[Path] = None
    blif_path: Optional[Path] = None
    openroad_netlist_path: Optional[Path] = None
    log_path: Optional[Path] = None
    stat_report_path: Optional[Path] = None

    # 统计信息（从 stat 报告解析）
    area: Optional[float] = None
    cell_count: Optional[int] = None
    flop_count: Optional[int] = None
    num_cells: dict[str, int] = field(default_factory=dict)

    # 诊断信息
    warnings: list[str] = field(default_factory=list)
    errors: list[str] = field(default_factory=list)
    yosys_version: Optional[str] = None

    def __str__(self) -> str:
        status = "SUCCESS" if self.success else "FAILED"
        lines = [f"Synthesis {status}: {self.top}"]
        if self.area is not None:
            lines.append(f"  Area: {self.area:.2f} um²")
        if self.cell_count is not None:
            lines.append(f"  Cells: {self.cell_count}")
        if self.flop_count is not None:
            lines.append(f"  Flip-flops: {self.flop_count}")
        if self.netlist_path:
            lines.append(f"  Netlist: {self.netlist_path}")
        if self.errors:
            lines.append(f"  Errors: {len(self.errors)}")
        return "\n".join(lines)


@dataclass
class TimingResult:
    """静态时序分析结果（如果集成 OpenSTA）。"""

    success: bool
    wns: Optional[float] = None  # Worst Negative Slack (ns)
    tns: Optional[float] = None  # Total Negative Slack (ns)
    fmax_mhz: Optional[float] = None
    report_path: Optional[Path] = None
    violations: list[str] = field(default_factory=list)

    def __str__(self) -> str:
        lines = ["Timing Result:"]
        if self.wns is not None:
            lines.append(f"  WNS: {self.wns:.3f} ns")
        if self.tns is not None:
            lines.append(f"  TNS: {self.tns:.3f} ns")
        if self.fmax_mhz is not None:
            lines.append(f"  Fmax: {self.fmax_mhz:.2f} MHz")
        return "\n".join(lines)
