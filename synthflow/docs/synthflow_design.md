
# Yosys Synthesis Flow 封装设计文档

## 1. 背景与目标

Yosys 是开源数字电路综合工具，常用于将 Verilog/SystemVerilog RTL 设计转换为门级网表。为了支持不同 RTL 项目、不同工艺库和不同综合策略，需要将 Yosys 综合流程进行参数化和工程化封装。

本设计文档描述一个通用的 Yosys synthesis flow 封装方案，其目标是：

- 支持不同 RTL 设计，而不是为某个固定 design 写死脚本
- 支持不同工艺库，例如 Sky130、GF180、Nangate45、ASAP7 等
- 支持通过配置文件描述 design、technology、constraints 和 flow options
- 支持由 Python API 自动生成 Yosys Tcl 脚本并调用 Yosys
- 支持输出 netlist、JSON、报告和日志
- 支持后续扩展到 OpenSTA、OpenROAD 等完整 RTL-to-GDS 流程

---

## 2. 总体架构

整体架构分为三层：

```text
User Configuration
        ↓
Python Flow API
        ↓
Generated Yosys Tcl Script
        ↓
Yosys Synthesis Engine
        ↓
Netlist / JSON / Reports
```

其中：

- **配置层**：描述设计、工艺库、约束和综合选项
- **Python API 层**：负责读取配置、检查参数、生成脚本、调用工具、解析结果
- **Yosys Tcl 层**：负责执行实际综合 pass
- **结果层**：输出门级网表、统计报告、日志和可供后端工具使用的文件

---

## 3. 设计原则

### 3.1 设计无关

综合脚本不应写死：

```text
top module 名称
RTL 文件路径
include 路径
宏定义
输出目录
```

这些信息应由外部配置传入。

### 3.2 工艺无关

综合脚本不应假设某个固定标准单元库，例如：

```text
DFF_X1
INV_X1
BUF_X1
TIEHI_X1
TIELO_X1
```

不同工艺库的 cell 命名和 Liberty 内容差异较大，应通过 technology config 描述。

### 3.3 流程可配置

不同设计可能需要不同处理方式，例如：

```text
是否 flatten
是否保留 hierarchy
是否使用 ABC
是否 blackbox memory
是否输出 JSON
是否为 OpenROAD 准备 netlist
```

这些行为应通过 flow options 控制。

### 3.4 工具职责分离

Yosys 主要负责 RTL synthesis，不应承担所有 EDA 工作。

推荐职责划分：

| 工具 | 职责 |
|---|---|
| Yosys | RTL elaboration、logic synthesis、technology mapping |
| ABC | 组合逻辑优化、标准单元映射 |
| OpenSTA | 静态时序分析 |
| OpenROAD | floorplan、placement、CTS、routing |
| Python API | 配置管理、脚本生成、流程调度、报告解析 |

---

## 4. 配置文件设计

推荐使用 YAML 作为用户配置格式。

### 4.1 Design Config

描述 RTL 设计本身。

```yaml
design:
  name: croc
  top: croc_chip

  rtl_files:
    - rtl/top.sv
    - rtl/core.sv
    - rtl/bus.sv

  include_dirs:
    - rtl/include

  defines:
    - SYNTHESIS
    - USE_SRAM_MACRO

  filelists:
    - rtl/files.f

  blackbox_files:
    - macros/sram_blackbox.v
```

字段说明：

| 字段 | 说明 |
|---|---|
| `name` | 设计名称 |
| `top` | 顶层 module 名称 |
| `rtl_files` | RTL 文件列表 |
| `include_dirs` | include 搜索路径 |
| `defines` | Verilog 宏定义 |
| `filelists` | 可选 filelist |
| `blackbox_files` | blackbox module 定义文件 |

---

### 4.2 Technology Config

描述目标工艺库。

```yaml
technology:
  name: sky130

  liberty_files:
    - libs/sky130_fd_sc_hd__tt_025C_1v80.lib

  lef_files:
    - libs/sky130_fd_sc_hd.tlef
    - libs/sky130_fd_sc_hd.lef

  techmap_files: []

  dont_use:
    - sky130_fd_sc_hd__probe*
    - sky130_fd_sc_hd__lpflow*

  tiehi_cell: sky130_fd_sc_hd__conb_1
  tielo_cell: sky130_fd_sc_hd__conb_1

  buffer_cell: sky130_fd_sc_hd__buf_1
  inverter_cell: sky130_fd_sc_hd__inv_1
```

字段说明：

| 字段 | 说明 |
|---|---|
| `name` | 工艺库名称 |
| `liberty_files` | Liberty timing library |
| `lef_files` | 后端物理库文件 |
| `techmap_files` | Yosys techmap 文件 |
| `dont_use` | 禁用 cell 列表 |
| `tiehi_cell` | 逻辑 1 tie cell |
| `tielo_cell` | 逻辑 0 tie cell |
| `buffer_cell` | 默认 buffer cell |
| `inverter_cell` | 默认 inverter cell |

---

### 4.3 Constraints Config

描述时钟和约束。

```yaml
constraints:
  clocks:
    - name: core_clk
      port: clk_i
      period_ns: 10.0

  resets:
    - name: reset
      port: rst_ni
      active_low: true

  input_delay_ns: 0.0
  output_delay_ns: 0.0
```

注意：Yosys 对完整 SDC 约束支持有限，复杂 timing constraints 建议交给 OpenSTA 或 OpenROAD。

---

### 4.4 Flow Config

描述综合策略。

```yaml
flow:
  frontend: yosys

  flatten: false
  preserve_hierarchy: true
  use_abc: true
  abc_delay_target_ns: 10.0

  map_memory: false
  memory_strategy: blackbox

  write_netlist: true
  write_json: true
  write_blif: false

  run_sta: true
  prepare_openroad: true
```

字段说明：

| 字段 | 说明 |
|---|---|
| `frontend` | RTL 前端，可选 `yosys`、`sv2v`、`surelog` |
| `flatten` | 是否打平设计 |
| `preserve_hierarchy` | 是否保留层次 |
| `use_abc` | 是否使用 ABC 映射标准单元 |
| `abc_delay_target_ns` | ABC 优化目标周期 |
| `map_memory` | 是否映射 memory |
| `memory_strategy` | memory 处理策略 |
| `write_netlist` | 是否输出 Verilog netlist |
| `write_json` | 是否输出 JSON |
| `run_sta` | 是否运行 OpenSTA |
| `prepare_openroad` | 是否准备 OpenROAD 输入 |

---

## 5. Yosys Tcl 脚本模板

Python API 根据配置生成 Yosys Tcl 脚本。

示例模板：

```tcl
yosys -import

set TOP_MODULE $::env(TOP_MODULE)
set OUTPUT_DIR $::env(OUTPUT_DIR)
set LIBERTY $::env(LIBERTY)

# Read blackbox files
if {[info exists ::env(BLACKBOX_FILES)]} {
    foreach file [split $::env(BLACKBOX_FILES) ":"] {
        read_verilog -sv -lib $file
    }
}

# Read RTL files
foreach file [split $::env(RTL_FILES) ":"] {
    read_verilog -sv $file
}

# Elaborate hierarchy
hierarchy -check -top $TOP_MODULE

# Generic synthesis
proc
opt
fsm
opt
memory
opt

# Optional flatten
if {[info exists ::env(FLATTEN)] && $::env(FLATTEN) == "1"} {
    flatten
    opt
}

# Technology mapping
techmap
opt

# ABC standard-cell mapping
abc -liberty $LIBERTY

# Cleanup
clean

# Reports
stat -liberty $LIBERTY

# Outputs
write_verilog -noattr $OUTPUT_DIR/${TOP_MODULE}_netlist.v
write_json $OUTPUT_DIR/${TOP_MODULE}.json
```

---

## 6. Python API 设计

### 6.1 核心对象

建议抽象以下对象：

```text
DesignConfig
TechnologyConfig
ConstraintsConfig
FlowOptions
SynthesisResult
YosysRunner
ReportParser
```

### 6.2 API 示例

```python
from synthflow import DesignConfig, TechnologyConfig, FlowOptions, YosysSynthFlow

design = DesignConfig(
    name="croc",
    top="croc_chip",
    rtl_files=[
        "rtl/top.sv",
        "rtl/core.sv",
        "rtl/bus.sv",
    ],
    include_dirs=["rtl/include"],
    defines=["SYNTHESIS"],
)

technology = TechnologyConfig(
    name="sky130",
    liberty_files=[
        "libs/sky130_fd_sc_hd__tt_025C_1v80.lib",
    ],
)

flow_options = FlowOptions(
    flatten=False,
    use_abc=True,
    write_netlist=True,
    write_json=True,
)

flow = YosysSynthFlow(
    design=design,
    technology=technology,
    options=flow_options,
    output_dir="build/synth",
)

result = flow.run()

print(result.netlist_path)
print(result.json_path)
print(result.area)
print(result.cell_count)
```

---

## 7. Python 模块结构

推荐目录结构：

```text
synthflow/
  __init__.py
  config.py
  design.py
  technology.py
  constraints.py
  options.py
  yosys_runner.py
  script_generator.py
  report_parser.py
  result.py
  templates/
    yosys_synth.tcl.j2
    opensta.tcl.j2

examples/
  sky130_croc.yaml
  nangate45_counter.yaml

tests/
  test_config_parse.py
  test_yosys_script_generation.py
  test_report_parser.py
```

---

## 8. 运行流程

完整运行流程如下：

```text
1. 用户提供 YAML 配置
2. Python API 解析配置
3. 检查 RTL 文件、Liberty 文件、输出目录
4. 生成 Yosys Tcl 脚本
5. 调用 yosys -s run_yosys.tcl
6. 保存日志到 synth.log
7. 输出 gate-level netlist
8. 输出 JSON/BLIF 等中间格式
9. 解析 stat 报告
10. 可选调用 OpenSTA
11. 返回 SynthesisResult
```

---

## 9. 输出文件设计

推荐输出目录结构：

```text
build/synth/
  run_yosys.tcl
  synth.log
  reports/
    yosys_stat.rpt
    cells.rpt
    hierarchy.rpt
  netlist/
    top_netlist.v
  json/
    top.json
  openroad/
    top.v
    constraints.sdc
    config.mk
```

---

## 10. SynthesisResult 设计

Python 返回结果建议包含：

```python
@dataclass
class SynthesisResult:
    success: bool
    top: str
    output_dir: Path

    netlist_path: Path | None
    json_path: Path | None
    log_path: Path

    area: float | None
    cell_count: int | None
    flop_count: int | None

    warnings: list[str]
    errors: list[str]
```

如果集成 OpenSTA，可以进一步扩展：

```python
@dataclass
class TimingResult:
    success: bool
    wns: float | None
    tns: float | None
    fmax_mhz: float | None
    report_path: Path
```

---

## 11. 常见问题与风险

### 11.1 SystemVerilog 支持不完整

Yosys 原生支持部分 SystemVerilog，但对复杂特性支持有限。

可能出问题的语法包括：

```text
interface
modport
package
class
复杂 typedef struct
复杂 unpacked array
部分 generate 写法
```

解决方案：

- 简单 RTL 使用 Yosys 原生前端
- 复杂 SystemVerilog 使用 `sv2v`
- 更复杂设计考虑 `Surelog + UHDM`

---

### 11.2 工艺库差异大

不同 standard cell library 的 cell 命名、Liberty 语法和特殊单元都不同。

需要在 technology config 中显式描述：

```text
Liberty 文件
dont_use cell
tie cell
buffer cell
clock gating cell
DFF mapping 规则
```

不能在通用脚本中写死 cell 名称。

---

### 11.3 Memory 处理复杂

RTL 中的 memory 可能需要：

```text
综合成寄存器
映射到 SRAM macro
作为 blackbox 保留
交给后端替换
```

默认不建议无脑综合大 memory，否则面积会非常大。

推荐在 flow config 中显式配置 memory strategy：

```yaml
flow:
  memory_strategy: blackbox
```

---

### 11.4 Blackbox IP 处理

SoC 常包含不能综合的模块：

```text
SRAM
PLL
pad ring
analog macro
vendor IP
```

这些模块应作为 blackbox 保留，并在后端 flow 中连接物理 macro。

---

### 11.5 Timing 约束有限

Yosys 不是完整 STA 工具。

复杂约束如：

```text
false path
multicycle path
generated clock
clock group
input/output delay
load
driving cell
```

应主要交给 OpenSTA 或 OpenROAD 处理。

---

### 11.6 Flatten 策略风险

`flatten` 可以带来更好的优化，但也可能带来问题：

优点：

- 优化空间更大
- 面积或时序可能更好

缺点：

- 层次结构丢失
- debug 更困难
- macro boundary 可能被破坏
- 后端 floorplan 约束更难写

因此应将 flatten 作为配置选项，而不是默认强制开启。

---

## 12. MVP 功能范围

第一版建议只实现最小可用版本：

- 支持单 top module
- 支持 RTL 文件列表
- 支持 include dirs 和 defines
- 支持单 Liberty 文件
- 支持可选 flatten
- 支持 blackbox files
- 支持输出 Verilog netlist
- 支持输出 JSON
- 支持保存 Yosys log
- 支持解析 cell count 和 area

示例 API：

```python
result = synthesize(
    top="top",
    rtl_files=["rtl/top.sv", "rtl/alu.sv"],
    liberty="libs/tech.lib",
    clock_period_ns=10.0,
    output_dir="build/synth",
)
```

---

## 13. 后续扩展方向

后续可以逐步增加：

- 多 Liberty / multi-corner 支持
- OpenSTA timing analysis
- OpenROAD handoff 文件生成
- SDC 生成
- memory macro mapping
- clock gating support
- DFT/scan 相关 cell 支持
- 多 clock domain 支持
- 报告可视化
- CI 集成
- Docker 化运行环境

---

## 14. 推荐结论

Yosys synthesis flow 可以封装成通用框架，但不应追求一个完全固定的“一键通用脚本”。

更合理的设计是：

```text
通用 Python API
+ 可配置 Yosys Tcl 模板
+ design config
+ technology config
+ constraints config
+ flow options
```

这样既能复用综合流程，又能适配不同设计和不同工艺库。

核心边界应保持清晰：

- **Yosys Tcl**：执行具体综合步骤
- **Python API**：管理配置、生成脚本、调用工具、解析结果
- **Technology Config**：屏蔽工艺库差异
- **Design Config**：屏蔽 RTL 项目差异
- **OpenSTA/OpenROAD**：处理时序分析和物理实现相关任务