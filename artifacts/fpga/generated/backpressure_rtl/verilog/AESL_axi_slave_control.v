// ==============================================================
// Vitis HLS - High-Level Synthesis from C, C++ and OpenCL v2023.2 (64-bit)
// Tool Version Limit: 2023.10
// Copyright 1986-2022 Xilinx, Inc. All Rights Reserved.
// Copyright 2022-2023 Advanced Micro Devices, Inc. All Rights Reserved.
// 
// ==============================================================

`timescale 1 ns / 1 ps

module AESL_axi_slave_control (
    clk,
    reset,
    TRAN_s_axi_control_AWADDR,
    TRAN_s_axi_control_AWVALID,
    TRAN_s_axi_control_AWREADY,
    TRAN_s_axi_control_WVALID,
    TRAN_s_axi_control_WREADY,
    TRAN_s_axi_control_WDATA,
    TRAN_s_axi_control_WSTRB,
    TRAN_s_axi_control_ARADDR,
    TRAN_s_axi_control_ARVALID,
    TRAN_s_axi_control_ARREADY,
    TRAN_s_axi_control_RVALID,
    TRAN_s_axi_control_RREADY,
    TRAN_s_axi_control_RDATA,
    TRAN_s_axi_control_RRESP,
    TRAN_s_axi_control_BVALID,
    TRAN_s_axi_control_BREADY,
    TRAN_s_axi_control_BRESP,
    TRAN_control_write_data_finish,
    TRAN_control_read_data_finish,
    TRAN_control_start_in,
    TRAN_control_idle_out,
    TRAN_control_ready_out,
    TRAN_control_ready_in,
    TRAN_control_done_out,
    TRAN_control_write_start_in   ,
    TRAN_control_write_start_finish,
    TRAN_control_interrupt,
    TRAN_control_transaction_done_in
    );

//------------------------Parameter----------------------
`define TV_IN_command "../tv/cdatafile/c.qnn_accel.autotvin_command.dat"
`define TV_IN_config_version "../tv/cdatafile/c.qnn_accel.autotvin_config_version.dat"
`define TV_IN_input_bytes "../tv/cdatafile/c.qnn_accel.autotvin_input_bytes.dat"
`define TV_IN_output_bytes "../tv/cdatafile/c.qnn_accel.autotvin_output_bytes.dat"
`define TV_OUT_status "../tv/rtldatafile/rtl.qnn_accel.autotvout_status.dat"
`define TV_OUT_error_flags "../tv/rtldatafile/rtl.qnn_accel.autotvout_error_flags.dat"
`define TV_OUT_cycle_count "../tv/rtldatafile/rtl.qnn_accel.autotvout_cycle_count.dat"
`define TV_OUT_active_config_version "../tv/rtldatafile/rtl.qnn_accel.autotvout_active_config_version.dat"
`define TV_OUT_hw_version "../tv/rtldatafile/rtl.qnn_accel.autotvout_hw_version.dat"
parameter ADDR_WIDTH = 8;
parameter DATA_WIDTH = 32;
parameter command_DEPTH = 1;
reg [31 : 0] command_OPERATE_DEPTH = 0;
parameter command_c_bitwidth = 32;
parameter config_version_DEPTH = 1;
reg [31 : 0] config_version_OPERATE_DEPTH = 0;
parameter config_version_c_bitwidth = 32;
parameter input_bytes_DEPTH = 1;
reg [31 : 0] input_bytes_OPERATE_DEPTH = 0;
parameter input_bytes_c_bitwidth = 32;
parameter output_bytes_DEPTH = 1;
reg [31 : 0] output_bytes_OPERATE_DEPTH = 0;
parameter output_bytes_c_bitwidth = 32;
parameter status_DEPTH = 1;
reg [31 : 0] status_OPERATE_DEPTH = 0;
parameter status_c_bitwidth = 32;
parameter error_flags_DEPTH = 1;
reg [31 : 0] error_flags_OPERATE_DEPTH = 0;
parameter error_flags_c_bitwidth = 32;
parameter cycle_count_DEPTH = 1;
reg [31 : 0] cycle_count_OPERATE_DEPTH = 0;
parameter cycle_count_c_bitwidth = 32;
parameter active_config_version_DEPTH = 1;
reg [31 : 0] active_config_version_OPERATE_DEPTH = 0;
parameter active_config_version_c_bitwidth = 32;
parameter hw_version_DEPTH = 1;
reg [31 : 0] hw_version_OPERATE_DEPTH = 0;
parameter hw_version_c_bitwidth = 32;
parameter START_ADDR = 0;
parameter qnn_accel_continue_addr = 0;
parameter qnn_accel_auto_start_addr = 0;
parameter command_data_in_addr = 16;
parameter job_id_data_in_addr = 24;
parameter config_version_data_in_addr = 36;
parameter input_bytes_data_in_addr = 44;
parameter output_bytes_data_in_addr = 52;
parameter status_data_out_addr = 60;
parameter status_valid_out_addr = 64;
parameter error_flags_data_out_addr = 76;
parameter error_flags_valid_out_addr = 80;
parameter cycle_count_data_out_addr = 92;
parameter cycle_count_valid_out_addr = 96;
parameter active_config_version_data_out_addr = 108;
parameter active_config_version_valid_out_addr = 112;
parameter hw_version_data_out_addr = 124;
parameter hw_version_valid_out_addr = 128;
parameter STATUS_ADDR = 0;

output [ADDR_WIDTH - 1 : 0] TRAN_s_axi_control_AWADDR;
output  TRAN_s_axi_control_AWVALID;
input  TRAN_s_axi_control_AWREADY;
output  TRAN_s_axi_control_WVALID;
input  TRAN_s_axi_control_WREADY;
output [DATA_WIDTH - 1 : 0] TRAN_s_axi_control_WDATA;
output [DATA_WIDTH/8 - 1 : 0] TRAN_s_axi_control_WSTRB;
output [ADDR_WIDTH - 1 : 0] TRAN_s_axi_control_ARADDR;
output  TRAN_s_axi_control_ARVALID;
input  TRAN_s_axi_control_ARREADY;
input  TRAN_s_axi_control_RVALID;
output  TRAN_s_axi_control_RREADY;
input [DATA_WIDTH - 1 : 0] TRAN_s_axi_control_RDATA;
input [2 - 1 : 0] TRAN_s_axi_control_RRESP;
input  TRAN_s_axi_control_BVALID;
output  TRAN_s_axi_control_BREADY;
input [2 - 1 : 0] TRAN_s_axi_control_BRESP;
output TRAN_control_write_data_finish;
output TRAN_control_read_data_finish;
input     clk;
input     reset;
input     TRAN_control_start_in;
output    TRAN_control_done_out;
output    TRAN_control_ready_out;
input     TRAN_control_ready_in;
output    TRAN_control_idle_out;
input  TRAN_control_write_start_in   ;
output TRAN_control_write_start_finish;
input     TRAN_control_interrupt;
input     TRAN_control_transaction_done_in;

reg [ADDR_WIDTH - 1 : 0] AWADDR_reg = 0;
reg  AWVALID_reg = 0;
reg  WVALID_reg = 0;
reg [DATA_WIDTH - 1 : 0] WDATA_reg = 0;
reg [DATA_WIDTH/8 - 1 : 0] WSTRB_reg = 0;
reg [ADDR_WIDTH - 1 : 0] ARADDR_reg = 0;
reg  ARVALID_reg = 0;
reg  RREADY_reg = 0;
reg [DATA_WIDTH - 1 : 0] RDATA_reg = 0;
reg  BREADY_reg = 0;
reg [DATA_WIDTH - 1 : 0] mem_command [command_DEPTH - 1 : 0] = '{default : 'h0};
reg [DATA_WIDTH-1 : 0] image_mem_command [ (command_c_bitwidth+DATA_WIDTH-1)/DATA_WIDTH * command_DEPTH -1 : 0] = '{default : 'hz};
reg command_write_data_finish;
reg [DATA_WIDTH - 1 : 0] mem_config_version [config_version_DEPTH - 1 : 0] = '{default : 'h0};
reg [DATA_WIDTH-1 : 0] image_mem_config_version [ (config_version_c_bitwidth+DATA_WIDTH-1)/DATA_WIDTH * config_version_DEPTH -1 : 0] = '{default : 'hz};
reg config_version_write_data_finish;
reg [DATA_WIDTH - 1 : 0] mem_input_bytes [input_bytes_DEPTH - 1 : 0] = '{default : 'h0};
reg [DATA_WIDTH-1 : 0] image_mem_input_bytes [ (input_bytes_c_bitwidth+DATA_WIDTH-1)/DATA_WIDTH * input_bytes_DEPTH -1 : 0] = '{default : 'hz};
reg input_bytes_write_data_finish;
reg [DATA_WIDTH - 1 : 0] mem_output_bytes [output_bytes_DEPTH - 1 : 0] = '{default : 'h0};
reg [DATA_WIDTH-1 : 0] image_mem_output_bytes [ (output_bytes_c_bitwidth+DATA_WIDTH-1)/DATA_WIDTH * output_bytes_DEPTH -1 : 0] = '{default : 'hz};
reg output_bytes_write_data_finish;
reg [DATA_WIDTH - 1 : 0] mem_status [status_DEPTH - 1 : 0] = '{default : 'h0};
reg [DATA_WIDTH-1 : 0] image_mem_status [ (status_c_bitwidth+DATA_WIDTH-1)/DATA_WIDTH * status_DEPTH -1 : 0] = '{default : 'hz};
reg status_read_data_finish;
reg [DATA_WIDTH - 1 : 0] mem_error_flags [error_flags_DEPTH - 1 : 0] = '{default : 'h0};
reg [DATA_WIDTH-1 : 0] image_mem_error_flags [ (error_flags_c_bitwidth+DATA_WIDTH-1)/DATA_WIDTH * error_flags_DEPTH -1 : 0] = '{default : 'hz};
reg error_flags_read_data_finish;
reg [DATA_WIDTH - 1 : 0] mem_cycle_count [cycle_count_DEPTH - 1 : 0] = '{default : 'h0};
reg [DATA_WIDTH-1 : 0] image_mem_cycle_count [ (cycle_count_c_bitwidth+DATA_WIDTH-1)/DATA_WIDTH * cycle_count_DEPTH -1 : 0] = '{default : 'hz};
reg cycle_count_read_data_finish;
reg [DATA_WIDTH - 1 : 0] mem_active_config_version [active_config_version_DEPTH - 1 : 0] = '{default : 'h0};
reg [DATA_WIDTH-1 : 0] image_mem_active_config_version [ (active_config_version_c_bitwidth+DATA_WIDTH-1)/DATA_WIDTH * active_config_version_DEPTH -1 : 0] = '{default : 'hz};
reg active_config_version_read_data_finish;
reg [DATA_WIDTH - 1 : 0] mem_hw_version [hw_version_DEPTH - 1 : 0] = '{default : 'h0};
reg [DATA_WIDTH-1 : 0] image_mem_hw_version [ (hw_version_c_bitwidth+DATA_WIDTH-1)/DATA_WIDTH * hw_version_DEPTH -1 : 0] = '{default : 'hz};
reg hw_version_read_data_finish;
reg AESL_ready_out_index_reg = 0;
reg AESL_write_start_finish = 0;
reg AESL_ready_reg;
reg ready_initial;
reg AESL_done_index_reg = 0;
reg AESL_idle_index_reg = 0;
reg AESL_auto_restart_index_reg;
reg process_0_finish = 0;
reg process_1_finish = 0;
reg process_2_finish = 0;
reg process_3_finish = 0;
reg process_4_finish = 0;
reg process_5_finish = 0;
reg process_6_finish = 0;
reg process_7_finish = 0;
reg process_8_finish = 0;
reg process_9_finish = 0;
reg process_10_finish = 0;
//write command reg
reg [31 : 0] write_command_count = 0;
reg [31 : 0] command_diff_count = 0;
reg write_command_run_flag = 0;
reg write_one_command_data_done = 0;
//write config_version reg
reg [31 : 0] write_config_version_count = 0;
reg [31 : 0] config_version_diff_count = 0;
reg write_config_version_run_flag = 0;
reg write_one_config_version_data_done = 0;
//write input_bytes reg
reg [31 : 0] write_input_bytes_count = 0;
reg [31 : 0] input_bytes_diff_count = 0;
reg write_input_bytes_run_flag = 0;
reg write_one_input_bytes_data_done = 0;
//write output_bytes reg
reg [31 : 0] write_output_bytes_count = 0;
reg [31 : 0] output_bytes_diff_count = 0;
reg write_output_bytes_run_flag = 0;
reg write_one_output_bytes_data_done = 0;
//read status reg
reg [31 : 0] read_status_count = 0;
reg read_status_run_flag = 0;
reg read_one_status_data_done = 0;
//read error_flags reg
reg [31 : 0] read_error_flags_count = 0;
reg read_error_flags_run_flag = 0;
reg read_one_error_flags_data_done = 0;
//read cycle_count reg
reg [31 : 0] read_cycle_count_count = 0;
reg read_cycle_count_run_flag = 0;
reg read_one_cycle_count_data_done = 0;
//read active_config_version reg
reg [31 : 0] read_active_config_version_count = 0;
reg read_active_config_version_run_flag = 0;
reg read_one_active_config_version_data_done = 0;
//read hw_version reg
reg [31 : 0] read_hw_version_count = 0;
reg read_hw_version_run_flag = 0;
reg read_one_hw_version_data_done = 0;
reg [31 : 0] write_start_count = 0;
reg write_start_run_flag = 0;

//===================process control=================
reg [31 : 0] ongoing_process_number = 0;
//process number depends on how much processes needed.
reg process_busy = 0;

//=================== signal connection ==============
assign TRAN_s_axi_control_AWADDR = AWADDR_reg;
assign TRAN_s_axi_control_AWVALID = AWVALID_reg;
assign TRAN_s_axi_control_WVALID = WVALID_reg;
assign TRAN_s_axi_control_WDATA = WDATA_reg;
assign TRAN_s_axi_control_WSTRB = WSTRB_reg;
assign TRAN_s_axi_control_ARADDR = ARADDR_reg;
assign TRAN_s_axi_control_ARVALID = ARVALID_reg;
assign TRAN_s_axi_control_RREADY = RREADY_reg;
assign TRAN_s_axi_control_BREADY = BREADY_reg;
assign TRAN_control_write_start_finish = AESL_write_start_finish;
assign TRAN_control_done_out = AESL_done_index_reg;
assign TRAN_control_ready_out = AESL_ready_out_index_reg;
assign TRAN_control_idle_out = AESL_idle_index_reg;
assign TRAN_control_read_data_finish = 1 & status_read_data_finish & error_flags_read_data_finish & cycle_count_read_data_finish & active_config_version_read_data_finish & hw_version_read_data_finish;
assign TRAN_control_write_data_finish = 1 & command_write_data_finish & config_version_write_data_finish & input_bytes_write_data_finish & output_bytes_write_data_finish;
always @(TRAN_control_ready_in or ready_initial) 
begin
    AESL_ready_reg <= TRAN_control_ready_in | ready_initial;
end

always @(reset or process_0_finish or process_1_finish or process_2_finish or process_3_finish or process_4_finish or process_5_finish or process_6_finish or process_7_finish or process_8_finish or process_9_finish or process_10_finish ) begin
    if (reset == 0) begin
        ongoing_process_number <= 0;
    end
    else if (ongoing_process_number == 0 && process_0_finish == 1) begin
            ongoing_process_number <= ongoing_process_number + 1;
    end
    else if (ongoing_process_number == 1 && process_1_finish == 1) begin
            ongoing_process_number <= ongoing_process_number + 1;
    end
    else if (ongoing_process_number == 2 && process_2_finish == 1) begin
            ongoing_process_number <= ongoing_process_number + 1;
    end
    else if (ongoing_process_number == 3 && process_3_finish == 1) begin
            ongoing_process_number <= ongoing_process_number + 1;
    end
    else if (ongoing_process_number == 4 && process_4_finish == 1) begin
            ongoing_process_number <= ongoing_process_number + 1;
    end
    else if (ongoing_process_number == 5 && process_5_finish == 1) begin
            ongoing_process_number <= ongoing_process_number + 1;
    end
    else if (ongoing_process_number == 6 && process_6_finish == 1) begin
            ongoing_process_number <= ongoing_process_number + 1;
    end
    else if (ongoing_process_number == 7 && process_7_finish == 1) begin
            ongoing_process_number <= ongoing_process_number + 1;
    end
    else if (ongoing_process_number == 8 && process_8_finish == 1) begin
            ongoing_process_number <= ongoing_process_number + 1;
    end
    else if (ongoing_process_number == 9 && process_9_finish == 1) begin
            ongoing_process_number <= ongoing_process_number + 1;
    end
    else if (ongoing_process_number == 10 && process_10_finish == 1) begin
            ongoing_process_number <= 0;
    end
end

task count_c_data_four_byte_num_by_bitwidth;
input  integer bitwidth;
output integer num;
integer factor;
integer i;
begin
    factor = 32;
    for (i = 1; i <= 1024; i = i + 1) begin
        if (bitwidth <= factor && bitwidth > factor - 32) begin
            num = i;
        end
        factor = factor + 32;
    end
end    
endtask

function integer ceil_align_to_pow_of_two;
input integer a;
begin
    ceil_align_to_pow_of_two = $pow(2,$clog2(a));
end
endfunction

task count_seperate_factor_by_bitwidth;
input  integer bitwidth;
output integer factor;
begin
    if (bitwidth <= 8) begin
        factor=4;
    end
    if (bitwidth <= 16 & bitwidth > 8 ) begin
        factor=2;
    end
    if (bitwidth <= 32 & bitwidth > 16 ) begin
        factor=1;
    end
    if (bitwidth > 32 ) begin
        factor=1;
    end
end    
endtask

task count_operate_depth_by_bitwidth_and_depth;
input  integer bitwidth;
input  integer depth;
output integer operate_depth;
integer factor;
integer remain;
begin
    count_seperate_factor_by_bitwidth (bitwidth , factor);
    operate_depth = depth / factor;
    remain = depth % factor;
    if (remain > 0) begin
        operate_depth = operate_depth + 1;
    end
end    
endtask

task write; /*{{{*/
    input  reg [ADDR_WIDTH - 1:0] waddr;   // write address
    input  reg [DATA_WIDTH - 1:0] wdata;   // write data
    output reg wresp;
    reg aw_flag;
    reg w_flag;
    reg [DATA_WIDTH/8 - 1:0] wstrb_reg;
    integer i;
begin 
    wresp = 0;
    aw_flag = 0;
    w_flag = 0;
//=======================one single write operate======================
    AWADDR_reg <= waddr;
    AWVALID_reg <= 1;
    WDATA_reg <= wdata;
    WVALID_reg <= 1;
    for (i = 0; i < DATA_WIDTH/8; i = i + 1) begin
        wstrb_reg [i] = 1;
    end    
    WSTRB_reg <= wstrb_reg;
    while (!(aw_flag && w_flag)) begin
        @(posedge clk);
        if (aw_flag != 1)
            aw_flag = TRAN_s_axi_control_AWREADY & AWVALID_reg;
        if (w_flag != 1)
            w_flag = TRAN_s_axi_control_WREADY & WVALID_reg;
        AWVALID_reg <= !aw_flag;
        WVALID_reg <= !w_flag;
    end

    BREADY_reg <= 1;
    while (TRAN_s_axi_control_BVALID != 1) begin
        //wait for response 
        @(posedge clk);
    end
    @(posedge clk);
    BREADY_reg <= 0;
    if (TRAN_s_axi_control_BRESP === 2'b00) begin
        wresp = 1;
        //input success. in fact BRESP is always 2'b00
    end   
//=======================one single write operate======================

end
endtask/*}}}*/

task read (/*{{{*/
    input  [ADDR_WIDTH - 1:0] raddr ,   // write address
    output [DATA_WIDTH - 1:0] RDATA_result ,
    output rresp
);
begin 
    rresp = 0;
//=======================one single read operate======================
    ARADDR_reg <= raddr;
    ARVALID_reg <= 1;
    while (TRAN_s_axi_control_ARREADY !== 1) begin
        @(posedge clk);
    end
    @(posedge clk);
    ARVALID_reg <= 0;
    RREADY_reg <= 1;
    while (TRAN_s_axi_control_RVALID !== 1) begin
        //wait for response 
        @(posedge clk);
    end
    @(posedge clk);
    RDATA_result  <= TRAN_s_axi_control_RDATA;
    RREADY_reg <= 0;
    if (TRAN_s_axi_control_RRESP === 2'b00 ) begin
        rresp <= 1;
        //output success. in fact RRESP is always 2'b00
    end  
    @(posedge clk);

//=======================one single read operate end======================

end
endtask/*}}}*/

initial begin : ready_initial_process
    ready_initial = 0;
    wait(reset === 1);
    @(posedge clk);
    ready_initial = 1;
    @(posedge clk);
    ready_initial = 0;
end

initial begin : update_status
    integer process_num ;
    integer read_status_resp;
    wait(reset === 1);
    @(posedge clk);
    process_num = 0;
    while (1) begin
        process_0_finish = 0;
        AESL_done_index_reg         <= 0;
        AESL_ready_out_index_reg        <= 0;
        if (ongoing_process_number === process_num && process_busy === 0) begin
            process_busy = 1;
            read (STATUS_ADDR, RDATA_reg, read_status_resp);
                AESL_done_index_reg         <= RDATA_reg[1 : 1];
                AESL_ready_out_index_reg    <= RDATA_reg[1 : 1];
                AESL_idle_index_reg         <= RDATA_reg[2 : 2];
            process_0_finish = 1;
            process_busy = 0;
        end 
        @(posedge clk);
    end
end

always @(reset or posedge clk) begin
    if (reset == 0) begin
        write_command_run_flag <= 0; 
        count_operate_depth_by_bitwidth_and_depth (command_c_bitwidth, command_DEPTH, command_OPERATE_DEPTH);
    end
    else begin
        if (AESL_ready_reg === 1) begin
            write_command_run_flag <= 1; 
        end
        else if ((write_one_command_data_done == 1 && write_command_count == command_diff_count - 1) || command_diff_count == 0) begin
            write_command_run_flag <= 0; 
        end
    end
end

always @(reset or posedge clk) begin
    if (reset == 0) begin
        write_command_count = 0;
    end
    else begin
        if (AESL_ready_reg === 1) begin
            write_command_count = 0;
        end
        if (write_one_command_data_done === 1) begin
            write_command_count = write_command_count + 1;
        end
    end
end

always @(reset or posedge clk) begin
    if (reset == 0) begin
        command_write_data_finish <= 0;
    end
    else begin
        if (TRAN_control_start_in === 1) begin
            command_write_data_finish <= 0;
        end
        if (write_command_run_flag == 1 && write_command_count == command_diff_count) begin
            command_write_data_finish <= 1;
        end
    end
end

initial begin : initial_diff_counter_command
    integer four_byte_num;
    integer ceil_align_to_pow_of_two_four_byte_num;
    integer c_bitwidth;
    integer i;
    integer j;
    integer k;
    reg [31 : 0] command_data_tmp_reg;
    wait(reset === 1);
    @(posedge clk);
    c_bitwidth = command_c_bitwidth;
    count_c_data_four_byte_num_by_bitwidth (c_bitwidth , four_byte_num);
    ceil_align_to_pow_of_two_four_byte_num = ceil_align_to_pow_of_two(four_byte_num);
    while (1) begin
        wait (AESL_ready_reg === 1);
        command_diff_count = 0;

        for (k = 0; k < command_OPERATE_DEPTH; k = k + 1) begin
            for (i = 0; i < four_byte_num; i = i + 1) begin
                if (command_c_bitwidth < 32) begin
                    command_data_tmp_reg = mem_command[k];
                end
                else begin
                    for (j = 0; j < 32; j = j + 1) begin
                        if (i*32 + j < command_c_bitwidth) begin
                            command_data_tmp_reg[j] = mem_command[k][i*32 + j];
                        end
                        else begin
                            command_data_tmp_reg[j] = 0;
                        end
                    end
                end
                if(image_mem_command[k * four_byte_num  + i]!==command_data_tmp_reg) begin
                command_diff_count = command_diff_count + 1;
                end
            end
        end

        @(posedge clk);
    end
end

initial begin : write_command
    integer write_command_resp;
    integer process_num ;
    integer get_ack;
    integer four_byte_num;
    integer ceil_align_to_pow_of_two_four_byte_num;
    integer c_bitwidth;
    integer i;
    integer j;
    integer check_command_count;
    reg [31 : 0] command_data_tmp_reg;
    wait(reset === 1);
    @(posedge clk);
    c_bitwidth = command_c_bitwidth;
    process_num = 1;
    count_c_data_four_byte_num_by_bitwidth (c_bitwidth , four_byte_num);
    ceil_align_to_pow_of_two_four_byte_num = ceil_align_to_pow_of_two(four_byte_num);
    while (1) begin
        process_1_finish <= 0;

        for (check_command_count = 0; check_command_count < command_OPERATE_DEPTH; check_command_count = check_command_count + 1) begin
            if (ongoing_process_number === process_num && process_busy === 0 ) begin
                get_ack = 1;
                if (write_command_run_flag === 1 && get_ack === 1) begin
                    process_busy = 1;
                    //write command data 
                    for (i = 0; i < four_byte_num; i = i + 1) begin
                        if (command_c_bitwidth < 32) begin
                            command_data_tmp_reg = mem_command[check_command_count];
                        end
                        else begin
                            for (j = 0; j < 32; j = j + 1) begin
                                if (i*32 + j < command_c_bitwidth) begin
                                    command_data_tmp_reg[j] = mem_command[check_command_count][i*32 + j];
                                end
                                else begin
                                    command_data_tmp_reg[j] = 0;
                                end
                            end
                        end
                        if(image_mem_command[check_command_count * four_byte_num  + i]!==command_data_tmp_reg) begin
                        write (command_data_in_addr + check_command_count * ceil_align_to_pow_of_two_four_byte_num * 4 + i * 4, command_data_tmp_reg, write_command_resp);
                        write_one_command_data_done <= 1;
                        @(posedge clk);
                        write_one_command_data_done <= 0;
                        image_mem_command[check_command_count * four_byte_num + i]=command_data_tmp_reg;
                        end
                    end
                    process_busy = 0;
                end   
                process_1_finish <= 1;
            end
        end

        @(posedge clk);
    end    
end

always @(reset or posedge clk) begin
    if (reset == 0) begin
        write_config_version_run_flag <= 0; 
        count_operate_depth_by_bitwidth_and_depth (config_version_c_bitwidth, config_version_DEPTH, config_version_OPERATE_DEPTH);
    end
    else begin
        if (AESL_ready_reg === 1) begin
            write_config_version_run_flag <= 1; 
        end
        else if ((write_one_config_version_data_done == 1 && write_config_version_count == config_version_diff_count - 1) || config_version_diff_count == 0) begin
            write_config_version_run_flag <= 0; 
        end
    end
end

always @(reset or posedge clk) begin
    if (reset == 0) begin
        write_config_version_count = 0;
    end
    else begin
        if (AESL_ready_reg === 1) begin
            write_config_version_count = 0;
        end
        if (write_one_config_version_data_done === 1) begin
            write_config_version_count = write_config_version_count + 1;
        end
    end
end

always @(reset or posedge clk) begin
    if (reset == 0) begin
        config_version_write_data_finish <= 0;
    end
    else begin
        if (TRAN_control_start_in === 1) begin
            config_version_write_data_finish <= 0;
        end
        if (write_config_version_run_flag == 1 && write_config_version_count == config_version_diff_count) begin
            config_version_write_data_finish <= 1;
        end
    end
end

initial begin : initial_diff_counter_config_version
    integer four_byte_num;
    integer ceil_align_to_pow_of_two_four_byte_num;
    integer c_bitwidth;
    integer i;
    integer j;
    integer k;
    reg [31 : 0] config_version_data_tmp_reg;
    wait(reset === 1);
    @(posedge clk);
    c_bitwidth = config_version_c_bitwidth;
    count_c_data_four_byte_num_by_bitwidth (c_bitwidth , four_byte_num);
    ceil_align_to_pow_of_two_four_byte_num = ceil_align_to_pow_of_two(four_byte_num);
    while (1) begin
        wait (AESL_ready_reg === 1);
        config_version_diff_count = 0;

        for (k = 0; k < config_version_OPERATE_DEPTH; k = k + 1) begin
            for (i = 0; i < four_byte_num; i = i + 1) begin
                if (config_version_c_bitwidth < 32) begin
                    config_version_data_tmp_reg = mem_config_version[k];
                end
                else begin
                    for (j = 0; j < 32; j = j + 1) begin
                        if (i*32 + j < config_version_c_bitwidth) begin
                            config_version_data_tmp_reg[j] = mem_config_version[k][i*32 + j];
                        end
                        else begin
                            config_version_data_tmp_reg[j] = 0;
                        end
                    end
                end
                if(image_mem_config_version[k * four_byte_num  + i]!==config_version_data_tmp_reg) begin
                config_version_diff_count = config_version_diff_count + 1;
                end
            end
        end

        @(posedge clk);
    end
end

initial begin : write_config_version
    integer write_config_version_resp;
    integer process_num ;
    integer get_ack;
    integer four_byte_num;
    integer ceil_align_to_pow_of_two_four_byte_num;
    integer c_bitwidth;
    integer i;
    integer j;
    integer check_config_version_count;
    reg [31 : 0] config_version_data_tmp_reg;
    wait(reset === 1);
    @(posedge clk);
    c_bitwidth = config_version_c_bitwidth;
    process_num = 2;
    count_c_data_four_byte_num_by_bitwidth (c_bitwidth , four_byte_num);
    ceil_align_to_pow_of_two_four_byte_num = ceil_align_to_pow_of_two(four_byte_num);
    while (1) begin
        process_2_finish <= 0;

        for (check_config_version_count = 0; check_config_version_count < config_version_OPERATE_DEPTH; check_config_version_count = check_config_version_count + 1) begin
            if (ongoing_process_number === process_num && process_busy === 0 ) begin
                get_ack = 1;
                if (write_config_version_run_flag === 1 && get_ack === 1) begin
                    process_busy = 1;
                    //write config_version data 
                    for (i = 0; i < four_byte_num; i = i + 1) begin
                        if (config_version_c_bitwidth < 32) begin
                            config_version_data_tmp_reg = mem_config_version[check_config_version_count];
                        end
                        else begin
                            for (j = 0; j < 32; j = j + 1) begin
                                if (i*32 + j < config_version_c_bitwidth) begin
                                    config_version_data_tmp_reg[j] = mem_config_version[check_config_version_count][i*32 + j];
                                end
                                else begin
                                    config_version_data_tmp_reg[j] = 0;
                                end
                            end
                        end
                        if(image_mem_config_version[check_config_version_count * four_byte_num  + i]!==config_version_data_tmp_reg) begin
                        write (config_version_data_in_addr + check_config_version_count * ceil_align_to_pow_of_two_four_byte_num * 4 + i * 4, config_version_data_tmp_reg, write_config_version_resp);
                        write_one_config_version_data_done <= 1;
                        @(posedge clk);
                        write_one_config_version_data_done <= 0;
                        image_mem_config_version[check_config_version_count * four_byte_num + i]=config_version_data_tmp_reg;
                        end
                    end
                    process_busy = 0;
                end   
                process_2_finish <= 1;
            end
        end

        @(posedge clk);
    end    
end

always @(reset or posedge clk) begin
    if (reset == 0) begin
        write_input_bytes_run_flag <= 0; 
        count_operate_depth_by_bitwidth_and_depth (input_bytes_c_bitwidth, input_bytes_DEPTH, input_bytes_OPERATE_DEPTH);
    end
    else begin
        if (AESL_ready_reg === 1) begin
            write_input_bytes_run_flag <= 1; 
        end
        else if ((write_one_input_bytes_data_done == 1 && write_input_bytes_count == input_bytes_diff_count - 1) || input_bytes_diff_count == 0) begin
            write_input_bytes_run_flag <= 0; 
        end
    end
end

always @(reset or posedge clk) begin
    if (reset == 0) begin
        write_input_bytes_count = 0;
    end
    else begin
        if (AESL_ready_reg === 1) begin
            write_input_bytes_count = 0;
        end
        if (write_one_input_bytes_data_done === 1) begin
            write_input_bytes_count = write_input_bytes_count + 1;
        end
    end
end

always @(reset or posedge clk) begin
    if (reset == 0) begin
        input_bytes_write_data_finish <= 0;
    end
    else begin
        if (TRAN_control_start_in === 1) begin
            input_bytes_write_data_finish <= 0;
        end
        if (write_input_bytes_run_flag == 1 && write_input_bytes_count == input_bytes_diff_count) begin
            input_bytes_write_data_finish <= 1;
        end
    end
end

initial begin : initial_diff_counter_input_bytes
    integer four_byte_num;
    integer ceil_align_to_pow_of_two_four_byte_num;
    integer c_bitwidth;
    integer i;
    integer j;
    integer k;
    reg [31 : 0] input_bytes_data_tmp_reg;
    wait(reset === 1);
    @(posedge clk);
    c_bitwidth = input_bytes_c_bitwidth;
    count_c_data_four_byte_num_by_bitwidth (c_bitwidth , four_byte_num);
    ceil_align_to_pow_of_two_four_byte_num = ceil_align_to_pow_of_two(four_byte_num);
    while (1) begin
        wait (AESL_ready_reg === 1);
        input_bytes_diff_count = 0;

        for (k = 0; k < input_bytes_OPERATE_DEPTH; k = k + 1) begin
            for (i = 0; i < four_byte_num; i = i + 1) begin
                if (input_bytes_c_bitwidth < 32) begin
                    input_bytes_data_tmp_reg = mem_input_bytes[k];
                end
                else begin
                    for (j = 0; j < 32; j = j + 1) begin
                        if (i*32 + j < input_bytes_c_bitwidth) begin
                            input_bytes_data_tmp_reg[j] = mem_input_bytes[k][i*32 + j];
                        end
                        else begin
                            input_bytes_data_tmp_reg[j] = 0;
                        end
                    end
                end
                if(image_mem_input_bytes[k * four_byte_num  + i]!==input_bytes_data_tmp_reg) begin
                input_bytes_diff_count = input_bytes_diff_count + 1;
                end
            end
        end

        @(posedge clk);
    end
end

initial begin : write_input_bytes
    integer write_input_bytes_resp;
    integer process_num ;
    integer get_ack;
    integer four_byte_num;
    integer ceil_align_to_pow_of_two_four_byte_num;
    integer c_bitwidth;
    integer i;
    integer j;
    integer check_input_bytes_count;
    reg [31 : 0] input_bytes_data_tmp_reg;
    wait(reset === 1);
    @(posedge clk);
    c_bitwidth = input_bytes_c_bitwidth;
    process_num = 3;
    count_c_data_four_byte_num_by_bitwidth (c_bitwidth , four_byte_num);
    ceil_align_to_pow_of_two_four_byte_num = ceil_align_to_pow_of_two(four_byte_num);
    while (1) begin
        process_3_finish <= 0;

        for (check_input_bytes_count = 0; check_input_bytes_count < input_bytes_OPERATE_DEPTH; check_input_bytes_count = check_input_bytes_count + 1) begin
            if (ongoing_process_number === process_num && process_busy === 0 ) begin
                get_ack = 1;
                if (write_input_bytes_run_flag === 1 && get_ack === 1) begin
                    process_busy = 1;
                    //write input_bytes data 
                    for (i = 0; i < four_byte_num; i = i + 1) begin
                        if (input_bytes_c_bitwidth < 32) begin
                            input_bytes_data_tmp_reg = mem_input_bytes[check_input_bytes_count];
                        end
                        else begin
                            for (j = 0; j < 32; j = j + 1) begin
                                if (i*32 + j < input_bytes_c_bitwidth) begin
                                    input_bytes_data_tmp_reg[j] = mem_input_bytes[check_input_bytes_count][i*32 + j];
                                end
                                else begin
                                    input_bytes_data_tmp_reg[j] = 0;
                                end
                            end
                        end
                        if(image_mem_input_bytes[check_input_bytes_count * four_byte_num  + i]!==input_bytes_data_tmp_reg) begin
                        write (input_bytes_data_in_addr + check_input_bytes_count * ceil_align_to_pow_of_two_four_byte_num * 4 + i * 4, input_bytes_data_tmp_reg, write_input_bytes_resp);
                        write_one_input_bytes_data_done <= 1;
                        @(posedge clk);
                        write_one_input_bytes_data_done <= 0;
                        image_mem_input_bytes[check_input_bytes_count * four_byte_num + i]=input_bytes_data_tmp_reg;
                        end
                    end
                    process_busy = 0;
                end   
                process_3_finish <= 1;
            end
        end

        @(posedge clk);
    end    
end

always @(reset or posedge clk) begin
    if (reset == 0) begin
        write_output_bytes_run_flag <= 0; 
        count_operate_depth_by_bitwidth_and_depth (output_bytes_c_bitwidth, output_bytes_DEPTH, output_bytes_OPERATE_DEPTH);
    end
    else begin
        if (AESL_ready_reg === 1) begin
            write_output_bytes_run_flag <= 1; 
        end
        else if ((write_one_output_bytes_data_done == 1 && write_output_bytes_count == output_bytes_diff_count - 1) || output_bytes_diff_count == 0) begin
            write_output_bytes_run_flag <= 0; 
        end
    end
end

always @(reset or posedge clk) begin
    if (reset == 0) begin
        write_output_bytes_count = 0;
    end
    else begin
        if (AESL_ready_reg === 1) begin
            write_output_bytes_count = 0;
        end
        if (write_one_output_bytes_data_done === 1) begin
            write_output_bytes_count = write_output_bytes_count + 1;
        end
    end
end

always @(reset or posedge clk) begin
    if (reset == 0) begin
        output_bytes_write_data_finish <= 0;
    end
    else begin
        if (TRAN_control_start_in === 1) begin
            output_bytes_write_data_finish <= 0;
        end
        if (write_output_bytes_run_flag == 1 && write_output_bytes_count == output_bytes_diff_count) begin
            output_bytes_write_data_finish <= 1;
        end
    end
end

initial begin : initial_diff_counter_output_bytes
    integer four_byte_num;
    integer ceil_align_to_pow_of_two_four_byte_num;
    integer c_bitwidth;
    integer i;
    integer j;
    integer k;
    reg [31 : 0] output_bytes_data_tmp_reg;
    wait(reset === 1);
    @(posedge clk);
    c_bitwidth = output_bytes_c_bitwidth;
    count_c_data_four_byte_num_by_bitwidth (c_bitwidth , four_byte_num);
    ceil_align_to_pow_of_two_four_byte_num = ceil_align_to_pow_of_two(four_byte_num);
    while (1) begin
        wait (AESL_ready_reg === 1);
        output_bytes_diff_count = 0;

        for (k = 0; k < output_bytes_OPERATE_DEPTH; k = k + 1) begin
            for (i = 0; i < four_byte_num; i = i + 1) begin
                if (output_bytes_c_bitwidth < 32) begin
                    output_bytes_data_tmp_reg = mem_output_bytes[k];
                end
                else begin
                    for (j = 0; j < 32; j = j + 1) begin
                        if (i*32 + j < output_bytes_c_bitwidth) begin
                            output_bytes_data_tmp_reg[j] = mem_output_bytes[k][i*32 + j];
                        end
                        else begin
                            output_bytes_data_tmp_reg[j] = 0;
                        end
                    end
                end
                if(image_mem_output_bytes[k * four_byte_num  + i]!==output_bytes_data_tmp_reg) begin
                output_bytes_diff_count = output_bytes_diff_count + 1;
                end
            end
        end

        @(posedge clk);
    end
end

initial begin : write_output_bytes
    integer write_output_bytes_resp;
    integer process_num ;
    integer get_ack;
    integer four_byte_num;
    integer ceil_align_to_pow_of_two_four_byte_num;
    integer c_bitwidth;
    integer i;
    integer j;
    integer check_output_bytes_count;
    reg [31 : 0] output_bytes_data_tmp_reg;
    wait(reset === 1);
    @(posedge clk);
    c_bitwidth = output_bytes_c_bitwidth;
    process_num = 4;
    count_c_data_four_byte_num_by_bitwidth (c_bitwidth , four_byte_num);
    ceil_align_to_pow_of_two_four_byte_num = ceil_align_to_pow_of_two(four_byte_num);
    while (1) begin
        process_4_finish <= 0;

        for (check_output_bytes_count = 0; check_output_bytes_count < output_bytes_OPERATE_DEPTH; check_output_bytes_count = check_output_bytes_count + 1) begin
            if (ongoing_process_number === process_num && process_busy === 0 ) begin
                get_ack = 1;
                if (write_output_bytes_run_flag === 1 && get_ack === 1) begin
                    process_busy = 1;
                    //write output_bytes data 
                    for (i = 0; i < four_byte_num; i = i + 1) begin
                        if (output_bytes_c_bitwidth < 32) begin
                            output_bytes_data_tmp_reg = mem_output_bytes[check_output_bytes_count];
                        end
                        else begin
                            for (j = 0; j < 32; j = j + 1) begin
                                if (i*32 + j < output_bytes_c_bitwidth) begin
                                    output_bytes_data_tmp_reg[j] = mem_output_bytes[check_output_bytes_count][i*32 + j];
                                end
                                else begin
                                    output_bytes_data_tmp_reg[j] = 0;
                                end
                            end
                        end
                        if(image_mem_output_bytes[check_output_bytes_count * four_byte_num  + i]!==output_bytes_data_tmp_reg) begin
                        write (output_bytes_data_in_addr + check_output_bytes_count * ceil_align_to_pow_of_two_four_byte_num * 4 + i * 4, output_bytes_data_tmp_reg, write_output_bytes_resp);
                        write_one_output_bytes_data_done <= 1;
                        @(posedge clk);
                        write_one_output_bytes_data_done <= 0;
                        image_mem_output_bytes[check_output_bytes_count * four_byte_num + i]=output_bytes_data_tmp_reg;
                        end
                    end
                    process_busy = 0;
                end   
                process_4_finish <= 1;
            end
        end

        @(posedge clk);
    end    
end


always @(reset or posedge clk) begin
    if (reset == 0) begin
        write_start_run_flag <= 0; 
        write_start_count <= 0;
    end
    else begin
        if (write_start_count >= 16) begin
            write_start_run_flag <= 0; 
        end
        else if (TRAN_control_write_start_in === 1) begin
            write_start_run_flag <= 1; 
        end
        if (AESL_write_start_finish === 1) begin
            write_start_count <= write_start_count + 1;
            write_start_run_flag <= 0; 
        end
    end
end

initial begin : write_start
    reg [DATA_WIDTH - 1 : 0] write_start_tmp;
    integer process_num;
    integer write_start_resp;
    wait(reset === 1);
    @(posedge clk);
    process_num = 5;
    while (1) begin
        process_5_finish = 0;
        if (ongoing_process_number === process_num && process_busy === 0 ) begin
            if (write_start_run_flag === 1) begin
                process_busy = 1;
                write_start_tmp=0;
                write_start_tmp[0 : 0] = 1;
                write (START_ADDR, write_start_tmp, write_start_resp);
                process_busy = 0;
                AESL_write_start_finish <= 1;
                @(posedge clk);
                AESL_write_start_finish <= 0;
            end
            process_5_finish <= 1;
        end 
        @(posedge clk);
    end
end

always @(reset or posedge clk) begin
    if (reset == 0) begin
        status_read_data_finish <= 0;
        read_status_run_flag <= 0; 
        read_status_count = 0;
        count_operate_depth_by_bitwidth_and_depth (status_c_bitwidth, status_DEPTH, status_OPERATE_DEPTH);
    end
    else begin
        if (AESL_done_index_reg === 1) begin
            read_status_run_flag = 1; 
        end
        if (TRAN_control_transaction_done_in === 1) begin
            status_read_data_finish <= 0;
            read_status_count = 0; 
        end
        if (read_one_status_data_done === 1) begin
            read_status_count = read_status_count + 1;
            if (read_status_count == status_OPERATE_DEPTH) begin
                read_status_run_flag <= 0; 
                status_read_data_finish <= 1;
            end
        end
    end
end

initial begin : read_status
    integer read_status_resp;
    integer process_num;
    integer get_vld;
    integer four_byte_num;
    integer c_bitwidth;
    integer i;
    integer j;

    wait(reset === 1);
    @(posedge clk);
    c_bitwidth = status_c_bitwidth;
    process_num = 6;
    count_c_data_four_byte_num_by_bitwidth (c_bitwidth , four_byte_num) ;
    while (1) begin
        process_6_finish <= 0;
        if (ongoing_process_number === process_num && process_busy === 0 ) begin
            if (read_status_run_flag === 1) begin
                process_busy = 1;
                get_vld = 0;
                //read status vld
                read (status_valid_out_addr, RDATA_reg, read_status_resp);
                if (RDATA_reg[0 : 0] == 1) begin
                    get_vld = 1;
                end
                if (get_vld == 1) begin
                    //read status data 
                    for (i = 0 ; i < four_byte_num ; i = i+1) begin
                        read (status_data_out_addr + read_status_count * four_byte_num * 4 + i * 4, RDATA_reg, read_status_resp);
                        if (status_c_bitwidth < 32) begin
                            mem_status[read_status_count] <= RDATA_reg;
                        end
                        else begin
                            for (j=0 ; j < 32 ; j = j + 1) begin
                                if (i*32 + j < status_c_bitwidth) begin
                                    mem_status[read_status_count][i*32 + j] <= RDATA_reg[j];
                                end
                            end
                        end
                    end
                    
                    read_one_status_data_done <= 1;
                    @(posedge clk);
                    read_one_status_data_done <= 0;
                end    
                process_busy = 0;
            end    
            process_6_finish <= 1;
        end
        @(posedge clk);
    end    
end
always @(reset or posedge clk) begin
    if (reset == 0) begin
        error_flags_read_data_finish <= 0;
        read_error_flags_run_flag <= 0; 
        read_error_flags_count = 0;
        count_operate_depth_by_bitwidth_and_depth (error_flags_c_bitwidth, error_flags_DEPTH, error_flags_OPERATE_DEPTH);
    end
    else begin
        if (AESL_done_index_reg === 1) begin
            read_error_flags_run_flag = 1; 
        end
        if (TRAN_control_transaction_done_in === 1) begin
            error_flags_read_data_finish <= 0;
            read_error_flags_count = 0; 
        end
        if (read_one_error_flags_data_done === 1) begin
            read_error_flags_count = read_error_flags_count + 1;
            if (read_error_flags_count == error_flags_OPERATE_DEPTH) begin
                read_error_flags_run_flag <= 0; 
                error_flags_read_data_finish <= 1;
            end
        end
    end
end

initial begin : read_error_flags
    integer read_error_flags_resp;
    integer process_num;
    integer get_vld;
    integer four_byte_num;
    integer c_bitwidth;
    integer i;
    integer j;

    wait(reset === 1);
    @(posedge clk);
    c_bitwidth = error_flags_c_bitwidth;
    process_num = 7;
    count_c_data_four_byte_num_by_bitwidth (c_bitwidth , four_byte_num) ;
    while (1) begin
        process_7_finish <= 0;
        if (ongoing_process_number === process_num && process_busy === 0 ) begin
            if (read_error_flags_run_flag === 1) begin
                process_busy = 1;
                get_vld = 0;
                //read error_flags vld
                read (error_flags_valid_out_addr, RDATA_reg, read_error_flags_resp);
                if (RDATA_reg[0 : 0] == 1) begin
                    get_vld = 1;
                end
                if (get_vld == 1) begin
                    //read error_flags data 
                    for (i = 0 ; i < four_byte_num ; i = i+1) begin
                        read (error_flags_data_out_addr + read_error_flags_count * four_byte_num * 4 + i * 4, RDATA_reg, read_error_flags_resp);
                        if (error_flags_c_bitwidth < 32) begin
                            mem_error_flags[read_error_flags_count] <= RDATA_reg;
                        end
                        else begin
                            for (j=0 ; j < 32 ; j = j + 1) begin
                                if (i*32 + j < error_flags_c_bitwidth) begin
                                    mem_error_flags[read_error_flags_count][i*32 + j] <= RDATA_reg[j];
                                end
                            end
                        end
                    end
                    
                    read_one_error_flags_data_done <= 1;
                    @(posedge clk);
                    read_one_error_flags_data_done <= 0;
                end    
                process_busy = 0;
            end    
            process_7_finish <= 1;
        end
        @(posedge clk);
    end    
end
always @(reset or posedge clk) begin
    if (reset == 0) begin
        cycle_count_read_data_finish <= 0;
        read_cycle_count_run_flag <= 0; 
        read_cycle_count_count = 0;
        count_operate_depth_by_bitwidth_and_depth (cycle_count_c_bitwidth, cycle_count_DEPTH, cycle_count_OPERATE_DEPTH);
    end
    else begin
        if (AESL_done_index_reg === 1) begin
            read_cycle_count_run_flag = 1; 
        end
        if (TRAN_control_transaction_done_in === 1) begin
            cycle_count_read_data_finish <= 0;
            read_cycle_count_count = 0; 
        end
        if (read_one_cycle_count_data_done === 1) begin
            read_cycle_count_count = read_cycle_count_count + 1;
            if (read_cycle_count_count == cycle_count_OPERATE_DEPTH) begin
                read_cycle_count_run_flag <= 0; 
                cycle_count_read_data_finish <= 1;
            end
        end
    end
end

initial begin : read_cycle_count
    integer read_cycle_count_resp;
    integer process_num;
    integer get_vld;
    integer four_byte_num;
    integer c_bitwidth;
    integer i;
    integer j;

    wait(reset === 1);
    @(posedge clk);
    c_bitwidth = cycle_count_c_bitwidth;
    process_num = 8;
    count_c_data_four_byte_num_by_bitwidth (c_bitwidth , four_byte_num) ;
    while (1) begin
        process_8_finish <= 0;
        if (ongoing_process_number === process_num && process_busy === 0 ) begin
            if (read_cycle_count_run_flag === 1) begin
                process_busy = 1;
                get_vld = 0;
                //read cycle_count vld
                read (cycle_count_valid_out_addr, RDATA_reg, read_cycle_count_resp);
                if (RDATA_reg[0 : 0] == 1) begin
                    get_vld = 1;
                end
                if (get_vld == 1) begin
                    //read cycle_count data 
                    for (i = 0 ; i < four_byte_num ; i = i+1) begin
                        read (cycle_count_data_out_addr + read_cycle_count_count * four_byte_num * 4 + i * 4, RDATA_reg, read_cycle_count_resp);
                        if (cycle_count_c_bitwidth < 32) begin
                            mem_cycle_count[read_cycle_count_count] <= RDATA_reg;
                        end
                        else begin
                            for (j=0 ; j < 32 ; j = j + 1) begin
                                if (i*32 + j < cycle_count_c_bitwidth) begin
                                    mem_cycle_count[read_cycle_count_count][i*32 + j] <= RDATA_reg[j];
                                end
                            end
                        end
                    end
                    
                    read_one_cycle_count_data_done <= 1;
                    @(posedge clk);
                    read_one_cycle_count_data_done <= 0;
                end    
                process_busy = 0;
            end    
            process_8_finish <= 1;
        end
        @(posedge clk);
    end    
end
always @(reset or posedge clk) begin
    if (reset == 0) begin
        active_config_version_read_data_finish <= 0;
        read_active_config_version_run_flag <= 0; 
        read_active_config_version_count = 0;
        count_operate_depth_by_bitwidth_and_depth (active_config_version_c_bitwidth, active_config_version_DEPTH, active_config_version_OPERATE_DEPTH);
    end
    else begin
        if (AESL_done_index_reg === 1) begin
            read_active_config_version_run_flag = 1; 
        end
        if (TRAN_control_transaction_done_in === 1) begin
            active_config_version_read_data_finish <= 0;
            read_active_config_version_count = 0; 
        end
        if (read_one_active_config_version_data_done === 1) begin
            read_active_config_version_count = read_active_config_version_count + 1;
            if (read_active_config_version_count == active_config_version_OPERATE_DEPTH) begin
                read_active_config_version_run_flag <= 0; 
                active_config_version_read_data_finish <= 1;
            end
        end
    end
end

initial begin : read_active_config_version
    integer read_active_config_version_resp;
    integer process_num;
    integer get_vld;
    integer four_byte_num;
    integer c_bitwidth;
    integer i;
    integer j;

    wait(reset === 1);
    @(posedge clk);
    c_bitwidth = active_config_version_c_bitwidth;
    process_num = 9;
    count_c_data_four_byte_num_by_bitwidth (c_bitwidth , four_byte_num) ;
    while (1) begin
        process_9_finish <= 0;
        if (ongoing_process_number === process_num && process_busy === 0 ) begin
            if (read_active_config_version_run_flag === 1) begin
                process_busy = 1;
                get_vld = 0;
                //read active_config_version vld
                read (active_config_version_valid_out_addr, RDATA_reg, read_active_config_version_resp);
                if (RDATA_reg[0 : 0] == 1) begin
                    get_vld = 1;
                end
                if (get_vld == 1) begin
                    //read active_config_version data 
                    for (i = 0 ; i < four_byte_num ; i = i+1) begin
                        read (active_config_version_data_out_addr + read_active_config_version_count * four_byte_num * 4 + i * 4, RDATA_reg, read_active_config_version_resp);
                        if (active_config_version_c_bitwidth < 32) begin
                            mem_active_config_version[read_active_config_version_count] <= RDATA_reg;
                        end
                        else begin
                            for (j=0 ; j < 32 ; j = j + 1) begin
                                if (i*32 + j < active_config_version_c_bitwidth) begin
                                    mem_active_config_version[read_active_config_version_count][i*32 + j] <= RDATA_reg[j];
                                end
                            end
                        end
                    end
                    
                    read_one_active_config_version_data_done <= 1;
                    @(posedge clk);
                    read_one_active_config_version_data_done <= 0;
                end    
                process_busy = 0;
            end    
            process_9_finish <= 1;
        end
        @(posedge clk);
    end    
end
always @(reset or posedge clk) begin
    if (reset == 0) begin
        hw_version_read_data_finish <= 0;
        read_hw_version_run_flag <= 0; 
        read_hw_version_count = 0;
        count_operate_depth_by_bitwidth_and_depth (hw_version_c_bitwidth, hw_version_DEPTH, hw_version_OPERATE_DEPTH);
    end
    else begin
        if (AESL_done_index_reg === 1) begin
            read_hw_version_run_flag = 1; 
        end
        if (TRAN_control_transaction_done_in === 1) begin
            hw_version_read_data_finish <= 0;
            read_hw_version_count = 0; 
        end
        if (read_one_hw_version_data_done === 1) begin
            read_hw_version_count = read_hw_version_count + 1;
            if (read_hw_version_count == hw_version_OPERATE_DEPTH) begin
                read_hw_version_run_flag <= 0; 
                hw_version_read_data_finish <= 1;
            end
        end
    end
end

initial begin : read_hw_version
    integer read_hw_version_resp;
    integer process_num;
    integer get_vld;
    integer four_byte_num;
    integer c_bitwidth;
    integer i;
    integer j;

    wait(reset === 1);
    @(posedge clk);
    c_bitwidth = hw_version_c_bitwidth;
    process_num = 10;
    count_c_data_four_byte_num_by_bitwidth (c_bitwidth , four_byte_num) ;
    while (1) begin
        process_10_finish <= 0;
        if (ongoing_process_number === process_num && process_busy === 0 ) begin
            if (read_hw_version_run_flag === 1) begin
                process_busy = 1;
                get_vld = 0;
                //read hw_version vld
                read (hw_version_valid_out_addr, RDATA_reg, read_hw_version_resp);
                if (RDATA_reg[0 : 0] == 1) begin
                    get_vld = 1;
                end
                if (get_vld == 1) begin
                    //read hw_version data 
                    for (i = 0 ; i < four_byte_num ; i = i+1) begin
                        read (hw_version_data_out_addr + read_hw_version_count * four_byte_num * 4 + i * 4, RDATA_reg, read_hw_version_resp);
                        if (hw_version_c_bitwidth < 32) begin
                            mem_hw_version[read_hw_version_count] <= RDATA_reg;
                        end
                        else begin
                            for (j=0 ; j < 32 ; j = j + 1) begin
                                if (i*32 + j < hw_version_c_bitwidth) begin
                                    mem_hw_version[read_hw_version_count][i*32 + j] <= RDATA_reg[j];
                                end
                            end
                        end
                    end
                    
                    read_one_hw_version_data_done <= 1;
                    @(posedge clk);
                    read_one_hw_version_data_done <= 0;
                end    
                process_busy = 0;
            end    
            process_10_finish <= 1;
        end
        @(posedge clk);
    end    
end
//------------------------Task and function-------------- 
task read_token; 
    input integer fp; 
    output reg [127 : 0] token;
    integer ret;
    begin
        token = "";
        ret = 0;
        ret = $fscanf(fp,"%s",token);
    end 
endtask 
 
//------------------------Read file------------------------ 
 
// Read data from file 
initial begin : read_command_file_process 
  integer fp; 
  integer ret; 
  integer factor; 
  reg [127 : 0] token; 
  reg [127 : 0] token_tmp; 
  //reg [command_c_bitwidth - 1 : 0] token_tmp; 
  reg [DATA_WIDTH - 1 : 0] tmp_cache_mem; 
  reg [ 8*5 : 1] str;
    reg [63:0] trans_depth;
  integer transaction_idx; 
  integer i; 
  transaction_idx = 0; 
  tmp_cache_mem [DATA_WIDTH - 1 : 0] = 0;
  count_seperate_factor_by_bitwidth (command_c_bitwidth , factor);
  fp = $fopen(`TV_IN_command ,"r"); 
  if(fp == 0) begin                               // Failed to open file 
      $display("Failed to open file \"%s\"!", `TV_IN_command); 
      $finish; 
  end 
  read_token(fp, token); 
  if (token != "[[[runtime]]]") begin             // Illegal format 
      $display("ERROR: Simulation using HLS TB failed.");
      $finish; 
  end 
  read_token(fp, token); 
  while (token != "[[[/runtime]]]") begin 
      if (token != "[[transaction]]") begin 
          $display("ERROR: Simulation using HLS TB failed.");
          $finish; 
      end 
      read_token(fp, token);                        // skip transaction number 
      @(posedge clk);
      # 0.2;
      while(AESL_ready_reg !== 1) begin
          @(posedge clk); 
          # 0.2;
      end
      for(i = 0; i < command_DEPTH; i = i + 1) begin 
          read_token(fp, token); 
          ret = $sscanf(token, "0x%x", token_tmp); 
          if (factor == 4) begin
              if (i%factor == 0) begin
                  tmp_cache_mem [7 : 0] = token_tmp;
              end
              if (i%factor == 1) begin
                  tmp_cache_mem [15 : 8] = token_tmp;
              end
              if (i%factor == 2) begin
                  tmp_cache_mem [23 : 16] = token_tmp;
              end
              if (i%factor == 3) begin
                  tmp_cache_mem [31 : 24] = token_tmp;
                  mem_command [i/factor] = tmp_cache_mem;
                  tmp_cache_mem [DATA_WIDTH - 1 : 0] = 0;
              end
          end
          if (factor == 2) begin
              if (i%factor == 0) begin
                  tmp_cache_mem [15 : 0] = token_tmp;
              end
              if (i%factor == 1) begin
                  tmp_cache_mem [31 : 16] = token_tmp;
                  mem_command [i/factor] = tmp_cache_mem;
                  tmp_cache_mem [DATA_WIDTH - 1: 0] = 0;
              end
          end
          if (factor == 1) begin
              mem_command [i] = token_tmp;
          end
      end 
      if (factor == 4) begin
          if (i%factor != 0) begin
              mem_command [i/factor] = tmp_cache_mem;
          end
      end
      if (factor == 2) begin
          if (i%factor != 0) begin
              mem_command [i/factor] = tmp_cache_mem;
          end
      end 
      read_token(fp, token); 
      if(token != "[[/transaction]]") begin 
          $display("ERROR: Simulation using HLS TB failed.");
          $finish; 
      end 
      read_token(fp, token); 
      transaction_idx = transaction_idx + 1; 
  end 
  $fclose(fp); 
end 
 
task write_binary_command;
    input integer fp;
    input reg[64-1:0] in;
    input integer in_bw;
    reg [63:0] tmp_long;
    reg[64-1:0] local_in;
    integer char_num;
    integer long_num;
    integer i;
    integer j;
    begin
        long_num = (in_bw + 63) / 64;
        char_num = ((in_bw - 1) % 64 + 7) / 8;
        for(i=long_num;i>0;i=i-1) begin
             local_in = in;
             tmp_long = local_in >> ((i-1)*64);
             for(j=0;j<64;j=j+1)
                 if (tmp_long[j] === 1'bx)
                     tmp_long[j] = 1'b0;
             if (i == long_num) begin
                 case(char_num)
                     1: $fwrite(fp,"%c",tmp_long[7:0]);
                     2: $fwrite(fp,"%c%c",tmp_long[15:8],tmp_long[7:0]);
                     3: $fwrite(fp,"%c%c%c",tmp_long[23:16],tmp_long[15:8],tmp_long[7:0]);
                     4: $fwrite(fp,"%c%c%c%c",tmp_long[31:24],tmp_long[23:16],tmp_long[15:8],tmp_long[7:0]);
                     5: $fwrite(fp,"%c%c%c%c%c",tmp_long[39:32],tmp_long[31:24],tmp_long[23:16],tmp_long[15:8],tmp_long[7:0]);
                     6: $fwrite(fp,"%c%c%c%c%c%c",tmp_long[47:40],tmp_long[39:32],tmp_long[31:24],tmp_long[23:16],tmp_long[15:8],tmp_long[7:0]);
                     7: $fwrite(fp,"%c%c%c%c%c%c%c",tmp_long[55:48],tmp_long[47:40],tmp_long[39:32],tmp_long[31:24],tmp_long[23:16],tmp_long[15:8],tmp_long[7:0]);
                     8: $fwrite(fp,"%c%c%c%c%c%c%c%c",tmp_long[63:56],tmp_long[55:48],tmp_long[47:40],tmp_long[39:32],tmp_long[31:24],tmp_long[23:16],tmp_long[15:8],tmp_long[7:0]);
                     default: ;
                 endcase
             end
             else begin
                 $fwrite(fp,"%c%c%c%c%c%c%c%c",tmp_long[63:56],tmp_long[55:48],tmp_long[47:40],tmp_long[39:32],tmp_long[31:24],tmp_long[23:16],tmp_long[15:8],tmp_long[7:0]);
             end
        end
    end
endtask;
//------------------------Read file------------------------ 
 
// Read data from file 
initial begin : read_config_version_file_process 
  integer fp; 
  integer ret; 
  integer factor; 
  reg [127 : 0] token; 
  reg [127 : 0] token_tmp; 
  //reg [config_version_c_bitwidth - 1 : 0] token_tmp; 
  reg [DATA_WIDTH - 1 : 0] tmp_cache_mem; 
  reg [ 8*5 : 1] str;
    reg [63:0] trans_depth;
  integer transaction_idx; 
  integer i; 
  transaction_idx = 0; 
  tmp_cache_mem [DATA_WIDTH - 1 : 0] = 0;
  count_seperate_factor_by_bitwidth (config_version_c_bitwidth , factor);
  fp = $fopen(`TV_IN_config_version ,"r"); 
  if(fp == 0) begin                               // Failed to open file 
      $display("Failed to open file \"%s\"!", `TV_IN_config_version); 
      $finish; 
  end 
  read_token(fp, token); 
  if (token != "[[[runtime]]]") begin             // Illegal format 
      $display("ERROR: Simulation using HLS TB failed.");
      $finish; 
  end 
  read_token(fp, token); 
  while (token != "[[[/runtime]]]") begin 
      if (token != "[[transaction]]") begin 
          $display("ERROR: Simulation using HLS TB failed.");
          $finish; 
      end 
      read_token(fp, token);                        // skip transaction number 
      @(posedge clk);
      # 0.2;
      while(AESL_ready_reg !== 1) begin
          @(posedge clk); 
          # 0.2;
      end
      for(i = 0; i < config_version_DEPTH; i = i + 1) begin 
          read_token(fp, token); 
          ret = $sscanf(token, "0x%x", token_tmp); 
          if (factor == 4) begin
              if (i%factor == 0) begin
                  tmp_cache_mem [7 : 0] = token_tmp;
              end
              if (i%factor == 1) begin
                  tmp_cache_mem [15 : 8] = token_tmp;
              end
              if (i%factor == 2) begin
                  tmp_cache_mem [23 : 16] = token_tmp;
              end
              if (i%factor == 3) begin
                  tmp_cache_mem [31 : 24] = token_tmp;
                  mem_config_version [i/factor] = tmp_cache_mem;
                  tmp_cache_mem [DATA_WIDTH - 1 : 0] = 0;
              end
          end
          if (factor == 2) begin
              if (i%factor == 0) begin
                  tmp_cache_mem [15 : 0] = token_tmp;
              end
              if (i%factor == 1) begin
                  tmp_cache_mem [31 : 16] = token_tmp;
                  mem_config_version [i/factor] = tmp_cache_mem;
                  tmp_cache_mem [DATA_WIDTH - 1: 0] = 0;
              end
          end
          if (factor == 1) begin
              mem_config_version [i] = token_tmp;
          end
      end 
      if (factor == 4) begin
          if (i%factor != 0) begin
              mem_config_version [i/factor] = tmp_cache_mem;
          end
      end
      if (factor == 2) begin
          if (i%factor != 0) begin
              mem_config_version [i/factor] = tmp_cache_mem;
          end
      end 
      read_token(fp, token); 
      if(token != "[[/transaction]]") begin 
          $display("ERROR: Simulation using HLS TB failed.");
          $finish; 
      end 
      read_token(fp, token); 
      transaction_idx = transaction_idx + 1; 
  end 
  $fclose(fp); 
end 
 
task write_binary_config_version;
    input integer fp;
    input reg[64-1:0] in;
    input integer in_bw;
    reg [63:0] tmp_long;
    reg[64-1:0] local_in;
    integer char_num;
    integer long_num;
    integer i;
    integer j;
    begin
        long_num = (in_bw + 63) / 64;
        char_num = ((in_bw - 1) % 64 + 7) / 8;
        for(i=long_num;i>0;i=i-1) begin
             local_in = in;
             tmp_long = local_in >> ((i-1)*64);
             for(j=0;j<64;j=j+1)
                 if (tmp_long[j] === 1'bx)
                     tmp_long[j] = 1'b0;
             if (i == long_num) begin
                 case(char_num)
                     1: $fwrite(fp,"%c",tmp_long[7:0]);
                     2: $fwrite(fp,"%c%c",tmp_long[15:8],tmp_long[7:0]);
                     3: $fwrite(fp,"%c%c%c",tmp_long[23:16],tmp_long[15:8],tmp_long[7:0]);
                     4: $fwrite(fp,"%c%c%c%c",tmp_long[31:24],tmp_long[23:16],tmp_long[15:8],tmp_long[7:0]);
                     5: $fwrite(fp,"%c%c%c%c%c",tmp_long[39:32],tmp_long[31:24],tmp_long[23:16],tmp_long[15:8],tmp_long[7:0]);
                     6: $fwrite(fp,"%c%c%c%c%c%c",tmp_long[47:40],tmp_long[39:32],tmp_long[31:24],tmp_long[23:16],tmp_long[15:8],tmp_long[7:0]);
                     7: $fwrite(fp,"%c%c%c%c%c%c%c",tmp_long[55:48],tmp_long[47:40],tmp_long[39:32],tmp_long[31:24],tmp_long[23:16],tmp_long[15:8],tmp_long[7:0]);
                     8: $fwrite(fp,"%c%c%c%c%c%c%c%c",tmp_long[63:56],tmp_long[55:48],tmp_long[47:40],tmp_long[39:32],tmp_long[31:24],tmp_long[23:16],tmp_long[15:8],tmp_long[7:0]);
                     default: ;
                 endcase
             end
             else begin
                 $fwrite(fp,"%c%c%c%c%c%c%c%c",tmp_long[63:56],tmp_long[55:48],tmp_long[47:40],tmp_long[39:32],tmp_long[31:24],tmp_long[23:16],tmp_long[15:8],tmp_long[7:0]);
             end
        end
    end
endtask;
//------------------------Read file------------------------ 
 
// Read data from file 
initial begin : read_input_bytes_file_process 
  integer fp; 
  integer ret; 
  integer factor; 
  reg [127 : 0] token; 
  reg [127 : 0] token_tmp; 
  //reg [input_bytes_c_bitwidth - 1 : 0] token_tmp; 
  reg [DATA_WIDTH - 1 : 0] tmp_cache_mem; 
  reg [ 8*5 : 1] str;
    reg [63:0] trans_depth;
  integer transaction_idx; 
  integer i; 
  transaction_idx = 0; 
  tmp_cache_mem [DATA_WIDTH - 1 : 0] = 0;
  count_seperate_factor_by_bitwidth (input_bytes_c_bitwidth , factor);
  fp = $fopen(`TV_IN_input_bytes ,"r"); 
  if(fp == 0) begin                               // Failed to open file 
      $display("Failed to open file \"%s\"!", `TV_IN_input_bytes); 
      $finish; 
  end 
  read_token(fp, token); 
  if (token != "[[[runtime]]]") begin             // Illegal format 
      $display("ERROR: Simulation using HLS TB failed.");
      $finish; 
  end 
  read_token(fp, token); 
  while (token != "[[[/runtime]]]") begin 
      if (token != "[[transaction]]") begin 
          $display("ERROR: Simulation using HLS TB failed.");
          $finish; 
      end 
      read_token(fp, token);                        // skip transaction number 
      @(posedge clk);
      # 0.2;
      while(AESL_ready_reg !== 1) begin
          @(posedge clk); 
          # 0.2;
      end
      for(i = 0; i < input_bytes_DEPTH; i = i + 1) begin 
          read_token(fp, token); 
          ret = $sscanf(token, "0x%x", token_tmp); 
          if (factor == 4) begin
              if (i%factor == 0) begin
                  tmp_cache_mem [7 : 0] = token_tmp;
              end
              if (i%factor == 1) begin
                  tmp_cache_mem [15 : 8] = token_tmp;
              end
              if (i%factor == 2) begin
                  tmp_cache_mem [23 : 16] = token_tmp;
              end
              if (i%factor == 3) begin
                  tmp_cache_mem [31 : 24] = token_tmp;
                  mem_input_bytes [i/factor] = tmp_cache_mem;
                  tmp_cache_mem [DATA_WIDTH - 1 : 0] = 0;
              end
          end
          if (factor == 2) begin
              if (i%factor == 0) begin
                  tmp_cache_mem [15 : 0] = token_tmp;
              end
              if (i%factor == 1) begin
                  tmp_cache_mem [31 : 16] = token_tmp;
                  mem_input_bytes [i/factor] = tmp_cache_mem;
                  tmp_cache_mem [DATA_WIDTH - 1: 0] = 0;
              end
          end
          if (factor == 1) begin
              mem_input_bytes [i] = token_tmp;
          end
      end 
      if (factor == 4) begin
          if (i%factor != 0) begin
              mem_input_bytes [i/factor] = tmp_cache_mem;
          end
      end
      if (factor == 2) begin
          if (i%factor != 0) begin
              mem_input_bytes [i/factor] = tmp_cache_mem;
          end
      end 
      read_token(fp, token); 
      if(token != "[[/transaction]]") begin 
          $display("ERROR: Simulation using HLS TB failed.");
          $finish; 
      end 
      read_token(fp, token); 
      transaction_idx = transaction_idx + 1; 
  end 
  $fclose(fp); 
end 
 
task write_binary_input_bytes;
    input integer fp;
    input reg[64-1:0] in;
    input integer in_bw;
    reg [63:0] tmp_long;
    reg[64-1:0] local_in;
    integer char_num;
    integer long_num;
    integer i;
    integer j;
    begin
        long_num = (in_bw + 63) / 64;
        char_num = ((in_bw - 1) % 64 + 7) / 8;
        for(i=long_num;i>0;i=i-1) begin
             local_in = in;
             tmp_long = local_in >> ((i-1)*64);
             for(j=0;j<64;j=j+1)
                 if (tmp_long[j] === 1'bx)
                     tmp_long[j] = 1'b0;
             if (i == long_num) begin
                 case(char_num)
                     1: $fwrite(fp,"%c",tmp_long[7:0]);
                     2: $fwrite(fp,"%c%c",tmp_long[15:8],tmp_long[7:0]);
                     3: $fwrite(fp,"%c%c%c",tmp_long[23:16],tmp_long[15:8],tmp_long[7:0]);
                     4: $fwrite(fp,"%c%c%c%c",tmp_long[31:24],tmp_long[23:16],tmp_long[15:8],tmp_long[7:0]);
                     5: $fwrite(fp,"%c%c%c%c%c",tmp_long[39:32],tmp_long[31:24],tmp_long[23:16],tmp_long[15:8],tmp_long[7:0]);
                     6: $fwrite(fp,"%c%c%c%c%c%c",tmp_long[47:40],tmp_long[39:32],tmp_long[31:24],tmp_long[23:16],tmp_long[15:8],tmp_long[7:0]);
                     7: $fwrite(fp,"%c%c%c%c%c%c%c",tmp_long[55:48],tmp_long[47:40],tmp_long[39:32],tmp_long[31:24],tmp_long[23:16],tmp_long[15:8],tmp_long[7:0]);
                     8: $fwrite(fp,"%c%c%c%c%c%c%c%c",tmp_long[63:56],tmp_long[55:48],tmp_long[47:40],tmp_long[39:32],tmp_long[31:24],tmp_long[23:16],tmp_long[15:8],tmp_long[7:0]);
                     default: ;
                 endcase
             end
             else begin
                 $fwrite(fp,"%c%c%c%c%c%c%c%c",tmp_long[63:56],tmp_long[55:48],tmp_long[47:40],tmp_long[39:32],tmp_long[31:24],tmp_long[23:16],tmp_long[15:8],tmp_long[7:0]);
             end
        end
    end
endtask;
//------------------------Read file------------------------ 
 
// Read data from file 
initial begin : read_output_bytes_file_process 
  integer fp; 
  integer ret; 
  integer factor; 
  reg [127 : 0] token; 
  reg [127 : 0] token_tmp; 
  //reg [output_bytes_c_bitwidth - 1 : 0] token_tmp; 
  reg [DATA_WIDTH - 1 : 0] tmp_cache_mem; 
  reg [ 8*5 : 1] str;
    reg [63:0] trans_depth;
  integer transaction_idx; 
  integer i; 
  transaction_idx = 0; 
  tmp_cache_mem [DATA_WIDTH - 1 : 0] = 0;
  count_seperate_factor_by_bitwidth (output_bytes_c_bitwidth , factor);
  fp = $fopen(`TV_IN_output_bytes ,"r"); 
  if(fp == 0) begin                               // Failed to open file 
      $display("Failed to open file \"%s\"!", `TV_IN_output_bytes); 
      $finish; 
  end 
  read_token(fp, token); 
  if (token != "[[[runtime]]]") begin             // Illegal format 
      $display("ERROR: Simulation using HLS TB failed.");
      $finish; 
  end 
  read_token(fp, token); 
  while (token != "[[[/runtime]]]") begin 
      if (token != "[[transaction]]") begin 
          $display("ERROR: Simulation using HLS TB failed.");
          $finish; 
      end 
      read_token(fp, token);                        // skip transaction number 
      @(posedge clk);
      # 0.2;
      while(AESL_ready_reg !== 1) begin
          @(posedge clk); 
          # 0.2;
      end
      for(i = 0; i < output_bytes_DEPTH; i = i + 1) begin 
          read_token(fp, token); 
          ret = $sscanf(token, "0x%x", token_tmp); 
          if (factor == 4) begin
              if (i%factor == 0) begin
                  tmp_cache_mem [7 : 0] = token_tmp;
              end
              if (i%factor == 1) begin
                  tmp_cache_mem [15 : 8] = token_tmp;
              end
              if (i%factor == 2) begin
                  tmp_cache_mem [23 : 16] = token_tmp;
              end
              if (i%factor == 3) begin
                  tmp_cache_mem [31 : 24] = token_tmp;
                  mem_output_bytes [i/factor] = tmp_cache_mem;
                  tmp_cache_mem [DATA_WIDTH - 1 : 0] = 0;
              end
          end
          if (factor == 2) begin
              if (i%factor == 0) begin
                  tmp_cache_mem [15 : 0] = token_tmp;
              end
              if (i%factor == 1) begin
                  tmp_cache_mem [31 : 16] = token_tmp;
                  mem_output_bytes [i/factor] = tmp_cache_mem;
                  tmp_cache_mem [DATA_WIDTH - 1: 0] = 0;
              end
          end
          if (factor == 1) begin
              mem_output_bytes [i] = token_tmp;
          end
      end 
      if (factor == 4) begin
          if (i%factor != 0) begin
              mem_output_bytes [i/factor] = tmp_cache_mem;
          end
      end
      if (factor == 2) begin
          if (i%factor != 0) begin
              mem_output_bytes [i/factor] = tmp_cache_mem;
          end
      end 
      read_token(fp, token); 
      if(token != "[[/transaction]]") begin 
          $display("ERROR: Simulation using HLS TB failed.");
          $finish; 
      end 
      read_token(fp, token); 
      transaction_idx = transaction_idx + 1; 
  end 
  $fclose(fp); 
end 
 
task write_binary_output_bytes;
    input integer fp;
    input reg[64-1:0] in;
    input integer in_bw;
    reg [63:0] tmp_long;
    reg[64-1:0] local_in;
    integer char_num;
    integer long_num;
    integer i;
    integer j;
    begin
        long_num = (in_bw + 63) / 64;
        char_num = ((in_bw - 1) % 64 + 7) / 8;
        for(i=long_num;i>0;i=i-1) begin
             local_in = in;
             tmp_long = local_in >> ((i-1)*64);
             for(j=0;j<64;j=j+1)
                 if (tmp_long[j] === 1'bx)
                     tmp_long[j] = 1'b0;
             if (i == long_num) begin
                 case(char_num)
                     1: $fwrite(fp,"%c",tmp_long[7:0]);
                     2: $fwrite(fp,"%c%c",tmp_long[15:8],tmp_long[7:0]);
                     3: $fwrite(fp,"%c%c%c",tmp_long[23:16],tmp_long[15:8],tmp_long[7:0]);
                     4: $fwrite(fp,"%c%c%c%c",tmp_long[31:24],tmp_long[23:16],tmp_long[15:8],tmp_long[7:0]);
                     5: $fwrite(fp,"%c%c%c%c%c",tmp_long[39:32],tmp_long[31:24],tmp_long[23:16],tmp_long[15:8],tmp_long[7:0]);
                     6: $fwrite(fp,"%c%c%c%c%c%c",tmp_long[47:40],tmp_long[39:32],tmp_long[31:24],tmp_long[23:16],tmp_long[15:8],tmp_long[7:0]);
                     7: $fwrite(fp,"%c%c%c%c%c%c%c",tmp_long[55:48],tmp_long[47:40],tmp_long[39:32],tmp_long[31:24],tmp_long[23:16],tmp_long[15:8],tmp_long[7:0]);
                     8: $fwrite(fp,"%c%c%c%c%c%c%c%c",tmp_long[63:56],tmp_long[55:48],tmp_long[47:40],tmp_long[39:32],tmp_long[31:24],tmp_long[23:16],tmp_long[15:8],tmp_long[7:0]);
                     default: ;
                 endcase
             end
             else begin
                 $fwrite(fp,"%c%c%c%c%c%c%c%c",tmp_long[63:56],tmp_long[55:48],tmp_long[47:40],tmp_long[39:32],tmp_long[31:24],tmp_long[23:16],tmp_long[15:8],tmp_long[7:0]);
             end
        end
    end
endtask;
task write_binary_status;
    input integer fp;
    input reg[64-1:0] in;
    input integer in_bw;
    reg [63:0] tmp_long;
    reg[64-1:0] local_in;
    integer char_num;
    integer long_num;
    integer i;
    integer j;
    begin
        long_num = (in_bw + 63) / 64;
        char_num = ((in_bw - 1) % 64 + 7) / 8;
        for(i=long_num;i>0;i=i-1) begin
             local_in = in;
             tmp_long = local_in >> ((i-1)*64);
             for(j=0;j<64;j=j+1)
                 if (tmp_long[j] === 1'bx)
                     tmp_long[j] = 1'b0;
             if (i == long_num) begin
                 case(char_num)
                     1: $fwrite(fp,"%c",tmp_long[7:0]);
                     2: $fwrite(fp,"%c%c",tmp_long[15:8],tmp_long[7:0]);
                     3: $fwrite(fp,"%c%c%c",tmp_long[23:16],tmp_long[15:8],tmp_long[7:0]);
                     4: $fwrite(fp,"%c%c%c%c",tmp_long[31:24],tmp_long[23:16],tmp_long[15:8],tmp_long[7:0]);
                     5: $fwrite(fp,"%c%c%c%c%c",tmp_long[39:32],tmp_long[31:24],tmp_long[23:16],tmp_long[15:8],tmp_long[7:0]);
                     6: $fwrite(fp,"%c%c%c%c%c%c",tmp_long[47:40],tmp_long[39:32],tmp_long[31:24],tmp_long[23:16],tmp_long[15:8],tmp_long[7:0]);
                     7: $fwrite(fp,"%c%c%c%c%c%c%c",tmp_long[55:48],tmp_long[47:40],tmp_long[39:32],tmp_long[31:24],tmp_long[23:16],tmp_long[15:8],tmp_long[7:0]);
                     8: $fwrite(fp,"%c%c%c%c%c%c%c%c",tmp_long[63:56],tmp_long[55:48],tmp_long[47:40],tmp_long[39:32],tmp_long[31:24],tmp_long[23:16],tmp_long[15:8],tmp_long[7:0]);
                     default: ;
                 endcase
             end
             else begin
                 $fwrite(fp,"%c%c%c%c%c%c%c%c",tmp_long[63:56],tmp_long[55:48],tmp_long[47:40],tmp_long[39:32],tmp_long[31:24],tmp_long[23:16],tmp_long[15:8],tmp_long[7:0]);
             end
        end
    end
endtask;
//------------------------Write file----------------------- 
 
// Write data to file 
 
initial begin : write_status_file_proc 
  integer fp; 
  integer factor; 
  integer transaction_idx; 
  reg [status_c_bitwidth - 1 : 0] tmp_cache_mem; 
  reg [ 100*8 : 1] str;
  reg [63:0] bin_data;
  integer i; 
  transaction_idx = 0; 
  count_seperate_factor_by_bitwidth (status_c_bitwidth , factor);
  while(1) begin 
      @(posedge clk);
      while (status_read_data_finish !== 1 || TRAN_control_transaction_done_in === 1) begin
          @(posedge clk);
      end
      # 0.1;
      fp = $fopen(`TV_OUT_status, "a"); 
      if(fp == 0) begin       // Failed to open file 
          $display("Failed to open file \"%s\"!", `TV_OUT_status); 
          $finish; 
      end 
      $fdisplay(fp, "[[transaction]] %d", transaction_idx);
      for (i = 0; i < (status_DEPTH - status_DEPTH % factor); i = i + 1) begin
          if (factor == 4) begin
              if (i%factor == 0) begin
                  tmp_cache_mem = mem_status[i/factor][7:0];
              end
              if (i%factor == 1) begin
                  tmp_cache_mem = mem_status[i/factor][15:8];
              end
              if (i%factor == 2) begin
                  tmp_cache_mem = mem_status[i/factor][23:16];
              end
              if (i%factor == 3) begin
                  tmp_cache_mem = mem_status[i/factor][31:24];
              end
              $fdisplay(fp,"0x%x",tmp_cache_mem);
          end
          if (factor == 2) begin
              if (i%factor == 0) begin
                  tmp_cache_mem = mem_status[i/factor][15:0];
              end
              if (i%factor == 1) begin
                  tmp_cache_mem = mem_status[i/factor][31:16];
              end
              $fdisplay(fp,"0x%x",tmp_cache_mem);
          end
          if (factor == 1) begin
              $fdisplay(fp,"0x%x",mem_status[i]);
          end
      end 
      if (factor == 4) begin
          if ((status_DEPTH - 1) % factor == 2) begin
              $fdisplay(fp,"0x%x",mem_status[status_DEPTH / factor][7:0]);
              $fdisplay(fp,"0x%x",mem_status[status_DEPTH / factor][15:8]);
              $fdisplay(fp,"0x%x",mem_status[status_DEPTH / factor][23:16]);
          end
          if ((status_DEPTH - 1) % factor == 1) begin
              $fdisplay(fp,"0x%x",mem_status[status_DEPTH / factor][7:0]);
              $fdisplay(fp,"0x%x",mem_status[status_DEPTH / factor][15:8]);
          end
          if ((status_DEPTH - 1) % factor == 0) begin
              $fdisplay(fp,"0x%x",mem_status[status_DEPTH / factor][7:0]);
          end
      end
      if (factor == 2) begin
          if ((status_DEPTH - 1) % factor == 0) begin
              $fdisplay(fp,"0x%x",mem_status[status_DEPTH / factor][15:0]);
          end
      end
      $fdisplay(fp, "[[/transaction]]");
      transaction_idx = transaction_idx + 1;
      $fclose(fp); 
      while (TRAN_control_start_in !== 1) begin
          @(posedge clk);
      end
  end 
end 
 
task write_binary_error_flags;
    input integer fp;
    input reg[64-1:0] in;
    input integer in_bw;
    reg [63:0] tmp_long;
    reg[64-1:0] local_in;
    integer char_num;
    integer long_num;
    integer i;
    integer j;
    begin
        long_num = (in_bw + 63) / 64;
        char_num = ((in_bw - 1) % 64 + 7) / 8;
        for(i=long_num;i>0;i=i-1) begin
             local_in = in;
             tmp_long = local_in >> ((i-1)*64);
             for(j=0;j<64;j=j+1)
                 if (tmp_long[j] === 1'bx)
                     tmp_long[j] = 1'b0;
             if (i == long_num) begin
                 case(char_num)
                     1: $fwrite(fp,"%c",tmp_long[7:0]);
                     2: $fwrite(fp,"%c%c",tmp_long[15:8],tmp_long[7:0]);
                     3: $fwrite(fp,"%c%c%c",tmp_long[23:16],tmp_long[15:8],tmp_long[7:0]);
                     4: $fwrite(fp,"%c%c%c%c",tmp_long[31:24],tmp_long[23:16],tmp_long[15:8],tmp_long[7:0]);
                     5: $fwrite(fp,"%c%c%c%c%c",tmp_long[39:32],tmp_long[31:24],tmp_long[23:16],tmp_long[15:8],tmp_long[7:0]);
                     6: $fwrite(fp,"%c%c%c%c%c%c",tmp_long[47:40],tmp_long[39:32],tmp_long[31:24],tmp_long[23:16],tmp_long[15:8],tmp_long[7:0]);
                     7: $fwrite(fp,"%c%c%c%c%c%c%c",tmp_long[55:48],tmp_long[47:40],tmp_long[39:32],tmp_long[31:24],tmp_long[23:16],tmp_long[15:8],tmp_long[7:0]);
                     8: $fwrite(fp,"%c%c%c%c%c%c%c%c",tmp_long[63:56],tmp_long[55:48],tmp_long[47:40],tmp_long[39:32],tmp_long[31:24],tmp_long[23:16],tmp_long[15:8],tmp_long[7:0]);
                     default: ;
                 endcase
             end
             else begin
                 $fwrite(fp,"%c%c%c%c%c%c%c%c",tmp_long[63:56],tmp_long[55:48],tmp_long[47:40],tmp_long[39:32],tmp_long[31:24],tmp_long[23:16],tmp_long[15:8],tmp_long[7:0]);
             end
        end
    end
endtask;
//------------------------Write file----------------------- 
 
// Write data to file 
 
initial begin : write_error_flags_file_proc 
  integer fp; 
  integer factor; 
  integer transaction_idx; 
  reg [error_flags_c_bitwidth - 1 : 0] tmp_cache_mem; 
  reg [ 100*8 : 1] str;
  reg [63:0] bin_data;
  integer i; 
  transaction_idx = 0; 
  count_seperate_factor_by_bitwidth (error_flags_c_bitwidth , factor);
  while(1) begin 
      @(posedge clk);
      while (error_flags_read_data_finish !== 1 || TRAN_control_transaction_done_in === 1) begin
          @(posedge clk);
      end
      # 0.1;
      fp = $fopen(`TV_OUT_error_flags, "a"); 
      if(fp == 0) begin       // Failed to open file 
          $display("Failed to open file \"%s\"!", `TV_OUT_error_flags); 
          $finish; 
      end 
      $fdisplay(fp, "[[transaction]] %d", transaction_idx);
      for (i = 0; i < (error_flags_DEPTH - error_flags_DEPTH % factor); i = i + 1) begin
          if (factor == 4) begin
              if (i%factor == 0) begin
                  tmp_cache_mem = mem_error_flags[i/factor][7:0];
              end
              if (i%factor == 1) begin
                  tmp_cache_mem = mem_error_flags[i/factor][15:8];
              end
              if (i%factor == 2) begin
                  tmp_cache_mem = mem_error_flags[i/factor][23:16];
              end
              if (i%factor == 3) begin
                  tmp_cache_mem = mem_error_flags[i/factor][31:24];
              end
              $fdisplay(fp,"0x%x",tmp_cache_mem);
          end
          if (factor == 2) begin
              if (i%factor == 0) begin
                  tmp_cache_mem = mem_error_flags[i/factor][15:0];
              end
              if (i%factor == 1) begin
                  tmp_cache_mem = mem_error_flags[i/factor][31:16];
              end
              $fdisplay(fp,"0x%x",tmp_cache_mem);
          end
          if (factor == 1) begin
              $fdisplay(fp,"0x%x",mem_error_flags[i]);
          end
      end 
      if (factor == 4) begin
          if ((error_flags_DEPTH - 1) % factor == 2) begin
              $fdisplay(fp,"0x%x",mem_error_flags[error_flags_DEPTH / factor][7:0]);
              $fdisplay(fp,"0x%x",mem_error_flags[error_flags_DEPTH / factor][15:8]);
              $fdisplay(fp,"0x%x",mem_error_flags[error_flags_DEPTH / factor][23:16]);
          end
          if ((error_flags_DEPTH - 1) % factor == 1) begin
              $fdisplay(fp,"0x%x",mem_error_flags[error_flags_DEPTH / factor][7:0]);
              $fdisplay(fp,"0x%x",mem_error_flags[error_flags_DEPTH / factor][15:8]);
          end
          if ((error_flags_DEPTH - 1) % factor == 0) begin
              $fdisplay(fp,"0x%x",mem_error_flags[error_flags_DEPTH / factor][7:0]);
          end
      end
      if (factor == 2) begin
          if ((error_flags_DEPTH - 1) % factor == 0) begin
              $fdisplay(fp,"0x%x",mem_error_flags[error_flags_DEPTH / factor][15:0]);
          end
      end
      $fdisplay(fp, "[[/transaction]]");
      transaction_idx = transaction_idx + 1;
      $fclose(fp); 
      while (TRAN_control_start_in !== 1) begin
          @(posedge clk);
      end
  end 
end 
 
task write_binary_cycle_count;
    input integer fp;
    input reg[64-1:0] in;
    input integer in_bw;
    reg [63:0] tmp_long;
    reg[64-1:0] local_in;
    integer char_num;
    integer long_num;
    integer i;
    integer j;
    begin
        long_num = (in_bw + 63) / 64;
        char_num = ((in_bw - 1) % 64 + 7) / 8;
        for(i=long_num;i>0;i=i-1) begin
             local_in = in;
             tmp_long = local_in >> ((i-1)*64);
             for(j=0;j<64;j=j+1)
                 if (tmp_long[j] === 1'bx)
                     tmp_long[j] = 1'b0;
             if (i == long_num) begin
                 case(char_num)
                     1: $fwrite(fp,"%c",tmp_long[7:0]);
                     2: $fwrite(fp,"%c%c",tmp_long[15:8],tmp_long[7:0]);
                     3: $fwrite(fp,"%c%c%c",tmp_long[23:16],tmp_long[15:8],tmp_long[7:0]);
                     4: $fwrite(fp,"%c%c%c%c",tmp_long[31:24],tmp_long[23:16],tmp_long[15:8],tmp_long[7:0]);
                     5: $fwrite(fp,"%c%c%c%c%c",tmp_long[39:32],tmp_long[31:24],tmp_long[23:16],tmp_long[15:8],tmp_long[7:0]);
                     6: $fwrite(fp,"%c%c%c%c%c%c",tmp_long[47:40],tmp_long[39:32],tmp_long[31:24],tmp_long[23:16],tmp_long[15:8],tmp_long[7:0]);
                     7: $fwrite(fp,"%c%c%c%c%c%c%c",tmp_long[55:48],tmp_long[47:40],tmp_long[39:32],tmp_long[31:24],tmp_long[23:16],tmp_long[15:8],tmp_long[7:0]);
                     8: $fwrite(fp,"%c%c%c%c%c%c%c%c",tmp_long[63:56],tmp_long[55:48],tmp_long[47:40],tmp_long[39:32],tmp_long[31:24],tmp_long[23:16],tmp_long[15:8],tmp_long[7:0]);
                     default: ;
                 endcase
             end
             else begin
                 $fwrite(fp,"%c%c%c%c%c%c%c%c",tmp_long[63:56],tmp_long[55:48],tmp_long[47:40],tmp_long[39:32],tmp_long[31:24],tmp_long[23:16],tmp_long[15:8],tmp_long[7:0]);
             end
        end
    end
endtask;
//------------------------Write file----------------------- 
 
// Write data to file 
 
initial begin : write_cycle_count_file_proc 
  integer fp; 
  integer factor; 
  integer transaction_idx; 
  reg [cycle_count_c_bitwidth - 1 : 0] tmp_cache_mem; 
  reg [ 100*8 : 1] str;
  reg [63:0] bin_data;
  integer i; 
  transaction_idx = 0; 
  count_seperate_factor_by_bitwidth (cycle_count_c_bitwidth , factor);
  while(1) begin 
      @(posedge clk);
      while (cycle_count_read_data_finish !== 1 || TRAN_control_transaction_done_in === 1) begin
          @(posedge clk);
      end
      # 0.1;
      fp = $fopen(`TV_OUT_cycle_count, "a"); 
      if(fp == 0) begin       // Failed to open file 
          $display("Failed to open file \"%s\"!", `TV_OUT_cycle_count); 
          $finish; 
      end 
      $fdisplay(fp, "[[transaction]] %d", transaction_idx);
      for (i = 0; i < (cycle_count_DEPTH - cycle_count_DEPTH % factor); i = i + 1) begin
          if (factor == 4) begin
              if (i%factor == 0) begin
                  tmp_cache_mem = mem_cycle_count[i/factor][7:0];
              end
              if (i%factor == 1) begin
                  tmp_cache_mem = mem_cycle_count[i/factor][15:8];
              end
              if (i%factor == 2) begin
                  tmp_cache_mem = mem_cycle_count[i/factor][23:16];
              end
              if (i%factor == 3) begin
                  tmp_cache_mem = mem_cycle_count[i/factor][31:24];
              end
              $fdisplay(fp,"0x%x",tmp_cache_mem);
          end
          if (factor == 2) begin
              if (i%factor == 0) begin
                  tmp_cache_mem = mem_cycle_count[i/factor][15:0];
              end
              if (i%factor == 1) begin
                  tmp_cache_mem = mem_cycle_count[i/factor][31:16];
              end
              $fdisplay(fp,"0x%x",tmp_cache_mem);
          end
          if (factor == 1) begin
              $fdisplay(fp,"0x%x",mem_cycle_count[i]);
          end
      end 
      if (factor == 4) begin
          if ((cycle_count_DEPTH - 1) % factor == 2) begin
              $fdisplay(fp,"0x%x",mem_cycle_count[cycle_count_DEPTH / factor][7:0]);
              $fdisplay(fp,"0x%x",mem_cycle_count[cycle_count_DEPTH / factor][15:8]);
              $fdisplay(fp,"0x%x",mem_cycle_count[cycle_count_DEPTH / factor][23:16]);
          end
          if ((cycle_count_DEPTH - 1) % factor == 1) begin
              $fdisplay(fp,"0x%x",mem_cycle_count[cycle_count_DEPTH / factor][7:0]);
              $fdisplay(fp,"0x%x",mem_cycle_count[cycle_count_DEPTH / factor][15:8]);
          end
          if ((cycle_count_DEPTH - 1) % factor == 0) begin
              $fdisplay(fp,"0x%x",mem_cycle_count[cycle_count_DEPTH / factor][7:0]);
          end
      end
      if (factor == 2) begin
          if ((cycle_count_DEPTH - 1) % factor == 0) begin
              $fdisplay(fp,"0x%x",mem_cycle_count[cycle_count_DEPTH / factor][15:0]);
          end
      end
      $fdisplay(fp, "[[/transaction]]");
      transaction_idx = transaction_idx + 1;
      $fclose(fp); 
      while (TRAN_control_start_in !== 1) begin
          @(posedge clk);
      end
  end 
end 
 
task write_binary_active_config_version;
    input integer fp;
    input reg[64-1:0] in;
    input integer in_bw;
    reg [63:0] tmp_long;
    reg[64-1:0] local_in;
    integer char_num;
    integer long_num;
    integer i;
    integer j;
    begin
        long_num = (in_bw + 63) / 64;
        char_num = ((in_bw - 1) % 64 + 7) / 8;
        for(i=long_num;i>0;i=i-1) begin
             local_in = in;
             tmp_long = local_in >> ((i-1)*64);
             for(j=0;j<64;j=j+1)
                 if (tmp_long[j] === 1'bx)
                     tmp_long[j] = 1'b0;
             if (i == long_num) begin
                 case(char_num)
                     1: $fwrite(fp,"%c",tmp_long[7:0]);
                     2: $fwrite(fp,"%c%c",tmp_long[15:8],tmp_long[7:0]);
                     3: $fwrite(fp,"%c%c%c",tmp_long[23:16],tmp_long[15:8],tmp_long[7:0]);
                     4: $fwrite(fp,"%c%c%c%c",tmp_long[31:24],tmp_long[23:16],tmp_long[15:8],tmp_long[7:0]);
                     5: $fwrite(fp,"%c%c%c%c%c",tmp_long[39:32],tmp_long[31:24],tmp_long[23:16],tmp_long[15:8],tmp_long[7:0]);
                     6: $fwrite(fp,"%c%c%c%c%c%c",tmp_long[47:40],tmp_long[39:32],tmp_long[31:24],tmp_long[23:16],tmp_long[15:8],tmp_long[7:0]);
                     7: $fwrite(fp,"%c%c%c%c%c%c%c",tmp_long[55:48],tmp_long[47:40],tmp_long[39:32],tmp_long[31:24],tmp_long[23:16],tmp_long[15:8],tmp_long[7:0]);
                     8: $fwrite(fp,"%c%c%c%c%c%c%c%c",tmp_long[63:56],tmp_long[55:48],tmp_long[47:40],tmp_long[39:32],tmp_long[31:24],tmp_long[23:16],tmp_long[15:8],tmp_long[7:0]);
                     default: ;
                 endcase
             end
             else begin
                 $fwrite(fp,"%c%c%c%c%c%c%c%c",tmp_long[63:56],tmp_long[55:48],tmp_long[47:40],tmp_long[39:32],tmp_long[31:24],tmp_long[23:16],tmp_long[15:8],tmp_long[7:0]);
             end
        end
    end
endtask;
//------------------------Write file----------------------- 
 
// Write data to file 
 
initial begin : write_active_config_version_file_proc 
  integer fp; 
  integer factor; 
  integer transaction_idx; 
  reg [active_config_version_c_bitwidth - 1 : 0] tmp_cache_mem; 
  reg [ 100*8 : 1] str;
  reg [63:0] bin_data;
  integer i; 
  transaction_idx = 0; 
  count_seperate_factor_by_bitwidth (active_config_version_c_bitwidth , factor);
  while(1) begin 
      @(posedge clk);
      while (active_config_version_read_data_finish !== 1 || TRAN_control_transaction_done_in === 1) begin
          @(posedge clk);
      end
      # 0.1;
      fp = $fopen(`TV_OUT_active_config_version, "a"); 
      if(fp == 0) begin       // Failed to open file 
          $display("Failed to open file \"%s\"!", `TV_OUT_active_config_version); 
          $finish; 
      end 
      $fdisplay(fp, "[[transaction]] %d", transaction_idx);
      for (i = 0; i < (active_config_version_DEPTH - active_config_version_DEPTH % factor); i = i + 1) begin
          if (factor == 4) begin
              if (i%factor == 0) begin
                  tmp_cache_mem = mem_active_config_version[i/factor][7:0];
              end
              if (i%factor == 1) begin
                  tmp_cache_mem = mem_active_config_version[i/factor][15:8];
              end
              if (i%factor == 2) begin
                  tmp_cache_mem = mem_active_config_version[i/factor][23:16];
              end
              if (i%factor == 3) begin
                  tmp_cache_mem = mem_active_config_version[i/factor][31:24];
              end
              $fdisplay(fp,"0x%x",tmp_cache_mem);
          end
          if (factor == 2) begin
              if (i%factor == 0) begin
                  tmp_cache_mem = mem_active_config_version[i/factor][15:0];
              end
              if (i%factor == 1) begin
                  tmp_cache_mem = mem_active_config_version[i/factor][31:16];
              end
              $fdisplay(fp,"0x%x",tmp_cache_mem);
          end
          if (factor == 1) begin
              $fdisplay(fp,"0x%x",mem_active_config_version[i]);
          end
      end 
      if (factor == 4) begin
          if ((active_config_version_DEPTH - 1) % factor == 2) begin
              $fdisplay(fp,"0x%x",mem_active_config_version[active_config_version_DEPTH / factor][7:0]);
              $fdisplay(fp,"0x%x",mem_active_config_version[active_config_version_DEPTH / factor][15:8]);
              $fdisplay(fp,"0x%x",mem_active_config_version[active_config_version_DEPTH / factor][23:16]);
          end
          if ((active_config_version_DEPTH - 1) % factor == 1) begin
              $fdisplay(fp,"0x%x",mem_active_config_version[active_config_version_DEPTH / factor][7:0]);
              $fdisplay(fp,"0x%x",mem_active_config_version[active_config_version_DEPTH / factor][15:8]);
          end
          if ((active_config_version_DEPTH - 1) % factor == 0) begin
              $fdisplay(fp,"0x%x",mem_active_config_version[active_config_version_DEPTH / factor][7:0]);
          end
      end
      if (factor == 2) begin
          if ((active_config_version_DEPTH - 1) % factor == 0) begin
              $fdisplay(fp,"0x%x",mem_active_config_version[active_config_version_DEPTH / factor][15:0]);
          end
      end
      $fdisplay(fp, "[[/transaction]]");
      transaction_idx = transaction_idx + 1;
      $fclose(fp); 
      while (TRAN_control_start_in !== 1) begin
          @(posedge clk);
      end
  end 
end 
 
task write_binary_hw_version;
    input integer fp;
    input reg[64-1:0] in;
    input integer in_bw;
    reg [63:0] tmp_long;
    reg[64-1:0] local_in;
    integer char_num;
    integer long_num;
    integer i;
    integer j;
    begin
        long_num = (in_bw + 63) / 64;
        char_num = ((in_bw - 1) % 64 + 7) / 8;
        for(i=long_num;i>0;i=i-1) begin
             local_in = in;
             tmp_long = local_in >> ((i-1)*64);
             for(j=0;j<64;j=j+1)
                 if (tmp_long[j] === 1'bx)
                     tmp_long[j] = 1'b0;
             if (i == long_num) begin
                 case(char_num)
                     1: $fwrite(fp,"%c",tmp_long[7:0]);
                     2: $fwrite(fp,"%c%c",tmp_long[15:8],tmp_long[7:0]);
                     3: $fwrite(fp,"%c%c%c",tmp_long[23:16],tmp_long[15:8],tmp_long[7:0]);
                     4: $fwrite(fp,"%c%c%c%c",tmp_long[31:24],tmp_long[23:16],tmp_long[15:8],tmp_long[7:0]);
                     5: $fwrite(fp,"%c%c%c%c%c",tmp_long[39:32],tmp_long[31:24],tmp_long[23:16],tmp_long[15:8],tmp_long[7:0]);
                     6: $fwrite(fp,"%c%c%c%c%c%c",tmp_long[47:40],tmp_long[39:32],tmp_long[31:24],tmp_long[23:16],tmp_long[15:8],tmp_long[7:0]);
                     7: $fwrite(fp,"%c%c%c%c%c%c%c",tmp_long[55:48],tmp_long[47:40],tmp_long[39:32],tmp_long[31:24],tmp_long[23:16],tmp_long[15:8],tmp_long[7:0]);
                     8: $fwrite(fp,"%c%c%c%c%c%c%c%c",tmp_long[63:56],tmp_long[55:48],tmp_long[47:40],tmp_long[39:32],tmp_long[31:24],tmp_long[23:16],tmp_long[15:8],tmp_long[7:0]);
                     default: ;
                 endcase
             end
             else begin
                 $fwrite(fp,"%c%c%c%c%c%c%c%c",tmp_long[63:56],tmp_long[55:48],tmp_long[47:40],tmp_long[39:32],tmp_long[31:24],tmp_long[23:16],tmp_long[15:8],tmp_long[7:0]);
             end
        end
    end
endtask;
//------------------------Write file----------------------- 
 
// Write data to file 
 
initial begin : write_hw_version_file_proc 
  integer fp; 
  integer factor; 
  integer transaction_idx; 
  reg [hw_version_c_bitwidth - 1 : 0] tmp_cache_mem; 
  reg [ 100*8 : 1] str;
  reg [63:0] bin_data;
  integer i; 
  transaction_idx = 0; 
  count_seperate_factor_by_bitwidth (hw_version_c_bitwidth , factor);
  while(1) begin 
      @(posedge clk);
      while (hw_version_read_data_finish !== 1 || TRAN_control_transaction_done_in === 1) begin
          @(posedge clk);
      end
      # 0.1;
      fp = $fopen(`TV_OUT_hw_version, "a"); 
      if(fp == 0) begin       // Failed to open file 
          $display("Failed to open file \"%s\"!", `TV_OUT_hw_version); 
          $finish; 
      end 
      $fdisplay(fp, "[[transaction]] %d", transaction_idx);
      for (i = 0; i < (hw_version_DEPTH - hw_version_DEPTH % factor); i = i + 1) begin
          if (factor == 4) begin
              if (i%factor == 0) begin
                  tmp_cache_mem = mem_hw_version[i/factor][7:0];
              end
              if (i%factor == 1) begin
                  tmp_cache_mem = mem_hw_version[i/factor][15:8];
              end
              if (i%factor == 2) begin
                  tmp_cache_mem = mem_hw_version[i/factor][23:16];
              end
              if (i%factor == 3) begin
                  tmp_cache_mem = mem_hw_version[i/factor][31:24];
              end
              $fdisplay(fp,"0x%x",tmp_cache_mem);
          end
          if (factor == 2) begin
              if (i%factor == 0) begin
                  tmp_cache_mem = mem_hw_version[i/factor][15:0];
              end
              if (i%factor == 1) begin
                  tmp_cache_mem = mem_hw_version[i/factor][31:16];
              end
              $fdisplay(fp,"0x%x",tmp_cache_mem);
          end
          if (factor == 1) begin
              $fdisplay(fp,"0x%x",mem_hw_version[i]);
          end
      end 
      if (factor == 4) begin
          if ((hw_version_DEPTH - 1) % factor == 2) begin
              $fdisplay(fp,"0x%x",mem_hw_version[hw_version_DEPTH / factor][7:0]);
              $fdisplay(fp,"0x%x",mem_hw_version[hw_version_DEPTH / factor][15:8]);
              $fdisplay(fp,"0x%x",mem_hw_version[hw_version_DEPTH / factor][23:16]);
          end
          if ((hw_version_DEPTH - 1) % factor == 1) begin
              $fdisplay(fp,"0x%x",mem_hw_version[hw_version_DEPTH / factor][7:0]);
              $fdisplay(fp,"0x%x",mem_hw_version[hw_version_DEPTH / factor][15:8]);
          end
          if ((hw_version_DEPTH - 1) % factor == 0) begin
              $fdisplay(fp,"0x%x",mem_hw_version[hw_version_DEPTH / factor][7:0]);
          end
      end
      if (factor == 2) begin
          if ((hw_version_DEPTH - 1) % factor == 0) begin
              $fdisplay(fp,"0x%x",mem_hw_version[hw_version_DEPTH / factor][15:0]);
          end
      end
      $fdisplay(fp, "[[/transaction]]");
      transaction_idx = transaction_idx + 1;
      $fclose(fp); 
      while (TRAN_control_start_in !== 1) begin
          @(posedge clk);
      end
  end 
end 
 
endmodule
