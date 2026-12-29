# Pico firmware

USB keyboard, absolute mouse and relative mouse, plus power/reset switching and LED sensing.
Written for the Pico (RP2040). Compiles cleanly (Pico SDK 2.3.1, Arm GCC 14.2). Not yet tested on hardware.

## Build (Debian)

```sh
sudo apt install git cmake build-essential gcc-arm-none-eabi libnewlib-arm-none-eabi libstdc++-arm-none-eabi-newlib
git clone --recurse-submodules https://github.com/raspberrypi/pico-sdk ~/pico-sdk
cmake -S firmware -B firmware/build -DPICO_SDK_PATH=$HOME/pico-sdk
cmake --build firmware/build
```

## Build (Windows)

With the portable tools in `%USERPROFILE%\pico-tools`:

```powershell
powershell -ExecutionPolicy Bypass -File tools\build-firmware.ps1
```

The result is `%USERPROFILE%\pico-tools\build\multikvm_pico.uf2`.

## Flash

Hold BOOTSEL while plugging the Pico in, then copy `multikvm_pico.uf2`
to the `RPI-RP2` drive. This replaces pico-hid; keep its `.uf2` if you want to go back.

## Wiring

| Pico | Connects to |
|---|---|
| GP20 (pin 26, TX) | CP2102 RXD |
| GP21 (pin 27, RX) | CP2102 TXD |
| GND | CP2102 GND |
| VSYS (pin 39) | CP2102 5V through a 1N5817 (stripe towards the Pico) |
| GP14 (pin 19) | power switch optocoupler |
| GP15 (pin 20) | reset switch optocoupler |
| GP16 (pin 21) | power LED optocoupler |
| GP17 (pin 22) | HDD LED optocoupler |

The optocoupler circuits are in the [installation guide](../docs/INSTALL.md#3-wiring). pico-hid's GP22 jumper is not used.

## Test

With the Pico's USB in the target and the CP2102 in any computer with `pyserial`:

```sh
python3 tools/kvmtest.py /dev/ttyUSB0
```

Check in this order:

1. `status` shows USB connected.
2. `type hello` and `key ctrl+alt+delete`.
3. `move 0.5 0.5`, `click right`, then `rel 20 0`.
4. Typing in the target's BIOS setup.
5. Front panel, with a multimeter on the optocoupler outputs first: `power`, `reset`, `status`.
6. Shut the target down, then `power` to start it again.
