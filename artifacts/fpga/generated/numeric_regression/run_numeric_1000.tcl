set root "D:/Zynq_QNN_Build_4Stage"
set work "$root/03_fpga_pl/generated/numeric_regression"
set hls_dir "$root/03_fpga_pl/hls"
set vectors "$root/03_fpga_pl/tests/vectors"
set regression "$work/full1000"

open_project -reset "$work/hls_numeric_1000"
set_top qnn_core_infer

add_files "$hls_dir/qnn_core.cpp" -cflags "-std=c++14 -DQNN_PAR_MAC=8"
add_files -tb "$work/numeric_regression.cpp" -cflags "-std=c++14 -DQNN_PAR_MAC=8 -I$hls_dir"

open_solution -reset solution1 -flow_target vivado
set_part {xc7z020clg400-2}
create_clock -period 10 -name default

puts "========================================"
puts "NUMERIC REGRESSION 1000 START"
puts "========================================"

csim_design -argv "$vectors $regression 1000 100"

puts "========================================"
puts "NUMERIC REGRESSION 1000 FINISHED"
puts "========================================"

exit
