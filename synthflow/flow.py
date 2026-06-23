"""主流程编排器。

将 ScriptGenerator + YosysRunner + ReportParser 组合为完整的综合流程，
提供可插拔的 API 供 RTL-to-GDS 流程集成。
"""

from __future__ import annotations

import logging
from pathlib import Path
from typing import Optional, Union

from synthflow.config import (
    ClockConstraint,
    ConstraintsConfig,
    DesignConfig,
    FlowOptions,
    TechnologyConfig,
)
from synthflow.report_parser import ReportParser
from synthflow.result import SynthesisResult
from synthflow.script_generator import ScriptGenerator
from synthflow.yosys_runner import YosysRunner

PathLike = Union[str, Path]

logger = logging.getLogger(__name__)


class YosysSynthFlow:
    """Yosys 综合流程编排器。

    可插拔组件，集成到任何 RTL-to-GDS 流程中作为综合阶段。

    用法:
        flow = YosysSynthFlow(
            design=design_config,
            technology=tech_config,
            constraints=constraints_config,
            options=flow_options,
            output_dir="build/synth",
        )
        result = flow.run()
        if result.success:
            print(f"Netlist: {result.netlist_path}")

    也可从 YAML 配置文件加载:
        flow = YosysSynthFlow.from_yaml("config.yaml")
        result = flow.run()
    """

    def __init__(
        self,
        design: DesignConfig,
        technology: TechnologyConfig,
        constraints: ConstraintsConfig,
        options: FlowOptions,
        output_dir: PathLike,
        base_dir: Optional[PathLike] = None,
        yosys_bin: Optional[str] = None,
    ):
        self.design = design
        self.technology = technology
        self.constraints = constraints
        self.options = options
        self.base_dir = Path(base_dir) if base_dir else Path.cwd()
        self.output_dir = Path(output_dir)

        self._generator = ScriptGenerator()
        self._runner = YosysRunner(yosys_bin=yosys_bin)
        self._parser = ReportParser()

    @classmethod
    def from_yaml(cls, config_path: PathLike, yosys_bin: Optional[str] = None) -> "YosysSynthFlow":
        """从 YAML 配置文件创建综合流程。

        YAML 格式见 examples/ 目录。
        """
        try:
            import yaml
        except ImportError:
            raise ImportError("PyYAML is required for YAML config. Install with: pip install pyyaml")

        config_path = Path(config_path).resolve()
        with open(config_path) as f:
            data = yaml.safe_load(f)

        # base_dir 决定所有相对路径（RTL/liberty/filelist 等）的解析基准。
        # 优先级：YAML 中显式指定 > 配置文件父目录 > 当前工作目录。
        if "base_dir" in data:
            base_dir = (config_path.parent / Path(data["base_dir"])).resolve()
        else:
            base_dir = config_path.parent

        # output_dir 默认相对 base_dir 解析；若为绝对路径则直接使用。
        output_dir_raw = data.get("output_dir", "build/synth")
        output_dir = (base_dir / output_dir_raw) if not Path(output_dir_raw).is_absolute() else Path(output_dir_raw)

        design = DesignConfig.from_dict(data["design"])
        technology = TechnologyConfig.from_dict(data["technology"])
        constraints = ConstraintsConfig.from_dict(data.get("constraints", {}))
        options = FlowOptions.from_dict(data.get("flow", {}))

        return cls(
            design=design,
            technology=technology,
            constraints=constraints,
            options=options,
            output_dir=output_dir,
            base_dir=base_dir,
            yosys_bin=yosys_bin,
        )

    def run(self, dry_run: bool = False) -> SynthesisResult:
        """执行完整综合流程。

        Args:
            dry_run: 如果为 True，只生成脚本但不执行 Yosys

        Returns:
            SynthesisResult 对象
        """
        # 创建输出目录结构
        self._create_output_dirs()

        # 生成 Tcl 脚本
        script_path = self.output_dir / "run_yosys.tcl"
        logger.info("Generating Yosys Tcl script: %s", script_path)
        script_content = self._generator.generate(
            design=self.design,
            technology=self.technology,
            constraints=self.constraints,
            options=self.options,
            output_dir=self.output_dir,
            base_dir=self.base_dir,
        )
        script_path.write_text(script_content)

        if dry_run:
            logger.info("Dry run mode - script generated but not executed")
            return SynthesisResult(
                success=True,
                top=self.design.top,
                output_dir=self.output_dir,
                log_path=None,
            )

        # 执行 Yosys
        log_path = self.output_dir / "synth.log"
        logger.info("Running Yosys synthesis...")
        logger.info("  Script: %s", script_path)
        logger.info("  Log: %s", log_path)

        returncode, stdout, stderr = self._runner.run(
            script_path=script_path,
            log_path=log_path,
            cwd=self.base_dir,
        )

        # 构建结果
        result = SynthesisResult(
            success=(returncode == 0),
            top=self.design.top,
            output_dir=self.output_dir,
            log_path=log_path,
            yosys_version=self._runner.version() if returncode == 0 else None,
        )

        # 设置输出文件路径
        if self.options.write_netlist:
            result.netlist_path = self.output_dir / "netlist" / f"{self.design.top}_netlist.v"
        if self.options.write_json:
            result.json_path = self.output_dir / "json" / f"{self.design.top}.json"
        if self.options.write_blif:
            result.blif_path = self.output_dir / "netlist" / f"{self.design.top}.blif"
        if self.options.prepare_openroad:
            result.openroad_netlist_path = self.output_dir / "openroad" / f"{self.design.top}.v"

        stat_json = self.output_dir / "reports" / "stat.json"
        stat_rpt = self.output_dir / "reports" / "stat.rpt"
        result.stat_report_path = stat_rpt if stat_rpt.exists() else None

        # 解析报告
        self._parser.parse(
            result=result,
            stat_json_path=stat_json if stat_json.exists() else None,
            stat_rpt_path=stat_rpt if stat_rpt.exists() else None,
            log_path=log_path,
        )

        if result.success:
            logger.info("Synthesis completed successfully")
            logger.info("  Cells: %s", result.cell_count)
            logger.info("  Area: %s", result.area)
        else:
            logger.error("Synthesis failed (returncode=%d)", returncode)
            if stderr:
                logger.error("  stderr: %s", stderr[:500])

        return result

    def _create_output_dirs(self) -> None:
        """创建输出目录结构。"""
        subdirs = ["reports", "netlist", "json", "openroad"]
        for subdir in subdirs:
            (self.output_dir / subdir).mkdir(parents=True, exist_ok=True)


def synthesize(
    top: str,
    rtl_files: list[str],
    liberty: str,
    clock_period_ns: float = 10.0,
    clock_port: str = "clk_i",
    output_dir: str = "build/synth",
    include_dirs: Optional[list[str]] = None,
    defines: Optional[list[str]] = None,
    flatten: bool = False,
    use_abc: bool = True,
    abc_script: Optional[str] = None,
    blackbox_files: Optional[list[str]] = None,
    dont_use: Optional[list[str]] = None,
    tiehi_cell: Optional[str] = None,
    tielo_cell: Optional[str] = None,
    buffer_cell: Optional[str] = None,
    prepare_openroad: bool = True,
    yosys_bin: Optional[str] = None,
) -> SynthesisResult:
    """便捷函数：一步完成综合。

    最简 API，适合快速使用或脚本集成。

    示例:
        result = synthesize(
            top="croc_chip",
            rtl_files=["rtl/croc_chip.sv", "rtl/croc_soc.sv"],
            liberty="libs/sg13g2_stdcell_typ_1p20V_25C.lib",
            clock_period_ns=10.0,
            output_dir="build/synth",
        )
    """
    design = DesignConfig(
        name=top,
        top=top,
        rtl_files=rtl_files,
        include_dirs=include_dirs or [],
        defines=defines or [],
        blackbox_files=blackbox_files or [],
    )

    technology = TechnologyConfig(
        name="custom",
        liberty_files=[liberty],
        dont_use=dont_use or [],
        tiehi_cell=tiehi_cell,
        tielo_cell=tielo_cell,
        buffer_cell=buffer_cell,
    )

    constraints = ConstraintsConfig(
        clocks=[ClockConstraint(
            name="clk", port=clock_port, period_ns=clock_period_ns
        )],
    )

    options = FlowOptions(
        flatten=flatten,
        use_abc=use_abc,
        abc_script=abc_script,
        prepare_openroad=prepare_openroad,
    )

    flow = YosysSynthFlow(
        design=design,
        technology=technology,
        constraints=constraints,
        options=options,
        output_dir=output_dir,
        yosys_bin=yosys_bin,
    )

    return flow.run()
