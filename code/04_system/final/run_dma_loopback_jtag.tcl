set project_root [file normalize [file join [file dirname [info script]] .. .. ..]]
set bit "$project_root/fpga/builds/dma_loopback/zqnn_dma_loopback_wrapper.bit"
set elf "$project_root/fpga/builds/dma_loopback/vitis_ws/dma_loopback/Debug/dma_loopback.elf"
set ps_init "$project_root/fpga/builds/dma_loopback/ps7_init.tcl"

foreach required [list $bit $elf $ps_init] {
    if {![file exists $required]} {
        error "Required DMA-loopback artifact not found: $required"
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

# The frozen DMA-loopback ELF has one common main() epilogue at 0x00100f00.
# At this instruction r3 is the main() return value: 0=PASS, nonzero=FAIL.
# This makes the physical test observable through JTAG without a UART cable.
bpadd -addr 0x00100f00 -type hw -temp
con -block -timeout 10
set result_register [rrd r3]
puts "DMA loopback main result: $result_register"

if {![regexp {([0-9A-Fa-f]{8})} $result_register match result_hex]} {
    error "Could not parse DMA-loopback result register: $result_register"
}
scan $result_hex %x result_code
if {$result_code == 0} {
    puts "DMA_LOOPBACK_RESULT: PASS (polling and interrupt checks passed)"
} else {
    error "DMA_LOOPBACK_RESULT: FAIL (main returned $result_code)"
}
