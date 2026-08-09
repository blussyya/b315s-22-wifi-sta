#!/bin/bash
# Build the mainline b43/mac80211 wireless stack for the Huawei B315s-22's
# stock Linux 3.4.5 kernel (Balong V7R11 / Hi6921, ARMv7).
#
# Produces modules whose vermagic exactly matches the device:
#     3.4.5 preempt mod_unload ARMv7
#
# No Huawei kernel source is needed: CONFIG_MODVERSIONS is off on this device,
# so only the vermagic string has to match, and /proc/config.gz gives us the
# exact kernel config to reproduce it from vanilla sources.
set -e

WORK="${WORK:-$(pwd)/build}"
JOBS="${JOBS:-$(nproc)}"
KVER=3.4.5
BPVER=3.18.1-1
GCCVER=4.9.4

mkdir -p "$WORK"
cd "$WORK"

echo "==> 1/6  ARM cross toolchain (GCC $GCCVER, arm-linux-gnueabi)"
# Era-appropriate GCC: modern compilers cannot build 3.4-era kernels cleanly.
[ -d gcc-$GCCVER-nolibc ] || {
  curl -sL -o gcc-arm.tar.xz \
    "https://mirrors.edge.kernel.org/pub/tools/crosstool/files/bin/x86_64/$GCCVER/x86_64-gcc-$GCCVER-nolibc-arm-linux-gnueabi.tar.xz"
  tar xf gcc-arm.tar.xz
}
export PATH="$WORK/gcc-$GCCVER-nolibc/arm-linux-gnueabi/bin:$PATH"

echo "==> 2/6  libmpfr.so.4 (GCC $GCCVER needs it; modern distros ship .so.6)"
[ -f compatlib/inst/lib/libmpfr.so.4 ] || {
  mkdir -p compatlib && cd compatlib
  curl -sL -o mpfr.tar.xz https://ftp.gnu.org/gnu/mpfr/mpfr-3.1.6.tar.xz
  tar xf mpfr.tar.xz && cd mpfr-3.1.6
  ./configure --prefix="$WORK/compatlib/inst" --disable-static --enable-shared >/dev/null
  make -j"$JOBS" >/dev/null && make install >/dev/null
  cd "$WORK"
}
export LD_LIBRARY_PATH="$WORK/compatlib/inst/lib:$LD_LIBRARY_PATH"

echo "==> 3/6  Linux $KVER source"
[ -d linux-$KVER ] || {
  curl -sL -o linux-$KVER.tar.xz "https://cdn.kernel.org/pub/linux/kernel/v3.x/linux-$KVER.tar.xz"
  tar xf linux-$KVER.tar.xz
}

echo "==> 4/6  Configure kernel to reproduce the device vermagic"
cd "linux-$KVER"
cp "$(dirname "$0")/config/huawei.config" .config
# Huawei's ARCH_V711/HI6930 don't exist upstream. ARCH_DOVE is the closest
# stand-in that provides BOTH CPU_V7 (for the "ARMv7" vermagic tag) and PCI
# (our WiFi chip is PCI 14e4:a8db, so bcma needs BCMA_HOST_PCI).
./scripts/config --disable ARCH_VERSATILE --enable ARCH_DOVE --enable PCI --enable CPU_V7
yes "" | make ARCH=arm CROSS_COMPILE=arm-linux-gnueabi- HOSTCFLAGS="-O2 -fcommon" oldconfig >/dev/null
make ARCH=arm CROSS_COMPILE=arm-linux-gnueabi- HOSTCFLAGS="-O2 -fcommon" modules_prepare -j"$JOBS" >/dev/null
KDIR="$PWD"
cd "$WORK"

echo "==> 5/6  backports $BPVER"
[ -d "backports-$BPVER" ] || {
  curl -sL -o "backports-$BPVER.tar.xz" \
    "https://cdn.kernel.org/pub/linux/kernel/projects/backports/stable/v${BPVER%-*}/backports-$BPVER.tar.xz"
  tar xf "backports-$BPVER.tar.xz"
  # This kernel has the legacy arch clk API; backports' stubs collide with it.
  patch -p0 -d "backports-$BPVER" < "$(dirname "$0")/patches/0001-compat-no-duplicate-clk-symbols.patch" || true
}
cd "backports-$BPVER"

echo "==> 6/6  Build b43 + bcma + ssb + mac80211 + cfg80211 + compat"
make KLIB="$KDIR" KLIB_BUILD="$KDIR" ARCH=arm CROSS_COMPILE=arm-linux-gnueabi- defconfig-b43 >/dev/null
make KLIB="$KDIR" KLIB_BUILD="$KDIR" ARCH=arm CROSS_COMPILE=arm-linux-gnueabi- -j"$JOBS" >/dev/null

OUT="$WORK/../out"
mkdir -p "$OUT"
for m in compat/compat.ko drivers/bcma/bcma.ko drivers/ssb/ssb.ko \
         net/wireless/cfg80211.ko net/mac80211/mac80211.ko \
         drivers/net/wireless/b43/b43.ko; do
  cp "$m" "$OUT/"
  arm-linux-gnueabi-strip --strip-debug "$OUT/$(basename "$m")"
done

echo
echo "Modules in $OUT:"
for f in "$OUT"/*.ko; do
  printf '  %-14s %8s  %s\n' "$(basename "$f")" "$(stat -c%s "$f")" \
    "$(readelf -p .modinfo "$f" | grep -o 'vermagic=.*')"
done
echo
echo "Device expects: vermagic=3.4.5 preempt mod_unload ARMv7"
echo "Next: extract firmware (see deploy/get_firmware.sh), then deploy/push.sh"
