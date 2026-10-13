setws D:/Zynq_QNN_Build_4Stage/03_fpga_pl/generated/dma_loopback/vitis_ws

app create \
    -name dma_loopback \
    -hw D:/Zynq_QNN_Build_4Stage/03_fpga_pl/generated/dma_loopback/zqnn_dma_loopback.xsa \
    -proc ps7_cortexa9_0 \
    -os standalone \
    -lang C \
    -template {Empty Application(C)}

importsources \
    -name dma_loopback \
    -path D:/Zynq_QNN_Build_4Stage/03_fpga_pl/generated/dma_loopback/baremetal_src

app build -name dma_loopback
exit