#!/bin/bash
cd /home/blus/router-mod/kernel_build/backports-3.18.1-1
export PATH="/home/blus/router-mod/kernel_build/gcc-4.9.4-nolibc/arm-linux-gnueabi/bin:$PATH"
NM=arm-linux-gnueabi-nm
MODS="compat/compat.ko drivers/bcma/bcma.ko drivers/ssb/ssb.ko net/wireless/cfg80211.ko net/mac80211/mac80211.ko drivers/net/wireless/b43/b43.ko"

: > /tmp/provided.txt
: > /tmp/required.txt
for m in $MODS; do
  $NM --defined-only "$m" 2>/dev/null | awk '{print $3}' >> /tmp/provided.txt
  $NM -u "$m" 2>/dev/null | awk '{print $2}' >> /tmp/required.txt
done
sort -u -o /tmp/provided.txt /tmp/provided.txt
sort -u -o /tmp/required.txt /tmp/required.txt
comm -23 /tmp/required.txt /tmp/provided.txt > /tmp/need_from_kernel.txt
echo "required: $(wc -l < /tmp/required.txt)"
echo "provided by module set: $(wc -l < /tmp/provided.txt)"
echo "must come from kernel: $(wc -l < /tmp/need_from_kernel.txt)"
