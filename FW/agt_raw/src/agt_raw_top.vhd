-------------------------------------------------------------------------------
-- agt_raw_top.vhd
-- Airgun target, raw-capture firmware (AGT1): top level.
--
-- Port list, pin names and idle levels are identical to the working
-- AIRGUN_TARGET_TOP (FW/Airguntarget/src/airgun_target_top.vhd, commit 1bd522e),
-- so the same UCF is used unchanged (constraints/agt_raw_top.ucf is a copy).
--
-- Clock: DH1 (40 MHz, GCLK pin AD16) -> IBUFG -> BUFG. No DCM.
-- Reset: FRESET_N (active low, synchronised) plus a short power-on reset.
--
-- What it does:
--   ADCs at 10 MS/s -> sum of 8 samples per channel (1.25 MS/s) -> trigger on
--   any channel leaving its baseline -> 4096-record buffer (3.3 ms) with
--   pre-trigger -> sent to the PC over the serial line. All analysis on the PC.
--
-- Channel order in the frame (see claude/interface-board.md):
--   ch0 = MV45  (SV4:6,  upper right mic)
--   ch1 = MV135 (SV4:8,  lower right mic)
--   ch2 = MV225 (SV4:10, lower left mic)
--   ch3 = MV315 (SV4:12, upper left mic)
--
-- LEDs (active low): LED_N(0) on while armed, LED_N(1) on while a capture is
-- being finished or sent. No blinking heartbeat on purpose: an LED switching
-- on the shared +5 V shows up on the mic signals.
-------------------------------------------------------------------------------
library UNISIM;
use UNISIM.VCOMPONENTS.all;

library ieee;
use ieee.std_logic_1164.all;
use ieee.numeric_std.all;

entity agt_raw_top is
   generic (
      ADC_DIV        : integer := 4;     -- 40 MHz / 4 = 10 MS/s per ADC
      DECIM          : integer := 8;     -- 10 MS/s / 8 = 1.25 MS/s per channel
      ADC_TWOS_COMP  : boolean := false; -- old firmware treated the data as unsigned
      DEPTH_LOG2     : integer := 12;    -- 4096 records = 3.3 ms
      BASE_SHIFT     : integer := 12;    -- baseline time constant 4096 samples
      UART_DIV_RESET : integer := 347;   -- 115200 baud at power-up
      THRESH_RESET   : integer := 160;   -- 20 ADC codes x DECIM
      PRE_RESET      : integer := 1024
   );
   port (
      -- ADC data
      MV135      : in  std_logic_vector(9 downto 0);
      MV225      : in  std_logic_vector(9 downto 0);
      MV315      : in  std_logic_vector(9 downto 0);
      MV45       : in  std_logic_vector(9 downto 0);

      DH1        : in  std_logic;                      -- 40 MHz clock
      FRESET_N   : in  std_logic;                      -- active low reset

      RXD        : in  std_logic;                      -- uart
      TXD        : out std_logic;                      -- uart

      CLK_0      : out std_logic;                      -- ADC clock
      CLK_1      : out std_logic;                      -- ADC clock

      -- other devices on the board: same idle levels as AIRGUN_TARGET_TOP
      THA        : out std_logic_vector(2 downto 0);
      THD        : out std_logic_vector(7 downto 0);
      THWR_N     : out std_logic;
      VID_BITE   : out std_logic_vector(3 downto 0);   -- test-video switches (command 'V')
      FBITETR    : out std_logic;
      WA0        : out std_logic_vector(17 downto 0);
      WA1        : out std_logic_vector(17 downto 0);
      WBE0_N     : out std_logic_vector(1 downto 0);
      WBE1_N     : out std_logic_vector(1 downto 0);
      WCE_N      : out std_logic_vector(1 downto 0);
      WOE_N      : out std_logic;
      WWE_N      : out std_logic;
      DHOLD_N    : out std_logic;
      DINT_N     : out std_logic_vector(2 downto 0);
      DOE_N      : out std_logic;
      YID        : out std_logic_vector(15 downto 0);
      YIRDY_N    : out std_logic;
      BINEN_N    : out std_logic_vector(1 downto 0);
      BOUTEN_N   : out std_logic_vector(1 downto 0);
      EXTRA      : out std_logic_vector(7 downto 0);
      LED_N      : out std_logic_vector(1 downto 0);
      P_CTRL     : out std_logic_vector(3 downto 0)
   );
end entity agt_raw_top;

architecture rtl of agt_raw_top is

   signal dh1_b          : std_logic;
   signal clk            : std_logic;

   signal rst_s1, rst_s2 : std_logic := '1';
   signal por_cnt        : unsigned(7 downto 0) := (others => '0');
   signal rst            : std_logic := '1';

   signal adc_clk        : std_logic;
   signal sample         : std_logic_vector(63 downto 0);
   signal sample_valid   : std_logic;

   signal threshold      : unsigned(15 downto 0);
   signal pre            : unsigned(DEPTH_LOG2 - 1 downto 0);
   signal arm, force, release : std_logic;
   signal armed, triggered, done : std_logic;
   signal trig_mask      : std_logic_vector(3 downto 0);
   signal trig_time      : unsigned(31 downto 0);
   signal rd_offset      : unsigned(DEPTH_LOG2 - 1 downto 0);
   signal rd_data        : std_logic_vector(63 downto 0);

   signal uart_div       : unsigned(15 downto 0);
   signal rx_data        : std_logic_vector(7 downto 0);
   signal rx_valid       : std_logic;
   signal tx_data        : std_logic_vector(7 downto 0);
   signal tx_start       : std_logic;
   signal tx_busy        : std_logic;
   signal sending        : std_logic;
   signal vid_bite_r     : std_logic_vector(3 downto 0);

begin

   ----------------------------------------------------------------------------
   -- Clock: same as the working old design (IBUFG -> BUFG, no DCM)
   ----------------------------------------------------------------------------
   dh1_ibufg : IBUFG port map (O => dh1_b, I => DH1);
   clk_bufg  : BUFG  port map (O => clk,   I => dh1_b);

   ----------------------------------------------------------------------------
   -- Reset: synchronised external reset plus a short power-on reset
   ----------------------------------------------------------------------------
   process (clk)
   begin
      if rising_edge(clk) then
         rst_s1 <= not FRESET_N;
         rst_s2 <= rst_s1;
         if rst_s2 = '1' then
            por_cnt <= (others => '0');
            rst     <= '1';
         elsif por_cnt /= 255 then
            por_cnt <= por_cnt + 1;
            rst     <= '1';
         else
            rst     <= '0';
         end if;
      end if;
   end process;

   ----------------------------------------------------------------------------
   -- Blocks
   ----------------------------------------------------------------------------
   adc_if_0 : entity work.agt_adc_if
      generic map (
         ADC_DIV       => ADC_DIV,
         DECIM         => DECIM,
         ADC_TWOS_COMP => ADC_TWOS_COMP
      )
      port map (
         clk          => clk,
         rst          => rst,
         adc_clk      => adc_clk,
         ad0          => MV45,
         ad1          => MV135,
         ad2          => MV225,
         ad3          => MV315,
         sample       => sample,
         sample_valid => sample_valid
      );

   capture_0 : entity work.agt_capture
      generic map (
         DEPTH_LOG2 => DEPTH_LOG2,
         BASE_SHIFT => BASE_SHIFT
      )
      port map (
         clk          => clk,
         rst          => rst,
         sample       => sample,
         sample_valid => sample_valid,
         threshold    => threshold,
         pre          => pre,
         arm          => arm,
         force        => force,
         release      => release,
         armed        => armed,
         triggered    => triggered,
         done         => done,
         trig_mask    => trig_mask,
         trig_time    => trig_time,
         rd_offset    => rd_offset,
         rd_data      => rd_data
      );

   host_if_0 : entity work.agt_host_if
      generic map (
         DEPTH_LOG2     => DEPTH_LOG2,
         DECIM          => DECIM,
         ADC_DIV        => ADC_DIV,
         UART_DIV_RESET => UART_DIV_RESET,
         THRESH_RESET   => THRESH_RESET,
         PRE_RESET      => PRE_RESET
      )
      port map (
         clk        => clk,
         rst        => rst,
         rx_data    => rx_data,
         rx_valid   => rx_valid,
         tx_data    => tx_data,
         tx_start   => tx_start,
         tx_busy    => tx_busy,
         uart_div   => uart_div,
         arm        => arm,
         force      => force,
         release    => release,
         threshold  => threshold,
         pre        => pre,
         vid_bite   => vid_bite_r,
         armed      => armed,
         triggered  => triggered,
         done       => done,
         trig_mask  => trig_mask,
         trig_time  => trig_time,
         rd_offset  => rd_offset,
         rd_data    => rd_data,
         sending    => sending
      );

   uart_rx_0 : entity work.agt_uart_rx
      port map (
         clk   => clk,
         rst   => rst,
         div   => uart_div,
         rxd   => RXD,
         data  => rx_data,
         valid => rx_valid
      );

   uart_tx_0 : entity work.agt_uart_tx
      port map (
         clk   => clk,
         rst   => rst,
         div   => uart_div,
         data  => tx_data,
         start => tx_start,
         busy  => tx_busy,
         txd   => TXD
      );

   ----------------------------------------------------------------------------
   -- Outputs
   ----------------------------------------------------------------------------
   CLK_0 <= adc_clk;
   CLK_1 <= adc_clk;

   LED_N(0) <= not armed;
   LED_N(1) <= not (triggered or done or sending);

   VID_BITE <= vid_bite_r;           -- "0000" = normal mic signals

   -- idle levels for the rest of the board, identical to AIRGUN_TARGET_TOP
   THA      <= (others => '0');
   THD      <= (others => '0');
   THWR_N   <= '1';
   FBITETR  <= '0';
   WA0      <= (others => '0');
   WA1      <= (others => '0');
   WBE0_N   <= (others => '1');
   WBE1_N   <= (others => '1');
   WCE_N    <= (others => '1');
   WOE_N    <= '1';
   WWE_N    <= '1';
   DHOLD_N  <= '1';
   DINT_N   <= (others => '1');
   DOE_N    <= '1';
   YID      <= (others => '0');
   YIRDY_N  <= '1';
   BINEN_N  <= (others => '1');
   BOUTEN_N <= (others => '1');
   EXTRA    <= (others => '0');
   P_CTRL   <= (others => '0');

end architecture rtl;
