proc audit_clocks {path} {
    set out [open $path w]
    set pins [get_pins -hierarchical -filter {IS_LEAF == 1 && IS_CLOCK == 1 && DIRECTION == IN}]
    # BUFGs may distribute resets/enables after opt_design. Their input pins
    # have IS_CLOCK even when they carry data. Seed from endpoint clock pins;
    # the traversal below still checks every buffer feeding a real clock sink.
    set buffers [get_cells -quiet -hierarchical -filter {REF_NAME =~ BUFG* || REF_NAME =~ BUFH* || REF_NAME =~ BUFMR* || REF_NAME =~ BUFR*}]
    if {[llength $buffers]} {
        foreach pin [get_pins -quiet -of_objects $buffers -filter {DIRECTION == IN && IS_CLOCK == 1}] {
            set pins [lsearch -all -inline -not -exact $pins $pin]
        }
    }
    if {![llength $pins]} {close $out; error "No primitive clock pins: empty timing audit"}
    puts $out "Primitive clock pins: [llength $pins]"
    set pending [lsort -unique [get_nets -quiet -of_objects $pins]]
    set seen [dict create]
    set bad {}
    set components 0
    while {[llength $pending]} {
        set next {}
        foreach name $pending {
            if {[dict exists $seen $name]} {continue}
            set segments [get_nets -quiet -segments $name]
            # A physical clock net can have many hierarchical aliases. Visit
            # each connected component once, not once per alias.
            dict set seen $name 1
            foreach segment $segments {dict set seen $segment 1}
            incr components
            set drivers [get_pins -quiet -leaf -of_objects $segments -filter {DIRECTION == OUT}]
            set clocks [get_clocks -quiet -of_objects [get_nets -quiet $name]]
            set constant 0
            foreach driver $drivers {
                set cell [get_cells -quiet -of_objects [get_pins -quiet $driver]]
                set ref [get_property REF_NAME $cell]
                if {$ref in {GND VCC}} {set constant 1}
            }
            if {$constant} {
                # Inactive clock ports of combinational DSPs / unused memory
                # ports can be tied off. check_timing separately rejects any
                # constant-clock sequential endpoints; never exempt FF clocks.
                set sinks [get_pins -quiet -leaf -of_objects $segments -filter {DIRECTION == IN && IS_CLOCK == 1}]
                foreach sink $sinks {
                    set cell [get_cells -quiet -of_objects [get_pins -quiet $sink]]
                    set ref [get_property REF_NAME $cell]
                    puts $out "CONSTANT_PRIMITIVE_CLOCK $sink ($ref)"
                    if {![regexp {^(DSP|RAMB|URAM)} $ref]} {lappend bad "CONSTANT_ACTIVE_CLOCK $sink ($ref)"}
                }
                continue
            }
            if {![llength $clocks]} {lappend bad "NO_CLOCK $name"}
            if {![llength $drivers]} {
                if {![llength [get_ports -quiet -of_objects $segments -filter {DIRECTION == IN}]]} {lappend bad "UNDRIVEN_CLOCK $name"}
                continue
            }
            foreach driver $drivers {
                set cell [get_cells -quiet -of_objects [get_pins -quiet $driver]]
                set ref [get_property REF_NAME $cell]
                if {[regexp {^(BUFG|BUFH|BUFMR|BUFR)} $ref]} {
                    set inputs [get_pins -of_objects $cell -filter {DIRECTION == IN && (REF_PIN_NAME == I || REF_PIN_NAME == I0 || REF_PIN_NAME == I1)}]
                    if {![llength $inputs]} {lappend bad "UNKNOWN_BUFFER $cell $ref"}
                    lappend next {*}[get_nets -quiet -of_objects $inputs]
                } elseif {[regexp {^(IBUF|MMCME|PLLE)} $ref]} {
                    puts $out "Clock root: $cell ($ref)"
                } elseif {$ref eq "LUT1" && [string match */socMisc/debugModule/dtm/tapIO_controllerInternal/* $name] && [lsort -unique $clocks] eq {jtag_clk} && [regexp {^2'[hHbB]0*1$} [get_property INIT $cell]]} {
                    # JtagTapController RTL explicitly clocks TDO on ~clock.
                    puts $out "EXPECTED_JTAG_INVERTER $cell INIT=[get_property INIT $cell] clock=$clocks"
                    lappend next {*}[get_nets -quiet -of_objects [get_pins -of_objects $cell -filter {DIRECTION == IN && REF_PIN_NAME == I0}]]
                } else {lappend bad "INVALID_CLOCK_DRIVER $cell $ref on $name"}
            }
        }
        set pending [lsort -unique $next]
    }
    puts $out "Clock net components: $components"
    foreach failure $bad {puts $out $failure}
    puts $out "Failures: [llength $bad]"
    close $out
    if {[llength $bad]} {error "Clock audit failed: $bad"}
}

proc clean_simulation_printer {} {
    foreach name [get_cells -quiet -hierarchical -filter {IS_BLACKBOX == 1}] {
        set cell [get_cells -quiet $name]
        set ref [get_property REF_NAME $cell]
        if {$ref ne "PrintCommitIDModule"} {error "Unexpected black box: $cell ($ref)"}
        if {[llength [get_pins -of_objects $cell -filter {DIRECTION != IN}]]} {
            error "Simulation printer unexpectedly has outputs"
        }
        puts "Removing input-only simulation printer $cell"
        remove_cell $cell
    }
}

proc audit_cpu {out} {
    set f [open [file join $out check_timing.rpt] r]
    set coverage [read $f]
    close $f
    foreach check {no_clock constant_clock unconstrained_internal_endpoints multiple_clock loops latch_loops} {
        set pattern [format {checking\s+%s\s+\(([0-9]+)\)} $check]
        if {![regexp $pattern $coverage -> count]} {error "Missing timing coverage check: $check"}
        if {$count > 0} {
            error "Timing coverage audit: $check has $count issues"
        }
    }
    audit_clocks [file join $out clock_audit.txt]
    foreach path {u_cpu u_cpu/core_with_l2/core/backend u_cpu/core_with_l2/core/frontend u_cpu/core_with_l2/l2top u_cpu/l3cacheOpt} {
        if {[llength [get_cells -quiet $path]] != 1} {error "Missing expected hierarchy: $path"}
    }
    set l3 [get_cells -quiet -hierarchical -filter {REF_NAME =~ URAM* && NAME =~ u_cpu/l3cacheOpt/*}]
    set total [get_cells -quiet -hierarchical -filter {REF_NAME =~ URAM*}]
    set f [open [file join $out memory_audit.txt] w]
    puts $f "L3 URAM instances: [llength $l3]"
    puts $f "Total URAM instances: [llength $total]"
    close $f
    if {[llength $l3] < 120 || [llength $total] > 320} {error "Unexpected UltraRAM mapping or capacity overflow"}
    if {[llength [get_cells -quiet -hierarchical -filter {IS_BLACKBOX == 1}]]} {error "Unresolved black boxes"}
}
