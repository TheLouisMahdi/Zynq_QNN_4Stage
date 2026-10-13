-- ==============================================================
-- Vitis HLS - High-Level Synthesis from C, C++ and OpenCL v2023.2 (64-bit)
-- Tool Version Limit: 2023.10
-- Copyright 1986-2022 Xilinx, Inc. All Rights Reserved.
-- Copyright 2022-2023 Advanced Micro Devices, Inc. All Rights Reserved.
-- 
-- ==============================================================
library IEEE;
use IEEE.STD_LOGIC_1164.all;
use IEEE.NUMERIC_STD.all;

entity qnn_accel_control_s_axi is
generic (
    C_S_AXI_ADDR_WIDTH    : INTEGER := 8;
    C_S_AXI_DATA_WIDTH    : INTEGER := 32);
port (
    ACLK                  :in   STD_LOGIC;
    ARESET                :in   STD_LOGIC;
    ACLK_EN               :in   STD_LOGIC;
    AWADDR                :in   STD_LOGIC_VECTOR(C_S_AXI_ADDR_WIDTH-1 downto 0);
    AWVALID               :in   STD_LOGIC;
    AWREADY               :out  STD_LOGIC;
    WDATA                 :in   STD_LOGIC_VECTOR(C_S_AXI_DATA_WIDTH-1 downto 0);
    WSTRB                 :in   STD_LOGIC_VECTOR(C_S_AXI_DATA_WIDTH/8-1 downto 0);
    WVALID                :in   STD_LOGIC;
    WREADY                :out  STD_LOGIC;
    BRESP                 :out  STD_LOGIC_VECTOR(1 downto 0);
    BVALID                :out  STD_LOGIC;
    BREADY                :in   STD_LOGIC;
    ARADDR                :in   STD_LOGIC_VECTOR(C_S_AXI_ADDR_WIDTH-1 downto 0);
    ARVALID               :in   STD_LOGIC;
    ARREADY               :out  STD_LOGIC;
    RDATA                 :out  STD_LOGIC_VECTOR(C_S_AXI_DATA_WIDTH-1 downto 0);
    RRESP                 :out  STD_LOGIC_VECTOR(1 downto 0);
    RVALID                :out  STD_LOGIC;
    RREADY                :in   STD_LOGIC;
    interrupt             :out  STD_LOGIC;
    command               :out  STD_LOGIC_VECTOR(31 downto 0);
    job_id                :out  STD_LOGIC_VECTOR(63 downto 0);
    config_version        :out  STD_LOGIC_VECTOR(31 downto 0);
    input_bytes           :out  STD_LOGIC_VECTOR(31 downto 0);
    output_bytes          :out  STD_LOGIC_VECTOR(31 downto 0);
    status                :in   STD_LOGIC_VECTOR(31 downto 0);
    status_ap_vld         :in   STD_LOGIC;
    error_flags           :in   STD_LOGIC_VECTOR(31 downto 0);
    error_flags_ap_vld    :in   STD_LOGIC;
    cycle_count           :in   STD_LOGIC_VECTOR(31 downto 0);
    cycle_count_ap_vld    :in   STD_LOGIC;
    active_config_version :in   STD_LOGIC_VECTOR(31 downto 0);
    active_config_version_ap_vld :in   STD_LOGIC;
    hw_version            :in   STD_LOGIC_VECTOR(31 downto 0);
    hw_version_ap_vld     :in   STD_LOGIC;
    ap_start              :out  STD_LOGIC;
    ap_done               :in   STD_LOGIC;
    ap_ready              :in   STD_LOGIC;
    ap_idle               :in   STD_LOGIC
);
end entity qnn_accel_control_s_axi;

-- ------------------------Address Info-------------------
-- Protocol Used: ap_ctrl_hs
--
-- 0x00 : Control signals
--        bit 0  - ap_start (Read/Write/COH)
--        bit 1  - ap_done (Read/COR)
--        bit 2  - ap_idle (Read)
--        bit 3  - ap_ready (Read/COR)
--        bit 7  - auto_restart (Read/Write)
--        bit 9  - interrupt (Read)
--        others - reserved
-- 0x04 : Global Interrupt Enable Register
--        bit 0  - Global Interrupt Enable (Read/Write)
--        others - reserved
-- 0x08 : IP Interrupt Enable Register (Read/Write)
--        bit 0 - enable ap_done interrupt (Read/Write)
--        bit 1 - enable ap_ready interrupt (Read/Write)
--        others - reserved
-- 0x0c : IP Interrupt Status Register (Read/TOW)
--        bit 0 - ap_done (Read/TOW)
--        bit 1 - ap_ready (Read/TOW)
--        others - reserved
-- 0x10 : Data signal of command
--        bit 31~0 - command[31:0] (Read/Write)
-- 0x14 : reserved
-- 0x18 : Data signal of job_id
--        bit 31~0 - job_id[31:0] (Read/Write)
-- 0x1c : Data signal of job_id
--        bit 31~0 - job_id[63:32] (Read/Write)
-- 0x20 : reserved
-- 0x24 : Data signal of config_version
--        bit 31~0 - config_version[31:0] (Read/Write)
-- 0x28 : reserved
-- 0x2c : Data signal of input_bytes
--        bit 31~0 - input_bytes[31:0] (Read/Write)
-- 0x30 : reserved
-- 0x34 : Data signal of output_bytes
--        bit 31~0 - output_bytes[31:0] (Read/Write)
-- 0x38 : reserved
-- 0x3c : Data signal of status
--        bit 31~0 - status[31:0] (Read)
-- 0x40 : Control signal of status
--        bit 0  - status_ap_vld (Read/COR)
--        others - reserved
-- 0x4c : Data signal of error_flags
--        bit 31~0 - error_flags[31:0] (Read)
-- 0x50 : Control signal of error_flags
--        bit 0  - error_flags_ap_vld (Read/COR)
--        others - reserved
-- 0x5c : Data signal of cycle_count
--        bit 31~0 - cycle_count[31:0] (Read)
-- 0x60 : Control signal of cycle_count
--        bit 0  - cycle_count_ap_vld (Read/COR)
--        others - reserved
-- 0x6c : Data signal of active_config_version
--        bit 31~0 - active_config_version[31:0] (Read)
-- 0x70 : Control signal of active_config_version
--        bit 0  - active_config_version_ap_vld (Read/COR)
--        others - reserved
-- 0x7c : Data signal of hw_version
--        bit 31~0 - hw_version[31:0] (Read)
-- 0x80 : Control signal of hw_version
--        bit 0  - hw_version_ap_vld (Read/COR)
--        others - reserved
-- (SC = Self Clear, COR = Clear on Read, TOW = Toggle on Write, COH = Clear on Handshake)

architecture behave of qnn_accel_control_s_axi is
    type states is (wridle, wrdata, wrresp, wrreset, rdidle, rddata, rdreset);  -- read and write fsm states
    signal wstate  : states := wrreset;
    signal rstate  : states := rdreset;
    signal wnext, rnext: states;
    constant ADDR_AP_CTRL                      : INTEGER := 16#00#;
    constant ADDR_GIE                          : INTEGER := 16#04#;
    constant ADDR_IER                          : INTEGER := 16#08#;
    constant ADDR_ISR                          : INTEGER := 16#0c#;
    constant ADDR_COMMAND_DATA_0               : INTEGER := 16#10#;
    constant ADDR_COMMAND_CTRL                 : INTEGER := 16#14#;
    constant ADDR_JOB_ID_DATA_0                : INTEGER := 16#18#;
    constant ADDR_JOB_ID_DATA_1                : INTEGER := 16#1c#;
    constant ADDR_JOB_ID_CTRL                  : INTEGER := 16#20#;
    constant ADDR_CONFIG_VERSION_DATA_0        : INTEGER := 16#24#;
    constant ADDR_CONFIG_VERSION_CTRL          : INTEGER := 16#28#;
    constant ADDR_INPUT_BYTES_DATA_0           : INTEGER := 16#2c#;
    constant ADDR_INPUT_BYTES_CTRL             : INTEGER := 16#30#;
    constant ADDR_OUTPUT_BYTES_DATA_0          : INTEGER := 16#34#;
    constant ADDR_OUTPUT_BYTES_CTRL            : INTEGER := 16#38#;
    constant ADDR_STATUS_DATA_0                : INTEGER := 16#3c#;
    constant ADDR_STATUS_CTRL                  : INTEGER := 16#40#;
    constant ADDR_ERROR_FLAGS_DATA_0           : INTEGER := 16#4c#;
    constant ADDR_ERROR_FLAGS_CTRL             : INTEGER := 16#50#;
    constant ADDR_CYCLE_COUNT_DATA_0           : INTEGER := 16#5c#;
    constant ADDR_CYCLE_COUNT_CTRL             : INTEGER := 16#60#;
    constant ADDR_ACTIVE_CONFIG_VERSION_DATA_0 : INTEGER := 16#6c#;
    constant ADDR_ACTIVE_CONFIG_VERSION_CTRL   : INTEGER := 16#70#;
    constant ADDR_HW_VERSION_DATA_0            : INTEGER := 16#7c#;
    constant ADDR_HW_VERSION_CTRL              : INTEGER := 16#80#;
    constant ADDR_BITS         : INTEGER := 8;

    signal waddr               : UNSIGNED(ADDR_BITS-1 downto 0);
    signal wmask               : UNSIGNED(C_S_AXI_DATA_WIDTH-1 downto 0);
    signal aw_hs               : STD_LOGIC;
    signal w_hs                : STD_LOGIC;
    signal rdata_data          : UNSIGNED(C_S_AXI_DATA_WIDTH-1 downto 0);
    signal ar_hs               : STD_LOGIC;
    signal raddr               : UNSIGNED(ADDR_BITS-1 downto 0);
    signal AWREADY_t           : STD_LOGIC;
    signal WREADY_t            : STD_LOGIC;
    signal ARREADY_t           : STD_LOGIC;
    signal RVALID_t            : STD_LOGIC;
    -- internal registers
    signal int_ap_idle         : STD_LOGIC := '0';
    signal int_ap_ready        : STD_LOGIC := '0';
    signal task_ap_ready       : STD_LOGIC;
    signal int_ap_done         : STD_LOGIC := '0';
    signal task_ap_done        : STD_LOGIC;
    signal int_task_ap_done    : STD_LOGIC := '0';
    signal int_ap_start        : STD_LOGIC := '0';
    signal int_interrupt       : STD_LOGIC := '0';
    signal int_auto_restart    : STD_LOGIC := '0';
    signal auto_restart_status : STD_LOGIC := '0';
    signal auto_restart_done   : STD_LOGIC;
    signal int_gie             : STD_LOGIC := '0';
    signal int_ier             : UNSIGNED(1 downto 0) := (others => '0');
    signal int_isr             : UNSIGNED(1 downto 0) := (others => '0');
    signal int_command         : UNSIGNED(31 downto 0) := (others => '0');
    signal int_job_id          : UNSIGNED(63 downto 0) := (others => '0');
    signal int_config_version  : UNSIGNED(31 downto 0) := (others => '0');
    signal int_input_bytes     : UNSIGNED(31 downto 0) := (others => '0');
    signal int_output_bytes    : UNSIGNED(31 downto 0) := (others => '0');
    signal int_status_ap_vld   : STD_LOGIC;
    signal int_status          : UNSIGNED(31 downto 0) := (others => '0');
    signal int_error_flags_ap_vld : STD_LOGIC;
    signal int_error_flags     : UNSIGNED(31 downto 0) := (others => '0');
    signal int_cycle_count_ap_vld : STD_LOGIC;
    signal int_cycle_count     : UNSIGNED(31 downto 0) := (others => '0');
    signal int_active_config_version_ap_vld : STD_LOGIC;
    signal int_active_config_version : UNSIGNED(31 downto 0) := (others => '0');
    signal int_hw_version_ap_vld : STD_LOGIC;
    signal int_hw_version      : UNSIGNED(31 downto 0) := (others => '0');


begin
-- ----------------------- Instantiation------------------


-- ----------------------- AXI WRITE ---------------------
    AWREADY_t <=  '1' when wstate = wridle else '0';
    AWREADY   <=  AWREADY_t;
    WREADY_t  <=  '1' when wstate = wrdata else '0';
    WREADY    <=  WREADY_t;
    BRESP     <=  "00";  -- OKAY
    BVALID    <=  '1' when wstate = wrresp else '0';
    wmask     <=  (31 downto 24 => WSTRB(3), 23 downto 16 => WSTRB(2), 15 downto 8 => WSTRB(1), 7 downto 0 => WSTRB(0));
    aw_hs     <=  AWVALID and AWREADY_t;
    w_hs      <=  WVALID and WREADY_t;

    -- write FSM
    process (ACLK)
    begin
        if (ACLK'event and ACLK = '1') then
            if (ARESET = '1') then
                wstate <= wrreset;
            elsif (ACLK_EN = '1') then
                wstate <= wnext;
            end if;
        end if;
    end process;

    process (wstate, AWVALID, WVALID, BREADY)
    begin
        case (wstate) is
        when wridle =>
            if (AWVALID = '1') then
                wnext <= wrdata;
            else
                wnext <= wridle;
            end if;
        when wrdata =>
            if (WVALID = '1') then
                wnext <= wrresp;
            else
                wnext <= wrdata;
            end if;
        when wrresp =>
            if (BREADY = '1') then
                wnext <= wridle;
            else
                wnext <= wrresp;
            end if;
        when others =>
            wnext <= wridle;
        end case;
    end process;

    waddr_proc : process (ACLK)
    begin
        if (ACLK'event and ACLK = '1') then
            if (ACLK_EN = '1') then
                if (aw_hs = '1') then
                    waddr <= UNSIGNED(AWADDR(ADDR_BITS-1 downto 0));
                end if;
            end if;
        end if;
    end process;

-- ----------------------- AXI READ ----------------------
    ARREADY_t <= '1' when (rstate = rdidle) else '0';
    ARREADY <= ARREADY_t;
    RDATA   <= STD_LOGIC_VECTOR(rdata_data);
    RRESP   <= "00";  -- OKAY
    RVALID_t  <= '1' when (rstate = rddata) else '0';
    RVALID    <= RVALID_t;
    ar_hs   <= ARVALID and ARREADY_t;
    raddr   <= UNSIGNED(ARADDR(ADDR_BITS-1 downto 0));

    -- read FSM
    process (ACLK)
    begin
        if (ACLK'event and ACLK = '1') then
            if (ARESET = '1') then
                rstate <= rdreset;
            elsif (ACLK_EN = '1') then
                rstate <= rnext;
            end if;
        end if;
    end process;

    process (rstate, ARVALID, RREADY, RVALID_t)
    begin
        case (rstate) is
        when rdidle =>
            if (ARVALID = '1') then
                rnext <= rddata;
            else
                rnext <= rdidle;
            end if;
        when rddata =>
            if (RREADY = '1' and RVALID_t = '1') then
                rnext <= rdidle;
            else
                rnext <= rddata;
            end if;
        when others =>
            rnext <= rdidle;
        end case;
    end process;

    rdata_proc : process (ACLK)
    begin
        if (ACLK'event and ACLK = '1') then
            if (ACLK_EN = '1') then
                if (ar_hs = '1') then
                    rdata_data <= (others => '0');
                    case (TO_INTEGER(raddr)) is
                    when ADDR_AP_CTRL =>
                        rdata_data(9) <= int_interrupt;
                        rdata_data(7) <= int_auto_restart;
                        rdata_data(3) <= int_ap_ready;
                        rdata_data(2) <= int_ap_idle;
                        rdata_data(1) <= int_task_ap_done;
                        rdata_data(0) <= int_ap_start;
                    when ADDR_GIE =>
                        rdata_data(0) <= int_gie;
                    when ADDR_IER =>
                        rdata_data(1 downto 0) <= int_ier;
                    when ADDR_ISR =>
                        rdata_data(1 downto 0) <= int_isr;
                    when ADDR_COMMAND_DATA_0 =>
                        rdata_data <= RESIZE(int_command(31 downto 0), 32);
                    when ADDR_JOB_ID_DATA_0 =>
                        rdata_data <= RESIZE(int_job_id(31 downto 0), 32);
                    when ADDR_JOB_ID_DATA_1 =>
                        rdata_data <= RESIZE(int_job_id(63 downto 32), 32);
                    when ADDR_CONFIG_VERSION_DATA_0 =>
                        rdata_data <= RESIZE(int_config_version(31 downto 0), 32);
                    when ADDR_INPUT_BYTES_DATA_0 =>
                        rdata_data <= RESIZE(int_input_bytes(31 downto 0), 32);
                    when ADDR_OUTPUT_BYTES_DATA_0 =>
                        rdata_data <= RESIZE(int_output_bytes(31 downto 0), 32);
                    when ADDR_STATUS_DATA_0 =>
                        rdata_data <= RESIZE(int_status(31 downto 0), 32);
                    when ADDR_STATUS_CTRL =>
                        rdata_data(0) <= int_status_ap_vld;
                    when ADDR_ERROR_FLAGS_DATA_0 =>
                        rdata_data <= RESIZE(int_error_flags(31 downto 0), 32);
                    when ADDR_ERROR_FLAGS_CTRL =>
                        rdata_data(0) <= int_error_flags_ap_vld;
                    when ADDR_CYCLE_COUNT_DATA_0 =>
                        rdata_data <= RESIZE(int_cycle_count(31 downto 0), 32);
                    when ADDR_CYCLE_COUNT_CTRL =>
                        rdata_data(0) <= int_cycle_count_ap_vld;
                    when ADDR_ACTIVE_CONFIG_VERSION_DATA_0 =>
                        rdata_data <= RESIZE(int_active_config_version(31 downto 0), 32);
                    when ADDR_ACTIVE_CONFIG_VERSION_CTRL =>
                        rdata_data(0) <= int_active_config_version_ap_vld;
                    when ADDR_HW_VERSION_DATA_0 =>
                        rdata_data <= RESIZE(int_hw_version(31 downto 0), 32);
                    when ADDR_HW_VERSION_CTRL =>
                        rdata_data(0) <= int_hw_version_ap_vld;
                    when others =>
                        NULL;
                    end case;
                end if;
            end if;
        end if;
    end process;

-- ----------------------- Register logic ----------------
    interrupt            <= int_interrupt;
    ap_start             <= int_ap_start;
    task_ap_done         <= (ap_done and not auto_restart_status) or auto_restart_done;
    task_ap_ready        <= ap_ready and not int_auto_restart;
    auto_restart_done    <= auto_restart_status and (ap_idle and not int_ap_idle);
    command              <= STD_LOGIC_VECTOR(int_command);
    job_id               <= STD_LOGIC_VECTOR(int_job_id);
    config_version       <= STD_LOGIC_VECTOR(int_config_version);
    input_bytes          <= STD_LOGIC_VECTOR(int_input_bytes);
    output_bytes         <= STD_LOGIC_VECTOR(int_output_bytes);

    process (ACLK)
    begin
        if (ACLK'event and ACLK = '1') then
            if (ARESET = '1') then
                int_interrupt <= '0';
            elsif (ACLK_EN = '1') then
                if (int_gie = '1' and (int_isr(0) or int_isr(1)) = '1') then
                    int_interrupt <= '1';
                else
                    int_interrupt <= '0';
                end if;
            end if;
        end if;
    end process;

    process (ACLK)
    begin
        if (ACLK'event and ACLK = '1') then
            if (ARESET = '1') then
                int_ap_start <= '0';
            elsif (ACLK_EN = '1') then
                if (w_hs = '1' and waddr = ADDR_AP_CTRL and WSTRB(0) = '1' and WDATA(0) = '1') then
                    int_ap_start <= '1';
                elsif (ap_ready = '1') then
                    int_ap_start <= int_auto_restart; -- clear on handshake/auto restart
                end if;
            end if;
        end if;
    end process;

    process (ACLK)
    begin
        if (ACLK'event and ACLK = '1') then
            if (ARESET = '1') then
                int_ap_done <= '0';
            elsif (ACLK_EN = '1') then
                if (true) then
                    int_ap_done <= ap_done;
                end if;
            end if;
        end if;
    end process;

    process (ACLK)
    begin
        if (ACLK'event and ACLK = '1') then
            if (ARESET = '1') then
                int_task_ap_done <= '0';
            elsif (ACLK_EN = '1') then
                if (task_ap_done = '1') then
                    int_task_ap_done <= '1';
                elsif (ar_hs = '1' and raddr = ADDR_AP_CTRL) then
                    int_task_ap_done <= '0'; -- clear on read
                end if;
            end if;
        end if;
    end process;

    process (ACLK)
    begin
        if (ACLK'event and ACLK = '1') then
            if (ARESET = '1') then
                int_ap_idle <= '0';
            elsif (ACLK_EN = '1') then
                if (true) then
                    int_ap_idle <= ap_idle;
                end if;
            end if;
        end if;
    end process;

    process (ACLK)
    begin
        if (ACLK'event and ACLK = '1') then
            if (ARESET = '1') then
                int_ap_ready <= '0';
            elsif (ACLK_EN = '1') then
                if (task_ap_ready = '1') then
                    int_ap_ready <= '1';
                elsif (ar_hs = '1' and raddr = ADDR_AP_CTRL) then
                    int_ap_ready <= '0';
                end if;
            end if;
        end if;
    end process;

    process (ACLK)
    begin
        if (ACLK'event and ACLK = '1') then
            if (ARESET = '1') then
                int_auto_restart <= '0';
            elsif (ACLK_EN = '1') then
                if (w_hs = '1' and waddr = ADDR_AP_CTRL and WSTRB(0) = '1') then
                    int_auto_restart <= WDATA(7);
                end if;
            end if;
        end if;
    end process;

    process (ACLK)
    begin
        if (ACLK'event and ACLK = '1') then
            if (ARESET = '1') then
                auto_restart_status <= '0';
            elsif (ACLK_EN = '1') then
                if (int_auto_restart = '1') then
                    auto_restart_status <= '1';
                elsif (ap_idle = '1') then
                    auto_restart_status <= '0';
                end if;
            end if;
        end if;
    end process;

    process (ACLK)
    begin
        if (ACLK'event and ACLK = '1') then
            if (ARESET = '1') then
                int_gie <= '0';
            elsif (ACLK_EN = '1') then
                if (w_hs = '1' and waddr = ADDR_GIE and WSTRB(0) = '1') then
                    int_gie <= WDATA(0);
                end if;
            end if;
        end if;
    end process;

    process (ACLK)
    begin
        if (ACLK'event and ACLK = '1') then
            if (ARESET = '1') then
                int_ier <= (others=>'0');
            elsif (ACLK_EN = '1') then
                if (w_hs = '1' and waddr = ADDR_IER and WSTRB(0) = '1') then
                    int_ier <= UNSIGNED(WDATA(1 downto 0));
                end if;
            end if;
        end if;
    end process;

    process (ACLK)
    begin
        if (ACLK'event and ACLK = '1') then
            if (ARESET = '1') then
                int_isr(0) <= '0';
            elsif (ACLK_EN = '1') then
                if (int_ier(0) = '1' and ap_done = '1') then
                    int_isr(0) <= '1';
                elsif (w_hs = '1' and waddr = ADDR_ISR and WSTRB(0) = '1') then
                    int_isr(0) <= int_isr(0) xor WDATA(0); -- toggle on write
                end if;
            end if;
        end if;
    end process;

    process (ACLK)
    begin
        if (ACLK'event and ACLK = '1') then
            if (ARESET = '1') then
                int_isr(1) <= '0';
            elsif (ACLK_EN = '1') then
                if (int_ier(1) = '1' and ap_ready = '1') then
                    int_isr(1) <= '1';
                elsif (w_hs = '1' and waddr = ADDR_ISR and WSTRB(0) = '1') then
                    int_isr(1) <= int_isr(1) xor WDATA(1); -- toggle on write
                end if;
            end if;
        end if;
    end process;

    process (ACLK)
    begin
        if (ACLK'event and ACLK = '1') then
            if (ACLK_EN = '1') then
                if (w_hs = '1' and waddr = ADDR_COMMAND_DATA_0) then
                    int_command(31 downto 0) <= (UNSIGNED(WDATA(31 downto 0)) and wmask(31 downto 0)) or ((not wmask(31 downto 0)) and int_command(31 downto 0));
                end if;
            end if;
        end if;
    end process;

    process (ACLK)
    begin
        if (ACLK'event and ACLK = '1') then
            if (ACLK_EN = '1') then
                if (w_hs = '1' and waddr = ADDR_JOB_ID_DATA_0) then
                    int_job_id(31 downto 0) <= (UNSIGNED(WDATA(31 downto 0)) and wmask(31 downto 0)) or ((not wmask(31 downto 0)) and int_job_id(31 downto 0));
                end if;
            end if;
        end if;
    end process;

    process (ACLK)
    begin
        if (ACLK'event and ACLK = '1') then
            if (ACLK_EN = '1') then
                if (w_hs = '1' and waddr = ADDR_JOB_ID_DATA_1) then
                    int_job_id(63 downto 32) <= (UNSIGNED(WDATA(31 downto 0)) and wmask(31 downto 0)) or ((not wmask(31 downto 0)) and int_job_id(63 downto 32));
                end if;
            end if;
        end if;
    end process;

    process (ACLK)
    begin
        if (ACLK'event and ACLK = '1') then
            if (ACLK_EN = '1') then
                if (w_hs = '1' and waddr = ADDR_CONFIG_VERSION_DATA_0) then
                    int_config_version(31 downto 0) <= (UNSIGNED(WDATA(31 downto 0)) and wmask(31 downto 0)) or ((not wmask(31 downto 0)) and int_config_version(31 downto 0));
                end if;
            end if;
        end if;
    end process;

    process (ACLK)
    begin
        if (ACLK'event and ACLK = '1') then
            if (ACLK_EN = '1') then
                if (w_hs = '1' and waddr = ADDR_INPUT_BYTES_DATA_0) then
                    int_input_bytes(31 downto 0) <= (UNSIGNED(WDATA(31 downto 0)) and wmask(31 downto 0)) or ((not wmask(31 downto 0)) and int_input_bytes(31 downto 0));
                end if;
            end if;
        end if;
    end process;

    process (ACLK)
    begin
        if (ACLK'event and ACLK = '1') then
            if (ACLK_EN = '1') then
                if (w_hs = '1' and waddr = ADDR_OUTPUT_BYTES_DATA_0) then
                    int_output_bytes(31 downto 0) <= (UNSIGNED(WDATA(31 downto 0)) and wmask(31 downto 0)) or ((not wmask(31 downto 0)) and int_output_bytes(31 downto 0));
                end if;
            end if;
        end if;
    end process;

    process (ACLK)
    begin
        if (ACLK'event and ACLK = '1') then
            if (ARESET = '1') then
                int_status <= (others => '0');
            elsif (ACLK_EN = '1') then
                if (status_ap_vld = '1') then
                    int_status <= UNSIGNED(status);
                end if;
            end if;
        end if;
    end process;

    process (ACLK)
    begin
        if (ACLK'event and ACLK = '1') then
            if (ARESET = '1') then
                int_status_ap_vld <= '0';
            elsif (ACLK_EN = '1') then
                if (status_ap_vld = '1') then
                    int_status_ap_vld <= '1';
                elsif (ar_hs = '1' and raddr = ADDR_STATUS_CTRL) then
                    int_status_ap_vld <= '0'; -- clear on read
                end if;
            end if;
        end if;
    end process;

    process (ACLK)
    begin
        if (ACLK'event and ACLK = '1') then
            if (ARESET = '1') then
                int_error_flags <= (others => '0');
            elsif (ACLK_EN = '1') then
                if (error_flags_ap_vld = '1') then
                    int_error_flags <= UNSIGNED(error_flags);
                end if;
            end if;
        end if;
    end process;

    process (ACLK)
    begin
        if (ACLK'event and ACLK = '1') then
            if (ARESET = '1') then
                int_error_flags_ap_vld <= '0';
            elsif (ACLK_EN = '1') then
                if (error_flags_ap_vld = '1') then
                    int_error_flags_ap_vld <= '1';
                elsif (ar_hs = '1' and raddr = ADDR_ERROR_FLAGS_CTRL) then
                    int_error_flags_ap_vld <= '0'; -- clear on read
                end if;
            end if;
        end if;
    end process;

    process (ACLK)
    begin
        if (ACLK'event and ACLK = '1') then
            if (ARESET = '1') then
                int_cycle_count <= (others => '0');
            elsif (ACLK_EN = '1') then
                if (cycle_count_ap_vld = '1') then
                    int_cycle_count <= UNSIGNED(cycle_count);
                end if;
            end if;
        end if;
    end process;

    process (ACLK)
    begin
        if (ACLK'event and ACLK = '1') then
            if (ARESET = '1') then
                int_cycle_count_ap_vld <= '0';
            elsif (ACLK_EN = '1') then
                if (cycle_count_ap_vld = '1') then
                    int_cycle_count_ap_vld <= '1';
                elsif (ar_hs = '1' and raddr = ADDR_CYCLE_COUNT_CTRL) then
                    int_cycle_count_ap_vld <= '0'; -- clear on read
                end if;
            end if;
        end if;
    end process;

    process (ACLK)
    begin
        if (ACLK'event and ACLK = '1') then
            if (ARESET = '1') then
                int_active_config_version <= (others => '0');
            elsif (ACLK_EN = '1') then
                if (active_config_version_ap_vld = '1') then
                    int_active_config_version <= UNSIGNED(active_config_version);
                end if;
            end if;
        end if;
    end process;

    process (ACLK)
    begin
        if (ACLK'event and ACLK = '1') then
            if (ARESET = '1') then
                int_active_config_version_ap_vld <= '0';
            elsif (ACLK_EN = '1') then
                if (active_config_version_ap_vld = '1') then
                    int_active_config_version_ap_vld <= '1';
                elsif (ar_hs = '1' and raddr = ADDR_ACTIVE_CONFIG_VERSION_CTRL) then
                    int_active_config_version_ap_vld <= '0'; -- clear on read
                end if;
            end if;
        end if;
    end process;

    process (ACLK)
    begin
        if (ACLK'event and ACLK = '1') then
            if (ARESET = '1') then
                int_hw_version <= (others => '0');
            elsif (ACLK_EN = '1') then
                if (hw_version_ap_vld = '1') then
                    int_hw_version <= UNSIGNED(hw_version);
                end if;
            end if;
        end if;
    end process;

    process (ACLK)
    begin
        if (ACLK'event and ACLK = '1') then
            if (ARESET = '1') then
                int_hw_version_ap_vld <= '0';
            elsif (ACLK_EN = '1') then
                if (hw_version_ap_vld = '1') then
                    int_hw_version_ap_vld <= '1';
                elsif (ar_hs = '1' and raddr = ADDR_HW_VERSION_CTRL) then
                    int_hw_version_ap_vld <= '0'; -- clear on read
                end if;
            end if;
        end if;
    end process;


-- ----------------------- Memory logic ------------------

end architecture behave;
