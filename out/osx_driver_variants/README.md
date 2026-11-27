# Tiger 1.0b58 driver variants (bisecting the Mac OS X hang)

Each `XGADRV/DRV_x.BIN` is a complete `ATIDriver.bundle/Contents/MacOS/ATIDriver` for Mac OS X 10.4,
stock device name `ATY,RageM_Lp`. They differ only in which of the XGA changes are applied to the
RageMobility_L 1.0b58 panel tables (keys 3,4,5,6,8). Built with `tools/patch_osx_atidriver.py --keep-name [--only=|--skip=]`.

Groups: **geom** = mode ID, width, height, timing ID; **clock** = 40 -> 65 MHz; **ctrl** = panel-control word
0x00830274 -> 0x00030274; **edid** = built-in EDID detailed timing -> 1024x768; **lists** = P1 mode lists.

| Var | Changes applied | MD5 | Expectation |
|---|---|---|---|
| A | none (Apple original) | e5cf6d9af4e495a04a1b7ba60f39d6fa | boots 800x600 |
| B | all | 4d01ce8490cd4af9990c069ff843ac2b | known to hang |
| C | ctrl only | 2ea3ff37c3d596e0c4fbd04e05b2de9e | boots 800x600 |
| D | edid only | 993d409abe0469236a6355a0418c7e98 | |
| E | lists only | cfe5d410472917d8313f0ffc835d3770 | |
| F | all except ctrl | 0a44458292791787b7511c51dba952dc | **boots 1024x768 millions** |
| G | all except clock | 4477b0afa64f3afac89193d4c02e449c | |
| H | all except edid | 93672f881638f4ffe6c8ff5edb6034f9 | |
| I | all except lists | ea7b7f2523ffad9195943b79b8de6b5f | |
| J | geom + clock only | 7fad3de683af8c327cc222fba31eeaf5 | boots 800x600 (1024 not offered) |
| K | **ROM 1.0b32 from fix 9** in b58's slot (`tools/make_b32_bundle.py`) | 32b5dac63c53be38424903e8ae48fd1a | **freezes like fix 9** (test bench for b32) |
| L | K with Control calls 7 SetInterrupt, 11 SetSync, 22/23 HW cursor, 25 SetPowerState, 0x80/0x84/0xC0 private -> controlErr | 52cd60afbe753b45b6e627eb6d596010 | bisect b32's OS X hang |
| N | **K + register-base fix**: code 0x3634 returns AAPL,address[0] (logical BAR0) instead of the physical BAR0 from config space (`--fix-regbase`) | 1128fefb59a356563974f9100438a98a | the panic fix; should boot 1024x768 |
| M | K with every Control call except 0 Reset, 2 SetMode, 9 SetDefaultMode, 10 SwitchMode -> controlErr | (see build) | if L still freezes |

Test: on the iBook, single-user `sh /xga.sh drv X` (copies the file, clears kext caches, powers off), then
start with Command+Power held until the long tone so the stock recovery ROM runs and Mac OS X uses the disk driver.

**With fix 8b flashed** (`out/xga_fix8b_diskdrv_main_only/`: fix 8 but the ROM driver keeps Apple's 1904 date),
Mac OS X always rejects the ROM driver and uses the disk one, so a normal startup tests the variant.
