import os
HOST = os.environ.get("B315_HOST", "192.168.8.1")
USER = os.environ.get("B315_USER", "root")
PASSWORD = os.environ.get("B315_PASS", "")  # set B315_PASS to your telnet root password
import socket, time, base64, sys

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

local_path = sys.argv[1]
remote_path = sys.argv[2]

with open(local_path, "rb") as f:
    data = f.read()
b64 = base64.b64encode(data).decode()
print(f"File size: {len(data)} bytes, base64 size: {len(b64)} chars")

s = socket.create_connection((HOST, 23), timeout=5)
s.setsockopt(socket.IPPROTO_TCP, socket.TCP_NODELAY, 1)
recv_all(s, 1.5)
s.sendall(USER.encode() + b"\r\n")
recv_all(s, 1)
s.sendall(PASSWORD.encode() + b"\r\n")
recv_all(s, 1.5)

s.sendall(f"rm -f {remote_path}.b64; touch {remote_path}.b64\r\n".encode())
recv_all(s, 1)

CHUNK = 256
total_chunks = (len(b64) + CHUNK - 1) // CHUNK
t0 = time.time()
for idx, i in enumerate(range(0, len(b64), CHUNK)):
    chunk = b64[i:i+CHUNK]
    cmd = f"echo -n '{chunk}' >> {remote_path}.b64\r\n".encode()
    s.sendall(cmd)
    recv_all(s, 0.05)
    if idx % 100 == 0:
        print(f"progress: {idx}/{total_chunks} chunks, {time.time()-t0:.0f}s elapsed")

print("transfer done, decoding on device...")
s.sendall(f"busybox base64 -d {remote_path}.b64 > {remote_path}; rm -f {remote_path}.b64; ls -la {remote_path}; md5sum {remote_path}; df -h /online\r\n".encode())
print(recv_all(s, 6).decode(errors="replace"))
s.close()
