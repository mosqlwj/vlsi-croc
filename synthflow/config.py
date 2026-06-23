"""Configuration dataclasses for SynthFlow.

所有配置对象使用 dataclass，支持从 YAML 字典直接构造，
屏蔽 RTL 项目差异（DesignConfig）和工艺库差异（TechnologyConfig）。
"""

from __future__ import annotations

from dataclasses import dataclass, field
from pathlib import Path
from typing import Optional, Union


PathLike = Union[str, Path]


@dataclass
class ClockConstraint:
    """单个时钟约束。"""

    name: str
    port: str
    period_ns: float


@dataclass
class ResetConstraint:
    """单个复位约束。"""

    name: str
    port: str
    active_low: bool = True


@dataclass
class DesignConfig:
    """RTL 设计描述，屏蔽不同项目差异。

    通过此对象传入 top module、RTL 文件列表、include 路径、宏定义等，
    使综合脚本不写死任何设计特定信息。
    """

    name: str
    top: str
    rtl_files: list[PathLike] = field(default_factory=list)
    include_dirs: list[PathLike] = field(default_factory=list)
    defines: list[str] = field(default_factory=list)
    filelists: list[PathLike] = field(default_factory=list)
    blackbox_files: list[PathLike] = field(default_factory=list)
    # yosys-slang 前端（推荐用于 SystemVerilog）
    use_slang_frontend: bool = False
    slang_args: list[str] = field(default_factory=list)

    def resolved_rtl_files(self, base: Optional[PathLike] = None) -> list[str]:
        """返回解析后的绝对路径 RTL 文件列表。"""
        b = Path(base) if base else Path.cwd()
        return [str(Path(f).resolve() if Path(f).is_absolute() else (b / f).resolve())
                for f in self.rtl_files]

    def resolved_include_dirs(self, base: Optional[PathLike] = None) -> list[str]:
        b = Path(base) if base else Path.cwd()
        return [str(Path(d).resolve() if Path(d).is_absolute() else (b / d).resolve())
                for d in self.include_dirs]

    def resolved_blackbox_files(self, base: Optional[PathLike] = None) -> list[str]:
        b = Path(base) if base else Path.cwd()
        return [str(Path(f).resolve() if Path(f).is_absolute() else (b / f).resolve())
                for f in self.blackbox_files]

    def resolved_filelists(self, base: Optional[PathLike] = None) -> list[str]:
        b = Path(base) if base else Path.cwd()
        return [str(Path(f).resolve() if Path(f).is_absolute() else (b / f).resolve())
                for f in self.filelists]

    @classmethod
    def from_dict(cls, d: dict) -> "DesignConfig":
        return cls(
            name=d["name"],
            top=d["top"],
            rtl_files=d.get("rtl_files", []),
            include_dirs=d.get("include_dirs", []),
            defines=d.get("defines", []),
            filelists=d.get("filelists", []),
            blackbox_files=d.get("blackbox_files", []),
            use_slang_frontend=d.get("use_slang_frontend", False),
            slang_args=d.get("slang_args", []),
        )


@dataclass
class TechnologyConfig:
    """目标工艺库描述，屏蔽不同工艺库差异。

    包含 Liberty 文件、LEF 文件、dont_use 列表、tie cell、buffer cell 等。
    不同工艺（Sky130/GF180/Nangate45/ASAP7/IHP-SG13G2）通过此对象描述。
    """

    name: str
    liberty_files: list[PathLike] = field(default_factory=list)
    lef_files: list[PathLike] = field(default_factory=list)
    techmap_files: list[PathLike] = field(default_factory=list)
    dont_use: list[str] = field(default_factory=list)
    tiehi_cell: Optional[str] = None
    tielo_cell: Optional[str] = None
    # tie cell 的输出端口名（用于 hilomap），如 IHP 的 "L_HI"/"L_LO"
    tiehi_port: Optional[str] = None
    tielo_port: Optional[str] = None
    buffer_cell: Optional[str] = None
    inverter_cell: Optional[str] = None
    driving_cell: Optional[str] = None

    def primary_liberty(self) -> Optional[str]:
        """返回第一个 Liberty 文件路径（用于 ABC 映射）。"""
        return str(self.liberty_files[0]) if self.liberty_files else None

    def resolved_liberty_files(self, base: Optional[PathLike] = None) -> list[str]:
        b = Path(base) if base else Path.cwd()
        return [str(Path(f).resolve() if Path(f).is_absolute() else (b / f).resolve())
                for f in self.liberty_files]

    @classmethod
    def from_dict(cls, d: dict) -> "TechnologyConfig":
        return cls(
            name=d["name"],
            liberty_files=d.get("liberty_files", []),
            lef_files=d.get("lef_files", []),
            techmap_files=d.get("techmap_files", []),
            dont_use=d.get("dont_use", []),
            tiehi_cell=d.get("tiehi_cell"),
            tielo_cell=d.get("tielo_cell"),
            tiehi_port=d.get("tiehi_port"),
            tielo_port=d.get("tielo_port"),
            buffer_cell=d.get("buffer_cell"),
            inverter_cell=d.get("inverter_cell"),
            driving_cell=d.get("driving_cell"),
        )


@dataclass
class ConstraintsConfig:
    """时钟和 I/O 约束。

    Yosys 对完整 SDC 约束支持有限，复杂 timing constraints 建议交给 OpenSTA。
    此处仅描述综合阶段需要的基本约束。
    """

    clocks: list[ClockConstraint] = field(default_factory=list)
    resets: list[ResetConstraint] = field(default_factory=list)
    input_delay_ns: float = 0.0
    output_delay_ns: float = 0.0
    driving_cell: Optional[str] = None
    output_load_pf: float = 0.0

    def primary_clock(self) -> Optional[ClockConstraint]:
        return self.clocks[0] if self.clocks else None

    @classmethod
    def from_dict(cls, d: dict) -> "ConstraintsConfig":
        clocks = [ClockConstraint(**c) for c in d.get("clocks", [])]
        resets = [ResetConstraint(**r) for r in d.get("resets", [])]
        return cls(
            clocks=clocks,
            resets=resets,
            input_delay_ns=d.get("input_delay_ns", 0.0),
            output_delay_ns=d.get("output_delay_ns", 0.0),
            driving_cell=d.get("driving_cell"),
            output_load_pf=d.get("output_load_pf", 0.0),
        )


@dataclass
class FlowOptions:
    """综合策略选项，控制综合流程行为。

    这些选项决定了是否 flatten、是否使用 ABC、memory 处理策略等，
    使综合流程可配置而非固定写死。
    """

    flatten: bool = False
    preserve_hierarchy_patterns: list[str] = field(default_factory=list)
    use_abc: bool = True
    abc_script: Optional[PathLike] = None
    # ABC 约束文件（set_driving_cell / set_load）
    abc_constr_file: Optional[PathLike] = None
    abc_delay_target_ns: Optional[float] = None
    map_memory: bool = False
    memory_strategy: str = "blackbox"  # blackbox | map | register
    write_netlist: bool = True
    write_json: bool = True
    write_blif: bool = False
    # 输出调试网表（保留多比特信号，用于仿真）
    write_debug_netlist: bool = True
    # 保留触发器命名（从驱动信号命名，加 _reg 后缀）
    preserve_dff_names: bool = True
    # blackbox 模块模式列表（应用 blackbox 属性）
    blackbox_patterns: list[str] = field(default_factory=list)
    # 将 RTL 中的 dont_touch 属性映射为 keep，防止被优化删除
    map_dont_touch_to_keep: bool = True
    # hilomap 使用 singleton 模式（所有常量共用一个 tie cell）
    hilomap_singleton: bool = True
    run_sta: bool = False
    prepare_openroad: bool = True
    extra_yosys_cmds: list[str] = field(default_factory=list)

    @classmethod
    def from_dict(cls, d: dict) -> "FlowOptions":
        return cls(
            flatten=d.get("flatten", False),
            preserve_hierarchy_patterns=d.get("preserve_hierarchy_patterns", []),
            use_abc=d.get("use_abc", True),
            abc_script=d.get("abc_script"),
            abc_constr_file=d.get("abc_constr_file"),
            abc_delay_target_ns=d.get("abc_delay_target_ns"),
            map_memory=d.get("map_memory", False),
            memory_strategy=d.get("memory_strategy", "blackbox"),
            write_netlist=d.get("write_netlist", True),
            write_json=d.get("write_json", True),
            write_blif=d.get("write_blif", False),
            write_debug_netlist=d.get("write_debug_netlist", True),
            preserve_dff_names=d.get("preserve_dff_names", True),
            blackbox_patterns=d.get("blackbox_patterns", []),
            map_dont_touch_to_keep=d.get("map_dont_touch_to_keep", True),
            hilomap_singleton=d.get("hilomap_singleton", True),
            run_sta=d.get("run_sta", False),
            prepare_openroad=d.get("prepare_openroad", True),
            extra_yosys_cmds=d.get("extra_yosys_cmds", []),
        )
