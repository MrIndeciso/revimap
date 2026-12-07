create_clock -name cpu_clk -period 20.0 -waveform {0 10} [get_ports io_clock]
create_clock -name jtag_clk -period 100.0 [get_ports io_systemjtag_jtag_TCK]
set_clock_uncertainty -setup 0.2 [get_clocks {cpu_clk jtag_clk}]
set_clock_uncertainty -hold 0.05 [get_clocks {cpu_clk jtag_clk}]
set_clock_groups -name cpu_jtag_async -asynchronous -group [get_clocks cpu_clk] -group [get_clocks jtag_clk]
# Boundary paths are explicitly out of scope, not missing accidentally.
set_false_path -from [get_ports -filter {DIRECTION == IN && NAME != io_clock && NAME != io_systemjtag_jtag_TCK}]
set_false_path -to [get_ports -filter {DIRECTION == OUT}]
