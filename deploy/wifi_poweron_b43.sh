#!/system/bin/busybox sh
#
# B315s-22: bring WiFi up on the mainline b43/mac80211 stack instead of the
# proprietary bcm43217.ko, so the chip supports client/STA mode.
#
# The key difference from the runtime handover (which panicked): bcm43217.ko is
# never loaded, so bcma probes a chip in its power-on state rather than one the
# proprietary driver already initialised.
#
# If anything short of a kernel panic goes wrong, this falls back to the stock
# driver and the router comes up exactly as before.

LOG=/online/b43_boot.log
B=/online/b43stack
echo "=== b43 boot attempt $(date) ===" > $LOG

PRODUCTNAME=$(cat /proc/productname)
if [ -e /system/bin/bcm43217/nv/"$PRODUCTNAME"_43217pa.nvm ]; then
    NVM_PATH=/system/bin/bcm43217/nv/"$PRODUCTNAME"_43217pa.nvm
else
    NVM_PATH=/system/bin/bcm43217/nv/43217epa.nvm
fi

stock_fallback() {
    echo "--> falling back to stock bcm43217.ko" >> $LOG
    # tear down anything b43-side that loaded, so wl gets a clean bus
    for m in b43 bcma ssb mac80211 cfg80211 compat; do
        lsmod | grep -q "^$m " && rmmod $m >> $LOG 2>&1
    done
    /system/bin/insmod /system/bin/bcm43217/driver/bcm43217.ko nvram_path=$NVM_PATH >> $LOG 2>&1
    /system/bin/bcm43217/exe/wl msglevel 0 >/dev/null 2>&1
    /system/bin/bcm43217/exe/wl phymsglevel 0 >/dev/null 2>&1
    cp -rf /system/bin/bcm43217/nv/bcm43217_nvm.txt /var/nvram/
    /app/bin/wlconf wl0 up /var/nvram/bcm43217_nvm.txt >/dev/null 2>&1
    /app/bin/eapd -c /var/nvram/bcm43217_nvm.txt >/dev/null 2>&1
    /app/bin/wlconf wl0 start /var/nvram/bcm43217_nvm.txt >/dev/null 2>&1
    busybox ifconfig wl0 up >/dev/null 2>&1
    /app/bin/wlconf wl0 down /var/nvram/bcm43217_nvm.txt >/dev/null 2>&1
    busybox ifconfig wl0 down >/dev/null 2>&1
    busybox killall -9 eapd >/dev/null 2>&1
    echo "--> stock driver path complete" >> $LOG
    exit 0
}

# Firmware lives on /online because /lib is a ramdisk wiped every boot.
mkdir -p /lib/firmware
rm -rf /lib/firmware/b43
cp -r "$B/firmware_b43" /lib/firmware/b43 2>>$LOG
echo "firmware files: $(ls /lib/firmware/b43 2>/dev/null | wc -l)" >> $LOG

echo "--> loading b43 stack" >> $LOG
for m in compat cfg80211 mac80211 ssb bcma b43; do
    /system/bin/insmod "$B/$m.ko" >> $LOG 2>&1
    if ! lsmod | grep -q "^$m "; then
        echo "!! $m failed to load" >> $LOG
        stock_fallback
    fi
    echo "   $m loaded" >> $LOG
done

# Give bcma/b43 a moment to probe PCI 14e4:a8db and register a netdev.
sleep 5

echo "--- bcma binding ---" >> $LOG
ls /sys/bus/pci/drivers/bcma-pci-bridge/ 2>/dev/null | grep 0000 >> $LOG
echo "--- interfaces ---" >> $LOG
busybox ifconfig -a 2>/dev/null | grep -E "^wlan|^wl" >> $LOG

if busybox ifconfig -a 2>/dev/null | grep -q "^wlan0"; then
    echo "*** SUCCESS: wlan0 present - b43 is driving the chip ***" >> $LOG
    busybox ifconfig wlan0 up >> $LOG 2>&1
    echo "b43 stack active; wl0/AP not started. Configure with iw/wpa_supplicant." >> $LOG
    exit 0
fi

echo "!! no wlan0 appeared" >> $LOG
stock_fallback
