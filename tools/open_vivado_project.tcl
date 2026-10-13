# Open the existing implementation and its block diagram from any working directory.
set root [file normalize [file join [file dirname [info script]] ..]]
set project [file join $root artifacts fpga generated system_p8_idx32 vivado_project zqnn_pl.xpr]
set ip_repo [file join $root artifacts fpga generated hls_project_p8 solution1 impl ip]
if {![file exists $project]} {error "Project missing: $project; restore repository files with git lfs pull"}
if {![file exists [file join $ip_repo component.xml]]} {error "HLS IP repository missing: $ip_repo"}
open_project $project
set_property ip_repo_paths [list $ip_repo] [current_project]
update_ip_catalog
set bd [get_files */zqnn_system.bd]
if {[llength $bd] != 1} {error "Expected the zqnn_system block design"}
open_bd_design $bd
puts "Opened zqnn_pl and zqnn_system. Inspect the Diagram tab."
