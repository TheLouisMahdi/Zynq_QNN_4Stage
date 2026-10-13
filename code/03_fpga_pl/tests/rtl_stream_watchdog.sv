`timescale 1ns/1ps
module rtl_stream_watchdog;
  reg clk=0, rst=0;
  always #5 clk=~clk;
  reg [7:0] awaddr=0, araddr=0;
  reg awvalid=0,wvalid=0,arvalid=0;
  wire awready,wready,arready,bvalid,rvalid;
  reg [31:0] wdata=0;
  wire [31:0] rdata;
  reg [63:0] indata=64'h0123456789abcdef;
  reg inval=0, inlast=0, outready=1;
  wire inready,outval;
  wire [63:0] outdata;
  integer outputs=0;
  reg [63:0] captured_output;
  always @(posedge clk) if(rst && outval && outready) begin outputs=outputs+1; captured_output=outdata; end
  qnn_accel dut(.ap_clk(clk),.ap_rst_n(rst),
    .s_axis_TDATA(indata),.s_axis_TVALID(inval),.s_axis_TREADY(inready),
    .s_axis_TKEEP(8'hff),.s_axis_TSTRB(8'hff),.s_axis_TLAST(inlast),
    .m_axis_TDATA(outdata),.m_axis_TVALID(outval),.m_axis_TREADY(outready),
    .m_axis_TKEEP(),.m_axis_TSTRB(),.m_axis_TLAST(),
    .s_axi_control_AWADDR(awaddr),.s_axi_control_AWVALID(awvalid),.s_axi_control_AWREADY(awready),
    .s_axi_control_WDATA(wdata),.s_axi_control_WSTRB(4'hf),.s_axi_control_WVALID(wvalid),.s_axi_control_WREADY(wready),
    .s_axi_control_BVALID(bvalid),.s_axi_control_BREADY(1'b1),.s_axi_control_BRESP(),
    .s_axi_control_ARADDR(araddr),.s_axi_control_ARVALID(arvalid),.s_axi_control_ARREADY(arready),
    .s_axi_control_RDATA(rdata),.s_axi_control_RVALID(rvalid),.s_axi_control_RREADY(1'b1),.s_axi_control_RRESP(),.interrupt());
  task write_reg(input [7:0] addr,input [31:0] value);
    begin
      @(negedge clk); awaddr=addr; awvalid=1;
      do @(posedge clk); while(!awready);
      @(negedge clk); awvalid=0; wdata=value; wvalid=1;
      do @(posedge clk); while(!wready);
      @(negedge clk); wvalid=0;
      do @(posedge clk); while(!bvalid);
    end
  endtask
  task read_ctrl(output [31:0] value);
    begin
      @(negedge clk); araddr=0; arvalid=1;
      do @(posedge clk); while(!arready);
      @(negedge clk); arvalid=0;
      do @(posedge clk); while(!rvalid);
      value=rdata;
    end
  endtask
  task reset_core;
    begin @(negedge clk); rst=0; inval=0; repeat(20) @(posedge clk);
      @(negedge clk); rst=1; repeat(20) @(posedge clk); end
  endtask
  task start_loop(input integer bytes);
    begin write_reg('h10,1); write_reg('h2c,bytes); write_reg('h34,bytes); write_reg(0,1); end
  endtask
  task send_beat(input bit last);
    begin @(negedge clk); inlast=last; inval=1;
      do @(posedge clk); while(!inready);
      @(negedge clk); inval=0; end
  endtask
  reg [31:0] ctrl;
  initial begin
    reset_core();
    start_loop(8); repeat(1000) @(posedge clk); read_ctrl(ctrl);
    if(ctrl[1] || ctrl[2]) $fatal(1,"No-input transfer unexpectedly completed");
    $display("NO_INPUT: watchdog observes stalled core");
    reset_core(); start_loop(16); send_beat(0); repeat(1000) @(posedge clk); read_ctrl(ctrl);
    if(ctrl[1] || ctrl[2]) $fatal(1,"Short transfer unexpectedly completed");
    $display("SHORT_INPUT: watchdog observes stalled core");
    reset_core(); outputs=0; start_loop(8); send_beat(1); repeat(1000) @(posedge clk); read_ctrl(ctrl);
    if(!ctrl[1] || outputs!=1) $fatal(1,"External reset did not permit a fresh job");
    if(captured_output !== 64'h0123456789abcdef) $fatal(1,"Loopback mismatch after reset");
    $display("RTL_STREAM_WATCHDOG_PASS: starvation requires external reset; fresh loopback succeeds");
    $finish;
  end
  initial begin #1000000; $fatal(1,"AXI testbench exceeded bounded simulation deadline"); end
endmodule
