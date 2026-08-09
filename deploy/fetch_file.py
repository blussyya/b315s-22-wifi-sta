import os
HOST = os.environ.get("B315_HOST", "192.168.8.1")
USER = os.environ.get("B315_USER", "root")
PASSWORD = os.environ.get("B315_PASS", "")  # set B315_PASS to your telnet root password
import socket, time, base64, sys

def recv_until_prompt(s, timeout=60):
    s.settimeout(2)
    buf = b""
    t0 = time.time()
    while time.time() - t0 < timeout:
        try:
            chunk = s.recv(65536)
            if not chunk:
                break
            buf += chunk
            if buf.rstrip().endswith(b"# ") and b"ENDOFDATA" in buf:
                break
        except socket.timeout:
            if b"ENDOFDATA" in buf:
                break
    return buf

remote_path = sys.argv[1]
local_path = sys.argv[2]

s = socket.create_connection((HOST, 23), timeout=5)
s.setsockopt(socket.IPPROTO_TCP, socket.TCP_NODELAY, 1)
time.sleep(1)
s.recv(65536)
s.sendall(USER.encode() + b"\r\n"); time.sleep(0.7); s.recv(65536)
s.sendall(PASSWORD.encode() + b"\r\n"); time.sleep(1.5)
try:
    s.recv(65536)
except Exception:
    pass

s.sendall(f"busybox base64 {remote_path}; echo ENDOFDATA\r\n".encode())
out = recv_until_prompt(s).decode(errors="replace")
s.close()

lines = out.splitlines()
b64lines = []
started = False
for ln in lines:
    t = ln.strip()
    if "busybox base64" in t:
        started = True
        continue
    if not started:
        continue
    if "ENDOFDATA" in t:
        break
    if t and all(c in "ABCDEFGHIJKLMNOPQRSTUVWXYZabcdefghijklmnopqrstuvwxyz0123456789+/=" for c in t):
        b64lines.append(t)

data = base64.b64decode("".join(b64lines))
with open(local_path, "wb") as f:
    f.write(data)
print(f"wrote {len(data)} bytes to {local_path}")
