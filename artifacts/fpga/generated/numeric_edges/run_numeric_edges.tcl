set root "D:/Zynq_QNN_Build_4Stage"
set work "$root/03_fpga_pl/generated/numeric_edges"
set hls "$root/03_fpga_pl/hls"

open_project -reset "$work/hls_edge_test"

set_top edge_round_shift

add_files "$work/numeric_edge_probe.cpp" \
    -cflags "-std=c++14 -DQNN_PAR_MAC=8 -I$hls"

add_files -tb "$work/numeric_edge_tb.cpp"

open_solution -reset solution1 -flow_target vivado
set_part {xc7z020clg400-2}
create_clock -period 10 -name default

csim_design

exit
