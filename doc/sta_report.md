# croc_chip 静态时序分析（STA）技术报告

## 1. 概述

本文档记录 croc SoC 项目使用 OpenSTA 对 Yosys 综合后的门级网表进行静态时序分析（Static Timing Analysis, STA）的完整过程、技术原理与结果分析。

| 项目 | 内容 |
|------|------|
| 分析对象 | `croc_chip` 顶层模块 |
| 综合网表 | `yosys/out/croc_chip_yosys.v` |
| STA 工具 | OpenSTA 3.1.0 |
| 工艺库 | IHP13 sg13g2（标准单元 + SRAM + IO） |
| 目标时钟 | `clk_sys`，周期 10 ns（100 MHz） |
| 分析报告 | `sta/reports/sta.rpt` |
| 分析脚本 | `sta/script/opensta.tcl` |

---

## 2. 静态时序分析技术原理

### 2.1 什么是 STA

静态时序分析是一种**不依赖测试向量**、通过遍历所有时序路径来验证数字电路是否满足时序约束的方法。与动态仿真相比，STA 具有以下特点：

- **完整性**：分析所有可能的时序路径，不会遗漏 corner case
- **高效性**：基于图算法，运行速度快
- **保守性**：采用 worst-case 假设，结果偏保守

### 2.2 核心时序概念

#### 建立时间（Setup Time）

数据必须在时钟捕获沿之前稳定的最小时间。

```
T_launch + T_ck2q + T_comb ≤ T_capture + T_period - T_setup
```

- **T_launch**：发射时钟到达时间
- **T_ck2q**：触发器时钟到输出延迟
- **T_comb**：组合逻辑延迟
- **T_capture**：捕获时钟到达时间
- **T_period**：时钟周期
- **T_setup**：触发器建立时间要求

#### 保持时间（Hold Time）

数据必须在时钟捕获沿之后保持稳定的最小时间，防止本周期数据被错误捕获。

```
T_launch + T_ck2q + T_comb ≥ T_capture + T_hold
```

#### 恢复时间（Recovery Time）

异步复位/置位信号在时钟沿之前必须失效（deassert）的最小时间。

#### 移除时间（Removal Time）

异步复位/置位信号在时钟沿之后必须保持有效的最小时间。

#### 时钟偏斜（Clock Skew）

同一时钟到达不同寄存器时钟端的差异：

```
Skew = T_capture - T_launch
```

#### 时钟抖动（Jitter）

时钟周期的不确定性，通常在 STA 中通过 `set_clock_uncertainty` 建模。

### 2.3 OpenSTA 工作流程

```
1. 读取 Liberty 库（.lib）      -> read_liberty
2. 读取门级网表（.v）           -> read_verilog
3. 链接设计并建立层次           -> link_design
4. 读取时序约束（SDC）          -> create_clock / set_input_delay / set_output_delay
5. 构建时序图并计算路径延迟
6. 报告 setup / hold / DRC 结果 -> report_checks / report_worst_slack
```

### 2.4 DRC（Design Rule Check）

STA 除了时序检查外，还会检查物理可实现性规则：

| 检查项 | 含义 |
|--------|------|
| max_transition / max_slew | 信号翻转时间上限 |
| max_capacitance | 引脚负载电容上限 |
| max_fanout | 一个驱动引脚可驱动的负载数量上限 |
| min_pulse_width | 时钟脉冲最小宽度 |

---

## 3. STA 脚本与运行过程

### 3.1 原始脚本

原始 STA 脚本 `sta/script/opensta.tcl` 是为教学示例编写的模板，默认读取 `croc_openroad.v` 网表。

### 3.2 修改内容

为适应本项目，对脚本做了以下修改：

1. **网表路径修正**：
   ```tcl
   read_verilog ../yosys/out/croc_chip_yosys.v
   ```

2. **报告内容增强**：
   - 输出 clk_sys 组前 10 条 setup 路径
   - 输出全设计所有 violating setup 路径
   - 输出 clk_sys 组前 5 条 hold 路径
   - 输出 worst slack、TNS 摘要
   - 输出 max_slew / max_capacitance / max_fanout / min_pulse_width DRC 检查

### 3.3 最终脚本内容

```tcl
# Copyright (c) 2025 ETH Zurich and University of Bologna.
# Licensed under the Apache License, Version 2.0, see LICENSE for details.
# SPDX-License-Identifier: Apache-2.0

# OpenSTA script for croc SoC timing analysis

if {[file exists "../technology"]} {
    puts "0. Executing init_tech: load technology from ETHZ DZ cockpit"
    set pdk_dir "../technology"
    set pdk_cells_lib ${pdk_dir}/lib
    set pdk_sram_lib  ${pdk_dir}/lib
    set pdk_io_lib    ${pdk_dir}/lib
} else {
    puts "0. Executing init_tech: load technology from Github PDK"
    if {![info exists pdk_dir]} {
        set pdk_dir "../ihp13/pdk"
    }
    set pdk_cells_lib ${pdk_dir}/ihp-sg13g2/libs.ref/sg13g2_stdcell/lib
    set pdk_sram_lib  ${pdk_dir}/ihp-sg13g2/libs.ref/sg13g2_sram/lib
    set pdk_io_lib    ${pdk_dir}/ihp-sg13g2/libs.ref/sg13g2_io/lib
}

set tech_cells [list "$pdk_cells_lib/sg13g2_stdcell_typ_1p20V_25C.lib"]
set tech_macros [glob -directory $pdk_sram_lib *_typ_1p20V_25C.lib]
lappend tech_macros "$pdk_io_lib/sg13g2_io_typ_1p2V_3p3V_25C.lib"

# Read library files
read_liberty ${pdk_cells_lib}/sg13g2_stdcell_typ_1p20V_25C.lib
read_liberty ${pdk_sram_lib}/RM_IHPSG13_1P_256x64_c2_bm_bist_typ_1p20V_25C.lib
read_liberty ${pdk_io_lib}/sg13g2_io_typ_1p2V_3p3V_25C.lib

# Load netlist
read_verilog ../yosys/out/croc_chip_yosys.v
link_design croc_chip

# Set constraints
create_clock -name clk_sys -period 10 [get_ports clk_i]

# Generate comprehensive timing reports
set rpt_file "reports/sta.rpt"

# Clear/create report file and write header
set fh [open $rpt_file w]
puts $fh "OpenSTA Timing Report for croc_chip"
puts $fh "Clock: clk_sys, Period: 10 ns"
puts $fh "Generated: [exec date]"
puts $fh "==============================================="
close $fh

# 1. Top 10 setup (max delay) paths in clk_sys group
report_checks -path_group clk_sys -path_delay max -group_path_count 10 >> $rpt_file

# 2. All violating setup paths across all groups
report_checks -path_delay max -slack_max 0 -group_path_count 20 >> $rpt_file

# 3. Hold (min delay) check for worst paths
report_checks -path_group clk_sys -path_delay min -group_path_count 5 >> $rpt_file

# 4. Summary metrics
report_worst_slack -max >> $rpt_file
report_worst_slack -min >> $rpt_file
report_tns >> $rpt_file

# 5. Design rule checks
report_check_types -max_slew -max_capacitance -max_fanout -min_period -min_pulse_width >> $rpt_file

exit
```

### 3.4 运行过程

OpenSTA 安装路径为 `/home/lwj/OpenROAD-flow-scripts/tools/install/OpenROAD/bin/sta`，在 WSL 环境中执行：

```bash
cd /home/lwj/croc/sta
/home/lwj/OpenROAD-flow-scripts/tools/install/OpenROAD/bin/sta script/opensta.tcl
```

运行输出：

```text
OpenSTA 3.1.0 76c4d6df35 Copyright (c) 2026, Parallax Software, Inc.
License GPLv3: GNU GPL version 3 <http://gnu.org/licenses/gpl.html>
...
0. Executing init_tech: load technology from Github PDK
```

运行完成后生成 `sta/reports/sta.rpt`。

---

## 4. STA 结果分析

### 4.1 总体结果

| 指标 | 数值 | 状态 |
|------|------|------|
| clk_sys 组 setup slack | +0.25 ns | 满足 |
| 全设计 worst setup slack | **-49.80 ns** | **严重违规** |
| 全设计 worst hold slack | **-0.09 ns** | **轻微违规** |
| TNS（Total Negative Slack）max | **-240 514.78 ns** | 大量违规累积 |

### 4.2 clk_sys 组 Setup 路径分析

`report_checks -path_group clk_sys -path_delay max` 显示的最差路径：

| 项目 | 内容 |
|------|------|
| 起点 | `i_croc_soc/i_croc/i_core_wrap/i_ibex.id_stage_i.controller_i.instr_i_20__reg` |
| 终点 | `i_croc_soc/i_croc/i_core_wrap/i_ibex.crash_dump_o_95__reg` |
| 数据到达时间 | 9.63 ns |
| 数据要求时间 | 9.88 ns |
| Slack | **+0.25 ns (MET)** |

路径分析：
- 该路径位于 Ibex 处理器核内部
- 从控制器中的 `instr_i[20]` 寄存器出发
- 经过寄存器文件读取、ALU/比较逻辑
- 最终到达 `crash_dump_o[95]` 输出寄存器
- 延迟 9.63 ns，在 10 ns 周期下仅余 0.25 ns 裕量

结论：100 MHz 目标下，Ibex 核内组合逻辑处于临界满足状态，但尚未违规。

### 4.3 全设计最差 Setup 路径分析

`report_checks -path_delay max -slack_max 0` 揭示的真正最差路径属于 **asynchronous 组**，为**复位恢复检查**：

```text
Startpoint: i_croc_soc/i_rstgen.i_rstgen_bypass.synch_regs_q_3__reg
            (rising edge-triggered flip-flop clocked by clk_sys)
Endpoint:   i_croc_soc/i_croc/all_periph_obi_rsp_100__reg
            (recovery check against rising-edge clock clk_sys)
Path Group: asynchronous
Path Type:  max

  Delay    Time   Description
---------------------------------------------------------
   0.00    0.00   clock clk_sys (rise edge)
   0.00    0.00   clock network delay (ideal)
   0.00    0.00 ^ i_croc_soc/i_rstgen.i_rstgen_bypass.synch_regs_q_3__reg/CLK
   0.16    0.16 ^ i_croc_soc/i_rstgen.i_rstgen_bypass.synch_regs_q_3__reg/Q
  50.13   50.29 ^ i_croc_soc/i_rstgen.i_rstgen_bypass.i_tc_clk_mux2_rst_no/i_mux/X
   0.00   50.29 ^ i_croc_soc/i_croc/all_periph_obi_rsp_100__reg/RESET_B
          50.29   data arrival time

  10.00   10.00   clock clk_sys (rise edge)
   0.00   10.00   clock network delay (ideal)
   0.00   10.00   clock reconvergence pessimism
          10.00 ^ i_croc_soc/i_croc/all_periph_obi_rsp_100__reg/CLK
  -9.51    0.49   library recovery time
           0.49   data required time
---------------------------------------------------------
         -49.80   slack (VIOLATED)
```

**关键分析**：

1. 路径起点是复位同步链末端的触发器 `synch_regs_q_3__reg`
2. 路径终点是外设 OBI 响应寄存器的**异步复位端 RESET_B**
3. 50.13 ns 的延迟全部消耗在复位 MUX 输出到目的寄存器 RESET_B 的网络上
4. 这是 **recovery time 违规**：复位释放沿必须在时钟沿前 0.49 ns 稳定，实际晚了 49.80 ns

**根本原因**：Yosys 综合阶段没有构建复位缓冲树，导致一个 MUX 输出直接驱动大量寄存器复位端，形成高扇出、大电容网络。

### 4.4 Hold 路径分析

最差 hold 路径集中在 Debug Module 到 SRAM 地址输入：

| 起点 | 终点 | Hold Slack |
|------|------|-----------|
| `i_dm_top.i_dm_top/master_add_o[4]_reg` | `gen_sram_bank[1].i_sram/.../A_ADDR[2]` | -0.09 ns |
| `i_dm_top.i_dm_top/master_add_o[4]_reg` | `gen_sram_bank[0].i_sram/.../A_ADDR[2]` | -0.09 ns |
| `i_dm_top.i_dm_top/master_add_o[5]_reg` | `gen_sram_bank[1].i_sram/.../A_ADDR[3]` | -0.08 ns |
| `i_dm_top.i_dm_top/master_add_o[6]_reg` | `gen_sram_bank[0].i_sram/.../A_ADDR[3]` | -0.06 ns |

**分析**：
- 违规量很小（< 0.1 ns），处于工程可修复范围
- 当前分析使用理想时钟，未包含 CTS 引入的 clock skew
- SRAM 宏的 hold time 要求较严格（约 0.46–0.47 ns）
- 组合逻辑路径太短，导致 hold 裕量不足

### 4.5 DRC 违规分析

| 检查项 | 违规值 | 限制值 | Slack | 违规引脚 | 原因 |
|--------|--------|--------|-------|----------|------|
| max slew | 72.67 ns | 2.51 ns | -70.16 | `all_periph_obi_rsp_100__reg/RESET_B` | 复位网络驱动能力严重不足 |
| max fanout | 3552 | 8 | -3544 | `i_rstgen.i_rstgen_bypass.i_tc_clk_mux2_rst_no/i_mux/X` | 单个 MUX 驱动 3552 个负载 |
| max capacitance | 18.09 pF | 0.30 pF | -17.79 | `i_rstgen.i_rstgen_bypass.i_tc_clk_mux2_rst_no/i_mux/X` | 复位网络总负载电容过大 |
| min pulse width | 6.78 ns | 26.63 ns | -19.85 | `all_periph_obi_rsp_100__reg/CLK (low)` | 时钟低电平宽度不足 |

**核心问题**：所有严重 DRC 违规都指向**复位分配网络**。这是综合后未做 reset tree synthesis 的典型现象。

**min pulse width 说明**：
- `all_periph_obi_rsp_100__reg/CLK` 低电平宽度仅 6.78 ns
- 库要求 26.63 ns
- 可能与门控时钟、时钟 MUX 或衍生时钟有关，需进一步检查该寄存器时钟来源

---

## 5. 问题根因总结

### 5.1 复位网络是当前最大瓶颈

- 一个复位 MUX 输出驱动 3552 个触发器复位端
- 总负载电容 18.09 pF，远超 0.30 pF 限制
- 信号翻转时间 72.67 ns，远超 2.51 ns 限制
- 导致 recovery time 出现 -49.80 ns 的严重违规

### 5.2 综合阶段缺少物理实现考虑

Yosys 综合仅做逻辑优化和工艺映射，不会：
- 插入复位缓冲树
- 优化高扇出网络
- 考虑 clock skew 和 transition

这些工作属于物理设计（布局布线、CTS、RC 提取）阶段。

### 5.3 时序约束不完整

当前脚本仅定义了一个时钟，缺少：
- 输入/输出延迟约束
- 复位 false path / multicycle path
- clock uncertainty
- max fanout / max transition 综合约束

---

## 6. 修复建议

### 6.1 STA 脚本层面

#### 复位路径例外

```tcl
# 复位信号通常不与时钟竞争，可设为 false path
set_false_path -from [get_ports rst_ni] -to [all_registers]
# 或仅对复位端设置
set_false_path -through [get_pins */RESET_B]
```

> 注意：false path 设置需根据设计实际意图确认。对于异步复位，通常复位恢复/移除检查在物理设计后通过 reset tree 优化解决，而非单纯设 false path。

#### 输入/输出延迟约束

```tcl
set_input_delay  -clock clk_sys -max 2.0 [all_inputs]
set_input_delay  -clock clk_sys -min 0.5 [all_inputs]
set_output_delay -clock clk_sys -max 2.0 [all_outputs]
set_output_delay -clock clk_sys -min 0.0 [all_outputs]

# 排除时钟和复位
set_input_delay 0 -clock clk_sys [get_ports clk_i]
set_false_path -from [get_ports rst_ni]
```

#### 时钟不确定性

```tcl
set_clock_uncertainty -setup 0.2 [get_clocks clk_sys]
set_clock_uncertainty -hold  0.1 [get_clocks clk_sys]
```

### 6.2 综合阶段

在 Yosys 脚本中增加综合约束：

```tcl
# 限制高扇出网络
yosys setundef -zero
yosys hilomap -singleton -hicell sg13g2_tiehi L_HI -locell sg13g2_tielo L_LO
```

对于复位网络，可在综合后插入 buffer tree：

```tcl
# 对复位网络进行缓冲
yosys insbuf -buf sg13g2_buf_1 A X \
  [get_nets -filter "name =~ *rst_ni* || name =~ *rst_no*"]
```

或在物理设计阶段使用工具自动构建 reset tree。

### 6.3 物理设计阶段

1. **Reset Tree Synthesis**
   - 对 `rst_ni` 网络插入 buffer chain
   - 控制每级 buffer 扇出 ≤ 16–32
   - 平衡各分支延迟，减小时钟域间 skew

2. **Clock Tree Synthesis（CTS）**
   - 构建 `clk_sys` 时钟树
   - 控制 clock skew 在可接受范围
   - 解决 min pulse width 问题

3. **RC 提取后的 STA**
   - 使用真实版图寄生参数
   - 重新验证 setup / hold / DRC

### 6.4 Hold 修复

对 SRAM 地址路径可增加 small delay buffer 或调整约束：

```tcl
set_min_delay 0.5 -from [get_pins i_dm_top.i_dm_top/master_add_o[*]_reg/CLK] \
                  -to [get_pins gen_sram_bank[*].i_sram/*/A_ADDR[*]]
```

或在物理设计中：
- 插入延迟缓冲单元
- 利用有用 skew（useful skew）优化

---

## 7. 结论

1. **clk_sys 寄存器到寄存器路径满足 100 MHz 时序**：最差路径 slack +0.25 ns，主要位于 Ibex 核内。
2. **复位网络是最大时序风险**：recovery 违规 -49.80 ns，根因是综合后未构建复位缓冲树，导致高扇出、大电容、慢翻转。
3. **存在轻微 hold 违规**：Debug Module 到 SRAM 地址路径 hold slack 约 -0.09 ns，可通过缓冲或约束修复。
4. **DRC 违规集中在复位网络**：max fanout 3552、max capacitance 18.09 pF、max slew 72.67 ns 均指向同一问题。
5. **当前约束不完整**：缺少 I/O delay、clock uncertainty、复位例外等，建议在物理设计前完善 SDC。

---

## 8. 下一步工作

1. 在 STA 脚本中补充完整 SDC 约束（I/O delay、false path、clock uncertainty）
2. 物理设计阶段优先完成 reset tree synthesis
3. 重新运行带 CTS 和 RC 提取的 STA
4. 验证 hold 修复效果
5. 对 min pulse width 违规进行根因分析

---

## 9. 附录

### 9.1 相关文件路径

| 文件 | 路径 |
|------|------|
| STA 脚本 | `sta/script/opensta.tcl` |
| STA 报告 | `sta/reports/sta.rpt` |
| 综合网表 | `yosys/out/croc_chip_yosys.v` |
| 面积报告 | `yosys/reports/croc_chip_area.rpt` |
| 综合脚本 | `yosys/scripts/yosys_synthesis.tcl` |

### 9.2 运行命令

```bash
cd /home/lwj/croc/sta
/home/lwj/OpenROAD-flow-scripts/tools/install/OpenROAD/bin/sta script/opensta.tcl
```

### 9.3 术语表

| 术语 | 解释 |
|------|------|
| Setup | 建立时间 |
| Hold | 保持时间 |
| Slack | 时序裕量 |
| TNS | Total Negative Slack，总负裕量 |
| Recovery | 异步复位恢复时间 |
| DRC | Design Rule Check，设计规则检查 |
| CTS | Clock Tree Synthesis，时钟树综合 |
| SDC | Synopsys Design Constraints，时序约束文件 |
