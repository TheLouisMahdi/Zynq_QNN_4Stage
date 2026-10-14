proc zqnn_require_file {path label} {
    if {![file exists $path]} { error "$label not found: $path" }
}

proc zqnn_create_project {name out_dir} {
    file mkdir $out_dir
    create_project -force $name $out_dir -part xc7z020clg400-2
    set_property target_language Verilog [current_project]
}

proc zqnn_create_ps {preset_tcl} {
    zqnn_require_file $preset_tcl "AX7Z020B PS7 preset"
    source $preset_tcl
    if {[llength [info procs apply_alinx_ax7z020b_ps7]] == 0} {
        error "preset must define apply_alinx_ax7z020b_ps7"
    }

    set DDR [create_bd_intf_port -mode Master -vlnv xilinx.com:interface:ddrx_rtl:1.0 DDR]
    set FIXED_IO [create_bd_intf_port -mode Master -vlnv xilinx.com:display_processing_system7:fixedio_rtl:1.0 FIXED_IO]
    set ps [create_bd_cell -type ip -vlnv xilinx.com:ip:processing_system7:5.5 processing_system7_0]
    apply_alinx_ax7z020b_ps7 $ps

    # Project-fixed PS/PL interfaces. Board DDR/MIO stays exactly from ALINX.
    set_property -dict [list \
        CONFIG.PCW_USE_M_AXI_GP0 {1} \
        CONFIG.PCW_USE_S_AXI_HP0 {1} \
        CONFIG.PCW_EN_CLK0_PORT {1} \
        CONFIG.PCW_CLK0_FREQ {100000000} \
        CONFIG.PCW_FPGA0_PERIPHERAL_FREQMHZ {100.000000} \
        CONFIG.PCW_USE_FABRIC_INTERRUPT {1} \
        CONFIG.PCW_IRQ_F2P_INTR {1} \
    ] $ps

    connect_bd_intf_net [get_bd_intf_ports DDR] [get_bd_intf_pins $ps/DDR]
    connect_bd_intf_net [get_bd_intf_ports FIXED_IO] [get_bd_intf_pins $ps/FIXED_IO]

    set rst [create_bd_cell -type ip -vlnv xilinx.com:ip:proc_sys_reset:5.0 rst_ps7_100M]
    connect_bd_net [get_bd_pins $ps/FCLK_CLK0] [get_bd_pins $rst/slowest_sync_clk]
    connect_bd_net [get_bd_pins $ps/FCLK_RESET0_N] [get_bd_pins $rst/ext_reset_in]
    connect_bd_net [get_bd_pins $ps/FCLK_CLK0] [get_bd_pins $ps/M_AXI_GP0_ACLK]
    connect_bd_net [get_bd_pins $ps/FCLK_CLK0] [get_bd_pins $ps/S_AXI_HP0_ACLK]
    return [list $ps $rst]
}

proc zqnn_create_dma {} {
    set dma [create_bd_cell -type ip -vlnv xilinx.com:ip:axi_dma:7.1 axi_dma_0]
    set_property -dict [list \
        CONFIG.c_include_sg {0} \
        CONFIG.c_include_mm2s {1} \
        CONFIG.c_include_s2mm {1} \
        CONFIG.c_m_axis_mm2s_tdata_width {64} \
        CONFIG.c_m_axi_mm2s_data_width {64} \
        CONFIG.c_m_axi_s2mm_data_width {64} \
        CONFIG.c_mm2s_burst_size {16} \
        CONFIG.c_s2mm_burst_size {16} \
        CONFIG.c_include_mm2s_dre {0} \
        CONFIG.c_include_s2mm_dre {0} \
        CONFIG.c_sg_length_width {23} \
    ] $dma
    return $dma
}

proc zqnn_connect_control {ps rst slaves} {
    set ic [create_bd_cell -type ip -vlnv xilinx.com:ip:axi_interconnect:2.1 ps7_0_axi_periph]
    set_property CONFIG.NUM_MI [llength $slaves] $ic
    connect_bd_intf_net [get_bd_intf_pins $ps/M_AXI_GP0] [get_bd_intf_pins $ic/S00_AXI]
    connect_bd_net [get_bd_pins $ps/FCLK_CLK0] [get_bd_pins $ic/ACLK] [get_bd_pins $ic/S00_ACLK]
    connect_bd_net [get_bd_pins $rst/interconnect_aresetn] [get_bd_pins $ic/ARESETN]
    connect_bd_net [get_bd_pins $rst/peripheral_aresetn] [get_bd_pins $ic/S00_ARESETN]
    set i 0
    foreach slave $slaves {
        set mi [format "M%02d_AXI" $i]
        set miclk [format "M%02d_ACLK" $i]
        set mirst [format "M%02d_ARESETN" $i]
        connect_bd_intf_net [get_bd_intf_pins $ic/$mi] $slave
        connect_bd_net [get_bd_pins $ps/FCLK_CLK0] [get_bd_pins $ic/$miclk]
        connect_bd_net [get_bd_pins $rst/peripheral_aresetn] [get_bd_pins $ic/$mirst]
        incr i
    }
    return $ic
}

proc zqnn_connect_dma_memory {ps rst dma} {
    set smc [create_bd_cell -type ip -vlnv xilinx.com:ip:smartconnect:1.0 dma_hp0]
    set_property -dict [list CONFIG.NUM_SI {2} CONFIG.NUM_MI {1}] $smc
    connect_bd_intf_net [get_bd_intf_pins $dma/M_AXI_MM2S] [get_bd_intf_pins $smc/S00_AXI]
    connect_bd_intf_net [get_bd_intf_pins $dma/M_AXI_S2MM] [get_bd_intf_pins $smc/S01_AXI]
    connect_bd_intf_net [get_bd_intf_pins $smc/M00_AXI] [get_bd_intf_pins $ps/S_AXI_HP0]
    connect_bd_net [get_bd_pins $ps/FCLK_CLK0] [get_bd_pins $smc/aclk]
    connect_bd_net [get_bd_pins $rst/interconnect_aresetn] [get_bd_pins $smc/aresetn]
    return $smc
}

proc zqnn_connect_dma_clocks {ps rst dma} {
    connect_bd_net [get_bd_pins $ps/FCLK_CLK0] \
        [get_bd_pins $dma/s_axi_lite_aclk] \
        [get_bd_pins $dma/m_axi_mm2s_aclk] \
        [get_bd_pins $dma/m_axis_mm2s_aclk] \
        [get_bd_pins $dma/m_axi_s2mm_aclk] \
        [get_bd_pins $dma/s_axis_s2mm_aclk]
    connect_bd_net [get_bd_pins $rst/peripheral_aresetn] [get_bd_pins $dma/axi_resetn]
}

proc zqnn_connect_irqs {ps pins} {
    set cat [create_bd_cell -type ip -vlnv xilinx.com:ip:xlconcat:2.1 irq_concat]
    set_property CONFIG.NUM_PORTS [llength $pins] $cat
    set i 0
    foreach pin $pins {
        connect_bd_net $pin [get_bd_pins $cat/In$i]
        incr i
    }
    connect_bd_net [get_bd_pins $cat/dout] [get_bd_pins $ps/IRQ_F2P]
    return $cat
}

proc zqnn_finish_bd {bd_name} {
    assign_bd_address
    validate_bd_design
    save_bd_design
    set bd_file [get_files ${bd_name}.bd]
    generate_target all $bd_file
    set wrapper [make_wrapper -files $bd_file -top -force]
    add_files -norecurse $wrapper
    update_compile_order -fileset sources_1
}

proc zqnn_run_impl {generated_dir wrapper_top xsa_name} {
    file mkdir $generated_dir
    file mkdir [file join $generated_dir reports]
    set_property top $wrapper_top [current_fileset]
    launch_runs synth_1 -jobs 4
    wait_on_run synth_1
    if {[get_property PROGRESS [get_runs synth_1]] ne "100%"} { error "synthesis failed" }
    open_run synth_1
    report_utilization -file [file join $generated_dir reports utilization_synth.rpt]
    close_design

    launch_runs impl_1 -to_step write_bitstream -jobs 4
    wait_on_run impl_1
    if {[get_property PROGRESS [get_runs impl_1]] ne "100%"} { error "implementation failed" }
    open_run impl_1
    report_timing_summary -delay_type max -max_paths 20 -report_unconstrained -file [file join $generated_dir reports timing_summary.rpt]
    report_utilization -file [file join $generated_dir reports utilization_impl.rpt]
    report_drc -file [file join $generated_dir reports drc.rpt]
    write_hw_platform -fixed -include_bit -force -file [file join $generated_dir $xsa_name]
    set bits [glob -nocomplain [file join [get_property DIRECTORY [current_project]] *.runs impl_1 *.bit]]
    if {[llength $bits] > 0} { file copy -force [lindex $bits 0] [file join $generated_dir ${wrapper_top}.bit] }
}
