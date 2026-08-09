#!/usr/bin/env python3
"""
Restore the B315s-22 to "where we were" after a fresh CFW reflash.

This does NOT flash firmware. Flash the rooted CFW first (see RESTORE.md /
../fw), let the router boot on stock WiFi, confirm telnet works, THEN run this.

What it restores, in order:
  1. The working b43/mac80211 wireless stack -> /online/b43stack/
     (6 kernel modules + 117 firmware blobs + load_b43.sh + wifi_poweron_b43.sh)
     verifies every file by md5 against the local copy.
  2. The WiFi-to-LAN WebUI config unlock (stawpsenabled + wifistation enable).
  3. A pristine stock-boot-script backup at
     /system/bin/bcm43217/exe/wifi_poweron_43217.sh.orig (only if missing).

What it deliberately does NOT do:
  * It does not install the b43 boot-swap over wifi_poweron_43217.sh. That step
    is the risky one (a panic in b43's probe at boot precedes telnet and needs
    USB reflash to recover) and must be done by hand with recovery ready --
    see RESTORE.md. After this script the router boots stock and you load b43
    on demand with:  sh /online/b43stack/load_b43.sh
  * It does not touch the dead R6250 "candidate_wl.ko" path.

Usage:
    python3 restore_router.py [--host 192.168.8.1] [--user root]
                              [--password WifiExt2026!] [--arm-boot-swap]

    --arm-boot-swap   ALSO install wifi_poweron_b43.sh as the boot WiFi script.
                      Only pass this with the recovery cable/boot-pin ready.
"""
import socket, time, base64, sys, os, argparse, hashlib

SCRIPT_DIR = os.path.dirname(os.path.abspath(__file__))
STACK_DIR = os.path.join(SCRIPT_DIR, "b43stack")

# Files pushed to /online/b43stack/. firmware_b43/ is handled separately (tar).
STACK_FILES = [
    "compat.ko", "cfg80211.ko", "mac80211.ko", "ssb.ko", "bcma.ko", "b43.ko",
    "load_b43.sh", "wifi_poweron_b43.sh",
]


def md5_local(path):
    h = hashlib.md5()
    with open(path, "rb") as f:
        for blk in iter(lambda: f.read(65536), b""):
            h.update(blk)
    return h.hexdigest()


def recv_all(s, timeout=0.5):
    s.settimeout(timeout)
    buf = b""
    try:
        while True:
            chunk = s.recv(65536)
            if not chunk:
                break
            buf += chunk
    except socket.timeout:
        pass
    return buf


def connect(host, user, password):
    s = socket.create_connection((host, 23), timeout=5)
    s.setsockopt(socket.IPPROTO_TCP, socket.TCP_NODELAY, 1)
    recv_all(s, 1.5)
    s.sendall(user.encode() + b"\r\n")
    recv_all(s, 1)
    s.sendall(password.encode() + b"\r\n")
    banner = recv_all(s, 1.5).decode(errors="replace")
    if "#" not in banner and "~" not in banner:
        print("!! login may have failed; banner was:\n" + banner)
    return s


def run_cmd(s, cmd, wait=2, label=None, quiet=False):
    if not quiet:
        print(f"$ {label or cmd}")
    s.sendall(cmd.encode() + b"\r\n")
    out = recv_all(s, wait).decode(errors="replace")
    if not quiet:
        print(out)
    return out


def push_file(s, local_path, remote_path, verify_md5=None):
    with open(local_path, "rb") as f:
        data = f.read()
    b64 = base64.b64encode(data).decode()
    print(f"  push {os.path.basename(local_path)} ({len(data)} bytes) -> {remote_path}")
    run_cmd(s, f"rm -f {remote_path}.b64; touch {remote_path}.b64", wait=1, quiet=True)
    # 256 bytes / 0.04s drain is the empirically reliable rate for this router's
    # telnetd -- pushing harder (512B / 0.012s) corrupts the stream (md5 fails).
    # A full drain every 100 chunks catches the socket buffer up on long files.
    CHUNK = 256
    for n, i in enumerate(range(0, len(b64), CHUNK)):
        s.sendall(f"echo -n '{b64[i:i+CHUNK]}' >> {remote_path}.b64\r\n".encode())
        recv_all(s, 0.04)
        if n % 100 == 99:
            recv_all(s, 0.3)
    out = run_cmd(
        s,
        f"busybox base64 -d {remote_path}.b64 > {remote_path}; rm -f {remote_path}.b64; md5sum {remote_path}",
        wait=6, quiet=True,
    )
    want = verify_md5 or md5_local(local_path)
    ok = want in out
    print(f"    md5 {'OK' if ok else 'MISMATCH'} ({want})")
    return ok


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--host", default="192.168.8.1")
    ap.add_argument("--user", default="root")
    ap.add_argument("--password", default="WifiExt2026!")
    ap.add_argument("--arm-boot-swap", action="store_true",
                    help="Also install wifi_poweron_b43.sh as the boot WiFi script (risky; have recovery ready)")
    args = ap.parse_args()

    for f in STACK_FILES:
        p = os.path.join(STACK_DIR, f)
        if not os.path.isfile(p):
            sys.exit(f"missing bundled file: {p}")
    fw_dir = os.path.join(STACK_DIR, "firmware_b43")
    fw_files = sorted(os.listdir(fw_dir)) if os.path.isdir(fw_dir) else []
    if len(fw_files) < 100:
        sys.exit(f"firmware_b43 looks incomplete ({len(fw_files)} files)")

    s = connect(args.host, args.user, args.password)

    print("\n=== Step 1: b43 wireless stack -> /online/b43stack/ ===")
    run_cmd(s, "mkdir -p /online/b43stack", label="(mkdir)", quiet=True)
    all_ok = True
    for f in STACK_FILES:
        all_ok &= push_file(s, os.path.join(STACK_DIR, f), f"/online/b43stack/{f}")
    run_cmd(s, "chmod 755 /online/b43stack/*.sh", quiet=True)

    print(f"\n  firmware_b43: {len(fw_files)} blobs (pushing as one tar)")
    # Tar the firmware locally, push once, extract on device -- far faster than
    # 117 separate base64 transfers.
    import tarfile, tempfile
    tf = tempfile.NamedTemporaryFile(suffix=".tar", delete=False)
    tf.close()
    with tarfile.open(tf.name, "w") as tar:
        for fn in fw_files:
            tar.add(os.path.join(fw_dir, fn), arcname=fn)
    run_cmd(s, "rm -rf /online/b43stack/firmware_b43; mkdir -p /online/b43stack/firmware_b43",
            quiet=True)
    push_file(s, tf.name, "/online/b43stack/fw.tar")
    os.unlink(tf.name)
    out = run_cmd(s, "cd /online/b43stack/firmware_b43 && busybox tar xf ../fw.tar && rm -f ../fw.tar && ls | wc -l",
                  wait=8, label="(extract firmware)")
    print(f"    device now has {out.strip().splitlines()[-2] if out.strip() else '?'} firmware files (want {len(fw_files)})")

    print("\n=== Step 2: WiFi-to-LAN config unlock ===")
    run_cmd(s, "cp /data/userdata/wifi/config.xml /data/userdata/wifi/config.xml.bak 2>/dev/null; "
               "cp /data/userdata/wifistation/config.xml /data/userdata/wifistation/config.xml.bak 2>/dev/null",
            label="(backup existing configs)", quiet=True)
    run_cmd(s, "printf '<?xml version=\"1.0\" encoding=\"UTF-8\"?>\\n<config>\\n<nvswitch>1</nvswitch>\\n<ssid0/>\\n<ssid1/>\\n<wififeature>\\n<stawpsenabled>1</stawpsenabled>\\n</wififeature>\\n</config>\\n' > /data/userdata/wifi/config.xml")
    run_cmd(s, "printf '<?xml version=\"1.0\" encoding=\"UTF-8\" ?>\\n<config>\\n<enable>1</enable>\\n<sta_policy>0</sta_policy>\\n<oper_profile_cp>0</oper_profile_cp>\\n<sta_sim_relation>0</sta_sim_relation>\\n<maxwifisignal>4</maxwifisignal>\\n</config>\\n' > /data/userdata/wifistation/config.xml")

    print("\n=== Step 3: preserve pristine stock boot script ===")
    run_cmd(s, "mount -o remount,rw /system", label="(remount /system rw)", quiet=True)
    run_cmd(s, "[ -f /system/bin/bcm43217/exe/wifi_poweron_43217.sh.orig ] || "
               "cp /system/bin/bcm43217/exe/wifi_poweron_43217.sh /system/bin/bcm43217/exe/wifi_poweron_43217.sh.orig",
            label="(backup stock boot script if not already)")

    if args.arm_boot_swap:
        print("\n=== Step 4: ARM b43 boot swap (RISKY) ===")
        run_cmd(s, "cp /online/b43stack/wifi_poweron_b43.sh /system/bin/bcm43217/exe/wifi_poweron_43217.sh && "
                   "chmod 755 /system/bin/bcm43217/exe/wifi_poweron_43217.sh",
                label="(install b43 boot script)")
        run_cmd(s, "md5sum /system/bin/bcm43217/exe/wifi_poweron_43217.sh", label="(verify)")
        print("  !! On next boot b43 drives the chip. If it panics before telnet,")
        print("  !! USB-reflash to recover. Log will be at /online/b43_boot.log")
    else:
        print("\n=== boot script left STOCK ===")
        print("  Router will boot on the proprietary wl driver (WiFi works normally).")
        print("  Load b43 on demand:  sh /online/b43stack/load_b43.sh")
        print("  To arm the boot swap later: re-run with --arm-boot-swap (recovery ready).")

    print("\nDone." + ("" if all_ok else "  (one or more module md5s mismatched -- re-run)"))
    s.close()


if __name__ == "__main__":
    main()
