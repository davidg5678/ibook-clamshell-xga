#!/bin/sh
# iBook XGA debug helper for Mac OS X 10.4. Copy it to /xga.sh on the Mac OS X disk
# (from Mac OS 9, or a USB stick in multi-user). See docs/DEVELOPING.md.
# Run from single-user mode (Cmd-S):
#   sh /xga.sh cap    snapshot driver state, start 1-second logger, then start the system (sh /etc/rc)
#   sh /xga.sh done   after a freeze: repair disk, save system.log, reboot (then start up in Mac OS 9)
#   sh /xga.sh ttys   put the normal login window back (undo the getty change)
#   sh /xga.sh noaccel  disable ATIRagePro.kext (2D/3D accelerator) + login window back, then reboot
#   sh /xga.sh accel    re-enable ATIRagePro.kext, then reboot
#   sh /xga.sh nonet    disable the built-in Ethernet driver (UniNEnet), then reboot
#   sh /xga.sh net      re-enable the Ethernet driver, then reboot
#   sh /xga.sh debug    turn on verbose boot + NMI kernel debugger (Cmd+Power at a freeze), then reboot
#   sh /xga.sh nodebug  turn that off again, then reboot
#   sh /xga.sh kdp      Ethernet driver back + debug boot-args (one step), then reboot; then use cap
#   sh /xga.sh drv X    install driver variant X (A-J) from /XGADRV, then power off.
#                       Test it by starting with Cmd+Power held until the long tone (recovery ROM).
K=/System/Library/Extensions/ATIRagePro.kext
KOFF=/System/Library/ATIRagePro.kext.off
L=/XGA-logs
PATH=/bin:/sbin:/usr/bin:/usr/sbin; export PATH
EXT=/System/Library/Extensions

prep() {
  if mount | grep ' on / ' | grep -q read-only; then
    /sbin/fsck -fy
    /sbin/mount -uw / || { echo "*** mount -uw / failed"; exit 1; }
  fi
  mkdir -p $L
}

case "$1" in
cap)
  prep
  dmesg > $L/dmesg_su.txt 2>&1
  kextstat > $L/kextstat_su.txt 2>&1
  ioreg -l -w0 > $L/ioreg_su.txt 2>&1
  sync
  echo; echo "===== PHOTOGRAPH THIS ====="
  grep -iE 'ndrv|vram|RageM|IONDRV' $L/dmesg_su.txt | tail -12
  grep -iE 'ati|ndrv|graphics' $L/kextstat_su.txt | cut -c1-110
  echo "==========================="; echo
  ( trap '' HUP
    while :; do
      ifconfig en0 2>/dev/null | grep -q 10.77.0.2 || ifconfig en0 inet 10.77.0.2 netmask 255.255.255.0 alias 2>/dev/null
      { uptime; echo "== dmesg"; dmesg; echo "== kextstat"; kextstat; echo "== ps"; ps axww; echo "== ioreg"; ioreg -w0 | grep -i -A4 'RageM'; } > $L/dm.new 2>&1
      mv $L/dm.new $L/dm.txt
      sync
      sleep 1
    done ) > /dev/null 2>&1 &
  echo "logger running. Starting the system in 10 s (photo time)..."
  sleep 10
  sh /etc/rc
  echo; echo "rc finished. If it has not frozen after ~1 minute, type:  exit"
  ;;
done)
  prep
  cp /var/log/system.log $L/system_log.txt 2>/dev/null
  ls -l $L
  sync
  echo "saved. Rebooting in 5 s - hold Option and pick Mac OS 9."
  sleep 5
  reboot
  ;;
ttys)
  prep
  cp -p /etc/ttys.orig /etc/ttys && echo "login window restored"
  grep '^console' /etc/ttys
  ;;
noaccel)
  prep
  [ -f /etc/ttys.orig ] && cp -p /etc/ttys.orig /etc/ttys && echo "login window restored"
  if [ -d $K ]; then mv $K $KOFF && echo "ATIRagePro.kext moved out"; else echo "ATIRagePro.kext already out"; fi
  rm -f /System/Library/Extensions.mkext /System/Library/Extensions.kextcache
  touch /System/Library/Extensions
  ls -d /System/Library/ATIRagePro* /System/Library/Extensions/ATIRagePro* 2>/dev/null
  sync
  echo "Rebooting in 5 s. Let it boot normally (hold Cmd-V for verbose if you like)."
  sleep 5
  reboot
  ;;
accel)
  prep
  if [ -d $KOFF ]; then mv $KOFF $K && echo "ATIRagePro.kext put back"; fi
  chown -R root:wheel $K; chmod -R go-w $K
  rm -f /System/Library/Extensions.mkext /System/Library/Extensions.kextcache
  touch /System/Library/Extensions
  sync
  echo "Rebooting in 5 s."
  sleep 5
  reboot
  ;;
nonet)
  prep
  for k in $EXT/*.kext; do
    if grep -q UniNEnet $k/Contents/Info.plist 2>/dev/null; then
      b=`basename $k`; mv $k /System/Library/$b.off && echo "moved out $b"
    fi
  done
  rm -f /System/Library/Extensions.mkext /System/Library/Extensions.kextcache
  touch $EXT
  ls -d /System/Library/*.off
  sync
  echo "Rebooting in 5 s. Let it boot normally."
  sleep 5
  reboot
  ;;
net)
  prep
  for k in /System/Library/*.kext.off; do
    case $k in *ATIRagePro*) continue;; esac
    b=`basename $k .off`; mv $k $EXT/$b && chown -R root:wheel $EXT/$b && chmod -R go-w $EXT/$b && echo "put back $b"
  done
  rm -f /System/Library/Extensions.mkext /System/Library/Extensions.kextcache
  touch $EXT
  sync
  echo "Rebooting in 5 s."
  sleep 5
  reboot
  ;;
debug)
  prep
  echo "old boot-args: `nvram boot-args 2>&1`" | tee -a $L/bootargs.txt
  nvram boot-args="-v debug=0x14e"
  echo "new boot-args: `nvram boot-args 2>&1`" | tee -a $L/bootargs.txt
  sync
  echo "Rebooting in 5 s. Hold Cmd-S again, then: sh /xga.sh cap"
  sleep 5
  reboot
  ;;
kdp)
  prep
  for k in /System/Library/*.kext.off; do
    [ -d "$k" ] || continue
    case $k in *ATIRagePro*) continue;; esac
    b=`basename $k .off`; mv $k $EXT/$b && chown -R root:wheel $EXT/$b && chmod -R go-w $EXT/$b && echo "put back $b"
  done
  rm -f /System/Library/Extensions.mkext /System/Library/Extensions.kextcache
  touch $EXT
  echo "old boot-args: `nvram boot-args 2>&1`" | tee -a $L/bootargs.txt
  nvram boot-args="-v debug=0x14e"
  echo "new boot-args: `nvram boot-args 2>&1`" | tee -a $L/bootargs.txt
  sync
  echo "Rebooting in 5 s. Hold Cmd-S again, then: sh /xga.sh cap"
  sleep 5
  reboot
  ;;
drv)
  prep
  v=`echo "$2" | tr a-z A-Z`
  f=/XGADRV/DRV_$v.BIN
  [ -f $f ] || { echo "*** no $f (use a letter A-J)"; exit 1; }
  T=$EXT/AppleNDRV/ATIDriver.bundle/Contents/MacOS/ATIDriver
  [ -f /ATIDriver.original ] || cp -p $T /ATIDriver.original
  cp $f $T && chown root:wheel $T && chmod 644 $T
  [ -f /etc/ttys.orig ] && cp -p /etc/ttys.orig /etc/ttys
  rm -f /System/Library/Extensions.mkext /System/Library/Extensions.kextcache
  touch $EXT
  sync
  echo "variant $v installed: `md5 -q $T`"
  echo "variant $v installed `md5 -q $T`" >> $L/drvtests.txt
  echo "Powering off in 5 s. Then start up normally (disk-driver test ROM) - or hold Cmd+Power to the LONG tone (stock recovery ROM)."
  sleep 5
  halt
  ;;
nodebug)
  prep
  nvram boot-args="-v"
  echo "boot-args: `nvram boot-args 2>&1`"
  sync; sleep 3; reboot
  ;;
*)
  echo "usage: sh /xga.sh cap | done | ttys | noaccel | accel | nonet | net | debug | nodebug | kdp | drv X"
  ;;
esac
