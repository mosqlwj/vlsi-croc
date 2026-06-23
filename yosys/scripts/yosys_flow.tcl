# Copyright (c) 2025 ETH Zurich and University of Bologna.
# Licensed under the Apache License, Version 2.0, see LICENSE for details.
# SPDX-License-Identifier: Apache-2.0
#
# Synthesis script template for VLSI-2 EX04     
# To use this script in Yosys (from the `yosys` directory):                  
# % > source scripts/yosys_flow.tcl
#
# Authors:
# - Bowen Wang      <bowwang@iis.ee.ethz.ch>
# - Enrico Zelioli  <ezelioli@iis.ee.ethz.ch>
# Last Modification: 09.03.2025

#######################################
###### Read Technology Libraries ######
#######################################

# TODO: student task 2
# Read liberty files for standard cells, SRAM macros, and I/O pads
# Copyright (c) 2022 ETH Zurich and University of Bologna.
# Licensed under the Apache License, Version 2.0, see LICENSE for details.
# SPDX-License-Identifier: Apache-2.0
#
# Authors:
# - Philippe Sauter <phsauter@iis.ee.ethz.ch>

# All paths relative to yosys/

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

# for hilomap
set tech_cell_tiehi {sg13g2_tiehi L_HI}
set tech_cell_tielo {sg13g2_tielo L_LO}

# pre-formated for easier use in yosys commands
# all liberty files
set lib_list [concat [split $tech_cells] [split $tech_macros] ]
set liberty_args_list [lmap lib $lib_list {concat "-liberty" $lib}]
set liberty_args [concat {*}$liberty_args_list]
# only the standard cells
set tech_cells_args_list [lmap lib $tech_cells {concat "-liberty" $lib}]
set tech_cells_args [concat {*}$tech_cells_args_list]

# read library files
foreach file $lib_list {
	yosys read_liberty -lib "$file"
}
#########################
###### Load Design ######
#########################

# TODO: student task 3 & 4
# 3.1: Enable Yosys SystemVerilog frontend
# 3.2: Load Croc chip design
yosys plugin -i slang.so
yosys read_slang --top croc_chip \
    -F /home/lwj/croc/croc.flist \
    --allow-use-before-declare \
    --ignore-unknown-modules \
    --no-proc \
    --keep-hierarchy
yosys stat
#yosys tee -q -o reports/croc_parsed.rpt stat 
#yosys write_verilog out/croc.analysis.v
yosys tee -o reports/croc_parsed_keep_hierarchy.rpt stat -width
yosys write_verilog out/croc.keep_hierarchy.v
#########################
###### Elaboration ######
#########################

# TODO: student task 5
# 5.1 Resolve design hierarchy 
# 5.2 Convert processes to netlists
# 5.3 Export report and netlist
yosys hierarchy -top croc_chip
yosys check
yosys proc

yosys tee -o reports/croc_elaborated.rpt stat -width
yosys write_verilog out/croc_elaborated.v
####################################
###### Coarse-grain Synthesis ######
####################################

# TODO: student task 6
# 6.1 Early-stage design check
# 6.2 First opt pass (no FF)
# 6.3 Extract FSM and write report
# 6.4 Perform wreduce
# 6.3 Infer memories and optimize register-files
# 6.4 Optimize flip-flops
yosys check
yosys opt -noff

yosys fsm
yosys tee -o reports/croc_after_fsm.rpt stat -width

yosys wreduce
yosys peepopt

yosys opt_clean
yosys opt -full

yosys share
yosys opt

yosys memory
yosys opt -fast

yosys opt_dff -sat -nodffe -nosdff

yosys opt -full
yosys clean -purge

yosys tee -o reports/croc_coarse.rpt stat -width
yosys write_verilog out/croc_coarse.v

###########################################
###### Define target clock frequency ######
###########################################

# TODO: student task 7
# 7.1 Define clock period variable
# -------------------------
# Synthesis constraints
# -------------------------
set period_ps 20000

yosys tee -o reports/croc_constraints.rpt stat -width
yosys write_verilog out/croc_constraints.v
##################################
###### Fine-grain synthesis ######
##################################

# TODO: student task 9
# 9.1 Generic cell substitution
# 9.2 Generate report
# -------------------------
# Generic cell substitution
# -------------------------
yosys techmap
yosys opt
yosys clean
yosys tee -o reports/croc_techmap.rpt stat -width
yosys write_verilog out/croc_techmap.v
############################
###### Flatten design ######
############################

# Before flattening the hierarchy to allow cross-module optimizations,
# preserve hierarchy of selected modules/instances.
# 't' means type as in select all instances of this type/module
# yosys-slang uniquifies all modules with the naming scheme:
# <module-name>$<instance-name> -> match for t:<module-name>$$
# Examples:
# yosys setattr -set keep_hierarchy 1 "t:croc_soc$*"
# yosys setattr -set keep_hierarchy 1 "t:cdc_*$*"

# TODO: student task 12 & 13
# 12.1 Flatten design
yosys flatten
yosys clean -purge
################################
###### Technology Mapping ######
################################

# TODO: student task 10
# 10.1 Register mapping
# 10.2 Generate a report
# 10.3 Combinational logic mapping
# 10.4 Export netlist

set stdcell_lib /home/lwj/croc/ihp13/pdk/ihp-sg13g2/libs.ref/sg13g2_stdcell/lib/sg13g2_stdcell_typ_1p20V_25C.lib

yosys dfflibmap -liberty ${stdcell_lib}
yosys stat -liberty ${stdcell_lib}

yosys abc \
  -liberty ${stdcell_lib} \
  -D ${period_ps} \
  -constr /home/lwj/croc/yosys/src/yosys_abc.constr \
  -script /home/lwj/croc/yosys/scripts/abc-opt.script

yosys tee -o reports/croc_abc.rpt stat -width
yosys write_verilog out/croc_abc.v
#######################################
###### Prepare for OpenROAD flow ######
#######################################

# TODO: student task 14
# 14.1 Split multi-bit nets
# 14.2 Replace undefined constants
# 14.3 Replace constant bits with driver cells
# 14.4 Export
yosys splitnets
yosys setundef -zero
yosys clean
yosys hilomap -hicell $tech_cell_tiehi -locell $tech_cell_tielo
yosys write_verilog out/croc_openroad.v
exit

