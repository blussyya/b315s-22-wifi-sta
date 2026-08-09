# Native WiFi client (STA) mode for the Huawei B315s-22

Work log and build tooling for adding **native WiFi client / station (STA) mode** to a
Huawei B315s-22 LTE CPE router — a device whose stock firmware can only ever act as an
access point.

Goal: use the router as a **WiFi-to-LAN bridge** (join an upstream WiFi network, hand the
connection out over Ethernet), which the stock firmware cannot do on any released version.

## The device

| | |
|---|---|
| Model | Huawei B315s-22 (`WL1B310FM01`) |
| Platform | HiSilicon Balong V7R11 (Hi6921), ARMv7 |
| Kernel | Linux 3.4.5, `vermagic=3.4.5 preempt mod_unload ARMv7` |
| WiFi chip | Broadcom **BCM43217**, PCI `14e4:a8db` |
| Stock driver | `bcm43217.ko` (Broadcom `wl` 6.37.14.93 r469350), proprietary |

## Finding 1 — the stock driver has STA compiled out

The stock Huawei WiFi driver is **AP-only**. This was confirmed four independent ways:

1. **Runtime iovars** — `wl0` rejects `apsta` and `psta` with
   `Operation not supported on transport endpoint` (ENOTSUP).
2. **Binary string analysis** — the iovar *name strings* are absent from the driver
   binary entirely, i.e. never registered in the iovar table:

   | iovar | stock `bcm43217.ko` | DD-WRT `wl.ko` (STA-capable) |
   |---|---|---|
   | `apsta` | 0 | 1 |
   | `psta` | 0 | 1 |
   | `join` | 0 | 1 |
   | `wet_tunnel` | 0 | 1 |
   | `sta_retry_time` | 0 | 1 |

3. **Mode switch** — `wl -i wl0 ap 0` returns `Not STA` (BCME_NOTSTA, a string that lives
   inside the driver binary).
4. **Direct join** — `wl -i wl0 join <ssid> amode wpa2psk` returns `Unsupported`
   (BCME_UNSUPPORTED).

All four **firmware versions** available for this device (21.311 / 21.313 / 21.321 / 21.329)
ship the same AP-only build — this is consistent Huawei policy for the B310/B315 CPE line,
not a per-version accident.

**This is a software limitation, not a hardware one.** The BCM43217 silicon is fully
STA-capable — the same chip does client mode in the Netgear R6250 and Linksys EA6300/EA6400.

## Finding 2 — cross-version binary driver swaps cannot work

Dropping in a STA-capable `wl.ko` from DD-WRT (Netgear R6250, same BCM43217) fails, and it
fails for structural reasons, not fixable ones:

* The DD-WRT module has **no `vermagic`** at all → `insmod` returns `Exec format error`.
* Of its 275 required kernel symbols, **40 are missing** on this kernel — including core
  locking primitives (`_raw_spin_lock`, `_raw_spin_lock_bh`, `_raw_spin_lock_irqsave`),
  the whole `rfkill_*` subsystem, and DD-WRT-only modules (`emfc_*`, `igsc_*`).

The missing spinlock symbols are a giveaway: this kernel is **uniprocessor** (no
`CONFIG_SMP`), so spinlocks are inlined and the out-of-line symbols don't exist. DD-WRT's
driver also expects Broadcom SoC support compiled *into* the kernel. The two driver
ecosystems are fundamentally incompatible.

## Finding 3 — the mainline `b43` driver supports this exact chip

This is the path that works. From `drivers/bcma/host_pci.c` in mainline Linux:

```c
{ PCI_DEVICE(PCI_VENDOR_ID_BROADCOM, 43227) },	/* 0xa8db, BCM43217 (sic!) */
```

`0xa8db` is exactly our device. So:

* `bcma` binds our chip over PCI,
* `b43` drives BCM43217 (`BCMA_CHIP_ID_BCM43217`) with N-PHY support,
* `b43` is a **mac80211** driver → native STA, AP, monitor, and mesh modes.

### Why building modules is feasible here

The stock kernel's vermagic is `3.4.5 preempt mod_unload ARMv7` — note there is **no
`modversions`** field, i.e. `CONFIG_MODVERSIONS` is off. Symbol *versions* are therefore
not checked; only the vermagic string must match. That means out-of-tree modules can be
built without Huawei's (reportedly unbuildable) GPL kernel source.

The device also exposes `/proc/config.gz`, giving the **exact** kernel config. Every
vermagic-affecting option was verified against it:

| Option | Value | vermagic effect |
|---|---|---|
| `CONFIG_SMP` | not set | (no `SMP`) |
| `CONFIG_PREEMPT` | `y` | `preempt` |
| `CONFIG_MODULE_UNLOAD` | `y` | `mod_unload` |
| `CONFIG_MODVERSIONS` | not set | (no `modversions`) |
| `CONFIG_CPU_V7` | `y` | `ARMv7` |
| `CONFIG_THUMB2_KERNEL` | not set | (no `thumb2`) |
| `CONFIG_ARM_PATCH_PHYS_VIRT` | not set | (no `p2v8`) |

## Result — the full wireless stack loads on the stock kernel

Built with the **backports** project (v3.18.1) against vanilla Linux 3.4.5 configured to
reproduce the device's vermagic, cross-compiled with GCC 4.9.4 `arm-linux-gnueabi`.

Pre-flight symbol check: of **342** kernel symbols the stack needs, **0 are missing** on the
device (versus 40 missing for the DD-WRT module — a good predictor of the outcome).

All six modules load cleanly on the stock, unmodified Huawei kernel:

```
b43       391955  0 - Live 0xbf763000 (O)
bcma       40546  1 b43, Live 0xbf753000 (O)
ssb        44678  1 b43, Live 0xbf742000 (O)
mac80211  378497  1 b43, Live 0xbf6d0000 (O)
cfg80211  200051  2 b43,mac80211, Live 0xbf692000 (O)
compat     28879  5 b43,bcma,ssb,mac80211,cfg80211, Live 0xbf684000 (O)
```

### One patch was required

backports provides `clk_enable`/`clk_disable` stubs guarded only by `#ifndef CONFIG_COMMON_CLK`.
This kernel uses the *legacy* arch clk API (`CONFIG_HAVE_CLK=y`, `CONFIG_COMMON_CLK` unset)
and already exports both, so loading failed with:

```
compat: exports duplicate symbol clk_disable (owned by kernel)
```

See `patches/` — the stubs are disabled for this target.

## Status

- [x] Prove the stock driver cannot do STA (4 independent confirmations)
- [x] Rule out cross-version binary driver swap (symbol/ABI analysis)
- [x] Confirm mainline `b43`/`bcma` support BCM43217 / PCI `14e4:a8db`
- [x] Reproduce the exact stock vermagic from `/proc/config.gz`
- [x] Cross-compile `b43` + `mac80211` + `cfg80211` + `bcma` + `ssb` + `compat`
- [x] Verify 342/342 required kernel symbols present
- [x] Extract b43 firmware (117 blobs, N-PHY + MIMO microcode)
- [x] **Load the entire stack on the stock kernel**
- [x] Unbind `wl` from the PCI device without crashing (sysfs unbind)
- [ ] Bind `bcma`/`b43` to the chip and bring up `wlan0`  ← **current blocker**
- [ ] Associate to an upstream AP and bridge to LAN

### Handover attempt: what happened

`wl` and `b43` cannot both own PCI `0000:01:00.0`, so the device has to be handed over.
Three approaches, in increasing order of what we learned:

| Approach | Result |
|---|---|
| `rmmod wl` | **Kernel panic.** Takes the whole network stack down, not just WiFi. Never do this. |
| `echo 0000:01:00.0 > /sys/bus/pci/drivers/wl/unbind` | **Clean.** Returns 0, device stays fully responsive, `wl` releases the device. |
| `echo 0000:01:00.0 > /sys/bus/pci/drivers/bcma-pci-bridge/bind` | **Kernel panic** during `bcma` probe. |

So unbinding is safe; it's `bcma`'s probe of a chip **previously initialised by `wl`** that
dies. `bcma` starts by scanning the chip's ChipCommon core over PCI, and it is almost
certainly hitting register/power state that `wl` left behind — `wl`'s `.remove` releases
the *driver* binding but does not return the silicon to a power-on state.

The device's hardware watchdog (`/sbin/watchdogd 60 1740`) rebooted it automatically after
roughly 6 minutes, coming back on the stock driver with WiFi working. Nothing was
persisted, so a crash here is self-healing — but it does cost several minutes of downtime.

### Next step

Give `bcma` a **pristine, power-on chip** by preventing `wl` from ever touching it, rather
than taking it away afterwards. That means editing the boot-time WiFi bring-up
(`/system/bin/bcm43217/exe/wifi_poweron_43217.sh`) to load the b43 stack *instead of*
`bcm43217.ko`.

This is deliberately **not** done here, because a panic inside `b43`'s probe at boot would
happen before telnet is up — a crash loop that a power cycle cannot fix, requiring
emergency USB reflash to recover. It should be attempted with physical access to the
device, and with a try-then-fallback wrapper (see `../apply_all_mods/`) that reverts to the
stock driver if the b43 path fails.

## Repo layout

| Path | What |
|---|---|
| `build_b43.sh` | End-to-end build: toolchain → kernel → backports → modules |
| `patches/` | The `clk` duplicate-symbol fix |
| `config/huawei.config` | Exact kernel config pulled from `/proc/config.gz` |
| `analysis/` | Driver capability survey + symbol-compatibility scripts |
| `deploy/` | Transfer + load helpers (telnet/base64, no SSH on this device) |

## Reproducing

```sh
./build_b43.sh          # downloads toolchain + kernel + backports, builds modules
./deploy/push.sh        # transfers modules + firmware to the device
./deploy/load.sh        # insmods the stack in dependency order
```

## Credit / prior art

* [backports](https://backports.wiki.kernel.org/) — the modern-driver-on-old-kernel machinery
* [b43](https://wireless.wiki.kernel.org/en/users/drivers/b43) — open Broadcom driver
* [forth32/balongflash](https://github.com/forth32/balongflash),
  [balong-usbdload](https://github.com/forth32/balong-usbdload) — flashing/recovery
  ([English forks](https://github.com/blussyya))
* [Huawei-LTE-routers-mods](https://github.com/Huawei-LTE-routers-mods) — modfw kitchen (telnet/root)
