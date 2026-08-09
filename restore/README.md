# Restore tooling

One-shot restore of a Huawei B315s-22 to the working b43 state after a firmware
reflash. This directory holds the **source** of the restore tooling; the prebuilt
binaries it needs (kernel modules + firmware) are not in the git tree.

## Getting a runnable copy

`restore_router.py` expects a `b43stack/` directory beside it (the 6 `.ko` modules +
`firmware_b43/` + the load/boot scripts). Two ways to get it:

1. **Download the self-contained backup** (recommended) — the
   [`router-backup-*` release](../../releases) ships
   `b315s-b43-prebuilt.tar.gz`, which already contains `restore_router.py`,
   `b43stack/`, `stock_reference/`, and the full `RESTORE.md` runbook. Extract it and
   run from there.

2. **Rebuild from source** — run `../build_b43.sh` (and `../deploy/get_firmware.sh`),
   then assemble `b43stack/` from the produced modules + firmware. The modules'
   vermagic must be `3.4.5 preempt mod_unload ARMv7`.

## What `restore_router.py` does

After a fresh CFW reflash, once telnet answers on `192.168.8.1`:

```sh
python3 restore_router.py            # re-deploy everything, boot stays STOCK
python3 restore_router.py --arm-boot-swap   # also install the b43 boot swap (risky)
```

1. Pushes the b43 stack to `/online/b43stack/` — every file md5-checked against the
   local copy (256-byte base64 chunks over telnet; this router's telnetd corrupts the
   stream if pushed faster).
2. Re-applies the WiFi-to-LAN WebUI config unlock.
3. Preserves the pristine stock boot script as `wifi_poweron_43217.sh.orig`.

It leaves the router booting the stock `wl` driver (WiFi works normally); load b43 on
demand with `sh /online/b43stack/load_b43.sh`. Only `--arm-boot-swap` installs the
boot-time swap, which needs physical recovery readiness — see `RESTORE.md` in the
release tarball for the full runbook and the flash command.

`stock_reference/wifi_poweron_43217.sh.orig` here is the pristine stock WiFi boot
script (md5 `52107e170c9c5b12c1f764867d3c36c1`), pulled from a device, kept as a
reference in case the on-device `.orig` is ever lost.
