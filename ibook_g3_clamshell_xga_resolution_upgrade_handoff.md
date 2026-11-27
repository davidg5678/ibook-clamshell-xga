# Project Handoff: iBook G3 (Clamshell) XGA (1024x768) Resolution Mod

## 1. Project Overview & Objective

* **Target Hardware:** Apple iBook G3 (Clamshell, Non-FireWire / Early Revision) with 4MB ATI Rage Mobility graphics.

* **Goal:** Override the hardcoded native SVGA (`800x600`) panel limit to support a swapped XGA (`1024x768`) LVDS LCD panel.

* **Baseline Assets Acquired:**

  * `clamshellmacrom.hex`: 1MB raw BootROM dump from the target Clamshell iBook (`800x600` baseline).

  * `snow41macrom.hex`: 1MB raw BootROM dump from a dual-USB "Snow" iBook (`1024x768` reference "Rosetta Stone").

## 2. Architectural Context

During the boot sequence on NewWorld PowerPC Macs, the ATI GPU does not execute self-contained initialization code. Instead, the **PowerPC G3 (32-bit, Big Endian)** host CPU reads the video driver out of the 1MB BootROM and writes configuration values directly to the ATI hardware registers over the AGP/PCI bus.

Early Clamshell iBooks do not rely on standard VESA EDID handshakes over I2C/DDC by default; they load a **Hardcoded Panel Profile** from the BootROM. There are two viable approaches to achieve `1024x768` output:

1. **Software / Firmware Approach:** Hex-editing the BootROM to replace the hardcoded `800x600` timing tables with `1024x768` timings from the Snow ROM.

2. **Hardware Spoofing Approach (The "iClam" Method):** Severing the motherboard's I2C/DDC display lines and injecting a custom VESA EDID block (via an ATMEL 93C46 EEPROM or an Arduino I2C slave) to force the ATI driver into VESA compliance mode.

## 3. Pathway A: BootROM Differential Analysis & Patching

### Tools & Environment Setup

* **Hex Editor:** 

* **Disassembler Settings (if inspecting instructions):**

  * **Architecture:** `PowerPC`

  * **Mode:** `32-bit`

  * **Endianness:** `Big Endian` *(Critical: PowerPC stores multi-byte values in Big Endian order).*

### Methodical Hex-Hunting Strategy

1. **Locate the Open Firmware Device Tree Node:**

   * Search (Text/String mode) for `AAPL,ndrv` or `ATI`.

   * Verify you are in the video driver node by looking for clustered Open Firmware property strings nearby: `name`, `device_type`, `display`, `model`, `compatible`, and `AAPL,logo`.

2. **Identify Driver Boundaries (Magic Numbers & Entropy):**

   * **Start Signatures:** Look for `F1` or `F2` (Open Firmware FCode bytecode header) or `4A 6F 79 21` (`Joy!` ASCII string, indicating a Mac OS 9 PEF Native Driver).

   * **End Signature (Entropy Drop):** Scroll past the high-entropy (chaotic) executable/data block until hitting a solid wall of low-entropy padding (`FF FF FF FF` or `00 00 00 00`), or until strings for a different subsystem appear (e.g., `AppleI2S`, `Airmac`, `Mace`).

3. **Differential Timing Table Search:**

   * Compare `clamshellmacrom.hex` and `snow41macrom.hex` side-by-side.

   * **Target Signatures (Big Endian):**

     * **Clamshell (`800x600`):** Width `800` = `03 20` | Height `600` = `02 58` (Look for sequences like `03 20 00 00 02 58` or `03 20 02 58`).

     * **Snow (`1024x768`):** Width `1024` = `04 00` | Height `768` = `03 00` (Look for sequences like `04 00 00 00 03 00` or `04 00 03 00`).

   * **Pixel Clock Verification:** For `1024x768 @ 60Hz`, look for a preceding 2-byte frequency value near `6500` decimal (`19 64` in hex, representing a \~65.00 MHz pixel clock).

### Patching Rules & Flashing

* **Strict Byte Preservation:** Overwrite bytes in-place. Never insert or delete bytes; the final file must remain exactly `1,048,576` bytes (`0x100000`).

* **Checksum Recalculation:** Before flashing, the Open Firmware/Sys-Config checksums must be recalculated (using community tools like `mac-rom-checksum.py` from 68kMLA / TinkerDifferent), or the machine will fail to chime/boot.

* **Flashing Command:**

  ```
  sudo ./flashrom -w patched_clamshell.bin -p anymem:address=0xfff00000,size=0x100000
  
  ```

## 4. Pathway B: Hardware I2C / EDID Spoofing (Prototyping Rig)

If the 4MB Clamshell FCode lacks XGA initialization routines entirely, spoofing an external EDID over the LVDS harness's `DDC_SDA` and `DDC_SCL` lines forces the OS-level driver to adopt `1024x768`.

### Hardware Requirements & Warnings

* **Logic Level Warning:** The iBook G3 I2C/DDC bus operates at **3.3V**. If using a 5V microcontroller (e.g., Arduino Uno/Nano), a **bidirectional logic level shifter** is mandatory to avoid damaging the ATI GPU.

* **Physical Modification:** Requires isolating/severing the `DDC_SDA` and `DDC_SCL` lines going to the LCD panel so the microcontroller can respond at I2C address `0x50` without bus contention.

### VESA 18-Byte Detailed Timing Descriptor (DTD) Reference

When constructing or validating the 128-byte EDID payload (specifically bytes `54–71`), the structure follows the VESA standard:

| Offset | Size | Parameter | 
| ----- | ----- | ----- | 
| `0–1` | 2 bytes | Pixel Clock (in 10 kHz units, Little Endian in EDID) | 
| `2` | 1 byte | Horizontal Active (lower 8 bits) | 
| `3` | 1 byte | Horizontal Blanking (lower 8 bits) | 
| `4` | 1 byte | Horizontal Active / Blanking (upper 4 bits each) | 
| `5` | 1 byte | Vertical Active (lower 8 bits) | 
| `6` | 1 byte | Vertical Blanking (lower 8 bits) | 
| `7` | 1 byte | Vertical Active / Blanking (upper 4 bits each) | 
| `8–11` | 4 bytes | Sync Offsets & Pulse Widths (Front/Back Porches) | 
| `12–13` | 2 bytes | Image Size (in mm) | 
| `14` | 1 byte | Border | 
| `15` | 1 byte | Flags (Interlace, Sync Polarity) | 
| `16–17` | 2 bytes | Reserved / Padding | 

### Arduino I2C Slave Emulator Sketch (Rapid Prototyping)

Use this sketch to dynamically test EDID payloads before committing to a permanent ATMEL `93C46` EEPROM chip:

```
#include <Wire.h>

// 128-byte EDID block template for 1024x768 @ 60Hz
// Note: Byte 127 must be updated with a valid 1-byte checksum (sum of all 128 bytes % 256 == 0)
byte edid_data[128] = {
  0x00, 0xFF, 0xFF, 0xFF, 0xFF, 0xFF, 0xFF, 0x00, // Header
  0x06, 0x10, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, // Vendor (Apple = 0x0610)
  0x01, 0x01, 0x03, 0x80, 0x30, 0x1B, 0x00, 0x78, // Version 1.3 & Basic Display Params
  0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, // Chromaticity
  0x00, 0x00, 0x00, 0x20, 0x00, 0x00, 0x01, 0x01, // Established Timings (1024x768 @ 60Hz bit set)
  0x01, 0x01, 0x01, 0x01, 0x01, 0x01, 0x01, 0x01, // Standard Timings (Unused)
  0x01, 0x01, 0x01, 0x01, 0x01, 0x01, 0x64, 0x19, // Byte 54-55: 65.00 MHz Pixel Clock (0x1964 LE)
  0x00, 0x40, 0x41, 0x00, 0x26, 0x30, 0x18, 0x88, // 1024x768 Active & Blanking Timings
  0x36, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x18, // Sync Offsets & Flags
  0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, // Descriptor 2 (Padding)
  0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00,
  0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, // Descriptor 3 (Padding)
  0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00,
  0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, // Descriptor 4 (Padding)
  0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00,
  0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00  // Byte 126: Extension Flag | Byte 127: Checksum
};

volatile int byte_ptr = 0;

void setup() {
  // 0x50 is the standard 7-bit I2C address for DDC/EDID EEPROMs
  Wire.begin(0x50);
  Wire.onReceive(receiveEvent);
  Wire.onRequest(requestEvent);
}

void receiveEvent(int howMany) {
  if (howMany >= 1) {
    byte_ptr = Wire.read() % 128;
  }
}

void requestEvent() {
  Wire.write(edid_data[byte_ptr]);
  byte_ptr = (byte_ptr + 1) % 128;
}

void loop() {
  // Handled via I2C interrupts
}

```

## 5. Immediate Next Steps & Reference Resources

1. **Isolate Driver Blocks in ImHex:** Extract the `AAPL,ndrv` / `ATI` segments from both `clamshellmacrom.hex` and `snow41macrom.hex` into separate `.hex` files to run a clean diff for `03 20 02 58` vs. `04 00 03 00`.

2. **Verify Checksum Tooling:** Locate the Open Firmware checksum script on **68kMLA.org** or **TinkerDifferent.com** before attempting any `flashrom` write operations.

3. **Key Documentation:**

   * *IEEE 1275-1994 Standard for Boot (Initialization Configuration) Firmware* (Open Firmware device tree & FCode specification).

   * *Writing FCode 3.x Programs* (Sun Microsystems).

   * *VESA Enhanced Extended Display Identification Data (E-EDID) Standard*.