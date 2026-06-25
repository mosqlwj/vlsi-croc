# croc SoC OpenROAD 后端设计目录详解

## 1. 概述

`openroad/` 目录包含 croc SoC 项目使用 OpenROAD 工具链进行物理设计（Place & Route, P&R）的完整脚本、约束和输出文件。该流程将 Yosys 综合生成的门级网表转换为可用于流片的版图数据（DEF、ODB、GDS 等）。

### OpenROAD 后端流程概览

```
综合网表 (yosys/out/croc_chip_yosys.v)
    ↓
读取工艺库 / LEF / LIB / SDC
    ↓
初始化 Floorplan（芯片尺寸、IO Pad Ring、宏单元摆放）
    ↓
电源网络设计（Power Grid、Power Ring、Stripe）
    ↓
全局布局（Global Placement）→ 详细布局（Detailed Placement）
    ↓
时钟树综合（Clock Tree Synthesis, CTS）
    ↓
全局布线（Global Route）→ 详细布线（Detailed Route）
    ↓
填充单元插入（Filler Placement）
    ↓
输出：DEF / ODB / Verilog / SDC
```

---

## 2. 目录结构

```
openroad/
├── openroad.mk              # Makefile，定义后端流程入口
├── .gitignore               # 忽略生成的 log/save/reports/out 目录
├── scripts/                 # OpenROAD 主流程和辅助脚本
│   ├── chip.tcl             # 主流程脚本，执行完整 P&R
│   ├── init_tech.tcl        # 工艺库、LEF、LIB 初始化
│   ├── floorplan.tcl        # Floorplan：IO、宏单元摆放
│   ├── floorplan_util.tcl   # Floorplan 辅助函数
│   ├── power_connect.tcl    # 全局电源网络连接
│   ├── power_grid.tcl       # 电源环、电源条带设计
│   ├── reports.tcl          # 报告生成与图像导出
│   └── checkpoint.tcl       # 流程中间状态保存/加载
├── src/                     # 设计源文件（约束、IO、实例定义）
│   ├── constraints.sdc      # 后端时序约束
│   ├── padring.tcl          # IO Pad Ring 定义
│   └── instances.tcl        # 宏单元/关键网络名称定义
├── out/                     # 最终输出文件
│   ├── croc.def             # 最终版图 DEF
│   ├── croc.odb             # OpenROAD 数据库
│   ├── croc.v               # 最终 Verilog 网表
│   ├── croc_lvs.v           # 含电源地的 LVS 网表
│   └── croc.sdc             # 最终 SDC 约束
├── save/                    # 中间检查点
│   └── croc.drt/            # 详细布线后检查点
│       ├── croc.drt.def
│       ├── croc.drt.odb
│       ├── croc.drt.v
│       └── croc.drt.sdc
├── reports/                 # 时序/面积/DRC 报告（当前为空）
└── pics/                    # 版图截图
    ├── final.png
    ├── final_io.png
    └── modules.png
```

---

## 3. 顶层构建脚本

### 3.1 `openroad.mk`

`openroad.mk` 是 OpenROAD 后端的 Makefile 入口，定义了 `backend` / `openroad` / `or_clean` 目标。

**关键配置**：

| 变量 | 默认值 | 说明 |
|------|--------|------|
| `TOP_DESIGN` | `croc_chip` | 顶层模块名 |
| `PROJ_NAME` | `croc` | 项目名，用于输出文件前缀 |
| `NETLIST` | `../yosys/out/croc_yosys.v` | 输入网表路径 |
| `SAVE` | `openroad/save` | 中间检查点目录 |
| `REPORTS` | `openroad/reports` | 报告目录 |
| `OR_OUT` | `openroad/out` | 最终输出目录 |

**核心规则**：

```makefile
backend openroad: $(OR_OUT)/$(PROJ_NAME).def

$(OR_OUT_FILES): $(NETLIST) $(OR_DIR)/scripts/*.tcl $(OR_DIR)/src/*.tcl $(OR_DIR)/src/*.sdc
	mkdir -p $(SAVE) $(REPORTS) $(OR_OUT)
	cd $(OR_DIR) && \
	NETLIST="$(NETLIST)" \
	TOP_DESIGN="$(TOP_DESIGN)" \
	PROJ_NAME="$(PROJ_NAME)" \
	SAVE="$(SAVE)" \
	REPORTS="$(REPORTS)" \
	PDK="$(CROC_ROOT)/ihp13/pdk" \
	$(OPENROAD) scripts/chip.tcl \
		-log $(PROJ_NAME).log
```

**说明**：
- 通过环境变量将参数传递给 `chip.tcl`
- `-log croc.log` 保存完整运行日志
- 支持 `gui=1` 参数启动 GUI 模式
- `or_clean` 目标清空所有生成文件

---

## 4. 主流程脚本 `scripts/chip.tcl`

`chip.tcl` 是 OpenROAD 后端流程的核心脚本，按顺序执行从 floorplan 到 detailed route 的所有步骤。

### 4.1 设计读入与初始化

```tcl
source scripts/init_tech.tcl          # 加载工艺数据
read_verilog $netlist                 # 读入门级网表
link_design $top_design               # 链接顶层设计
read_sdc src/constraints.sdc          # 读取时序约束
check_setup -verbose                  # 检查约束完整性
```

### 4.2 Floorplan 初始化

```tcl
set chipW            1760.0           # 芯片宽度 (um)
set chipH            1760.0           # 芯片高度 (um)
set padRing           180.0           # IO Pad Ring 宽度
set coreMargin [expr $padRing + 35]   # Core 区域边距

initialize_floorplan -die_area "0 0 $chipW $chipH" \
                     -core_area "$coreMargin $coreMargin [expr $chipW-$coreMargin] [expr $chipH-$coreMargin]" \
                     -site "CoreSite"
```

**芯片尺寸**：
- 芯片总面积：1760 × 1760 μm²（约 3.1 mm²）
- Core 区域：约 1400 × 1400 μm²
- IO Pad 环宽度：180 μm

### 4.3 网表修复阶段

```tcl
set_wire_rc -clock -layer Metal4      # 时钟网络 RC 模型
set_wire_rc -signal -layer Metal4     # 信号网络 RC 模型
set_dont_touch $clock_nets            # 保护时钟网络，避免被修复
set_dont_use $dont_use_cells          # 禁用 IO 单元作为缓冲

repair_tie_fanout sg13g2_tielo/L_LO   # 修复 tie-low 高扇出
repair_tie_fanout sg13g2_tiehi/L_HI   # 修复 tie-high 高扇出
remove_buffers                        # 移除冗余缓冲
repair_design -verbose                # 修复 DRC/最大电容/最大扇出
```

### 4.4 全局布局（Global Placement）

```tcl
set GPL_ARGS  { -density 0.60 }
set GPL2_ARGS { -density 0.60
                -routability_driven
                -routability_check_overflow 0.30
                -timing_driven }

global_placement {*}$GPL_ARGS         # 第一次粗布局
repair_design -verbose                # 修复布局后 DRC
repair_timing -setup -skip_pin_swap   # 修复 setup 违规

global_placement {*}$GPL2_ARGS        # 第二次时序/可布线性驱动布局
```

**参数说明**：
- `-density 0.60`：目标布局密度 60%
- `-routability_driven`：根据布线拥塞调整密度
- `-timing_driven`：优先缩短关键时序路径

### 4.5 详细布局（Detailed Placement）

```tcl
detailed_placement                    # 合法化单元位置
optimize_mirroring                    # 优化单元镜像
estimate_parasitics -placement        # 估计寄生参数
report_metrics "${proj_name}.dpl"     # 输出时序/面积报告
```

### 4.6 时钟树综合（CTS）

```tcl
unset_dont_touch $clock_nets          # 允许修复时钟网络
repair_clock_inverters                # 修复时钟反相器

clock_tree_synthesis -buf_list $ctsBuf \
                     -root_buf $ctsBufRoot \
                     -sink_clustering_enable \
                     -obstruction_aware \
                     -balance_levels

repair_clock_nets                     # 修复时钟网络线长
detailed_placement
repair_timing -setup -skip_pin_swap   # 修复 setup
report_cts -out_file ...              # 输出 CTS 报告
```

**CTS 缓冲器列表**：`sg13g2_buf_16`, `sg13g2_buf_8`, `sg13g2_buf_4`, `sg13g2_buf_2`

### 4.7 全局布线（Global Route）

```tcl
set_global_routing_layer_adjustment Metal2-Metal3 0.30
set_global_routing_layer_adjustment TopMetal1 0.20
set_routing_layers -signal Metal2-TopMetal1 -clock Metal2-TopMetal1

global_route -guide_file ...          # 生成布线导引
             -congestion_report_file ...
             -allow_congestion
```

**布线层配置**：
- 信号/时钟：Metal2 到 TopMetal1
- Metal2/Metal3 预留 30% 资源给通孔
- TopMetal1 预留 20% 资源

### 4.8 时序修复与详细布线

```tcl
repair_design -verbose
repair_timing -setup -repair_tns 100  # 修复 setup
repair_timing -hold  -hold_margin 0.05 -repair_tns 100  # 修复 hold

global_route -start_incremental       # 增量全局布线
detailed_placement
global_route -end_incremental         # 结束增量布线

repair_antennas -ratio_margin 30      # 修复天线效应

detailed_route -output_drc ...        # 详细布线
               -bottom_routing_layer Metal2 \
               -top_routing_layer TopMetal1 \
               -droute_end_iter 30
```

### 4.9 最终输出

```tcl
filler_placement $stdfill             # 插入填充单元
global_connect                        # 重新连接电源
report_design_area                    # 报告芯片面积
report_metrics "${proj_name}.final"   # 最终时序/功耗报告

write_def                      out/${proj_name}.def
write_verilog -include_pwr_gnd out/${proj_name}_lvs.v
write_verilog                  out/${proj_name}.v
write_db                       out/${proj_name}.odb
write_sdc                      out/${proj_name}.sdc
```

---

## 5. 工艺初始化脚本 `scripts/init_tech.tcl`

该脚本加载物理设计所需的全部工艺文件，并定义 CTS/填充单元等。

### 5.1 工艺库路径

使用 IHP13 PDK 的 Github 版本：

```tcl
set pdk_dir "../ihp13/pdk"
set pdk_cells_lib ${pdk_dir}/ihp-sg13g2/libs.ref/sg13g2_stdcell/lib
set pdk_cells_lef ${pdk_dir}/ihp-sg13g2/libs.ref/sg13g2_stdcell/lef
set pdk_sram_lib  ${pdk_dir}/ihp-sg13g2/libs.ref/sg13g2_sram/lib
set pdk_sram_lef  ${pdk_dir}/ihp-sg13g2/libs.ref/sg13g2_sram/lef
set pdk_io_lib    ${pdk_dir}/ihp-sg13g2/libs.ref/sg13g2_io/lib
set pdk_io_lef    ${pdk_dir}/ihp-sg13g2/libs.ref/sg13g2_io/lef
set pdk_pad_lef   ../ihp13/bondpad/lef
```

### 5.2 加载的库文件

| 类型 | 文件 | 说明 |
|------|------|------|
| 标准单元 Liberty（tt） | `sg13g2_stdcell_typ_1p20V_25C.lib` | 典型角 |
| 标准单元 Liberty（ff） | `sg13g2_stdcell_fast_1p32V_m40C.lib` | 快速角 |
| IO Liberty（tt） | `sg13g2_io_typ_1p2V_3p3V_25C.lib` | 典型角 |
| IO Liberty（ff） | `sg13g2_io_fast_1p32V_3p6V_m40C.lib` | 快速角 |
| SRAM Liberty | `*_typ_1p20V_25C.lib`, `*_fast_1p32V_m55C.lib` | 所有 SRAM 宏 |
| 工艺 LEF | `sg13g2_tech.lef` | 金属层、通孔、设计规则 |
| 标准单元 LEF | `sg13g2_stdcell.lef` | 标准单元几何信息 |
| IO LEF | `sg13g2_io.lef` | IO Pad 几何信息 |
| 焊盘 LEF | `bondpad_70x70.lef` | 70×70 μm 焊盘 |
| SRAM LEF | `*.lef` | 所有 SRAM 宏几何 |

### 5.3 角点定义

```tcl
define_corners tt ff
```

定义两个 PVT 角点：
- **tt**：Typical-Typical（1.20V, 25°C）
- **ff**：Fast-Fast（1.32V, -40°C）

### 5.4 CTS 与填充单元

```tcl
set ctsBuf [list sg13g2_buf_16 sg13g2_buf_8 sg13g2_buf_4 sg13g2_buf_2]
set ctsBufRoot sg13g2_buf_8
set stdfill [list sg13g2_fill_8 sg13g2_fill_4 sg13g2_fill_2 sg13g2_fill_1]
set iofill [list sg13g2_Filler10000 sg13g2_Filler4000 ...]
set dont_use_cells sg13g2_IOPad*      # 防止工具用 IO 单元做缓冲
```

### 5.5 金属轨道定义

```tcl
proc makeTracks {} {
    make_tracks Metal1    -x_pitch 0.48 -y_pitch 0.48
    make_tracks Metal2    -x_pitch 0.42 -y_pitch 0.42
    make_tracks Metal3    -x_pitch 0.48 -y_pitch 0.48
    make_tracks Metal4    -x_pitch 0.42 -y_pitch 0.42
    make_tracks Metal5    -x_pitch 0.48 -y_pitch 0.48
    make_tracks TopMetal1 -x_pitch 2.28 -y_pitch 2.28
    make_tracks TopMetal2 -x_pitch 4.00 -y_pitch 4.00
}
```

这些轨道定义了标准单元行和布线网格。

---

## 6. Floorplan 脚本

### 6.1 `scripts/floorplan.tcl`

负责芯片 floorplan 的核心步骤：

1. **重置布局状态**：删除 IO filler，取消所有实例布局
2. **创建 Pad Ring**：调用 `src/padring.tcl`
3. **获取 SRAM 尺寸**：从 LEF 读取 `RM_IHPSG13_1P_256x64_c2_bm_bist`
4. **定义 Core 区域**：基于 `initialize_floorplan` 的结果
5. **生成金属轨道**：调用 `makeTracks`
6. **宏单元摆放**：
   - Bank0 放在 Core 上方中间
   - Bank1 放在 Bank0 下方，间距 15 μm
7. **切割标准单元行**：在宏单元周围留出 halo

```tcl
placeInstance $bank0_sram0 $X $Y R0
placeInstance $bank1_sram0 $X $Y R0
cut_rows -halo_width_x 2 -halo_width_y 1
```

### 6.2 `scripts/floorplan_util.tcl`

提供 floorplan 辅助过程：

- `placeInstance name x y orient`：手动放置宏单元，支持 R0/R90/R180/R270
- `add_macro_blockage negative_padding name1 name2`：在两个宏单元之间添加布局阻挡区

### 6.3 `src/instances.tcl`

定义关键层次化实例名称和 CDC 网络：

```tcl
set CROC            i_croc_soc/i_croc
set USER            i_croc_soc/i_user
set IBEX            $CROC/i_core_wrap.i_ibex
set SRAM            $CROC/gen_sram_bank
set JTAG            $CROC/i_dmi_jtag
set SRAM_512x32     gen_512x32xBx1.i_cut

set bank0_sram0 $SRAM\[0\].i_sram/$SRAM_512x32
set bank1_sram0 $SRAM\[1\].i_sram/$SRAM_512x32

set JTAG_ASYNC_REQ [get_nets $JTAG/i_dmi_cdc.i_cdc_req/*async_*]
set JTAG_ASYNC_RSP [get_nets $JTAG/i_dmi_cdc.i_cdc_resp/*async_*]
```

该文件被 `constraints.sdc` 和 `floorplan.tcl` 共同引用。

---

## 7. IO Pad Ring 定义 `src/padring.tcl`

`padring.tcl` 定义了 QFN48 封装的 IO 布局，共 56 个 die 引脚（48 个 package 引脚）。

### 7.1 芯片/焊盘参数

```tcl
set padD    180      # Pad 深度（边缘到 Core）
set padW     80      # Pad 宽度（beachfront）
set chipH  1760      # 芯片高度
set chipW  1760      # 芯片宽度
```

### 7.2 IO 排布

每边 16 个 Pad，共 64 个位置，包含：

| 边 | 主要信号 | 特殊 Pad |
|----|----------|----------|
| LEFT | clk_i, rst_ni, ref_clk_i, JTAG, UART, fetch_en_i, status_o | VDD/VSS/VDDIO/VSSIO |
| BOTTOM | gpio0_io ~ gpio11_io | VDD/VSS/VDDIO/VSSIO |
| RIGHT | gpio12_io ~ gpio23_io | VDD/VSS/VDDIO/VSSIO |
| TOP | gpio24_io ~ gpio31_io, unused0_o~3_o | VDD/VSS/VDDIO/VSSIO |

### 7.3 特殊处理

```tcl
make_io_sites -horizontal_site sg13g2_ioSite \
    -vertical_site sg13g2_ioSite \
    -corner_site sg13g2_ioSite

place_corners $iocorner
place_io_fill -row IO_NORTH {*}$iofill
place_bondpad -bond bondpad_70x70 -offset {5.0 -70.0} pad_*
connect_by_abutment
remove_io_rows
```

- 使用 `sg13g2_ioSite` 定义 IO 行
- 四角放置 corner cell
- IO filler 填充 Pad 间隙
- 单独放置 70×70 μm 键合焊盘
- 通过 abutment 连接 Pad 内置电源环

---

## 8. 电源网络设计

### 8.1 `scripts/power_connect.tcl`

定义全局电源连接规则：

```tcl
# 标准单元
add_global_connection -net {VDD} -inst_pattern {.*} -pin_pattern {VDD} -power
add_global_connection -net {VSS} -inst_pattern {.*} -pin_pattern {VSS} -ground

# IO Pad
add_global_connection -net {VDD} -inst_pattern {.*} -pin_pattern {vdd} -power
add_global_connection -net {VSS} -inst_pattern {.*} -pin_pattern {vss} -ground

# IO 环电源
add_global_connection -net {VDDIO} -pin_pattern {.*vdd_RING} -power
add_global_connection -net {VSSIO} -pin_pattern {.*vss_RING} -ground

# SRAM 阵列电源
add_global_connection -net {VDD} -pin_pattern {VDDARRAY} -power
add_global_connection -net {VDD} -pin_pattern {VDDARRAY!} -power

# 电压域
global_connect
set_voltage_domain -name {CORE} -power {VDD} -ground {VSS}
define_pdn_grid -name {core_grid} -voltage_domains {CORE}
```

### 8.2 `scripts/power_grid.tcl`

定义完整的电源网络几何结构：

#### Core Power Ring（TopMetal1/TopMetal2）

```tcl
set pgcrSpacing 6       # 电源环间距
set pgcrWidth  10       # 电源环宽度
set pgcrOffset [expr ($PowRingSpace - $pgcrSpacing - 2*$pgcrWidth) / 2]

add_pdn_ring -grid {core_grid} \
   -layer {TopMetal1 TopMetal2} \
   -widths "$pgcrWidth $pgcrWidth" \
   -spacings "$pgcrSpacing $pgcrSpacing" \
   -pad_offsets "6 6" \
   -connect_to_pads
```

#### 标准单元电源轨（Metal1）

```tcl
add_pdn_stripe -grid {core_grid} -layer {Metal1} -width {0.44} \
               -offset {0} -followpins -extend_to_core_ring
```

Metal1 水平电源轨跟随标准单元行。

#### SRAM 电源环与条带

```tcl
sram_power "sram_256x64" "RM_IHPSG13_1P_256x64_c2_bm_bist"
```

每个 SRAM 周围有 Metal3/Metal4 电源环，内部有 TopMetal1 电源条带。

#### TopMetal2 全局电源条带

```tcl
set tpg2Width   6
set tpg2Pitch 204
set tpg2Spacing 60
set tpg2Offset  97

add_pdn_stripe -grid {core_grid} -layer {TopMetal2} -width $tpg2Width \
               -pitch $tpg2Pitch -spacing $tpg2Spacing -offset $tpg2Offset \
               -extend_to_core_ring -number_of_straps 7
```

在 Core 顶部生成 7 根 TopMetal2 电源条带。

#### 层间连接

```tcl
add_pdn_connect -grid {core_grid} -layers {TopMetal2 Metal1}
add_pdn_connect -grid {core_grid} -layers {TopMetal2 Metal2}
add_pdn_connect -grid {core_grid} -layers {TopMetal2 Metal4}
add_pdn_connect -grid {core_grid} -layers {Metal3 Metal1}
add_pdn_connect -grid {core_grid} -layers {Metal3 Metal2}
```

通过 `pdngen` 自动生成通孔连接。

---

## 9. 时序约束 `src/constraints.sdc`

### 9.1 时钟定义

```tcl
set TCK_SYS 12.5      # 80 MHz
create_clock -name clk_sys -period $TCK_SYS [get_ports clk_i]

set TCK_JTG 20.0      # 50 MHz
create_clock -name clk_jtg -period $TCK_JTG [get_ports jtag_tck_i]

set TCK_RTC 50.0      # 20 MHz
create_clock -name clk_rtc -period $TCK_RTC [get_ports ref_clk_i]
```

**注意**：后端目标频率为 80 MHz（12.5 ns），与 Yosys 综合时使用的 100 MHz 不同。后端会降低频率要求以留出物理设计裕量。

### 9.2 时钟组与不确定性

```tcl
set_clock_groups -asynchronous -name clk_groups_async \
     -group {clk_rtc} -group {clk_jtg} -group {clk_sys}

set_clock_uncertainty 0.1 [all_clocks]
set_clock_transition  0.2 [all_clocks]
```

三个时钟域互设为异步，CDC 路径通过 `set_max_delay` 单独约束。

### 9.3 CDC 约束

```tcl
set_false_path -hold -through $JTAG_ASYNC_REQ
set_max_delay [expr $TCK_SYS * 0.35] -through $JTAG_ASYNC_REQ -ignore_clock_latency

set_false_path -hold -through $JTAG_ASYNC_RSP
set_max_delay [expr $TCK_SYS * 0.35] -through $JTAG_ASYNC_RSP -ignore_clock_latency
```

JTAG 异步请求/响应路径：
- 关闭 hold 检查（避免插入保持缓冲影响亚稳态恢复）
- 最大延迟限制为 `12.5 * 0.35 = 4.375 ns`

### 9.4 输入/输出延迟

| 端口 | 输入延迟 min | 输入延迟 max | 输出延迟 min | 输出延迟 max |
|------|-------------|-------------|-------------|-------------|
| GPIO / fetch_en_i / status_o | 10% TCK_SYS | 30% TCK_SYS | 10% TCK_SYS | 30% TCK_SYS |
| uart_rx_i | 10% TCK_SYS | 30% TCK_SYS | - | - |
| uart_tx_o | - | - | 10% TCK_SYS | 30% TCK_SYS |
| JTAG TDI/TMS | 10% TCK_JTG | 50% TCK_JTG | - | - |
| JTAG TDO | - | - | 10% TCK_JTG / 2 | 50% TCK_JTG / 2 |

### 9.5 复位约束

```tcl
set_input_delay -max [expr $TCK_JTG * 0.10] [get_ports rst_ni]
set_false_path -hold -from [get_ports rst_ni]
set_max_delay $TCK_SYS -from [get_ports rst_ni]
```

复位信号：
- 最大输入延迟 1.25 ns（基于 JTAG 时钟）
- 关闭 hold 检查
- 最大传播延迟限制为一个系统时钟周期

---

## 10. 报告与检查点脚本

### 10.1 `scripts/reports.tcl`

提供 `report_metrics` 和 `report_image` 两个核心过程：

#### `report_metrics`

每个主要阶段调用一次，生成包含以下内容的报告：

- `check_setup` 检查结果
- `report_tns`（总负 slack）
- `report_wns`（最差负 slack）
- `report_worst_slack`
- `report_clock_skew`（可选）
- `report_checks -path_delay min/max`
- `report_checks -unconstrained`
- DRC 检查（max_slew / max_cap / max_fanout）
- `report_power`（tt 角点）
- `report_design_area`

#### `report_image`

生成版图可视化图像：

- `${name}.png`：默认视图
- `${name}.place.png`：模块层次视图
- `${name}.density.png`：布局密度热图
- `${name}.congestion.png`：布线拥塞热图
- `${name}.clocks.png`：时钟树视图
- `${name}_cts_${clock}.png`：单一时钟树图像

### 10.2 `scripts/checkpoint.tcl`

提供检查点保存/加载功能：

```tcl
save_checkpoint ${proj_name}.power_grid  # 保存当前状态
load_checkpoint ${proj_name}.drt         # 恢复之前状态
```

保存时同时输出 `.def`、`.v`、`.odb`、`.sdc` 并打包为 `.zip`。

---

## 11. 输出文件分析

### 11.1 `out/` 目录

| 文件 | 大小 | 说明 |
|------|------|------|
| `croc.def` | 51 MB | 最终版图设计交换格式，包含所有单元位置、布线几何 |
| `croc.odb` | 68 MB | OpenROAD 二进制数据库，保留完整设计状态 |
| `croc.v` | 13 MB | 最终 Verilog 网表，包含 CTS/缓冲/填充单元 |
| `croc_lvs.v` | 16 MB | 含电源/地网络的 LVS 网表 |
| `croc.sdc` | 40 KB | 最终时序约束（含 CTS 后约束） |

### 11.2 `save/croc.drt/` 目录

详细布线完成后的检查点：

| 文件 | 大小 | 说明 |
|------|------|------|
| `croc.drt.def` | 45 MB | 详细布线后 DEF |
| `croc.drt.odb` | 51 MB | 详细布线后 ODB |
| `croc.drt.v` | 10 MB | 详细布线后 Verilog |
| `croc.drt.sdc` | 40 KB | 详细布线后 SDC |

### 11.3 `pics/` 目录

| 文件 | 大小 | 说明 |
|------|------|------|
| `final.png` | 201 KB | 最终版图整体视图 |
| `final_io.png` | 233 KB | 带 IO Pad 的版图视图 |
| `modules.png` | 181 KB | 模块层次视图 |

---

## 12. `.gitignore` 说明

```
*.log
save
reports
out
```

- `*.log`：OpenROAD 运行日志（如 `croc.log`）
- `save/`：中间检查点，体积大且可重新生成
- `reports/`：时序/面积/DRC 报告，可重新生成
- `out/`：最终输出文件，体积大且可重新生成

这些目录/文件被忽略，因为它们是流程产物，不应提交到版本控制。

---

## 13. 关键设计参数总结

| 参数 | 值 | 说明 |
|------|-----|------|
| 工艺 | IHP13 sg13g2 | 130 nm CMOS |
| 芯片尺寸 | 1760 × 1760 μm² | 约 3.1 mm² |
| Core 区域 | ~1400 × 1400 μm² | 去除 Pad Ring 后 |
| 封装 | QFN48 | 48 引脚封装，56 个 die 引脚 |
| IO 数量 | 40 | 用户 IO |
| 电源域 | CORE (VDD/VSS), IO (VDDIO/VSSIO) | 双电源域 |
| 系统时钟 | 80 MHz（后端目标） | Yosys 综合目标为 100 MHz |
| JTAG 时钟 | 50 MHz | 调试接口 |
| RTC 时钟 | 20 MHz | 实时时钟 |
| SRAM 宏 | 2 × RM_IHPSG13_1P_256x64 | 两个 256×64 SRAM bank |
| 布局密度 | 60% | 全局布局目标密度 |
| 布线层 | Metal2 ~ TopMetal1 | 信号和时钟布线 |

---

## 14. 使用说明

### 14.1 单独运行 OpenROAD 后端

```bash
cd /home/lwj/croc
make openroad
```

或直接进入 openroad 目录：

```bash
cd openroad
make -f openroad.mk openroad
```

### 14.2 带 GUI 运行

```bash
make openroad gui=1
```

### 14.3 清理生成文件

```bash
make -f openroad.mk or_clean
```

### 14.4 直接调用 OpenROAD

```bash
cd /home/lwj/croc/openroad
openroad scripts/chip.tcl -log croc.log
```

---

## 15. 与其他目录的关系

```
yosys/out/croc_chip_yosys.v ──┐
                              ▼
                        openroad/scripts/chip.tcl
                              │
                              ├── ihp13/pdk/     (工艺数据)
                              ├── src/*.tcl/sdc  (约束与 IO)
                              └── scripts/*.tcl  (流程脚本)
                              │
                              ▼
                        openroad/out/*.def/odb/v/sdc
                              │
                              ▼
                        后续：LVS / DRC / GDS 生成
```

---

## 16. 附录：文件清单

### Tcl 脚本

| 文件 | 功能 |
|------|------|
| `openroad.mk` | Makefile 入口 |
| `scripts/chip.tcl` | 主 P&R 流程 |
| `scripts/init_tech.tcl` | 工艺数据初始化 |
| `scripts/floorplan.tcl` | Floorplan 实现 |
| `scripts/floorplan_util.tcl` | Floorplan 工具函数 |
| `scripts/power_connect.tcl` | 全局电源连接 |
| `scripts/power_grid.tcl` | 电源网格设计 |
| `scripts/reports.tcl` | 报告与图像生成 |
| `scripts/checkpoint.tcl` | 检查点保存/加载 |
| `src/padring.tcl` | IO Pad Ring |
| `src/constraints.sdc` | 时序约束 |
| `src/instances.tcl` | 宏单元/网络名称 |

### 输出文件

| 文件 | 格式 | 用途 |
|------|------|------|
| `out/croc.def` | DEF | 版图交换 |
| `out/croc.odb` | ODB | OpenROAD 数据库 |
| `out/croc.v` | Verilog | 最终网表 |
| `out/croc_lvs.v` | Verilog | LVS 网表（含电源） |
| `out/croc.sdc` | SDC | 最终约束 |
| `save/croc.drt/croc.drt.*` | 多格式 | 详细布线检查点 |
