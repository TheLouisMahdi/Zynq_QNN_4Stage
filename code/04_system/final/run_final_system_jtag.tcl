set project_root [file normalize [file join [file dirname [info script]] .. .. ..]]
set workspace "$project_root/artifacts/vitis/arm_ps_p8_idx32"
set bit "$project_root/fpga/builds/system_p8_idx32/zqnn_system_wrapper.bit"
set elf "$workspace/zqnn_arm_ps/Debug/zqnn_arm_ps.elf"
set ps_init "$project_root/fpga/builds/system_p8_idx32/ps7_init.tcl"

foreach required [list $bit $elf $ps_init] {
    if {![file exists $required]} {
        error "Required final-system artifact not found: $required"
    }
}

connect
targets -set -nocase -filter {name =~ "APU*"}
rst -system
after 1000
fpga -file $bit
configparams force-mem-access 1
source $ps_init
ps7_init
ps7_post_config
targets -set -nocase -filter {name =~ "ARM*#0"}
rst -processor
dow $elf
configparams force-mem-access 0
con
puts "Final ZQNN system is running. Verify 192.168.1.10:5000 over LAN."
