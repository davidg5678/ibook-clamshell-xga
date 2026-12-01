# Hardware

## The iBook side

The clamshell iBook (Apple called it P1) has an ATI Rage Mobility-L with 4 MB of video memory, and drives its screen over a single LVDS channel at 18-bit colour. The stock panel is 12.1" 800×600, running at 40 MHz.

There's enough video memory for 1024×768 in millions of colours (that takes 3 MB), so no compromises there.

## The panel

I used a **Samsung LTN121X1-L02**: 12.1", 1024×768, single-channel 18-bit LVDS, 65 MHz. The firmware drives the standard VESA 1024×768 at 60 Hz, which is what that panel expects. Other 12.1" XGA panels with the same kind of interface will probably work too, but I haven't tried any.

The connector is different from the stock panel's, so you'll need an adapter cable.

You don't need to worry about which panel the iBook *thinks* is connected. The driver reads some ID pins on the panel connector and picks one of several built-in panel profiles. I've made every 12.1" profile 1024×768, so whichever one it picks, you get the right result. (Mine shows up as an LG, even though it's a Samsung.)

## Shield your LVDS cable

At 65 MHz the LVDS signals are a lot fussier than at the stock 40 MHz. My first hand-made adapter cable gave a noisy picture, with speckle everywhere and streaks trailing off bright edges. It looked exactly like a driver bug, and I spent a while chasing it in the firmware before realising it was the cable.

A shielded cable with tightly twisted pairs fixed it completely. If you see noise, look at the wiring first: keep the pairs twisted all the way to the connectors, shield them, keep them short and the same length, and route them away from the backlight driver.

## Backlight

I used an LED backlight board that takes its on/off and brightness signals from the iBook. Brightness control only works once the OS has loaded its display driver.

## Still to come

The adapter cable pinout, parts list and photos. Contributions welcome.
