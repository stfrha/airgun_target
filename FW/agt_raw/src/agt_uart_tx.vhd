-------------------------------------------------------------------------------
-- agt_uart_tx.vhd
-- Airgun target, raw-capture firmware: UART transmitter, 8N1.
-- Bit time = div clock cycles (div is a run-time input, so the baud rate can
-- be changed by a host command).
-------------------------------------------------------------------------------
library ieee;
use ieee.std_logic_1164.all;
use ieee.numeric_std.all;

entity agt_uart_tx is
   port (
      clk   : in  std_logic;
      rst   : in  std_logic;                     -- synchronous, active high
      div   : in  unsigned(15 downto 0);         -- clock cycles per bit (>= 4)
      data  : in  std_logic_vector(7 downto 0);
      start : in  std_logic;                     -- 1-cycle pulse, ignored when busy
      busy  : out std_logic;
      txd   : out std_logic
   );
end entity agt_uart_tx;

architecture rtl of agt_uart_tx is
   signal shreg    : std_logic_vector(9 downto 0) := (others => '1');  -- stop & data & start
   signal bitcnt   : unsigned(3 downto 0) := (others => '0');
   signal tick_cnt : unsigned(15 downto 0) := (others => '0');
   signal busy_i   : std_logic := '0';
begin

   process (clk)
   begin
      if rising_edge(clk) then
         if rst = '1' then
            shreg    <= (others => '1');
            bitcnt   <= (others => '0');
            tick_cnt <= (others => '0');
            busy_i   <= '0';
         elsif busy_i = '0' then
            if start = '1' then
               shreg    <= '1' & data & '0';   -- shifted out LSB first: start, d0..d7, stop
               bitcnt   <= to_unsigned(10, 4);
               tick_cnt <= div - 1;
               busy_i   <= '1';
            end if;
         else
            if tick_cnt = 0 then
               shreg    <= '1' & shreg(9 downto 1);
               bitcnt   <= bitcnt - 1;
               tick_cnt <= div - 1;
               if bitcnt = 1 then
                  busy_i <= '0';
               end if;
            else
               tick_cnt <= tick_cnt - 1;
            end if;
         end if;
      end if;
   end process;

   txd  <= shreg(0) when busy_i = '1' else '1';
   busy <= busy_i;

end architecture rtl;
