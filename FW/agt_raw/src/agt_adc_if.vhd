-------------------------------------------------------------------------------
-- agt_adc_if.vhd
-- Airgun target, raw-capture firmware: ADC clocking, data capture and
-- decimation for the four AD9203 converters.
--
-- * The ADC clock is clk / ADC_DIV (ADC_DIV even, >= 4). With clk = 40 MHz and
--   ADC_DIV = 4 the ADCs run at 10 MS/s.
-- * The data buses are registered every clock cycle (meant to be packed into
--   the IOB input flip-flops) and the value is taken 3/4 of an ADC period
--   after the ADC clock's rising edge, well after the AD9203 output delay.
-- * DECIM consecutive ADC samples are summed per channel (box-car average:
--   anti-alias filter + less noise). The output is the plain sum, unsigned,
--   10 bits + log2(DECIM) bits wide, in a 16-bit field. Divide by DECIM on the
--   PC to get ADC codes.
--   Defaults: 10 MS/s / 8 = 1.25 MS/s output rate, sum range 0..8184.
-- * All four channels are sampled on the same clock edge, so their relative
--   timing is exact.
-------------------------------------------------------------------------------
library ieee;
use ieee.std_logic_1164.all;
use ieee.numeric_std.all;

entity agt_adc_if is
   generic (
      ADC_DIV       : integer := 4;      -- clk cycles per ADC sample (even, >= 4)
      DECIM         : integer := 8;      -- ADC samples summed per output sample (1..64)
      ADC_TWOS_COMP : boolean := false   -- true if the ADCs output two's complement
   );
   port (
      clk          : in  std_logic;
      rst          : in  std_logic;
      adc_clk      : out std_logic;
      ad0          : in  std_logic_vector(9 downto 0);
      ad1          : in  std_logic_vector(9 downto 0);
      ad2          : in  std_logic_vector(9 downto 0);
      ad3          : in  std_logic_vector(9 downto 0);
      -- decimated output: channel n in bits 16*n+15 downto 16*n
      sample       : out std_logic_vector(63 downto 0);
      sample_valid : out std_logic       -- 1-cycle pulse per output sample
   );
end entity agt_adc_if;

architecture rtl of agt_adc_if is

   type acc_array_t is array (0 to 3) of unsigned(15 downto 0);

   signal phase     : integer range 0 to ADC_DIV - 1 := 0;
   signal adc_clk_r : std_logic := '0';

   signal din0_q, din1_q, din2_q, din3_q : std_logic_vector(9 downto 0) := (others => '0');

   -- keep the input registers in the IOBs (also set "Pack I/O registers into IOBs"
   -- = For Inputs Only, or -pr i, in the map options)
   attribute iob : string;
   attribute iob of din0_q : signal is "true";
   attribute iob of din1_q : signal is "true";
   attribute iob of din2_q : signal is "true";
   attribute iob of din3_q : signal is "true";

   signal acc       : acc_array_t := (others => (others => '0'));
   signal dec_cnt   : integer range 0 to DECIM - 1 := 0;
   signal sample_r  : std_logic_vector(63 downto 0) := (others => '0');
   signal valid_r   : std_logic := '0';

   function to_offset_bin(d : std_logic_vector(9 downto 0)) return unsigned is
      variable v : std_logic_vector(9 downto 0);
   begin
      v := d;
      if ADC_TWOS_COMP then
         v(9) := not d(9);
      end if;
      return unsigned(v);
   end function;

begin

   -- input registers, every clock cycle
   process (clk)
   begin
      if rising_edge(clk) then
         din0_q <= ad0;
         din1_q <= ad1;
         din2_q <= ad2;
         din3_q <= ad3;
      end if;
   end process;

   process (clk)
      variable x   : unsigned(15 downto 0);
      variable s   : unsigned(15 downto 0);
      variable din : std_logic_vector(9 downto 0);
   begin
      if rising_edge(clk) then
         valid_r <= '0';

         if rst = '1' then
            phase     <= 0;
            adc_clk_r <= '0';
            dec_cnt   <= 0;
            acc       <= (others => (others => '0'));
         else
            -- phase counter; the ADC clock rises on the edge after phase = ADC_DIV-1
            -- and stays high for ADC_DIV/2 cycles
            if phase = ADC_DIV - 1 then
               phase <= 0;
            else
               phase <= phase + 1;
            end if;

            if phase = ADC_DIV - 1 or phase < ADC_DIV / 2 - 1 then
               adc_clk_r <= '1';
            else
               adc_clk_r <= '0';
            end if;

            -- din*_q now holds the bus sampled ADC_DIV-1 cycles after the ADC clock
            -- edge (75 ns at 40 MHz / 4): take it.
            if phase = ADC_DIV - 1 then
               for ch in 0 to 3 loop
                  case ch is
                     when 0      => din := din0_q;
                     when 1      => din := din1_q;
                     when 2      => din := din2_q;
                     when others => din := din3_q;
                  end case;
                  x := resize(to_offset_bin(din), 16);
                  s := acc(ch) + x;
                  if dec_cnt = DECIM - 1 then
                     sample_r(16 * ch + 15 downto 16 * ch) <= std_logic_vector(s);
                     acc(ch) <= (others => '0');
                  else
                     acc(ch) <= s;
                  end if;
               end loop;

               if dec_cnt = DECIM - 1 then
                  dec_cnt <= 0;
                  valid_r <= '1';
               else
                  dec_cnt <= dec_cnt + 1;
               end if;
            end if;
         end if;
      end if;
   end process;

   adc_clk      <= adc_clk_r;
   sample       <= sample_r;
   sample_valid <= valid_r;

end architecture rtl;
