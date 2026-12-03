-------------------------------------------------------------------------------
-- agt_capture.vhd
-- Airgun target, raw-capture firmware: trigger and capture buffer.
--
-- * A running baseline per channel (first-order low-pass, time constant
--   2^BASE_SHIFT samples) follows the slow level of each input.
-- * When ARMED, samples are written continuously into a circular buffer of
--   2^DEPTH_LOG2 records (one record = all four channels).
-- * Trigger: any channel deviates from its baseline by more than 'threshold'
--   (same units as the samples, i.e. the DECIM-sample sum), or a forced
--   trigger from the host. The trigger is only accepted once at least 'pre'
--   samples have been written since arming, so the pre-trigger part of the
--   buffer is always fresh.
-- * After the trigger, 2^DEPTH_LOG2 - pre - 1 more samples are written, then
--   the buffer freezes (DONE). The trigger sample is record number 'pre' of the
--   frame.
-- * The host interface reads the frozen buffer in chronological order through
--   rd_offset/rd_data (rd_data valid one clock after rd_offset) and pulses
--   'release' when done, which returns the block to IDLE.
-------------------------------------------------------------------------------
library ieee;
use ieee.std_logic_1164.all;
use ieee.numeric_std.all;

entity agt_capture is
   generic (
      DEPTH_LOG2 : integer := 12;    -- 4096 records
      BASE_SHIFT : integer := 12     -- baseline time constant 4096 samples (~3.3 ms at 1.25 MS/s)
   );
   port (
      clk          : in  std_logic;
      rst          : in  std_logic;
      -- samples
      sample       : in  std_logic_vector(63 downto 0);
      sample_valid : in  std_logic;
      -- configuration
      threshold    : in  unsigned(15 downto 0);
      pre          : in  unsigned(DEPTH_LOG2 - 1 downto 0);
      -- commands (1-cycle pulses)
      arm          : in  std_logic;
      force        : in  std_logic;
      release      : in  std_logic;
      -- status
      armed        : out std_logic;
      triggered    : out std_logic;   -- trigger seen, post-trigger samples being written
      done         : out std_logic;   -- buffer frozen, ready to read
      trig_mask    : out std_logic_vector(3 downto 0);  -- channels over threshold at the trigger (0000 = forced)
      trig_time    : out unsigned(31 downto 0);         -- free-running sample counter at the trigger
      -- read port
      rd_offset    : in  unsigned(DEPTH_LOG2 - 1 downto 0);
      rd_data      : out std_logic_vector(63 downto 0)
   );
end entity agt_capture;

architecture rtl of agt_capture is

   constant DEPTH : integer := 2 ** DEPTH_LOG2;

   type ram_t is array (0 to DEPTH - 1) of std_logic_vector(63 downto 0);
   signal ram : ram_t;

   type state_t is (S_IDLE, S_ARMED, S_POST, S_DONE);
   signal state : state_t := S_IDLE;

   type base_array_t is array (0 to 3) of unsigned(15 + BASE_SHIFT downto 0);
   signal base_acc : base_array_t := (others => (others => '0'));

   signal wr_ptr       : unsigned(DEPTH_LOG2 - 1 downto 0) := (others => '0');
   signal fill_cnt     : unsigned(DEPTH_LOG2 - 1 downto 0) := (others => '0');
   signal post_cnt     : unsigned(DEPTH_LOG2 - 1 downto 0) := (others => '0');
   signal force_pend   : std_logic := '0';
   signal base_init    : std_logic := '0';   -- '1' once the baselines are loaded
   signal trig_mask_r  : std_logic_vector(3 downto 0) := (others => '0');
   signal sample_cnt   : unsigned(31 downto 0) := (others => '0');
   signal trig_time_r  : unsigned(31 downto 0) := (others => '0');

   signal we           : std_logic;
   signal rd_data_r    : std_logic_vector(63 downto 0) := (others => '0');

begin

   ----------------------------------------------------------------------------
   -- Capture RAM (inferred block RAM: one write port, one synchronous read port)
   ----------------------------------------------------------------------------
   we <= sample_valid when (state = S_ARMED or state = S_POST) else '0';

   process (clk)
   begin
      if rising_edge(clk) then
         if we = '1' then
            ram(to_integer(wr_ptr)) <= sample;
         end if;
         -- when DONE, wr_ptr points at the oldest record
         rd_data_r <= ram(to_integer(wr_ptr + rd_offset));
      end if;
   end process;

   rd_data <= rd_data_r;

   ----------------------------------------------------------------------------
   -- Baseline, trigger and state machine
   ----------------------------------------------------------------------------
   process (clk)
      variable x       : unsigned(15 downto 0);
      variable base    : unsigned(15 downto 0);
      variable dev     : signed(17 downto 0);
      variable diff    : signed(17 + BASE_SHIFT downto 0);
      variable nb      : signed(17 + BASE_SHIFT downto 0);
      variable over    : std_logic_vector(3 downto 0);
      variable fill_ok : boolean;
      variable trig    : boolean;
   begin
      if rising_edge(clk) then
         if rst = '1' then
            state       <= S_IDLE;
            base_acc    <= (others => (others => '0'));
            base_init   <= '0';
            wr_ptr      <= (others => '0');
            fill_cnt    <= (others => '0');
            post_cnt    <= (others => '0');
            force_pend  <= '0';
            trig_mask_r <= (others => '0');
            sample_cnt  <= (others => '0');
            trig_time_r <= (others => '0');
         else
            if force = '1' then
               force_pend <= '1';
            end if;

            if sample_valid = '1' then
               sample_cnt <= sample_cnt + 1;

               -- deviation from baseline per channel, and baseline update
               for ch in 0 to 3 loop
                  x    := unsigned(sample(16 * ch + 15 downto 16 * ch));
                  base := base_acc(ch)(15 + BASE_SHIFT downto BASE_SHIFT);
                  dev  := signed(resize(x, 18)) - signed(resize(base, 18));
                  if dev > signed(resize(threshold, 18)) or dev < -signed(resize(threshold, 18)) then
                     over(ch) := '1';
                  else
                     over(ch) := '0';
                  end if;
                  -- the baseline follows the input except while the post-trigger
                  -- part is being written (so it isn't dragged by the pulse it
                  -- triggered on). It does follow during DONE: sending a frame takes
                  -- ~3 s at 115200 baud, and a baseline frozen that long would be
                  -- stale (slow input drift) and cause a false trigger on re-arm.
                  if base_init = '0' then
                     -- first sample after reset: start the baseline at the input
                     -- level instead of 0 (else it needs ~10 ms to settle)
                     base_acc(ch) <= x & to_unsigned(0, BASE_SHIFT);
                     over(ch)     := '0';
                  elsif state /= S_POST then
                     diff := signed(shift_left(resize(x, 18 + BASE_SHIFT), BASE_SHIFT))
                           - signed(resize(base_acc(ch), 18 + BASE_SHIFT));
                     nb   := signed(resize(base_acc(ch), 18 + BASE_SHIFT)) + shift_right(diff, BASE_SHIFT);
                     base_acc(ch) <= unsigned(nb(15 + BASE_SHIFT downto 0));
                  end if;
               end loop;
               base_init <= '1';
            else
               over := (others => '0');
            end if;

            case state is
               when S_IDLE =>
                  if arm = '1' then
                     fill_cnt   <= (others => '0');
                     force_pend <= force;    -- forget forces from before arming
                     state      <= S_ARMED;
                  end if;

               when S_ARMED =>
                  if sample_valid = '1' then
                     wr_ptr  <= wr_ptr + 1;
                     fill_ok := fill_cnt >= pre;
                     if fill_cnt /= DEPTH - 1 then
                        fill_cnt <= fill_cnt + 1;
                     end if;
                     trig := fill_ok and (force_pend = '1' or over /= "0000");
                     if trig then
                        force_pend  <= '0';
                        trig_time_r <= sample_cnt;
                        trig_mask_r <= over;         -- 0000 for a forced capture on a quiet input
                        if pre = DEPTH - 1 then
                           state <= S_DONE;          -- no post-trigger samples
                        else
                           post_cnt <= to_unsigned(DEPTH - 1, DEPTH_LOG2) - pre;
                           state    <= S_POST;
                        end if;
                     end if;
                  end if;

               when S_POST =>
                  if sample_valid = '1' then
                     wr_ptr <= wr_ptr + 1;
                     if post_cnt = 1 then
                        state <= S_DONE;
                     end if;
                     post_cnt <= post_cnt - 1;
                  end if;

               when S_DONE =>
                  if release = '1' then
                     state <= S_IDLE;
                  end if;
            end case;
         end if;
      end if;
   end process;

   armed     <= '1' when state = S_ARMED else '0';
   triggered <= '1' when state = S_POST else '0';
   done      <= '1' when state = S_DONE else '0';
   trig_mask <= trig_mask_r;
   trig_time <= trig_time_r;

end architecture rtl;
