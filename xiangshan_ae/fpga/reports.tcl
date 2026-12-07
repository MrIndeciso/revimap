proc stage_reports {out routed} {
    file mkdir $out
    report_utilization -file [file join $out utilization.rpt]
    report_utilization -hierarchical -hierarchical_depth 30 -file [file join $out utilization_hierarchical.rpt]
    report_timing_summary -delay_type min_max -report_unconstrained -file [file join $out timing_summary.rpt]
    report_timing -delay_type max -max_paths 20 -path_type full_clock_expanded -file [file join $out worst_setup.rpt]
    report_timing -delay_type min -max_paths 20 -path_type full_clock_expanded -file [file join $out worst_hold.rpt]
    report_clocks -file [file join $out clocks.rpt]
    report_clock_interaction -file [file join $out clock_interaction.rpt]
    report_exceptions -file [file join $out exceptions.rpt]
    check_timing -verbose -file [file join $out check_timing.rpt]
    report_drc -file [file join $out drc.rpt]
    report_methodology -file [file join $out methodology.rpt]
    if {$routed} {report_route_status -file [file join $out route_status.rpt]}
    set f [open [file join $out boundary.txt] w]
    puts $f "Internal sequential timing only. All external non-clock input and output paths are excluded."
    puts $f "CPU and JTAG are asynchronous; RTC is an asynchronously sampled data input."
    puts $f "All internal synchronous paths, including internal reset paths, remain timed."
    close $f
}

proc cpu_slack {kind} {
    set p [get_timing_paths -quiet -from [get_clocks cpu_clk] -to [get_clocks cpu_clk] -delay_type $kind -max_paths 1]
    if {![llength $p]} {error "No CPU internal $kind timing paths"}
    return [get_property SLACK $p]
}

proc frequency_estimate {out routed {resolution 0.01} {bracket {}}} {
    if {$resolution <= 0 || $resolution > 0.1} {error "Invalid period resolution"}
    file mkdir $out
    set trace [open [file join $out frequency-search.tsv] w]
    puts $trace "period_ns\tsetup_slack_ns"
    set base_setup [cpu_slack max]
    set base_hold [cpu_slack min]
    set high [expr {int(ceil(20.0/$resolution))}]
    set low 1
    set bracket_ok 0
    # Recheck the old pass/fail bracket to refine an existing result efficiently.
    if {[llength $bracket] == 2} {
        lassign $bracket lower upper
        set a [expr {max(1,int(floor($lower/$resolution+1e-8)))}]
        set b [expr {int(ceil($upper/$resolution-1e-8))}]
        if {$b > $a} {
            set_cpu_period [expr {$a*$resolution}]
            set lo_slack [cpu_slack max]
            puts $trace "[expr {$a*$resolution}]\t$lo_slack"; flush $trace
            set_cpu_period [expr {$b*$resolution}]
            set hi_slack [cpu_slack max]
            puts $trace "[expr {$b*$resolution}]\t$hi_slack"; flush $trace
            if {$lo_slack < 0 && $hi_slack >= 0} {
                set low $a; set high $b; set bracket_ok 1
            }
        }
    }
    if {!$bracket_ok} {
        while {1} {
            set_cpu_period [expr {$high*$resolution}]
            set slack [cpu_slack max]
            puts $trace "[expr {$high*$resolution}]\t$slack"; flush $trace
            if {$slack >= 0} {break}
            set high [expr {$high*2}]
            if {$high*$resolution > 160.0} {close $trace; error "No setup pass found at periods through 160 ns"}
        }
    }
    while {$high-$low > 1} {
        set mid [expr {($high+$low)/2}]
        set_cpu_period [expr {$mid*$resolution}]
        set slack [cpu_slack max]
        puts $trace "[expr {$mid*$resolution}]\t$slack"; flush $trace
        if {$slack >= 0} {set high $mid} else {set low $mid}
    }
    set period [expr {$high*$resolution}]
    set_cpu_period $period
    set setup_period $period
    # Include primitive minimum-period and pulse-width limits. A short logic
    # path alone can suggest a frequency above the clock buffer's legal limit.
    for {set attempt 0} {$attempt < 4} {incr attempt} {
        report_timing_summary -delay_type min_max -report_unconstrained -file [file join $out estimated-frequency-timing.rpt]
        set f [open [file join $out estimated-frequency-timing.rpt] r]
        set timing_text [read $f]
        close $f
        set cpu_section 0
        set increase 0.0
        foreach line [split $timing_text \n] {
            if {[regexp {^Clock Name:\s+(\S+)} $line -> clock]} {set cpu_section [expr {$clock eq "cpu_clk"}]}
            if {$cpu_section && [regexp {^(Min Period|Low Pulse Width|High Pulse Width)\s+\S+\s+\S+\s+\S+\s+[0-9.]+\s+[0-9.]+\s+(-?[0-9.]+)} $line -> type slack] && $slack < 0} {
                set factor 2.0
                if {$type eq "Min Period"} {set factor 1.0}
                set increase [expr {max($increase,-$factor*$slack)}]
            }
        }
        if {$increase == 0} {break}
        set period [expr {ceil(($period+$increase)/$resolution-1e-8)*$resolution}]
        set_cpu_period $period
    }
    set setup [cpu_slack max]
    set hold [cpu_slack min]
    report_timing_summary -delay_type min_max -report_unconstrained -file [file join $out estimated-frequency-timing.rpt]
    report_timing -from [get_clocks cpu_clk] -to [get_clocks cpu_clk] -delay_type max -path_type full_clock_expanded -max_paths 10 -file [file join $out cpu_critical_paths.rpt]
    close $trace
    set f [open [file join $out frequency.json] w]
    set basis synthesis_estimate
    if {$routed} {set basis routed_fixed_implementation}
    puts $f "\{\"basis\":\"$basis\",\"target_period_ns\":20.0,\"target_setup_slack_ns\":$base_setup,\"target_hold_slack_ns\":$base_hold,\"setup_limited_period_ns\":$setup_period,\"estimated_period_ns\":$period,\"estimated_frequency_mhz\":[expr {1000.0/$period}],\"estimated_setup_slack_ns\":$setup,\"estimated_hold_slack_ns\":$hold,\"resolution_ns\":$resolution\}"
    close $f
    set_cpu_period 20.0
}
