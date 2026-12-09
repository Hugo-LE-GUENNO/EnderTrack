# NeoPixel via SPI — Raspberry Pi 5

On RPi 5, the classic `rpi_ws281x` / `neopixel` GPIO approach no longer works reliably due to the new RP1 chip. EnderTrack automatically uses SPI instead.

## Wiring

| NeoPixel | RPi 5 pin |
|----------|-----------|
| DATA     | GPIO10 — MOSI (pin 19) |
| GND      | GND (pin 6) |
| 5V       | 5V (pin 2) — use external PSU for >10 LEDs |

## Setup

**1. Enable SPI**
```bash
sudo raspi-config
# Interface Options → SPI → Enable
```

**2. Install library**
```bash
pip install adafruit-circuitpython-neopixel-spi
```

**3. Run EnderTrack normally** — no `sudo` needed for SPI
```bash
python3 endertrack-server.py
```

The server prints `Light: NeoPixel SPI (RPi 5)` on startup if detected.

## Notes

- SPI0 is used (GPIO10/MOSI). Only one strip is supported per RPi (single SPI bus).
- Multiple logical lights on the same strip are supported via `start`/`end` pixel ranges.
- On RPi 4 and earlier, the classic GPIO/PWM backend is used automatically.
