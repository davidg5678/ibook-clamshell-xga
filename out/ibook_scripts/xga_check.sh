#!/bin/sh
# Health check for the XGA clamshell iBook under Mac OS X 10.4 (run as the normal user).
# From the modern Mac:   ssh ibook 'sh -s' < out/ibook_scripts/xga_check.sh
# On the iBook itself:   sh xga_check.sh
# Read-only: it changes nothing.

PATH=/bin:/sbin:/usr/bin:/usr/sbin; export PATH
pass() { echo "  PASS  $*"; }
warn() { echo "  WARN  $*"; }
info() { echo "  info  $*"; }

echo "== System"
info "`sw_vers -productName` `sw_vers -productVersion` (`sw_vers -buildVersion`), `uname -v | sed 's/;.*//'`"
system_profiler SPHardwareDataType 2>/dev/null | grep -E 'Machine Model|Boot ROM|Memory|CPU Speed' | sed 's/^ */  info  /'
info "uptime:`uptime | sed 's/.*up/ up/; s/,  *[0-9]* user.*//'`"

echo "== Firmware: ROM display driver (fix 10)"
# Once Mac OS X runs, driver,AAPL,MacOS,PowerPC holds the driver's DriverDescription
# ('mtej' + version + nameInfoStr[32] + version): version 09998000 = the ROM driver,
# 0100603a = Tiger's 1.0b58 from disk.  Before that (or in the device-tree plane) it is
# the PEF container itself, whose date e72e7880 marks fix 7 and later.
for P in `ioreg -l -w0 2>/dev/null | grep -o '"driver,AAPL,MacOS,PowerPC" = <[0-9a-f]*' | sed 's/.*<//' | cut -c1-96 | sort -u`; do
  case $P in
    6d74656a*) V=`echo "$P" | cut -c81-88`
               case $V in
                 09998000) pass "display driver in use: ROM RageMobility_L, version 9.9.9 (09998000)";;
                 0100603a) warn "display driver in use: Tiger's disk 1.0b58 (0100603a), not the ROM driver";;
                 *) warn "display driver version $V";;
               esac;;
    4a6f7921*) D=`echo "$P" | cut -c33-40`
               [ "$D" = "e72e7880" ] && pass "ROM driver PEF date e72e7880 (2026)" || warn "ROM driver PEF date $D (expected e72e7880)";;
  esac
done
K=`kextstat 2>/dev/null | grep 'ndrv.ATY,RageM_Lp'`
echo "$K" | grep -q '(9\.9\.9)' && pass "kextstat: ROM ndrv 9.9.9 loaded" || warn "ROM ndrv 9.9.9 not in kextstat: $K"
L=/var/log/system.log
N=`grep -n 'kernel\[0\]: standard timeslicing' $L 2>/dev/null | tail -1 | cut -d: -f1`
if [ -n "$N" ]; then
  B=`tail -n +$N $L`
  echo "$B" | grep -q 'too old' && warn "this boot logged 'ROM ndrv ... too old' (disk driver in use)" || pass "no 'ROM ndrv too old' this boot"
  V=`echo "$B" | grep -o 'vram \[[0-9a-f:]*\]' | tail -1`
  [ "$V" = "vram [91800000:00400000]" ] && pass "VRAM mapping $V (4 MB, stock-name quirk)" || warn "VRAM mapping '$V' (expected vram [91800000:00400000])"
else
  info "no kernel boot marker in $L (log rotated?)"
fi
M=`md5 -q /System/Library/Extensions/AppleNDRV/ATIDriver.bundle/Contents/MacOS/ATIDriver 2>/dev/null`
case $M in
  e5cf6d9af4e495a04a1b7ba60f39d6fa) pass "disk ATIDriver is Apple's stock Tiger driver (ROM-only setup)";;
  *) warn "disk ATIDriver is not stock (md5 $M) - see out/osx_driver_variants/README.md";;
esac

echo "== Display"
system_profiler SPDisplaysDataType 2>/dev/null | grep -E 'Chipset Model|VRAM|Resolution|Depth|Display Type|Mirror|Quartz Extreme' | sed 's/^ */  info  /'
R=`system_profiler SPDisplaysDataType 2>/dev/null | grep 'Resolution'`
echo "$R" | grep -q '1024 x 768' && pass "running at 1024 x 768" || warn "resolution: $R"
info "panel: `ioreg -l -w0 -n ATY,RageM_Lp | grep -o '"ATY,Panel" = <[^>]*>' | head -1`"

echo "== 2D/3D acceleration (ATIRagePro.kext)"
if kextstat 2>/dev/null | grep -qi 'ATIRagePro'; then
  pass "ATIRagePro.kext loaded: `kextstat | grep -i ATIRagePro | awk '{print $6, $7}'`"
else
  if [ -d /System/Library/ATIRagePro.kext.off ]; then
    warn "ATIRagePro.kext disabled (in /System/Library/ATIRagePro.kext.off) - enable: sudo sh /xga.sh accel"
  else
    warn "ATIRagePro.kext not loaded"
  fi
fi
A=`ioreg -w0 | grep -c 'class ATIRagePro'`
[ "$A" -gt 0 ] && pass "accelerator service attached (class ATIRagePro)" || warn "no ATIRagePro accelerator service in the I/O Registry"
ioreg -l -w0 | grep -q '"IOAccelTypes"' && pass "framebuffer advertises IOAccelTypes" || warn "framebuffer has no IOAccelTypes"
# In use, not just loaded: the window server opens a 2D context and a surface on the
# accelerator.  IOKitDiagnostics counts the live objects by class.
C2=`ioreg -l -w0 | grep -o '"IOATIRPro2DContext"=[0-9]*' | head -1 | cut -d= -f2`
CS=`ioreg -l -w0 | grep -o '"IOATIRProSurface"=[0-9]*' | head -1 | cut -d= -f2`
CU=`ioreg -l -w0 | grep -o '"IOAccelerationUserClient"=[0-9]*' | head -1 | cut -d= -f2`
GL=`ioreg -l -w0 | grep -o '"IOATIRProGLContext"=[0-9]*' | head -1 | cut -d= -f2`
if [ "${C2:-0}" -gt 0 ] && [ "${CS:-0}" -gt 0 ]; then
  pass "accelerator in use: ${C2} 2D context(s), ${CS} surface(s), ${CU:-0} client(s) open (window server)"
else
  warn "accelerator loaded but not in use (2D contexts: ${C2:-0}, surfaces: ${CS:-0})"
fi
info "OpenGL contexts on the accelerator right now: ${GL:-0} (non-zero only while a 3D app runs)"

echo "== Leftovers from testing"
grep -q '^console.*loginwindow' /etc/ttys && pass "/etc/ttys: login window (stock)" || warn "/etc/ttys console is not loginwindow - restore: sh /xga.sh ttys (single-user)"
BA=`nvram boot-args 2>/dev/null | cut -f2-`
[ -z "$BA" ] && pass "boot-args empty" || info "boot-args: '$BA' (sh /xga.sh nodebug to clear debug flags)"
ls -d /System/Library/*.kext.off 2>/dev/null | sed 's/^/  info  disabled kext: /'

echo "== Crashes"
if [ -f /Library/Logs/panic.log ]; then
  info "panic.log: `grep -c 'panic(' /Library/Logs/panic.log` panic(s); newest entry dated: `grep -E '^[A-Z][a-z]{2} [A-Z][a-z]{2} ' /Library/Logs/panic.log | tail -1`"
else
  pass "no /Library/Logs/panic.log"
fi

echo "== Power"
pmset -g 2>/dev/null | grep -E 'sleep|displaysleep|disksleep|womp' | sed 's/^ */  info  /'
echo "done."
