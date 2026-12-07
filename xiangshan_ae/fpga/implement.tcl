if {$argc != 2} {error "Expected DESIGN_DIRECTORY STAGE"}
lassign $argv out stage
set out [file normalize $out]
set scripts [file dirname [file normalize [info script]]]
source [file join $scripts constraints.tcl]
source [file join $scripts reports.tcl]
source [file join $scripts audit.tcl]
if {![regexp {^2022\.2(\.|$)} [version -short]]} {error "Vivado 2022.2 required"}
set_param general.maxThreads 8
set_param synth.elaboration.rodinMoreOptions {rt::set_parameter var_size_limit 8355840}
if {$stage eq "synthesis"} {
    if {[file exists [file join $out synthesis COMPLETE]]} {error "Refusing to overwrite completed synthesis"}
    set report [file join $out synthesis]
    file mkdir $report
    if {[file exists [file join $report NETLIST_READY]]} {
        open_checkpoint [file join $report design.dcp]
    } else {
        if {[file exists [file join $report RAW_READY]]} {
            open_checkpoint [file join $report raw.dcp]
        } else {
            create_project -in_memory -part xcvu19p-fsva3824-2-e
            set_property verilog_define {SYNTHESIS XIANGSHAN_FPGA SRAM_SYN} [current_fileset]
            set rtl [file join $out inputs]
            set top [file join $rtl cpu_measure_top.sv]
            set rtl_files [lsort -ascii [glob -directory $rtl *.sv *.v]]
            set rtl_files [lsearch -all -inline -not -exact $rtl_files $top]
            lappend rtl_files $top
            add_files -norecurse $rtl_files
            set_property top cpu_measure_top [current_fileset]
            update_compile_order -fileset sources_1
            read_xdc [file join $scripts constraints.xdc]
            synth_design -top cpu_measure_top -part xcvu19p-fsva3824-2-e -mode out_of_context -directive AlternateRoutability -flatten_hierarchy rebuilt
            # Vivado 2022.2 writes synthesis metadata with the ordinary checkpoint command.
            write_checkpoint -force [file join $report raw.dcp]
            close [open [file join $report RAW_READY] w]
        }
        clean_simulation_printer
        write_checkpoint -force [file join $report design.dcp]
        close [open [file join $report NETLIST_READY] w]
    }
    if {![file exists [file join $report RESOURCES_READY]]} {
        stage_reports $report 0
        close [open [file join $report RESOURCES_READY] w]
    }
    audit_cpu $report
    frequency_estimate $report 0
    close [open [file join $report COMPLETE] w]
} elseif {$stage eq "implementation"} {
    if {![file exists [file join $out synthesis COMPLETE]]} {error "Synthesis not accepted"}
    set done [file join $out implementation COMPLETE]
    if {[file exists $done]} {error "Refusing to overwrite completed implementation"}
    set steps {optimized placed physopt routed postroute}
    set latest -1
    for {set i 0} {$i < [llength $steps]} {incr i} {
        set p [file join $out [lindex $steps $i]]
        if {[file exists [file join $p design.dcp]] && ([file exists [file join $p COMPLETE]] || [file exists [file join $p REPORTS_READY]])} {set latest $i} else {break}
    }
    if {$latest < 0} {open_checkpoint [file join $out synthesis design.dcp]} else {
        set report [file join $out [lindex $steps $latest]]
        open_checkpoint [file join $report design.dcp]
        if {![file exists [file join $report COMPLETE]]} {
            close [open [file join $report COMPLETE] w]
            puts "RECOVERED_STAGE_REPORTS: $variant [lindex $steps $latest]"
        }
    }
    for {set i [expr {$latest+1}]} {$i < [llength $steps]} {incr i} {
        set name [lindex $steps $i]
        switch $name {
            optimized {opt_design -directive Explore}
            placed {place_design -directive WLDrivenBlockPlacement}
            physopt {phys_opt_design -directive ExploreWithAggressiveHoldFix}
            routed {route_design -directive Explore}
            postroute {phys_opt_design -directive Explore}
        }
        set report [file join $out $name]
        file mkdir $report
        write_checkpoint -force [file join $report design.dcp]
        stage_reports $report [expr {$i >= 3}]
        close [open [file join $report REPORTS_READY] w]
        close [open [file join $report COMPLETE] w]
    }
    frequency_estimate [file join $out postroute] 1
    file mkdir [file dirname $done]
    close [open $done w]
} else {error "Invalid stage"}
close_design
exit
