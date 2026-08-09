#!/system/bin/busybox sh
# Load the mainline b43/mac80211 wireless stack on the B315s-22.
#
# SAFE to run: b43 cannot take the WiFi chip while the stock `wl` driver holds
# it, so this only loads the modules. It does NOT touch the running AP.
#
# /lib is a ramdisk and is wiped on every boot, so the firmware is re-copied
# from /online each time.

set -e
B=/online/b43stack

echo "==> installing b43 firmware into /lib/firmware/b43"
mkdir -p /lib/firmware
rm -rf /lib/firmware/b43
cp -r "$B/firmware_b43" /lib/firmware/b43
echo "    $(ls /lib/firmware/b43 | wc -l) firmware files"

echo "==> loading modules in dependency order"
for m in compat cfg80211 mac80211 ssb bcma b43; do
    if lsmod | grep -q "^$m "; then
        echo "    $m already loaded"
        continue
    fi
    insmod "$B/$m.ko" && echo "    $m OK" || echo "    $m FAILED"
done

echo
lsmod | grep -E "^(b43|bcma|ssb|mac80211|cfg80211|compat) " || true
echo
echo "Stack loaded. The chip is still owned by the stock 'wl' driver, so b43"
echo "has no device yet. Handing it over crashes bcma's probe (see README);"
echo "the chip must come up unbound from power-on instead."
