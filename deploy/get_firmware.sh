#!/bin/bash
# Extract b43 firmware blobs for the BCM43217 (N-PHY).
#
# b43 needs firmware cut out of a proprietary Broadcom driver. The stock Huawei
# bcm43217.ko cannot be used as the source - b43-fwcutter only knows the layout
# of specific upstream Broadcom releases and rejects Huawei's custom build
# ("unknown MD5sum"). broadcom-wl 5.100.138 is the version b43 documents for
# N-PHY parts, and it yields the n0*/ucode*_mimo blobs this chip needs.
set -e

WORK="${WORK:-$(pwd)/build}"
OUT="${OUT:-$(pwd)/out/firmware_b43}"
mkdir -p "$WORK" && cd "$WORK"

echo "==> b43-fwcutter"
[ -d b43-fwcutter-019 ] || {
  curl -sL -o b43-fwcutter.tar.bz2 https://bues.ch/b43/fwcutter/b43-fwcutter-019.tar.bz2
  tar xf b43-fwcutter.tar.bz2
  make -C b43-fwcutter-019 >/dev/null
}

echo "==> broadcom-wl 5.100.138 (firmware source)"
[ -d broadcom-wl-5.100.138 ] || {
  curl -sL -o broadcom-wl-5.100.138.tar.bz2 \
    https://sources.openwrt.org/broadcom-wl-5.100.138.tar.bz2
  tar xjf broadcom-wl-5.100.138.tar.bz2
}

echo "==> extracting"
rm -rf "$OUT" && mkdir -p "$(dirname "$OUT")"
./b43-fwcutter-019/b43-fwcutter -w "$(dirname "$OUT")/fwtmp" \
  broadcom-wl-5.100.138/linux/wl_apsta.o >/dev/null
mv "$(dirname "$OUT")/fwtmp/b43" "$OUT"
rmdir "$(dirname "$OUT")/fwtmp" 2>/dev/null || true

echo "Extracted $(ls "$OUT" | wc -l) firmware files to $OUT"
echo "N-PHY initvals: $(ls "$OUT" | grep -c '^n[0-9]')   MIMO microcode: $(ls "$OUT" | grep -c 'ucode.*mimo')"
echo "On the device these go in /lib/firmware/b43/"
