# Yosys 综合脚本使用说明

本文档详细说明了 `synthflow` 包封装的 Yosys 综合流程，以及参考的 Croc 项目生产级综合脚本 `yosys/scripts/yosys_synthesis.tcl` 的设计原理与使用方法。

---

## 目录

1. [概述](#1-概述)
2. [快速开始](#2-快速开始)
3. [配置文件详解](#3-配置文件详解)
4. [Python API 参考](#4-python-api-参考)
5. [Yosys Tcl 脚本流程详解](#5-yosys-tcl-脚本流程详解)
6. [ABC 优化算法](#6-abc-优化算法)
7. [输出文件说明](#7-输出文件说明)
8. [集成到 RTL-to-GDS 流程](#8-集成到-rtl-to-gds-流程)
9. [常见问题](#9-常见问题)
10. [附录：生产级脚本参考](#10-附录生产级脚本参考)

---

## 1. 概述

### 1.1 什么是 SynthFlow

`synthflow` 是一个**可插拔的 Yosys 综合流程组件**，将 Yosys 综合封装为独立模块，支持：

- **设计无关**：通过 `DesignConfig` 描述不同 RTL 设计
- **工艺无关**：通过 `TechnologyConfig` 描述不同工艺库（IHP-SG13G2、Sky130、Nangate45 等）
- **策略可配置**：通过 `FlowOptions` 控制 flatten、ABC、memory 处理等策略
- **可插拔集成**：提供 Python API，可集成到任何 RTL-to-GDS 流程

### 1.2 核心架构

```
┌─────────────────────────────────────────────────────────┐
│                    用户配置 (YAML)                        │
│  design.yml + technology.yml + constraints.yml + flow   │
└──────────────────────────┬──────────────────────────────┘
                           ▼
┌─────────────────────────────────────────────────────────┐
│              SynthFlow Python API                        │
│  ┌──────────────┐  ┌──────────────┐  ┌──────────────┐  │
│  │ ConfigParser │→ │ScriptGenerator│→ │ YosysRunner  │  │
│  └──────────────┘  └──────────────┘  └──────┬───────┘  │
│                                             ▼            │
│                                    ┌──────────────┐      │
│                                    │ ReportParser │      │
│                                    └──────┬───────┘      │
└───────────────────────────────────────────┼──────────────┘
                                            ▼
┌─────────────────────────────────────────────────────────┐
│              Yosys Tcl 脚本 (自动生成)                    │
│  read_liberty → read_slang → elaborate → opt → map      │
└──────────────────────────┬──────────────────────────────┘
                           ▼
┌─────────────────────────────────────────────────────────┐
│                    输出产物                               │
│  netlist.v + stat.json + reports/ + openroad/           │
└─────────────────────────────────────────────────────────┘
```

### 1.3 与生产级脚本的关系

`synthflow` 参考了 Croc 项目的生产级综合脚本 [yosys/scripts/yosys_synthesis.tcl](file:///home/lwj/croc/yosys/scripts/yosys_synthesis.tcl)，将其核心流程参数化为可配置组件：

| 生产脚本特性 | SynthFlow 对应 |
|-------------|---------------|
| `read_slang` 前端 | `DesignConfig.use_slang_frontend` |
| `setattr keep_hierarchy` | `FlowOptions.preserve_hierarchy_patterns` |
| `blackbox` 命令 | `FlowOptions.blackbox_patterns` |
| ABC + LMS 脚本 | `FlowOptions.abc_script` + `abc_constr_file` |
| `dfflibmap` + `abc` | 自动生成 |
| `hilomap -singleton` | `FlowOptions.hilomap_singleton` |
| 寄存器命名保留 | `FlowOptions.preserve_dff_names` |
| debug 网表 | `FlowOptions.write_debug_netlist` |

---

## 2. 快速开始

### 2.1 环境准备

```bash
# 安装 Python 依赖
pip install pyyaml jinja2

# 确认 Yosys 可用
yosys -V
```

### 2.2 方式一：YAML 配置文件

创建配置文件 `my_design.yaml`：

```yaml
output_dir: build/synth

design:
  name: my_chip
  top: my_top
  rtl_files:
    - rtl/top.sv
    - rtl/submodule.sv
  include_dirs:
    - rtl/include
  defines:
    - SYNTHESIS
  use_slang_frontend: true

technology:
  name: ihp-sg13g2
  liberty_files:
    - libs/sg13g2_stdcell_typ_1p20V_25C.lib
  tiehi_cell: sg13g2_tiehi
  tielo_cell: sg13g2_tielo
  buffer_cell: sg13g2_buf_1
  driving_cell: sg13g2_buf_1

constraints:
  clocks:
    - name: clk
      port: clk_i
      period_ns: 10.0
  driving_cell: sg13g2_buf_1
  output_load_pf: 0.015

flow:
  flatten: false
  use_abc: true
  prepare_openroad: true
```

运行综合：

```python
from synthflow import YosysSynthFlow

flow = YosysSynthFlow.from_yaml("my_design.yaml")
result = flow.run()

if result.success:
    print(f"Netlist: {result.netlist_path}")
    print(f"Area: {result.area}")
    print(f"Cells: {result.cell_count}")
```

### 2.2 方式二：Python API

```python
from synthflow import (
    DesignConfig, TechnologyConfig, ConstraintsConfig,
    FlowOptions, ClockConstraint, YosysSynthFlow,
)

design = DesignConfig(
    name="my_chip",
    top="my_top",
    rtl_files=["rtl/top.sv", "rtl/submodule.sv"],
    include_dirs=["rtl/include"],
    defines=["SYNTHESIS"],
    use_slang_frontend=True,
)

technology = TechnologyConfig(
    name="ihp-sg13g2",
    liberty_files=["libs/sg13g2_stdcell_typ_1p20V_25C.lib"],
    tiehi_cell="sg13g2_tiehi",
    tielo_cell="sg13g2_tielo",
    buffer_cell="sg13g2_buf_1",
    driving_cell="sg13g2_buf_1",
)

constraints = ConstraintsConfig(
    clocks=[ClockConstraint(name="clk", port="clk_i", period_ns=10.0)],
    driving_cell="sg13g2_buf_1",
    output_load_pf=0.015,
)

options = FlowOptions(
    flatten=False,
    use_abc=True,
    prepare_openroad=True,
)

flow = YosysSynthFlow(
    design=design,
    technology=technology,
    constraints=constraints,
    options=options,
    output_dir="build/synth",
)

result = flow.run()
```

### 2.3 方式三：便捷函数

```python
from synthflow import synthesize

result = synthesize(
    top="my_top",
    rtl_files=["rtl/top.sv", "rtl/submodule.sv"],
    liberty="libs/sg13g2_stdcell_typ_1p20V_25C.lib",
    clock_period_ns=10.0,
    clock_port="clk_i",
    output_dir="build/synth",
)
```

### 2.4 方式四：Dry Run（只生成脚本不执行）

```python
flow = YosysSynthFlow.from_yaml("my_design.yaml")
result = flow.run(dry_run=True)
# 脚本保存在 output_dir/run_yosys.tcl
# 可手动检查后执行: yosys -s build/synth/run_yosys.tcl
```

---

## 3. 配置文件详解

### 3.1 DesignConfig — 设计描述

| 字段 | 类型 | 默认值 | 说明 |
|------|------|--------|------|
| `name` | str | (必填) | 设计名称 |
| `top` | str | (必填) | 顶层模块名 |
| `rtl_files` | list[str] | [] | RTL 源文件列表 |
| `include_dirs` | list[str] | [] | include 搜索路径 |
| `defines` | list[str] | [] | Verilog 宏定义 |
| `filelists` | list[str] | [] | 文件列表（.f 文件） |
| `blackbox_files` | list[str] | [] | blackbox 模块定义文件 |
| `use_slang_frontend` | bool | False | 使用 yosys-slang 前端（推荐） |
| `slang_args` | list[str] | [] | slang 前端额外参数 |

**`use_slang_frontend` 说明**：

Croc 项目使用现代 SystemVerilog 特性（`always_comb`、`typedef`、`struct`、`package`），Yosys 内置前端支持有限。`yosys-slang` 插件基于 [slang](https://github.com/MikePopoloski/slang) 实现完整 SV 支持。

启用后生成的脚本：
```tcl
yosys plugin -i slang.so
yosys read_slang --top croc_chip -F croc.flist \
    --compat-mode --keep-hierarchy \
    --allow-use-before-declare --ignore-unknown-modules
```

### 3.2 TechnologyConfig — 工艺库描述

| 字段 | 类型 | 默认值 | 说明 |
|------|------|--------|------|
| `name` | str | (必填) | 工艺库名称 |
| `liberty_files` | list[str] | [] | Liberty 时序库文件 |
| `lef_files` | list[str] | [] | LEF 物理库文件 |
| `techmap_files` | list[str] | [] | Yosys techmap 文件 |
| `dont_use` | list[str] | [] | 禁用 cell 列表 |
| `tiehi_cell` | str | None | 逻辑 1 tie cell |
| `tielo_cell` | str | None | 逻辑 0 tie cell |
| `buffer_cell` | str | None | 默认 buffer cell |
| `inverter_cell` | str | None | 默认 inverter cell |
| `driving_cell` | str | None | 输入驱动 cell（用于 ABC 约束） |

**常见工艺库配置**：

| 工艺 | tiehi | tielo | buffer | driving |
|------|-------|-------|--------|---------|
| IHP SG13G2 | sg13g2_tiehi | sg13g2_tielo | sg13g2_buf_1 | sg13g2_buf_1 |
| Sky130 | sky130_fd_sc_hd__conb_1 | sky130_fd_sc_hd__conb_1 | sky130_fd_sc_hd__buf_1 | sky130_fd_sc_hd__buf_1 |
| Nangate45 | LOGIC1_X1 | LOGIC0_X1 | BUF_X1 | BUF_X1 |

### 3.3 ConstraintsConfig — 约束描述

| 字段 | 类型 | 默认值 | 说明 |
|------|------|--------|------|
| `clocks` | list[ClockConstraint] | [] | 时钟约束列表 |
| `resets` | list[ResetConstraint] | [] | 复位约束列表 |
| `input_delay_ns` | float | 0.0 | 输入延迟 (ns) |
| `output_delay_ns` | float | 0.0 | 输出延迟 (ns) |
| `driving_cell` | str | None | 输入驱动 cell |
| `output_load_pf` | float | 0.0 | 输出负载 (pF) |

**ClockConstraint**：

| 字段 | 类型 | 说明 |
|------|------|------|
| `name` | str | 时钟名 |
| `port` | str | 时钟端口 |
| `period_ns` | float | 时钟周期 (ns) |

### 3.4 FlowOptions — 综合策略

| 字段 | 类型 | 默认值 | 说明 |
|------|------|--------|------|
| `flatten` | bool | False | 是否展平设计 |
| `preserve_hierarchy_patterns` | list[str] | [] | 保留层次的模块模式 |
| `use_abc` | bool | True | 使用 ABC 进行组合逻辑映射 |
| `abc_script` | str | None | ABC 优化脚本路径 |
| `abc_constr_file` | str | None | ABC 约束文件路径 |
| `abc_delay_target_ns` | float | None | ABC 目标延迟 (ns) |
| `map_memory` | bool | False | 是否映射存储器 |
| `memory_strategy` | str | "blackbox" | 存储器策略：blackbox/map/register |
| `write_netlist` | bool | True | 输出 Verilog 网表 |
| `write_json` | bool | True | 输出 JSON |
| `write_blif` | bool | False | 输出 BLIF |
| `write_debug_netlist` | bool | True | 输出调试网表（保留多比特信号） |
| `preserve_dff_names` | bool | True | 保留触发器命名 |
| `blackbox_patterns` | list[str] | [] | blackbox 模块模式 |
| `map_dont_touch_to_keep` | bool | True | 将 dont_touch 映射为 keep |
| `hilomap_singleton` | bool | True | hilomap 使用 singleton 模式 |
| `run_sta` | bool | False | 运行 OpenSTA（未实现） |
| `prepare_openroad` | bool | True | 准备 OpenROAD 输入 |
| `extra_yosys_cmds` | list[str] | [] | 额外 Yosys 命令 |

---

## 4. Python API 参考

### 4.1 YosysSynthFlow

```python
class YosysSynthFlow:
    def __init__(
        self,
        design: DesignConfig,
        technology: TechnologyConfig,
        constraints: ConstraintsConfig,
        options: FlowOptions,
        output_dir: PathLike,
        base_dir: Optional[PathLike] = None,
        yosys_bin: Optional[str] = None,
    )

    @classmethod
    def from_yaml(cls, config_path: PathLike, yosys_bin: Optional[str] = None) -> "YosysSynthFlow"

    def run(self, dry_run: bool = False) -> SynthesisResult
```

### 4.2 SynthesisResult

```python
@dataclass
class SynthesisResult:
    success: bool
    top: str
    output_dir: Path

    # 输出文件路径
    netlist_path: Optional[Path]          # 最终网表
    json_path: Optional[Path]             # JSON 格式网表
    blif_path: Optional[Path]             # BLIF 格式
    openroad_netlist_path: Optional[Path] # OpenROAD 输入网表
    log_path: Optional[Path]              # 综合日志
    stat_report_path: Optional[Path]      # 统计报告

    # 统计信息
    area: Optional[float]                 # 面积 (um²)
    cell_count: Optional[int]             # 总单元数
    flop_count: Optional[int]             # 触发器数
    num_cells: dict[str, int]             # 各类型单元统计

    # 诊断信息
    warnings: list[str]
    errors: list[str]
    yosys_version: Optional[str]
```

### 4.3 便捷函数

```python
def synthesize(
    top: str,
    rtl_files: list[str],
    liberty: str,
    clock_period_ns: float = 10.0,
    clock_port: str = "clk_i",
    output_dir: str = "build/synth",
    ...
) -> SynthesisResult
```

---

## 5. Yosys Tcl 脚本流程详解

SynthFlow 生成的 Tcl 脚本遵循以下流程（参考生产脚本 `yosys_synthesis.tcl`）：

### 5.1 读取工艺库

```tcl
# 读取所有 Liberty 文件（标准单元 + SRAM 宏 + IO Pad）
read_liberty -lib sg13g2_stdcell_typ_1p20V_25C.lib
read_liberty -lib RM_IHPSG13_1P_256x64_c2_bm_bist_typ_1p20V_25C.lib
read_liberty -lib sg13g2_io_typ_1p2V_3p3V_25C.lib
```

### 5.2 加载设计

**使用 slang 前端（推荐）**：
```tcl
yosys plugin -i slang.so
yosys read_slang --top croc_chip -F croc.flist \
    --compat-mode --keep-hierarchy \
    --allow-use-before-declare --ignore-unknown-modules
```

**使用 Yosys 内置前端**：
```tcl
read_verilog -sv -Irtl/include -DSYNTHESIS rtl/top.sv
read_verilog -sv -Irtl/include -DSYNTHESIS rtl/submodule.sv
```

### 5.3 层次保留与黑盒化

```tcl
# 保留关键模块层次（防止 flatten 破坏）
setattr -set keep_hierarchy 1 "t:croc_soc$*"
setattr -set keep_hierarchy 1 "t:tc_sram$*"
setattr -set keep_hierarchy 1 "t:cdc_*$*"

# 黑盒化 SRAM 封装
blackbox "t:tc_sram_blackbox$*"

# 将 RTL 中的 dont_touch 属性映射为 keep
attrmap -rename dont_touch keep
attrmvcp -copy -attr keep
```

**为什么要保留层次**：

| 模块类型 | 原因 |
|---------|------|
| `tc_sram` | SRAM 宏单元，必须保留作为 blackbox |
| `cdc_*` / `sync` | 跨时钟域同步器，展平会破坏 CDC 约束 |
| `tc_clk*` | 时钟分频器，物理设计需特殊处理 |
| `croc_soc` | 主要层次边界，便于调试 |

### 5.4 细化（Elaboration）

```tcl
hierarchy -check -top croc_chip    # 层次检查
check                               # 设计规则检查
proc                                # always 块 → 多路选择器/触发器
tee -q -o reports/elaborated.rpt stat
```

### 5.5 粗粒度优化

```tcl
opt_expr          # 常量传播
opt -noff         # 优化但保留触发器
fsm               # FSM 提取和优化
wreduce           # 信号位宽削减
peepopt           # 窥孔优化
opt_clean
opt -full         # 完整优化
booth             # Booth 乘法器优化
share             # 资源共享
memory -nomap     # 存储器提取（不映射）
memory_map        # 存储器映射
opt -fast
opt_dff -sat -nodffe -nosdff   # DFF 优化
share
opt -full
clean -purge
```

### 5.6 技术映射

```tcl
techmap          # 通用技术映射
opt -fast
clean -purge
```

### 5.7 展平设计

```tcl
# 展平所有非 keep_hierarchy 模块
flatten
clean -purge
```

### 5.8 寄存器命名保留

```tcl
# 拆分多比特信号
splitnets -format __v
# DFF 从驱动信号命名（如 count_reg）
rename -wire -suffix _reg t:*DFF*
# 导出寄存器报告
select -write reports/registers.rpt t:*DFF*
# 自动命名其余 cell
autoname t:*DFF* %n
clean -purge
```

**为什么重要**：物理设计工具（OpenROAD）会保留这些名字，便于后续时序分析和调试时定位信号。

### 5.9 触发器映射

```tcl
# 将通用 DFF 映射到工艺库中的具体触发器
dfflibmap -liberty sg13g2_stdcell_typ_1p20V_25C.lib
```

### 5.10 组合逻辑映射（ABC）

```tcl
# ABC 优化 + 工艺映射
abc -liberty sg13g2_stdcell_typ_1p20V_25C.lib \
    -D 10000 \                        # 时钟周期 10000ps
    -script scripts/abc-opt.script \  # LMS 优化脚本
    -constr src/abc.constr \          # 驱动单元+负载约束
    -showtmp                          # 显示临时文件路径

clean -purge
```

### 5.11 OpenROAD 准备

```tcl
# 保存调试网表（保留多比特信号）
write_verilog -norename -noexpr -attr2comment out/croc_chip_yosys_debug.v

# 拆分多比特端口（OpenROAD 要求单比特信号）
splitnets -ports -format __v
setundef -zero                        # 未定义值置零
clean -purge

# 常量映射到 tie cell
hilomap -singleton \
    -hicell sg13g2_tiehi L_HI \
    -locell sg13g2_tielo L_LO
```

### 5.12 最终输出

```tcl
# 报告
tee -q -o reports/synth.rpt check
tee -q -o reports/area.rpt stat -top croc_chip -liberty ...
tee -q -o reports/area_logic.rpt stat -top croc_chip -liberty ...

# 最终网表（OpenROAD 输入）
write_verilog -noattr -noexpr -nohex -nodec out/croc_chip_yosys.v
```

---

## 6. ABC 优化算法

### 6.1 Lazy Man's Synthesis (LMS)

Croc 项目使用基于 LMS 算法的 ABC 脚本 [yosys/scripts/abc-opt.script](file:///home/lwj/croc/yosys/scripts/abc-opt.script)：

```tcl
strash                                # 结构哈希（AIG 去重）
rec_start3 src/lazy_man_synth_library.aig   # 加载 6-input records 库

# 优化迭代
alias &opt_iter "&st; &if -y -K 6; &syn2; &if -K 6; &st; &b"
alias &map_iter "&st; &nf {D}; &ps"

# 8 轮优化 + 8 轮映射
&opt_iter; &opt_iter; &ps;  # ×4
&opt_iter; &map_iter;       # ×8

# 时序优化
topo
stime
buffer -p        # 插入 buffer 优化延迟
upsize {D}       # 增大 cell 尺寸
dnsize {D}       # 减小 cell 尺寸
stime
```

**LMS 核心思想**：预计算 6-input 函数的最优实现，综合时直接查表替换，比传统 AIG 重写更高效。

参考论文：[Lazy Man's Synthesis (ICCAD 2012)](https://people.eecs.berkeley.edu/~alanmi/publications/2012/iccad12_lms.pdf)

### 6.2 ABC 约束文件

[yosys/src/abc.constr](file:///home/lwj/croc/yosys/src/abc.constr)：

```tcl
set_driving_cell sg13g2_buf_1   # 输入由 buf_1 驱动
set_load 0.015                  # 输出负载 0.015pF
```

**作用**：ABC 在优化时序时需要知道输入驱动强度和输出负载，否则无法准确估算延迟。

### 6.3 在 SynthFlow 中使用 ABC

```yaml
flow:
  use_abc: true
  abc_script: yosys/scripts/abc-opt.script  # LMS 脚本
  abc_constr_file: yosys/src/abc.constr     # 约束文件
  abc_delay_target_ns: 10.0                 # 目标周期
```

---

## 7. 输出文件说明

### 7.1 目录结构

```
build/synth/
├── run_yosys.tcl                    # 生成的 Tcl 脚本
├── synth.log                        # 完整综合日志
├── reports/
│   ├── elaboration.json             # 细化后统计
│   ├── fine_grain.json              # 细粒度综合后统计
│   ├── after_dfflibmap.json         # DFF 映射后统计
│   ├── stat.rpt                     # 最终统计报告
│   ├── stat.json                    # 最终统计（JSON）
│   ├── registers.rpt                # 寄存器列表
│   └── instances.rpt                # SRAM/时钟实例
├── netlist/
│   └── croc_chip_netlist.v          # 最终网表
├── json/
│   └── croc_chip.json               # JSON 格式网表
└── openroad/
    └── croc_chip.v                  # OpenROAD 输入网表
```

### 7.2 两个网表的区别

| 网表 | 用途 | 特点 |
|------|------|------|
| `*_netlist.v` | 仿真/调试 | 保留多比特信号，可读性好 |
| `openroad/*.v` | OpenROAD 物理设计 | 拆分总线，插入 tie cell，单比特信号 |

### 7.3 统计报告解析

```python
result = flow.run()
print(f"面积: {result.area} um²")
print(f"总单元数: {result.cell_count}")
print(f"触发器数: {result.flop_count}")

# 各类型单元统计
for cell_type, count in result.num_cells.items():
    print(f"  {cell_type}: {count}")

# 警告和错误
print(f"警告数: {len(result.warnings)}")
print(f"错误数: {len(result.errors)}")
```

---

## 8. 集成到 RTL-to-GDS 流程

### 8.1 作为可插拔组件

```python
from synthflow import YosysSynthFlow

def run_rtl_to_gds(config_path: str):
    """完整 RTL-to-GDS 流程。"""
    # 1. 综合
    synth_flow = YosysSynthFlow.from_yaml(config_path)
    synth_result = synth_flow.run()

    if not synth_result.success:
        raise RuntimeError("Synthesis failed")

    # 2. 静态时序分析（可选）
    # sta_result = run_opensta(synth_result.openroad_netlist_path)

    # 3. 物理设计
    # openroad_result = run_openroad(synth_result.openroad_netlist_path)

    # 4. GDSII 生成
    # gds_result = run_klayout(openroad_result.def_file)

    return synth_result
```

### 8.2 与 Makefile 集成

```makefile
# Makefile 片段
SYNTHFLOW := python -m synthflow

synth: $(SW_HEX)
	$(SYNTHFLOW) synthflow/examples/ihp13_croc.yaml

synth-dry:
	$(SYNTHFLOW) synthflow/examples/ihp13_croc.yaml --dry-run
```

### 8.3 自定义综合策略

```python
# 高性能策略
options = FlowOptions(
    flatten=True,                    # 展平以获得最佳优化
    use_abc=True,
    abc_script="scripts/abc-high-effort.script",
    abc_delay_target_ns=5.0,         # 200MHz 目标
    preserve_dff_names=True,
)

# 快速综合策略（调试用）
options = FlowOptions(
    flatten=False,
    use_abc=False,                   # 跳过 ABC 加速
    write_json=False,
    prepare_openroad=False,
)
```

---

## 9. 常见问题

### 9.1 SystemVerilog 支持问题

**问题**：Yosys 内置前端不支持 `interface`、`package`、复杂 `typedef`。

**解决方案**：启用 slang 前端
```yaml
design:
  use_slang_frontend: true
```

### 9.2 SRAM 宏单元处理

**问题**：直接综合 SRAM 会导致面积爆炸。

**解决方案**：使用 blackbox 策略
```yaml
flow:
  memory_strategy: blackbox
  blackbox_patterns:
    - tc_sram_blackbox
```

### 9.3 跨时钟域模块被优化掉

**问题**：CDC 同步器在 flatten 后可能被优化删除。

**解决方案**：保留 CDC 模块层次
```yaml
flow:
  preserve_hierarchy_patterns:
    - cdc_
    - sync
    - tc_sram
```

### 9.4 ABC 优化质量不佳

**问题**：默认 ABC 脚本优化效果有限。

**解决方案**：使用 LMS 脚本
```yaml
flow:
  abc_script: yosys/scripts/abc-opt.script
  abc_constr_file: yosys/src/abc.constr
```

### 9.5 OpenROAD 网表报错

**问题**：OpenROAD 报错 "multi-bit net" 或 "undefined constant"。

**解决方案**：确保启用 OpenROAD 准备
```yaml
flow:
  prepare_openroad: true
```

---

## 10. 附录：生产级脚本参考

### 10.1 文件清单

```
yosys/
├── yosys.mk                          # Makefile 入口
├── scripts/
│   ├── yosys_synthesis.tcl           # 主综合流程脚本（生产用）
│   ├── yosys_common.tcl              # 公共配置和工具函数
│   ├── init_tech.tcl                 # 工艺库初始化
│   ├── abc-opt.script                # ABC 优化脚本（LMS 算法）
│   ├── filter_output.awk             # 日志过滤/着色
│   └── yosys_flow.tcl                # 学生模板（VLSI-2 课程作业）
└── src/
    ├── abc.constr                    # ABC 约束（驱动单元+负载）
    └── lazy_man_synth_library.aig    # LMS 6-input records 库
```

### 10.2 生产脚本特点

与 SynthFlow 生成的脚本相比，生产脚本 `yosys_synthesis.tcl` 的额外特性：

1. **模块化脚本架构**：`yosys_common.tcl` + `init_tech.tcl` + `yosys_synthesis.tcl`
2. **环境变量传参**：通过 Makefile 注入环境变量，脚本与配置解耦
3. **日志时间戳**：`gawk '{ print strftime(...), $$0 }'`
4. **日志过滤**：`filter_output.awk` 高亮警告/错误
5. **双网表输出**：debug 网表 + OpenROAD 网表
6. **完整报告链**：elaborated → initial_opt → memories → abstract → generic → registers → instances → synth → area

### 10.3 完整流程图

```
read_liberty → read_slang → setattr keep_hierarchy → blackbox
    ↓
hierarchy → check → proc → stat
    ↓
opt_expr → opt -noff → fsm → wreduce → peepopt → opt -full
    ↓
booth → share → memory -nomap → memory_map → opt -fast
    ↓
opt_dff → share → opt -full → clean
    ↓
techmap → opt -fast → clean → flatten → clean
    ↓
splitnets → rename DFF → autoname → clean
    ↓
dfflibmap → abc (LMS) → clean
    ↓
write debug netlist → splitnets -ports → setundef → hilomap
    ↓
stat → write final netlist
```

---

## 参考文献

- [Yosys Documentation](https://yosyshq.net/yosys/)
- [yosys-slang Plugin](https://github.com/povik/yosys-slang)
- [Lazy Man's Synthesis (ICCAD 2012)](https://people.eecs.berkeley.edu/~alanmi/publications/2012/iccad12_lms.pdf)
- [ABC: A System for Sequential Synthesis and Verification](https://people.eecs.berkeley.edu/~alanmi/abc/)
- [IHP SG13G2 PDK](https://github.com/IHP-GmbH/IHP-Open-PDK)
