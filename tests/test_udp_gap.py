"""Verifie la diffusion UDP + la detection de trou avec 50% de perte simulee."""
import json, socket, subprocess, time, sys

srv = subprocess.Popen([sys.executable, "server/server.py", "--port", "5100", "--loss", "0.5"])
time.sleep(1)
u = socket.socket(socket.AF_INET, socket.SOCK_DGRAM); u.bind(("127.0.0.1", 0)); u.settimeout(0.3)
t = socket.create_connection(("127.0.0.1", 5100)); f = t.makefile("r")
req = lambda o: (t.sendall((json.dumps(o) + "\n").encode()), json.loads(f.readline()))[1]
req({"cmd": "LOGIN", "user": "x", "udp_port": u.getsockname()[1]})
for s in ["A1", "A2", "A3", "A4", "A5", "A6", "A7", "A8"]:
    req({"cmd": "HOLD", "seat": s})
seqs = []
try:
    while True: seqs.append(json.loads(u.recvfrom(2048)[0])["seq"])
except socket.timeout: pass
snap = req({"cmd": "SYNC"})
print("seq recus:", seqs, "| seq serveur:", snap["seq"])
print("trou detecte:", len(seqs) < 8, "-> SYNC TCP restaure l'etat complet:",
      sum(v == "H" for v in snap["seats"].values()) == 8)
srv.terminate()
