set script_dir [file normalize [file dirname [info script]]]
set root [file normalize [file join $script_dir ..]]
set workspace_root [file normalize [file join $root .. ..]]
set build_dir [file normalize [file join $workspace_root fpga builds hls_project_p8]]
set vector_dir [file normalize [file join $workspace_root tests fpga vectors]]

open_project $build_dir
set_top qnn_accel
open_solution solution1

puts "========================================"
puts "P8 RTL COSIM START"
puts "Project: $build_dir"
puts "Vectors: $vector_dir"
puts "========================================"

cosim_design -rtl verilog -tool xsim -argv $vector_dir

puts "========================================"
puts "P8 RTL COSIM FINISHED"
puts "========================================"

exit

