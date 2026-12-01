# Hardware: the panel and its wiring

## The machine

- **iBook G3 clamshell**, `PowerBook2,1`, Apple codename **P1**.
- **Graphics:** ATI Rage Mobility-L (`1002:4C4E`) with 4 MB of VRAM; device-tree name `ATY,RageM_Lp`.
- **LCD interface:** single-channel LVDS, 18-bit colour (6 bits per channel, dithered to millions by the OS).
- **Stock panel:** 12.1" 800×600 at a 40 MHz pixel clock.

At 1024×768 and 32 bits per pixel the framebuffer takes 3 MB of the 4 MB. 16- and 32-bit both fit, and the driver's own bandwidth check allows both.

## The panel used

**Samsung LTN121X1-L02**, 12.1", 1024×768:
- single-channel, 18-bit LVDS;
- 65 MHz typical pixel clock;
- 1344 × 806 total timing, which matches VESA 1024×768 @ 60 Hz.

The firmware drives VESA 1024×768 @ 60 Hz (65 MHz). Any 12.1" single-channel 18-bit LVDS panel that accepts that timing should work the same way, but only this one has been tested.

The panel has to fit the clamshell's bezel and lid, and its connector differs from the stock panel's, so an adapter harness is needed.

### Panel identification

The driver reads the panel-ID lines from the panel connector and picks one of its built-in panel records (Sharp, Samsung, Sanyo, IBM, LG 12.1"; Apple 14.1"). Unknown codes fall back to the Samsung 12.1" record.

The firmware gives **every** 12.1" record the same XGA values. So it doesn't matter which record a new panel and harness happen to select: this setup senses as `LG 12.1",LVDS`, and the original panel sensed as `Samsung 12.1"`. Details: [WRITEUP.md §2.3](WRITEUP.md#23-how-the-ndrv-chooses-the-panel-and-modes).

## The wiring lesson: shield the LVDS pairs

At 65 MHz each LVDS pair carries about 455 Mbit/s, much more than the stock panel's 40 MHz. The first, hand-wired adapter harness produced:

- speckle across the whole picture;
- horizontal streaks trailing bright edges;
- noise that looked exactly like a driver or timing bug.

Several firmware changes were made chasing it before a photo of the boot framebuffer showed correct geometry with the same noise. With no OS driver involved at that point, the cause had to be the signal. A **shielded harness with tightly twisted pairs** fixed it completely.

If you see noise, fix the wiring before suspecting the firmware: keep the pairs twisted all the way to the connector, shield them, keep them short and equal in length, and keep them away from the inverter or backlight driver.

## Backlight

The build used an LED backlight driver board that takes its enable and brightness (PWM) signals from the iBook. Without a display driver (the boot framebuffer only), there's no brightness control.

## Pinout and harness details

*To be added:* the adapter harness pinout (iBook LCD connector → panel connector), the parts used, and photos. Contributions are welcome.
