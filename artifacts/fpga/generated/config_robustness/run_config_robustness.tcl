set root "D:/Zynq_QNN_Build_4Stage"
set work "$root/03_fpga_pl/generated/config_robustness"
set hls  "$root/03_fpga_pl/hls"
set vec  "$root/03_fpga_pl/tests/vectors"

open_project -reset "$work/hls_project"

set_top qnn_core_load_config

add_files "$hls/qnn_core.cpp" \
    -cflags "-std=c++14 -DQNN_PAR_MAC=8"

add_files -tb "$work/config_robustness.cpp" \
    -cflags "-std=c++14 -DQNN_PAR_MAC=8 -I$hls"

open_solution -reset solution1 -flow_target vivado

set_part {xc7z020clg400-2}
create_clock -period 10 -name default

csim_design -argv $vec

exit
