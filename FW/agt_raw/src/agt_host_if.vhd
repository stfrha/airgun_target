-------------------------------------------------------------------------------
-- agt_host_if.vhd
-- Airgun target, raw-capture firmware: command parser and frame transmitter.
--
-- Serial link 8N1. Power-up baud rate = clk / UART_DIV_RESET (115200 at
-- 40 MHz with 347). The host can switch to a faster rate with 'B'.
--
-- Commands (host -> FPGA). Wait for each reply before sending the next
-- command; bytes that arrive while a reply or a frame is being sent are dropped.
--
--   'I'           -> "AGT1"                 identify
--   'S'           -> 'S', status            status: bit0 armed, bit1 triggered
--                                            (post-trigger samples being written),
--                                            bit2 done
--   'A'           -> 'a'                    arm (wait for a trigger)
--   'F'           -> 'f'                    force a capture (arms first if idle)
--   'T' hi lo     -> 't'                    trigger threshold (16 bit, sample units)
--   'P' hi lo     -> 'p'                    pre-trigger records (0..DEPTH-1)
--   'V' b         -> 'v'                    vid_bite(3:0) = b(3:0) (test-video switches)
--   'B' hi lo     -> 'b'                    new UART divider (clock cycles per bit,
--                                            >= 8); 'b' is sent at the OLD rate,
--                                            then the new rate applies
--   other         -> '?'
--
-- Frame (FPGA -> host), sent automatically when a capture is complete:
--   0xA5 0x5A 'D'
--   N        2 bytes  records in the frame (= DEPTH)
--   PRE      2 bytes  index of the trigger record
--   MASK     1 byte   channels over threshold at the trigger (bit n = channel n)
--   DECIM    1 byte   ADC samples summed per record
--   ADC_DIV  1 byte   clock cycles per ADC sample
--   TIME     4 bytes  sample counter at the trigger
--   N records, each 4 x 16 bit: channel 0, 1, 2, 3
--   CSUM     2 bytes  16-bit sum of all record bytes
-- All multi-byte values are big-endian (high byte first).
-------------------------------------------------------------------------------
library ieee;
use ieee.std_logic_1164.all;
use ieee.numeric_std.all;

entity agt_host_if is
   generic (
      DEPTH_LOG2     : integer := 12;
      DECIM          : integer := 8;
      ADC_DIV        : integer := 4;
      UART_DIV_RESET : integer := 347;   -- 40 MHz / 347 = 115274 baud (115200 + 0.06 %)
      THRESH_RESET   : integer := 160;   -- 20 ADC codes x DECIM 8
      PRE_RESET      : integer := 1024
   );
   port (
      clk        : in  std_logic;
      rst        : in  std_logic;
      -- UART
      rx_data    : in  std_logic_vector(7 downto 0);
      rx_valid   : in  std_logic;
      tx_data    : out std_logic_vector(7 downto 0);
      tx_start   : out std_logic;
      tx_busy    : in  std_logic;
      uart_div   : out unsigned(15 downto 0);
      -- capture control
      arm        : out std_logic;
      force      : out std_logic;
      release    : out std_logic;
      threshold  : out unsigned(15 downto 0);
      pre        : out unsigned(DEPTH_LOG2 - 1 downto 0);
      vid_bite   : out std_logic_vector(3 downto 0);
      -- capture status
      armed      : in  std_logic;
      triggered  : in  std_logic;
      done       : in  std_logic;
      trig_mask  : in  std_logic_vector(3 downto 0);
      trig_time  : in  unsigned(31 downto 0);
      -- capture read port
      rd_offset  : out unsigned(DEPTH_LOG2 - 1 downto 0);
      rd_data    : in  std_logic_vector(63 downto 0);
      -- for LEDs
      sending    : out std_logic
   );
end entity agt_host_if;

architecture rtl of agt_host_if is

   constant DEPTH : integer := 2 ** DEPTH_LOG2;

   type byte_array_t is array (natural range <>) of std_logic_vector(7 downto 0);

   type main_t is (M_IDLE, M_REPLY, M_BAUD_WAIT, M_HDR, M_RD_SET, M_RD_WAIT, M_RD_LATCH,
                   M_REC, M_CSUM, M_END);
   signal mstate : main_t := M_IDLE;

   type parse_t is (P_CMD, P_ARG1, P_ARG2);
   signal pstate   : parse_t := P_CMD;
   signal cmd      : std_logic_vector(7 downto 0) := (others => '0');
   signal arg1     : std_logic_vector(7 downto 0) := (others => '0');
   signal p_timer  : unsigned(19 downto 0) := (others => '0');   -- partial-command timeout

   -- reply buffer
   signal reply     : byte_array_t(0 to 3) := (others => (others => '0'));
   signal reply_len : integer range 0 to 4 := 0;
   signal idx       : integer range 0 to 15 := 0;

   -- configuration registers
   signal div_r      : unsigned(15 downto 0) := to_unsigned(UART_DIV_RESET, 16);
   signal div_new    : unsigned(15 downto 0) := to_unsigned(UART_DIV_RESET, 16);
   signal baud_pend  : std_logic := '0';
   signal thresh_r   : unsigned(15 downto 0) := to_unsigned(THRESH_RESET, 16);
   signal pre_r      : unsigned(DEPTH_LOG2 - 1 downto 0) := to_unsigned(PRE_RESET, DEPTH_LOG2);
   signal vid_bite_r : std_logic_vector(3 downto 0) := (others => '0');

   -- TX handshake
   signal tx_data_r  : std_logic_vector(7 downto 0) := (others => '0');
   signal tx_start_r : std_logic := '0';
   signal tx_hold    : std_logic := '0';

   -- frame read-out
   signal rec_idx    : unsigned(DEPTH_LOG2 - 1 downto 0) := (others => '0');
   signal rec        : std_logic_vector(63 downto 0) := (others => '0');
   signal csum       : unsigned(15 downto 0) := (others => '0');
   signal hdr        : byte_array_t(0 to 13);

   signal arm_r, force_r, release_r : std_logic := '0';

   signal pre16      : unsigned(15 downto 0);

   function to_byte(n : integer) return std_logic_vector is
   begin
      return std_logic_vector(to_unsigned(n, 8));
   end function;

begin

   -- frame header (combinational from the captured status)
   hdr(0)  <= x"A5";
   hdr(1)  <= x"5A";
   hdr(2)  <= x"44";  -- 'D'
   hdr(3)  <= std_logic_vector(to_unsigned(DEPTH / 256, 8));
   hdr(4)  <= std_logic_vector(to_unsigned(DEPTH mod 256, 8));
   pre16   <= resize(pre_r, 16);
   hdr(5)  <= std_logic_vector(pre16(15 downto 8));
   hdr(6)  <= std_logic_vector(pre16(7 downto 0));
   hdr(7)  <= "0000" & trig_mask;
   hdr(8)  <= to_byte(DECIM);
   hdr(9)  <= to_byte(ADC_DIV);
   hdr(10) <= std_logic_vector(trig_time(31 downto 24));
   hdr(11) <= std_logic_vector(trig_time(23 downto 16));
   hdr(12) <= std_logic_vector(trig_time(15 downto 8));
   hdr(13) <= std_logic_vector(trig_time(7 downto 0));

   process (clk)
      variable can_send : boolean;
      variable b        : std_logic_vector(7 downto 0);
      variable arg16    : unsigned(15 downto 0);
   begin
      if rising_edge(clk) then
         tx_start_r <= '0';
         tx_hold    <= tx_start_r;       -- one extra cycle after each start (busy latency)
         arm_r      <= '0';
         force_r    <= '0';
         release_r  <= '0';

         can_send := tx_busy = '0' and tx_start_r = '0' and tx_hold = '0';

         if rst = '1' then
            mstate     <= M_IDLE;
            pstate     <= P_CMD;
            div_r      <= to_unsigned(UART_DIV_RESET, 16);
            baud_pend  <= '0';
            thresh_r   <= to_unsigned(THRESH_RESET, 16);
            pre_r      <= to_unsigned(PRE_RESET, DEPTH_LOG2);
            vid_bite_r <= (others => '0');
            reply_len  <= 0;
            idx        <= 0;
            p_timer    <= (others => '0');
         else
            case mstate is

               ----------------------------------------------------------------
               -- idle: parse commands, start a frame when a capture is done
               ----------------------------------------------------------------
               when M_IDLE =>
                  -- partial-command timeout (~26 ms at 40 MHz)
                  if pstate /= P_CMD then
                     p_timer <= p_timer + 1;
                     if p_timer = 2 ** 20 - 1 then
                        pstate <= P_CMD;
                     end if;
                  else
                     p_timer <= (others => '0');
                  end if;

                  if rx_valid = '1' then
                     p_timer <= (others => '0');
                     case pstate is
                        when P_CMD =>
                           cmd <= rx_data;
                           case rx_data is
                              when x"49" =>                           -- 'I'
                                 reply(0) <= x"41"; reply(1) <= x"47";   -- "AG"
                                 reply(2) <= x"54"; reply(3) <= x"31";   -- "T1"
                                 reply_len <= 4; idx <= 0; mstate <= M_REPLY;
                              when x"53" =>                           -- 'S'
                                 reply(0) <= x"53";
                                 reply(1) <= "00000" & done & triggered & armed;
                                 reply_len <= 2; idx <= 0; mstate <= M_REPLY;
                              when x"41" =>                           -- 'A'
                                 arm_r <= '1';
                                 reply(0) <= x"61"; reply_len <= 1; idx <= 0; mstate <= M_REPLY;
                              when x"46" =>                           -- 'F'
                                 if armed = '0' and triggered = '0' and done = '0' then
                                    arm_r <= '1';
                                 end if;
                                 force_r <= '1';
                                 reply(0) <= x"66"; reply_len <= 1; idx <= 0; mstate <= M_REPLY;
                              when x"54" | x"50" | x"42" | x"56" =>   -- 'T' 'P' 'B' 'V': arguments follow
                                 pstate <= P_ARG1;
                              when others =>
                                 reply(0) <= x"3F"; reply_len <= 1; idx <= 0; mstate <= M_REPLY;
                           end case;

                        when P_ARG1 =>
                           arg1 <= rx_data;
                           if cmd = x"56" then                        -- 'V' has one argument
                              vid_bite_r <= rx_data(3 downto 0);
                              pstate <= P_CMD;
                              reply(0) <= x"76"; reply_len <= 1; idx <= 0; mstate <= M_REPLY;
                           else
                              pstate <= P_ARG2;
                           end if;

                        when P_ARG2 =>
                           -- (no '&' inside a type conversion: ISim finds two
                           -- matching "&" operators there, HDLCompiler:9)
                           arg16  := unsigned(arg1) & unsigned(rx_data);
                           pstate <= P_CMD;
                           idx    <= 0;
                           reply_len <= 1;
                           mstate <= M_REPLY;
                           case cmd is
                              when x"54" =>                           -- 'T'
                                 thresh_r <= arg16;
                                 reply(0) <= x"74";
                              when x"50" =>                           -- 'P'
                                 if arg16 > DEPTH - 1 then
                                    pre_r <= to_unsigned(DEPTH - 1, DEPTH_LOG2);
                                 else
                                    pre_r <= resize(arg16, DEPTH_LOG2);
                                 end if;
                                 reply(0) <= x"70";
                              when others =>                          -- 'B'
                                 if arg16 >= 8 then
                                    div_new   <= arg16;
                                    baud_pend <= '1';
                                    reply(0)  <= x"62";
                                 else
                                    reply(0)  <= x"3F";
                                 end if;
                           end case;
                     end case;

                  elsif done = '1' and pstate = P_CMD then
                     idx     <= 0;
                     csum    <= (others => '0');
                     rec_idx <= (others => '0');
                     mstate  <= M_HDR;
                  end if;

               ----------------------------------------------------------------
               -- short reply
               ----------------------------------------------------------------
               when M_REPLY =>
                  if can_send then
                     tx_data_r  <= reply(idx);
                     tx_start_r <= '1';
                     if idx = reply_len - 1 then
                        if baud_pend = '1' then
                           mstate <= M_BAUD_WAIT;
                        else
                           mstate <= M_IDLE;
                        end if;
                     else
                        idx <= idx + 1;
                     end if;
                  end if;

               when M_BAUD_WAIT =>                  -- let the reply finish at the old rate
                  if can_send then
                     div_r     <= div_new;
                     baud_pend <= '0';
                     mstate    <= M_IDLE;
                  end if;

               ----------------------------------------------------------------
               -- frame
               ----------------------------------------------------------------
               when M_HDR =>
                  if can_send then
                     tx_data_r  <= hdr(idx);
                     tx_start_r <= '1';
                     if idx = 13 then
                        mstate <= M_RD_SET;
                     else
                        idx <= idx + 1;
                     end if;
                  end if;

               when M_RD_SET =>                     -- rd_offset = rec_idx is driven below
                  mstate <= M_RD_WAIT;

               when M_RD_WAIT =>                    -- RAM read latency
                  mstate <= M_RD_LATCH;

               when M_RD_LATCH =>
                  -- channel n is in rd_data(16n+15 downto 16n); bytes go out from
                  -- the top of rec, so put ch0 at the top: ch0 hi, ch0 lo, ... ch3 lo
                  rec    <= rd_data(15 downto 0) & rd_data(31 downto 16)
                          & rd_data(47 downto 32) & rd_data(63 downto 48);
                  idx    <= 0;
                  mstate <= M_REC;

               when M_REC =>                        -- 8 bytes: ch0 hi, ch0 lo, ... ch3 lo (order set in M_RD_LATCH)
                  if can_send then
                     b := rec(63 downto 56);
                     rec <= rec(55 downto 0) & x"00";   -- next byte to the top
                     tx_data_r  <= b;
                     tx_start_r <= '1';
                     csum <= csum + unsigned(b);
                     if idx = 7 then
                        if rec_idx = DEPTH - 1 then
                           idx    <= 0;
                           mstate <= M_CSUM;
                        else
                           rec_idx <= rec_idx + 1;
                           mstate  <= M_RD_SET;
                        end if;
                     else
                        idx <= idx + 1;
                     end if;
                  end if;

               when M_CSUM =>
                  if can_send then
                     if idx = 0 then
                        tx_data_r <= std_logic_vector(csum(15 downto 8));
                        idx <= 1;
                     else
                        tx_data_r <= std_logic_vector(csum(7 downto 0));
                        mstate <= M_END;
                     end if;
                     tx_start_r <= '1';
                  end if;

               when M_END =>
                  -- Release the capture block and stay here until it has left
                  -- DONE. Going straight to M_IDLE would see done = '1' for one
                  -- more cycle and send the same frame a second time.
                  if done = '1' then
                     release_r <= '1';
                  else
                     mstate    <= M_IDLE;
                  end if;
            end case;
         end if;
      end if;
   end process;

   tx_data   <= tx_data_r;
   tx_start  <= tx_start_r;
   uart_div  <= div_r;
   arm       <= arm_r;
   force     <= force_r;
   release   <= release_r;
   threshold <= thresh_r;
   pre       <= pre_r;
   vid_bite  <= vid_bite_r;
   rd_offset <= rec_idx;
   sending   <= '0' when mstate = M_IDLE or mstate = M_REPLY or mstate = M_BAUD_WAIT else '1';

end architecture rtl;
