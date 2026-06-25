# Copyright (c) 2025 ETH Zurich and University of Bologna.
# Licensed under the Apache License, Version 2.0, see LICENSE for details.
# SPDX-License-Identifier: Apache-2.0
#
# OpenSTA script template for VLSI-2 EX04           
#                                               
# Author: Philippe Sauter <phsauter@iis.ee.ethz.ch>
#         Bowen Wang      <bowwang@iis.ee.ethz.ch>
#         Enrico Zelioli  <ezelioli@iis.ee.ethz.ch>  
#
# Last Modification: 19.02.2025    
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
# set lib_dir "../technology/lib"
read_liberty ${pdk_cells_lib}/sg13g2_stdcell_typ_1p20V_25C.lib
read_liberty ${pdk_sram_lib}/RM_IHPSG13_1P_256x64_c2_bm_bist_typ_1p20V_25C.lib
read_liberty ${pdk_io_lib}/sg13g2_io_typ_1p2V_3p3V_25C.lib

# Load netlist
# Student Task 12: Modify the path to the output netlist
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

