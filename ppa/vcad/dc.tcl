# Synopsys Design Compiler synthesis on ASAP7 (7.5-track, RVT, TT corner).
# Environment: PPA_TOP PPA_ASIC_CLK PPA_PARAMS PPA_FILES ASAP7_DB_DIR
# ASAP7 Liberty uses a 1 ps time unit, so the clock period is given in ps.
set top    $env(PPA_TOP)
set clk_ps [expr {$env(PPA_ASIC_CLK) * 1000.0}]

set dbs [glob -nocomplain $env(ASAP7_DB_DIR)/*.db]
if {[llength $dbs] == 0} { puts "ERROR: no .db in $env(ASAP7_DB_DIR)"; exit 1 }
set_app_var target_library $dbs
set_app_var link_library   [concat "*" $dbs]
set_app_var hdlin_vrlg_std 2005

define_design_lib WORK -path ./work
set files [split [string trim $env(PPA_FILES)]]
if {[catch {analyze -format sverilog $files} e]} { puts "analyze: $e"; exit 1 }
if {$env(PPA_PARAMS) ne ""} {
    elaborate $top -parameters $env(PPA_PARAMS)
} else {
    elaborate $top
}
current_design [get_designs ${top}*]
link
uniquify

create_clock -name clk -period $clk_ps [get_ports clk]
set_input_delay  0 -clock clk [remove_from_collection [all_inputs] [get_ports clk]]
set_output_delay 0 -clock clk [all_outputs]
set_load 1.0 [all_outputs]

compile_ultra -no_autoungroup
report_area   -hierarchy > area.rpt
report_timing -max_paths 5 > timing.rpt
report_power  > power.rpt
report_qor    > qor.rpt
set fp [open summary.txt w]
puts $fp "library [join [lmap d $dbs {file tail $d}] { }]"
puts $fp "clock_ps $clk_ps"
close $fp
write -format verilog -hierarchy -output netlist.v
exit
