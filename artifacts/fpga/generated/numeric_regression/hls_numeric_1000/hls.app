<AutoPilot:project xmlns:AutoPilot="com.autoesl.autopilot.project" projectType="C/C++" top="qnn_core_infer" name="hls_numeric_1000">
    <files>
        <file name="D:/Zynq_QNN_Build_4Stage/03_fpga_pl/generated/numeric_regression/numeric_regression.cpp" sc="0" tb="1" cflags="-std=c++14 -DQNN_PAR_MAC=8 -ID:/Zynq_QNN_Build_4Stage/03_fpga_pl/hls -Wno-unknown-pragmas" csimflags="" blackbox="false"/>
        <file name="D:/Zynq_QNN_Build_4Stage/03_fpga_pl/hls/qnn_core.cpp" sc="0" tb="false" cflags="-std=c++14 -DQNN_PAR_MAC=8" csimflags="" blackbox="false"/>
    </files>
    <solutions>
        <solution name="solution1" status=""/>
    </solutions>
    <Simulation argv="D:/Zynq_QNN_Build_4Stage/03_fpga_pl/tests/vectors D:/Zynq_QNN_Build_4Stage/03_fpga_pl/generated/numeric_regression/full1000 1000 100">
        <SimFlow name="csim" setup="false" optimizeCompile="false" clean="false" ldflags="" mflags=""/>
    </Simulation>
</AutoPilot:project>

