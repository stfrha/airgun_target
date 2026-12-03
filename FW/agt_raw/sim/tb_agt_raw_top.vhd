-------------------------------------------------------------------------------
-- tb_agt_raw_top.vhd
-- Self-checking testbench for the raw-capture firmware (ISim / any VHDL-93
-- simulator). Uses a small buffer (64 records) and a fast UART so it runs in
-- a few simulated milliseconds.
--
-- Checks:
--   1. 'I' -> "AGT1"
--   2. 'P' and 'T' set pre-trigger and threshold
--   3. 'A' arms; a step on channel 2 triggers a frame; header, trigger mask,
--      record values around the trigger and checksum are verified
--   4. 'F' forces a capture on quiet inputs (mask 0000); its 'f' reply must
--      come right after frame 3 (catches a duplicate frame)
--   5. 'B' changes the baud rate; 'I' works at the new rate
-- Ends with "TEST PASSED" or a failure report.
-------------------------------------------------------------------------------
library ieee;
use ieee.std_logic_1164.all;
use ieee.numeric_std.all;

entity tb_agt_raw_top is
end entity tb_agt_raw_top;

architecture sim of tb_agt_raw_top is

   constant CLK_PERIOD : time := 25 ns;          -- 40 MHz
   constant DEPTH_LOG2 : integer := 6;           -- 64 records
   constant DEPTH      : integer := 2 ** DEPTH_LOG2;
   constant DECIM      : integer := 8;
   constant PRE        : integer := 16;
   constant FRAME_LEN  : integer := 14 + DEPTH * 8 + 2;

   signal clk     : std_logic := '0';
   signal reset_n : std_logic := '0';
   signal clk_0, clk_1 : std_logic;
   signal led_n   : std_logic_vector(1 downto 0);
   signal mv45, mv135, mv225, mv315 : std_logic_vector(9 downto 0) := (others => '0');
   signal rxd     : std_logic := '1';           -- into the FPGA
   signal txd     : std_logic;                  -- from the FPGA

   -- unused board pins
   signal tha, dint_n : std_logic_vector(2 downto 0);
   signal thd, extra  : std_logic_vector(7 downto 0);
   signal vid_bite, p_ctrl : std_logic_vector(3 downto 0);
   signal wa0, wa1    : std_logic_vector(17 downto 0);
   signal wbe0_n, wbe1_n, wce_n, binen_n, bouten_n : std_logic_vector(1 downto 0);
   signal thwr_n, fbitetr, woe_n, wwe_n, dhold_n, doe_n, yirdy_n : std_logic;
   signal yid         : std_logic_vector(15 downto 0);

   -- analog levels seen by the four ADCs (ADC codes)
   signal level0 : integer := 100;
   signal level1 : integer := 200;
   signal level2 : integer := 300;
   signal level3 : integer := 500;

   -- host side UART
   signal host_div : integer := 8;              -- clock cycles per bit, must follow the FPGA
   type byte_buf_t is array (0 to 4095) of integer range 0 to 255;
   signal rx_buf   : byte_buf_t := (others => 0);
   signal rx_count : integer := 0;

   signal done_sim : boolean := false;

begin

   clk <= not clk after CLK_PERIOD / 2 when not done_sim else '0';

   ----------------------------------------------------------------------------
   -- DUT
   ----------------------------------------------------------------------------
   dut : entity work.agt_raw_top
      generic map (
         ADC_DIV        => 4,
         DECIM          => DECIM,
         ADC_TWOS_COMP  => false,
         DEPTH_LOG2     => DEPTH_LOG2,
         BASE_SHIFT     => 3,
         UART_DIV_RESET => 8,
         THRESH_RESET   => 1000,
         PRE_RESET      => 0
      )
      port map (
         MV135 => mv135, MV225 => mv225, MV315 => mv315, MV45 => mv45,
         DH1 => clk, FRESET_N => reset_n, RXD => rxd, TXD => txd,
         CLK_0 => clk_0, CLK_1 => clk_1,
         THA => tha, THD => thd, THWR_N => thwr_n, VID_BITE => vid_bite, FBITETR => fbitetr,
         WA0 => wa0, WA1 => wa1, WBE0_N => wbe0_n, WBE1_N => wbe1_n, WCE_N => wce_n,
         WOE_N => woe_n, WWE_N => wwe_n, DHOLD_N => dhold_n, DINT_N => dint_n, DOE_N => doe_n,
         YID => yid, YIRDY_N => yirdy_n, BINEN_N => binen_n, BOUTEN_N => bouten_n,
         EXTRA => extra, LED_N => led_n, P_CTRL => p_ctrl
      );

   ----------------------------------------------------------------------------
   -- ADC model: new output data 10 ns after the ADC clock's rising edge
   ----------------------------------------------------------------------------
   adc_model : process
   begin
      wait until rising_edge(clk_0);
      wait for 10 ns;
      mv45  <= std_logic_vector(to_unsigned(level0, 10));
      mv135 <= std_logic_vector(to_unsigned(level1, 10));
      mv225 <= std_logic_vector(to_unsigned(level2, 10));
      mv315 <= std_logic_vector(to_unsigned(level3, 10));
   end process;

   ----------------------------------------------------------------------------
   -- host UART receiver: collects every byte from the FPGA into rx_buf
   ----------------------------------------------------------------------------
   host_rx : process
      variable b : integer;
   begin
      wait until falling_edge(txd);
      wait for CLK_PERIOD * host_div / 2;          -- middle of the start bit
      assert txd = '0' report "host_rx: bad start bit" severity error;
      b := 0;
      for i in 0 to 7 loop
         wait for CLK_PERIOD * host_div;
         if txd = '1' then
            b := b + 2 ** i;
         end if;
      end loop;
      wait for CLK_PERIOD * host_div;
      assert txd = '1' report "host_rx: bad stop bit" severity error;
      rx_buf(rx_count) <= b;
      rx_count <= rx_count + 1;
   end process;

   ----------------------------------------------------------------------------
   -- test sequence
   ----------------------------------------------------------------------------
   main : process

      variable pos : integer := 0;   -- next unread byte in rx_buf

      procedure host_send(b : in integer) is
         variable v : std_logic_vector(7 downto 0);
      begin
         v := std_logic_vector(to_unsigned(b, 8));
         rxd <= '0';
         wait for CLK_PERIOD * host_div;
         for i in 0 to 7 loop
            rxd <= v(i);
            wait for CLK_PERIOD * host_div;
         end loop;
         rxd <= '1';
         wait for CLK_PERIOD * host_div;
      end procedure;

      procedure wait_bytes(n : in integer; what : in string) is
      begin
         if rx_count < pos + n then
            wait until rx_count >= pos + n for 20 ms;
         end if;
         assert rx_count >= pos + n
            report "timeout waiting for " & what severity failure;
      end procedure;

      procedure expect(b : in integer; what : in string) is
      begin
         wait_bytes(1, what);
         assert rx_buf(pos) = b
            report what & ": got " & integer'image(rx_buf(pos)) & ", expected " & integer'image(b)
            severity failure;
         pos := pos + 1;
      end procedure;

      impure function u16(p : integer) return integer is
      begin
         return rx_buf(p) * 256 + rx_buf(p + 1);
      end function;

      -- value of channel ch in record r of the frame starting at f
      impure function rec_val(f, r, ch : integer) return integer is
      begin
         return u16(f + 14 + r * 8 + ch * 2);
      end function;

      procedure check_frame(exp_mask : in integer; f : out integer) is
         variable sum : integer;
      begin
         wait_bytes(FRAME_LEN, "frame");
         f := pos;
         assert rx_buf(pos) = 16#A5# and rx_buf(pos + 1) = 16#5A# and rx_buf(pos + 2) = 16#44#
            report "frame: bad sync" severity failure;
         assert u16(pos + 3) = DEPTH report "frame: N = " & integer'image(u16(pos + 3)) severity failure;
         assert u16(pos + 5) = PRE   report "frame: PRE = " & integer'image(u16(pos + 5)) severity failure;
         assert rx_buf(pos + 7) = exp_mask
            report "frame: MASK = " & integer'image(rx_buf(pos + 7)) & ", expected " & integer'image(exp_mask)
            severity failure;
         assert rx_buf(pos + 8) = DECIM report "frame: DECIM" severity failure;
         assert rx_buf(pos + 9) = 4 report "frame: ADC_DIV" severity failure;
         sum := 0;
         for i in 0 to DEPTH * 8 - 1 loop
            sum := (sum + rx_buf(pos + 14 + i)) mod 65536;
         end loop;
         assert u16(pos + 14 + DEPTH * 8) = sum
            report "frame: checksum " & integer'image(u16(pos + 14 + DEPTH * 8)) &
                   " /= computed " & integer'image(sum) severity failure;
         -- channels without a step must read DECIM x their level everywhere
         for r in 0 to DEPTH - 1 loop
            assert rec_val(pos, r, 0) = DECIM * 100 report "frame: ch0 value" severity failure;
            assert rec_val(pos, r, 1) = DECIM * 200 report "frame: ch1 value" severity failure;
            assert rec_val(pos, r, 3) = DECIM * 500 report "frame: ch3 value" severity failure;
         end loop;
         pos := pos + FRAME_LEN;
      end procedure;

      variable f : integer;

   begin
      -- reset
      reset_n <= '0';
      wait for 1 us;
      reset_n <= '1';
      wait for 20 us;

      -- 1. identify
      host_send(16#49#);                                  -- 'I'
      expect(16#41#, "I/A"); expect(16#47#, "I/G"); expect(16#54#, "I/T"); expect(16#31#, "I/1");
      report "1. identify OK";

      -- 2. configuration
      host_send(16#50#); host_send(0); host_send(PRE);     -- 'P' pre = 16
      expect(16#70#, "P reply");
      host_send(16#54#); host_send(16#00#); host_send(80); -- 'T' threshold = 80 (10 codes x 8)
      expect(16#74#, "T reply");
      host_send(16#53#);                                  -- 'S'
      expect(16#53#, "S reply"); expect(0, "status idle");
      report "2. configuration OK";

      -- let the baselines settle, then arm
      wait for 200 us;
      host_send(16#41#);                                  -- 'A'
      expect(16#61#, "A reply");
      wait for 60 us;
      host_send(16#53#);
      expect(16#53#, "S reply"); expect(1, "status armed");

      -- 3. step on channel 2: 300 -> 400 codes
      level2 <= 400;
      check_frame(4, f);
      -- records clearly before the trigger: old level, after: new level
      assert rec_val(f, PRE - 2, 2) = DECIM * 300
         report "ch2 before trigger = " & integer'image(rec_val(f, PRE - 2, 2)) severity failure;
      assert rec_val(f, PRE + 2, 2) = DECIM * 400
         report "ch2 after trigger = " & integer'image(rec_val(f, PRE + 2, 2)) severity failure;
      assert rec_val(f, PRE, 2) > DECIM * 300 and rec_val(f, PRE - 1, 2) <= DECIM * 300 + 80
         report "trigger record not at PRE" severity failure;
      report "3. triggered capture OK";

      -- 4. forced capture on quiet inputs
      wait for 200 us;                                    -- baseline follows the new level
      host_send(16#46#);                                  -- 'F'
      expect(16#66#, "F reply");
      check_frame(0, f);
      assert rec_val(f, 0, 2) = DECIM * 400 and rec_val(f, DEPTH - 1, 2) = DECIM * 400
         report "forced capture: ch2 value" severity failure;
      report "4. forced capture OK";

      -- 5. baud change to 12 clocks per bit
      host_send(16#42#); host_send(0); host_send(12);      -- 'B'
      expect(16#62#, "B reply");
      wait for 2 us;
      host_div <= 12;
      wait for 1 us;
      host_send(16#49#);
      expect(16#41#, "I/A @new baud"); expect(16#47#, "I/G"); expect(16#54#, "I/T"); expect(16#31#, "I/1");
      report "5. baud change OK";

      report "TEST PASSED" severity note;
      done_sim <= true;
      wait;
   end process;

end architecture sim;
