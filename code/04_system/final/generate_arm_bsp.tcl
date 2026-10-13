# Headless BSP generation avoids the Eclipse Empty Application template.
set root [file normalize [file join [file dirname [info script]] .. .. ..]]
set out "$root/artifacts/vitis/arm_ps_p8_idx32/headless_bsp"
file mkdir $out
hsi set_repo_path "$root/artifacts/fpga/generated/hls_project_p8/solution1/impl/ip"
hsi open_hw_design "$root/artifacts/fpga/generated/system_p8_idx32/zqnn_system.xsa"
hsi create_sw_design zqnn_bsp -proc ps7_cortexa9_0 -os standalone
hsi set_property CONFIG.stdin ps7_uart_1 [hsi get_os]
hsi set_property CONFIG.stdout ps7_uart_1 [hsi get_os]
hsi add_library lwip213
set lwip [hsi get_libs lwip213]
hsi set_property CONFIG.api_mode RAW_API $lwip
hsi set_property CONFIG.no_sys_no_timers true $lwip
hsi generate_bsp -dir $out
hsi write_mss -name system -dir $out -force
puts "BSP_SOURCES_READY: $out"
exit
