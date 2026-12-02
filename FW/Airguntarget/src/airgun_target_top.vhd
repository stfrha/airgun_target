library UNISIM;
use UNISIM.VCOMPONENTS.all;

library IEEE;
use IEEE.std_logic_1164.all;
use IEEE.numeric_std.all;

entity AIRGUN_TARGET_TOP is
  port(

   -- Analogue video in
   MV135      : in  std_logic_vector(9 downto 0);  -- Digital video data from ADC
   MV225      : in  std_logic_vector(9 downto 0);  -- Digital video data from ADC
   MV315      : in  std_logic_vector(9 downto 0);  -- Digital video data from ADC
   MV45       : in  std_logic_vector(9 downto 0);  -- Digital video data from ADC

   
   DH1        : in std_logic;          -- DH1 40MHz clock from DSP.
   FRESET_N   : in std_logic;          -- Active low reset from VMX


   -- Check that RXD and TXD does not pass through a buffer. If so, the buffer drivers need to enabled
   RXD        : in std_logic;          -- uart
   TXD        : out std_logic;         -- uart

   CLK_0      : out std_logic;         -- Clock to ADC.
   CLK_1      : out std_logic;         -- Clock to ADC.

   THA        : out std_logic_vector(2 downto 0);  -- Address lines to threshold DAC
   THD        : out std_logic_vector(7 downto 0);  -- Data lines to threshold DAC
   THWR_N     : out std_logic;                     -- Write line to threshold DAC
   VID_BITE   : out std_logic_vector(3 downto 0); -- Video BIT switch enable, channel 0-3.
   FBITETR    : out std_logic; -- Built in test pulse train
   WA0        : out std_logic_vector(17 downto 0); -- LUT memory 0 address.
   WA1        : out std_logic_vector(17 downto 0); -- LUT memory 1 address.
   WBE0_N     : out std_logic_vector(1 downto 0); -- LUT memory 0 byte control.
   WBE1_N     : out std_logic_vector(1 downto 0); -- LUT memory 1 byte control.
   WCE_N      : out std_logic_vector(1 downto 0);  -- LUT memory chip select.
   WOE_N      : out   std_logic;    -- LUT memory output enable.
   WWE_N      : out   std_logic;    -- LUT memory write enable.
   DHOLD_N    : out std_logic;                     -- DSP Hold. Tells the DSP to tristate DSP bus
   DINT_N     : out std_logic_vector(2 downto 0);  -- DSP external interrupt
   DOE_N      : out std_logic;                     -- DSP SRAM & FLASH output enable.
   YID        : out std_logic_vector(15 downto 0); -- Internal Y bus to VMX.
   YIRDY_N    : out std_logic;                     -- Internal Y bus rdy to VMX. 
   BINEN_N    : out  std_logic_vector(1 downto 0); -- bit 0: Y-bus direction control. Input en. Default.
   BOUTEN_N   : out  std_logic_vector(1 downto 0); -- bit 0: Y-bus direction control. Output enable.
   EXTRA      : out   std_logic_vector(7 downto 0);  -- Extra signals.
   LED_N      : out std_logic_vector(1 downto 0);
   P_CTRL     : out std_logic_vector(3 downto 0)  -- Peak video switch control
);
end entity AIRGUN_TARGET_TOP;

architecture rtl of AIRGUN_TARGET_TOP is

---------------------------------------------------------------------------
-- Constant declarations
---------------------------------------------------------------------------
   -- ADC clock generation
   constant ADC_FS : integer := 768000;            -- [samples per second]
   constant CLK_F : integer := 40000000;           -- [Hz]
   constant ADC_HALF_PERIOD : integer := CLK_F / ADC_FS / 2;

-------------------------------------------------------------------------------
-- Define signals
-------------------------------------------------------------------------------
  signal CLK_40 : std_logic;
  signal dh1_b : std_logic;
  signal clk_40_ub : std_logic;

   -- ADC clock generation
   signal adc_clk_counter : unsigned(6 downto 0);
   signal adc_clk : std_logic;
   signal adc_clk_transit : std_logic;
   signal adc_clk_en : std_logic;


 -------------------------------------------------------------------------------
 -- Xilinx components declarations
 ------------------------------------------------------------------------------- 
  component IBUFG
    port(
      O : out std_logic;
      I : in  std_logic
      );
  end component;

  component BUFG
    port(
      O : out std_logic;
      I : in  std_logic
      );
  end component;

  component DCM
    port(
      DSSEN    : in  std_logic := 'X';
      STATUS   : out std_logic_vector(7 downto 0);
      PSDONE   : out std_logic;
      PSCLK    : in  std_logic := 'X';
      PSEN     : in  std_logic := 'X';
      PSINCDEC : in  std_logic := 'X';
      RST      : in  std_logic := 'X';
      CLKFB    : in  std_logic := 'X';
      CLKIN    : in  std_logic := 'X';
      LOCKED   : out std_logic;
      CLKFX180 : out std_logic;
      CLKFX    : out std_logic;
      CLK2X    : out std_logic;
      CLK2X180 : out std_logic;
      CLK270   : out std_logic;
      CLKDV    : out std_logic;
      CLK180   : out std_logic;
      CLK90    : out std_logic;
      CLK0     : out std_logic
      );
  end component;
  
  begin
  
      
  XCMP70 : IBUFG
    port map(
      O => dh1_b,
      I => DH1);
      
  XCMP71 : BUFG
    port map(
      O => CLK_40,
      I => clk_40_ub); 
     

  XCMP72 : DCM
    port map(
      DSSEN    => open,
      STATUS   => open,
      PSDONE   => open,
      PSCLK    => open,
      PSEN     => open,
      PSINCDEC => open,
      RST      => FRESET_N,
      CLKFB    => CLK_40,
      CLKIN    => dh1_b,
      LOCKED   => open,
      CLKFX180 => open,
      CLKFX    => open,
      CLK2X    => open,
      CLK2X180 => open,
      CLK270   => open,
      CLKDV    => open,
      CLK180   => open,
      CLK90    => open,
      CLK0     => clk_40_ub);
      
      

---------------------------------------------------------------------------
-- Airgun target instansiation
---------------------------------------------------------------------------
airgun_target_0 : entity work.airgun_target
   generic map (
      SAMPLE_FREQ    => ADC_FS
   )
   port map (
      clk            => CLK_40,
      reset_n        => FRESET_N,
      
      ce             => adc_clk_en,

      mv135          => mv135,
      mv225          => mv225,
      mv315          => mv315,
      mv45           => mv45,
      
      rxd            => rxd,
      txd            => txd
   );


---------------------------------------------------------------------------
-- ADC clock generation process
---------------------------------------------------------------------------
   adc_clk_p : process (CLK_40)
   begin
      if rising_edge(CLK_40) then
         adc_clk_transit <= '0';
         adc_clk_en <= '0';
         
         if adc_clk_counter < ADC_HALF_PERIOD - 1 then
            adc_clk_counter <= adc_clk_counter + 1;
         else
            if adc_clk = '0' then
               adc_clk_en <= '1';
            end if;
            adc_clk_transit <= '1';
            adc_clk_counter <= (others => '0');
         end if;

         if adc_clk_transit = '1' then
            adc_clk <= not adc_clk ;
         end if;
         
         if FRESET_N = '0' then
            adc_clk_counter <= (others => '0');
            adc_clk <= '0';
            adc_clk_transit <= '0';
         end if;
      end if;
   end process adc_clk_p;

      
      
 -------------------------------------------------------------------------------
 -- Concurrent statements
 -------------------------------------------------------------------------------     
---------------------------------------------------------------------------
-- ADC clock signals
---------------------------------------------------------------------------
   CLK_0 <= adc_clk;  
   CLK_1 <= adc_clk;  

   THA <= (others => '0');
   THD <= (others => '0');
   THWR_N <= '1';
   VID_BITE <= (others => '0');
   FBITETR <= '0';
   WA0 <= (others => '0');
   WA1 <= (others => '0');
   WBE0_N <= (others => '1');
   WBE1_N <= (others => '1');
   WCE_N <= (others => '1');
   WOE_N <= '1';
   WWE_N <= '1';
   DHOLD_N <= '1';
   DINT_N <= (others => '1');
   DOE_N <= '1';
   YID <= (others => '0');
   YIRDY_N <= '1';
   BINEN_N <= (others => '1');
   BOUTEN_N <= (others => '1');
   EXTRA <= (others => '0');
   LED_N <= "01";
   P_CTRL <= (others => '0');
   
end;
       
