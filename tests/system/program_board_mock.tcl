# Real XSCT interpreter, fully mocked commands. Never connects to hardware.
set ::program_library_only 1
source [lindex $argv 0]
rename source original_source
proc source {path} {
    if {[file tail $path] ne "ps7_init.tcl"} {error "Unexpected source path"}
    if {[uplevel 1 {info level}] != 0} {error "PS7 variables must be sourced globally"}
    proc ::mask_poll {args} {}
    lappend ::writes source_ps7
}
foreach command {connect disconnect targets jtag rst fpga configparams dow con after mrd mwr mask_write} {
    if {[llength [info commands $command]]} {rename $command real_$command}
}
proc connect {args} {if {$::fault eq "SERVER"} {error "server unavailable"}}
proc disconnect {} {incr ::disconnected}
proc after {args} {}
proc jtag {args} {return $::chain}
proc targets {args} {
    if {[lsearch $args -set] >= 0} {lappend ::writes select; return}
    if {[lsearch $args -target-properties] < 0} {return "mock inventory"}
    if {[string match *APU* $args]} {return $::apus}
    return $::arms
}
proc write_command {name fault} {
    lappend ::writes $name
    if {$::fault eq $fault} {error "injected $fault failure"}
}
proc rst {args} {write_command reset RESET}
proc fpga {args} {write_command fpga FPGA}
proc configparams {args} {
    set ::force [lindex $args end]
    lappend ::writes "force_$::force"
}
proc ps7_init {} {write_command ps7_init DDR}
proc ps7_post_config {} {write_command ps7_post_config DDR}
proc dow {args} {write_command download ARM}
proc con {} {write_command resume START}
proc assert {condition text} {if {![uplevel 1 [list expr $condition]]} {error "ASSERT: $text"}}

set ::count 0
proc scenario {kind mode expected} {
    set ::fault $kind; set ::writes {}; set ::force 0; set ::disconnected 0
    set cable [dict create name cableA level 0]
    set chip [dict create name xc7z020 level 1 jtag_cable_name cableA jtag_cable_serial 123]
    set cpu [dict create name APU jtag_cable_name cableA jtag_cable_serial 123]
    set arm [dict create name {ARM Cortex-A9 MPCore #0} jtag_cable_name cableA jtag_cable_serial 123]
    set ::chain [list $cable $chip]; set ::apus [list $cpu]; set ::arms [list $arm]
    switch $kind {
        NO_CABLE {set ::chain {}; set ::apus {}; set ::arms {}}
        NO_DEVICE {set ::chain [list $cable]; set ::apus {}; set ::arms {}}
        WRONG_DEVICE {dict set chip name xc7z010; set ::chain [list $cable $chip]; set ::apus {}; set ::arms {}}
        AMBIGUOUS {lappend ::chain $chip}
        CROSS_CABLE {dict set arm jtag_cable_name cableB; set ::arms [list $arm]}
        NO_APU {set ::apus {}; set ::arms {}}
        MULTI_ARM {lappend ::arms $arm}
    }
    set failed [catch {program_main $mode} detail]
    if {$expected ne "OK"} {
        assert {$failed} "Expected failure $expected"
        assert {[string match "ZQNN_ERROR: $expected:*" $detail]} "Wrong classification: $detail"
    } else {assert {!$failed} "Unexpected failure: $detail"}
    if {$kind in {NO_CABLE NO_DEVICE WRONG_DEVICE AMBIGUOUS CROSS_CABLE NO_APU MULTI_ARM SERVER} || $mode eq "probe"} {
        assert {[llength $::writes] == 0} "Discovery/probe must never write or reset"
    }
    assert {$::force == 0} "Forced memory access must be cleared on success/failure"
    if {$kind ne "SERVER"} {assert {$::disconnected == 1} "Must disconnect on all connected paths"}
    if {$kind eq "OK" && $mode eq "program"} {
        assert {$::writes eq {select reset fpga force_1 source_ps7 ps7_init ps7_post_config force_0 select reset download resume}} "Wrong programming sequence"
    }
    if {$mode eq "fpga-only"} {
        assert {[lsearch $::writes download] < 0 && [lsearch $::writes resume] < 0} "FPGA-only must not start ARM"
    }
    incr ::count
}

if {[catch {
    scenario OK probe OK
    scenario OK fpga-only OK
    scenario OK program OK
    foreach kind {NO_CABLE NO_DEVICE WRONG_DEVICE AMBIGUOUS NO_APU SERVER RESET FPGA DDR ARM START} {
        scenario $kind program $kind
    }
    scenario CROSS_CABLE program AMBIGUOUS
    scenario MULTI_ARM program AMBIGUOUS
} detail]} {puts stderr $detail; exit 1}
assert {$::count == 16} "Scenario coverage changed"
# Real frozen PS7 script, fake register reads/writes. Verifies namespace variables
# and initialization procedures without touching hardware.
proc mwr {args} {}
proc mask_write {args} {}
proc mrd {addr} {
    if {$::poll_fault} {return "[format %08X $addr]: 00000000\n"}
    if {$addr == 0xF8007080} {return "[format %08X $addr]: 30000000\n"}
    return "[format %08X $addr]: FFFFFFFF\n"
}
set ::poll_fault 0
original_source [file join $::program_root fpga builds system_p8_idx32 ps7_init.tcl]
program_init_ps7 [file join $::program_root fpga builds system_p8_idx32 ps7_init.tcl]
program_mask_poll 0xF800010C 1 0
set ::poll_fault 1
set failed [catch {program_mask_poll 0xF800010C 1 0} detail]
assert {$failed && [string match "PS7 register not ready:*" $detail]} "PS7 register timeout must throw"
puts "MOCK_PIPELINE: PASS scenarios=16 real_ps7=PASS strict_poll=PASS"
exit 0
