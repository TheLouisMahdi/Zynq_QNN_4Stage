set root [file normalize [file join [file dirname [info script]] ..]]
set project [file join $root vivado main zqnn_pl.xpr]
open_project $project
set_property ip_repo_paths [list [file join $root fpga builds hls_project_p8 solution1 impl ip]] [current_project]
update_ip_catalog
set bd [get_files */zqnn_system.bd]
if {[llength $bd] != 1} {error "Expected one system block design"}
open_bd_design $bd
validate_bd_design -force
generate_target all $bd -force
save_bd_design
puts "PROJECT_OPEN_AND_BD_VALIDATED"
close_project
