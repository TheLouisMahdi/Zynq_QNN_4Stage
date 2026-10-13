<AutoPilot:project xmlns:AutoPilot="com.autoesl.autopilot.project" top="qnn_accel" name="hls_project_p8_fault_csim">
    <files>
        <file name="D:/Zynq_QNN_Build_4Stage/code/03_fpga_pl/hls/qnn_accel_tb.cpp" sc="0" tb="1" cflags="-std=c++14 -DQNN_PAR_MAC=8 -Wno-unknown-pragmas" csimflags="" blackbox="false"/>
        <file name="D:/Zynq_QNN_Build_4Stage/code/03_fpga_pl/hls/qnn_accel.cpp" sc="0" tb="false" cflags="-std=c++14 -DQNN_PAR_MAC=8" csimflags="" blackbox="false"/>
        <file name="D:/Zynq_QNN_Build_4Stage/code/03_fpga_pl/hls/qnn_core.cpp" sc="0" tb="false" cflags="-std=c++14 -DQNN_PAR_MAC=8" csimflags="" blackbox="false"/>
    </files>
    <solutions>
        <solution name="solution1" status=""/>
    </solutions>
    <Simulation argv="D:/Zynq_QNN_Build_4Stage/code/03_fpga_pl/tests/vectors">
        <SimFlow name="csim" setup="false" optimizeCompile="false" clean="false" ldflags="" mflags=""/>
    </Simulation>
</AutoPilot:project>

