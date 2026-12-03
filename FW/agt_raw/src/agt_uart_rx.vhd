-------------------------------------------------------------------------------
-- agt_uart_rx.vhd
-- Airgun target, raw-capture firmware: UART receiver, 8N1.
-- Bit time = div clock cycles (run-time input). Samples each bit in the middle.
-------------------------------------------------------------------------------
library ieee;
use ieee.std_logic_1164.all;
use ieee.numeric_std.all;

entity agt_uart_rx is
   port (
      clk   : in  std_logic;
      rst   : in  std_logic;                     -- synchronous, active high
      div   : in  unsigned(15 downto 0);         -- clock cycles per bit (>= 4)
      rxd   : in  std_logic;                     -- asynchronous input
      data  : out std_logic_vector(7 downto 0);
      valid : out std_logic                      -- 1-cycle pulse when data is new
   );
end entity agt_uart_rx;

architecture rtl of agt_uart_rx is
   type state_t is (S_IDLE, S_START, S_DATA, S_STOP);
   signal state    : state_t := S_IDLE;
   signal rx_s1    : std_logic := '1';
   signal rx_s2    : std_logic := '1';
   signal tick_cnt : unsigned(15 downto 0) := (others => '0');
   signal bitcnt   : unsigned(2 downto 0) := (others => '0');
   signal shreg    : std_logic_vector(7 downto 0) := (others => '0');
   signal valid_i  : std_logic := '0';
begin

   process (clk)
   begin
      if rising_edge(clk) then
         -- two-stage synchroniser for the asynchronous input
         rx_s1 <= rxd;
         rx_s2 <= rx_s1;

         valid_i <= '0';

         if rst = '1' then
            state    <= S_IDLE;
            tick_cnt <= (others => '0');
            bitcnt   <= (others => '0');
         else
            case state is
               when S_IDLE =>
                  if rx_s2 = '0' then                       -- start bit edge
                     tick_cnt <= '0' & div(15 downto 1);    -- wait half a bit
                     state    <= S_START;
                  end if;

               when S_START =>
                  if tick_cnt = 0 then
                     if rx_s2 = '0' then                    -- still low: real start bit
                        tick_cnt <= div - 1;
                        bitcnt   <= (others => '0');
                        state    <= S_DATA;
                     else                                   -- glitch
                        state <= S_IDLE;
                     end if;
                  else
                     tick_cnt <= tick_cnt - 1;
                  end if;

               when S_DATA =>
                  if tick_cnt = 0 then
                     shreg    <= rx_s2 & shreg(7 downto 1); -- LSB first
                     tick_cnt <= div - 1;
                     if bitcnt = 7 then
                        state <= S_STOP;
                     else
                        bitcnt <= bitcnt + 1;
                     end if;
                  else
                     tick_cnt <= tick_cnt - 1;
                  end if;

               when S_STOP =>
                  if tick_cnt = 0 then
                     if rx_s2 = '1' then                    -- valid stop bit
                        valid_i <= '1';
                     end if;                                -- else framing error: drop byte
                     state <= S_IDLE;
                  else
                     tick_cnt <= tick_cnt - 1;
                  end if;
            end case;
         end if;
      end if;
   end process;

   data  <= shreg;
   valid <= valid_i;

end architecture rtl;
