# AGT Acquisition Board rev2 - bring-up steps A2 and A3
# MicroPython on a Raspberry Pi Pico 2. Press Enter to go on, Ctrl-C to stop.
# Everything is switched off again when the script ends.

from machine import ADC, Pin
import time

led = Pin(28, Pin.OUT, value=0)      # LED1
strobe = Pin(11, Pin.OUT, value=0)   # STROBE test point
pwr_en = Pin(9, Pin.OUT, value=0)    # A3.3V on/off
ref_en = Pin(10, Pin.OUT, value=0)   # VREF on/off
adc_cs = Pin(3, Pin.OUT, value=1)    # ADC not selected
vin_sense = ADC(26)                  # VIN through 68k/10k


def read_vin():
    total = 0
    for _ in range(200):
        total += vin_sense.read_u16()
        time.sleep_ms(1)
    return total / 200 / 65535 * 3.3 * 78 / 10


try:
    print("Step 1: LED1 blinks 5 times")
    for _ in range(5):
        led.value(1)
        strobe.value(1)
        time.sleep_ms(300)
        led.value(0)
        strobe.value(0)
        time.sleep_ms(300)

    print("Step 2: VIN read by the Pico: {:.2f} V".format(read_vin()))
    input("Compare with the multimeter, then press Enter to switch on A3.3V ")

    pwr_en.value(1)
    print("Step 3: A3.3V is ON. Expect about 3.3 V. VREF should still be 0 V")
    input("Measure, note the current, then press Enter to switch on VREF ")

    ref_en.value(1)
    time.sleep(1)
    print("Step 4: VREF is ON. Expect VREF 3.300 V and VOCM 1.65 V")
    input("Measure, note the current, then press Enter to switch off ")
finally:
    ref_en.value(0)
    time.sleep_ms(100)
    pwr_en.value(0)
    led.value(0)
    print("VREF and A3.3V are OFF")
