"""Yosys 报告解析器。

从 Yosys 的 stat 报告和日志中提取面积、单元数量、触发器数量等统计信息。
"""

from __future__ import annotations

import json
import re
from pathlib import Path
from typing import Optional

from synthflow.result import SynthesisResult


class ReportParser:
    """解析 Yosys 综合报告。

    支持两种格式：
    1. stat -json 输出的 JSON 格式（首选）
    2. stat 文本报告（回退）
    """

    # 匹配 "Number of cells: 1234"
    _RE_NUM_CELLS = re.compile(r"Number of cells:\s+(\d+)")
    # 匹配 "  DFF 123" 之类的行
    _RE_CELL_LINE = re.compile(r"^\s+(\S+)\s+(\d+)\s*$")
    # 匹配 "Chip area for module: 1234.56"
    _RE_AREA = re.compile(r"Chip area.*?:\s+([\d.]+)")
    # 匹配 "$_DFF_" 或 "SDFF" 触发器
    _RE_FF = re.compile(r"(DFF|SDFF|dff)", re.IGNORECASE)

    def parse(
        self,
        result: SynthesisResult,
        stat_json_path: Optional[Path] = None,
        stat_rpt_path: Optional[Path] = None,
        log_path: Optional[Path] = None,
    ) -> SynthesisResult:
        """解析报告并填充 result 对象。"""

        # 优先解析 JSON 格式
        if stat_json_path and stat_json_path.exists():
            self._parse_json(result, stat_json_path)
        elif stat_rpt_path and stat_rpt_path.exists():
            self._parse_text_report(result, stat_rpt_path)

        # 从日志中提取警告和错误
        if log_path and log_path.exists():
            self._parse_log(result, log_path)

        return result

    def _parse_json(self, result: SynthesisResult, json_path: Path) -> None:
        """解析 stat -json 输出。"""
        try:
            data = json.loads(json_path.read_text())
        except (json.JSONDecodeError, OSError):
            return

        # Yosys stat JSON 格式:
        # { "modules": { "top": { "num_cells": N, "num_wires": N, ... } } }
        # 或包含 "area" 字段
        modules = data.get("modules", {})
        top_module = modules.get(result.top, {})

        if "num_cells" in top_module:
            result.cell_count = top_module["num_cells"]

        # 统计触发器
        cells = top_module.get("cells", {})
        ff_count = 0
        num_cells = {}
        for cell_name, count in cells.items():
            num_cells[cell_name] = count
            if self._RE_FF.search(cell_name):
                ff_count += count
        result.flop_count = ff_count if ff_count > 0 else None
        result.num_cells = num_cells

        # 面积信息
        if "area" in top_module:
            result.area = float(top_module["area"])
        elif "area" in data:
            result.area = float(data["area"])

    def _parse_text_report(self, result: SynthesisResult, rpt_path: Path) -> None:
        """解析 stat 文本报告。"""
        try:
            text = rpt_path.read_text()
        except OSError:
            return

        # 总单元数
        m = self._RE_NUM_CELLS.search(text)
        if m:
            result.cell_count = int(m.group(1))

        # 面积
        m = self._RE_AREA.search(text)
        if m:
            result.area = float(m.group(1))

        # 统计各类型单元和触发器
        ff_count = 0
        num_cells = {}
        for line in text.splitlines():
            m = self._RE_CELL_LINE.match(line)
            if m:
                cell_type = m.group(1)
                count = int(m.group(2))
                num_cells[cell_type] = count
                if self._RE_FF.search(cell_type):
                    ff_count += count
        result.num_cells = num_cells
        if ff_count > 0:
            result.flop_count = ff_count

    def _parse_log(self, result: SynthesisResult, log_path: Path) -> None:
        """从 Yosys 日志中提取警告和错误。"""
        try:
            text = log_path.read_text()
        except OSError:
            return

        for line in text.splitlines():
            stripped = line.strip()
            if stripped.startswith("Warning:"):
                result.warnings.append(stripped)
            elif stripped.startswith("ERROR:") or stripped.startswith("Error:"):
                result.errors.append(stripped)
