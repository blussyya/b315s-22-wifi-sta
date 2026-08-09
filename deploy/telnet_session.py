import os
HOST = os.environ.get("B315_HOST", "192.168.8.1")
USER = os.environ.get("B315_USER", "root")
PASSWORD = os.environ.get("B315_PASS", "")  # set B315_PASS to your telnet root password
import socket, time, sys

def recv_all(s, timeout=2):
    s.settimeout(timeout)
    buf = b""
    try:
        while True:
            chunk = s.recv(4096)
            if not chunk:
                break
            buf += chunk
    except socket.timeout:
        pass
    return buf

def run(commands, host=HOST, user=USER, pw=PASSWORD):
    s = socket.create_connection((host, 23), timeout=5)
    recv_all(s, 1.5)  # banner
    s.sendall(user.encode() + b"\r\n")
    recv_all(s, 1)
    s.sendall(pw.encode() + b"\r\n")
    recv_all(s, 1.5)  # motd
    results = []
    for cmd in commands:
        s.sendall(cmd.encode() + b"\r\n")
        out = recv_all(s, 2).decode(errors="replace")
        results.append((cmd, out))
    s.close()
    return results

if __name__ == "__main__":
    cmds = [l.rstrip("\n") for l in sys.stdin if l.strip()]
    for cmd, out in run(cmds):
        print(f"\n$ {cmd}")
        print(out)
