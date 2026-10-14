# Shared JTAG pipeline. Device discovery is read-only; writes start at RESET.
set ::program_root [file normalize [file join [file dirname [info script]] .. .. ..]]

proc program_stage {code command} {
    puts "ZQNN_STAGE: $code"
    if {[catch {uplevel 1 $command} detail]} {
        return -code error "ZQNN_ERROR: $code: $detail"
    }
}

proc program_discover {} {
    for {set attempt 0} {$attempt < 3} {incr attempt} {
        set chain [jtag targets -target-properties]
        set silicon {}
        foreach target $chain {
            if {[dict exists $target name] && [string match -nocase *xc7z020* [dict get $target name]]} {lappend silicon $target}
        }
        set apus [targets -target-properties -nocase -filter {name =~ "APU*"}]
        set arms [targets -target-properties -nocase -filter {name =~ "ARM*#0"}]
        if {[llength $silicon] == 1 && [llength $apus] == 1 && [llength $arms] == 1} {
            set fpga [lindex $silicon 0]
            foreach cpu [concat $apus $arms] {
                foreach property {jtag_cable_name jtag_cable_serial} {
                    if {[dict exists $fpga $property] && [dict exists $cpu $property] &&
                        [dict get $fpga $property] ne [dict get $cpu $property]} {
                        error "ZQNN_ERROR: AMBIGUOUS: FPGA and CPU belong to different cables"
                    }
                }
            }
            puts "ZQNN_DEVICE: [dict get $fpga name]"
            return
        }
        if {[llength $silicon] > 1 || [llength $apus] > 1 || [llength $arms] > 1} {
            error "ZQNN_ERROR: AMBIGUOUS: Multiple devices/APUs/core-0 targets; disconnect other boards"
        }
        if {$attempt < 2} {after 1500}
    }
    puts "JTAG inventory: [jtag targets]"
    puts "CPU inventory: [targets]"
    if {[llength $chain] == 0} {error "ZQNN_ERROR: NO_CABLE: No JTAG cable/targets found"}
    if {[llength $silicon] == 0} {
        set wrong 0
        foreach target $chain {
            if {[dict exists $target name] && [regexp -nocase {xc[0-9]} [dict get $target name]]} {set wrong 1}
        }
        if {$wrong} {error "ZQNN_ERROR: WRONG_DEVICE: Scan chain does not contain XC7Z020"}
        error "ZQNN_ERROR: NO_DEVICE: No powered XC7Z020 visible behind the cable"
    }
    error "ZQNN_ERROR: NO_APU: XC7Z020 visible but APU/core 0 unavailable"
}

# The generated PS7 mask_poll prints a timeout and continues. Make that a hard
# failure before ELF download; preserve the frozen register values/preset.
proc program_mask_poll {addr mask {timeout_ms 10000}} {
    set deadline [expr {[clock milliseconds] + $timeout_ms}]
    while {1} {
        set value "0x[string range [string trim [mrd $addr]] end-7 end]"
        if {[expr {$value & $mask}] != 0} {return}
        if {[clock milliseconds] >= $deadline} {
            error "PS7 register not ready: address=$addr mask=$mask (PLL/DDR/power/preset)"
        }
        after 1
    }
}

proc program_init_ps7 {init} {
    # Generated procedures use namespace variables, so source at global scope.
    uplevel #0 [list source $init]
    if {![llength [info commands ::mask_poll]]} {error "PS7 mask_poll procedure missing"}
    proc ::mask_poll {addr mask} {program_mask_poll $addr $mask}
    ps7_init
    ps7_post_config
}

proc program_main {mode} {
    if {$mode ni {probe fpga-only program}} {error "ZQNN_ERROR: XSCT: Unknown programming mode"}
    set root $::program_root
    set bit [file join $root fpga builds system_p8_idx32 zqnn_system_wrapper.bit]
    set elf [file join $root artifacts vitis arm_ps_p8_idx32 zqnn_arm_ps Debug zqnn_arm_ps.elf]
    set init [file join $root fpga builds system_p8_idx32 ps7_init.tcl]
    foreach path [list $bit $init] {if {![file exists $path]} {error "ZQNN_ERROR: ARTIFACTS: Missing $path"}}
    if {$mode eq "program" && ![file exists $elf]} {error "ZQNN_ERROR: ARTIFACTS: Missing $elf"}
    program_stage SERVER {connect -url tcp:127.0.0.1:3121}
    set status [catch {program_connected_main $mode $bit $elf $init} detail options]
    catch {disconnect}
    if {$status} {return -options $options $detail}
}

proc program_connected_main {mode bit elf init} {
    puts "ZQNN_STAGE: DISCOVERY"
    program_discover
    if {$mode eq "probe"} {puts "ZQNN_RESULT: PROBE_OK"; return}
    program_stage RESET {
        targets -set -nocase -filter {name =~ "APU*"}
        rst -system
        after 1000
    }
    program_stage FPGA {fpga -file $bit}
    program_stage DDR {
        configparams force-mem-access 1
        set status [catch {
            program_init_ps7 $init
        } detail]
        set cleanup_status [catch {configparams force-mem-access 0} cleanup_detail]
        if {$status} {error $detail}
        if {$cleanup_status} {error $cleanup_detail}
    }
    if {$mode eq "fpga-only"} {puts "ZQNN_RESULT: FPGA_PS_READY"; return}
    program_stage ARM {
        targets -set -nocase -filter {name =~ "ARM*#0"} -timeout 10
        rst -processor
        dow $elf
    }
    program_stage START {con}
    puts "ZQNN_RESULT: PROGRAMMED_ARM_RESUMED"
}

if {![info exists ::program_library_only]} {
    set mode [expr {$argc ? [lindex $argv 0] : "program"}]
    if {[catch {program_main $mode} detail]} {puts stderr $detail; exit 2}
    exit 0
}
