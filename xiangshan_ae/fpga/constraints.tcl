# Measurement boundary: internal sequential timing, not external board interfaces.
proc set_cpu_period {period} {
    create_clock -name cpu_clk -period $period -waveform [list 0 [expr {$period/2.0}]] [get_ports io_clock]
    set_clock_uncertainty -setup 0.2 [get_clocks cpu_clk]
    set_clock_uncertainty -hold 0.05 [get_clocks cpu_clk]
}
proc measurement_constraints {} {
    set_cpu_period 20.0
    create_clock -name jtag_clk -period 100 [get_ports io_systemjtag_jtag_TCK]
    set_clock_uncertainty -setup 0.2 [get_clocks jtag_clk]
    set_clock_uncertainty -hold 0.05 [get_clocks jtag_clk]
    set_clock_groups -name cpu_jtag_async -asynchronous -group [get_clocks cpu_clk] -group [get_clocks jtag_clk]
    # Every non-clock input and every output remains present. Its external timing
    # environment is unspecified; do not claim frequency closure for these paths.
    set inputs [get_ports -filter {DIRECTION == IN && NAME != io_clock && NAME != io_systemjtag_jtag_TCK}]
    set outputs [get_ports -filter {DIRECTION == OUT}]
    if {[llength $inputs]} {set_false_path -from $inputs}
    if {[llength $outputs]} {set_false_path -to $outputs}
}
