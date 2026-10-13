set root [file normalize [file join [file dirname [info script]] ..]]
set project [file join $root artifacts fpga generated system_p8_idx32 vivado_project zqnn_pl.xpr]
open_project $project
set_property ip_repo_paths [list [file join $root artifacts fpga generated hls_project_p8 solution1 impl ip]] [current_project]
update_ip_catalog
set bd [get_files */zqnn_system.bd]
if {[llength $bd] != 1} {error "Expected one system block design"}
open_bd_design $bd
validate_bd_design -force
puts "PROJECT_OPEN_AND_BD_VALIDATED"
close_project
