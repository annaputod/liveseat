"""Client console LiveSeat. TCP = commandes, UDP = mises a jour live."""
import json, socket, sys, threading, argparse

ROWS, COLS = "ABCDEFGHIJ", 10
seats, last_seq, lock = {}, 0, threading.Lock()


def draw():
    print("\n      " + " ".join(f"{c:>2}" for c in range(1, COLS + 1)))
    for r in ROWS:
        print(f"  {r}   " + " ".join(f"{seats.get(f'{r}{c}', '?'):>2}" for c in range(1, COLS + 1)))
    print("  . = libre | H = reserve | S = vendu   (seq=%d)" % last_seq)


def tcp_request(f, sock, obj):
    sock.sendall((json.dumps(obj) + "\n").encode())
    return json.loads(f.readline())


def apply_snapshot(resp):
    global last_seq
    with lock:
        seats.clear()
        seats.update({k: ("." if v == "F" else v) for k, v in resp["seats"].items()})
        last_seq = resp["seq"]


def udp_listener(usock, f, tsock):
    """Detecte les trous de seq UDP et resynchronise via TCP."""
    global last_seq
    while True:
        data, _ = usock.recvfrom(2048)
        m = json.loads(data)

        if m.get("type") == "HB":
            if m["seq"] > last_seq:
                print(f"\n[!] Heartbeat annonce une mise a jour manquee -> SYNC via TCP")
                resp = tcp_request(f, tsock, {"cmd": "SYNC"})
                apply_snapshot(resp)
                draw()
            continue

        with lock:
            gap = m["seq"] > last_seq + 1
            if m["seq"] > last_seq:
                last_seq = m["seq"]
            if "seat" in m:
                seats[m["seat"]] = {"FREE": ".", "HELD": "H", "SOLD": "S"}[m["state"]]
        if gap:
            print(f"\n[!] Paquet(s) UDP perdu(s) -> SYNC via TCP")
            apply_snapshot(tcp_request(f, tsock, {"cmd": "SYNC"}))  # note: partage la socket
        draw()


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("user")
    ap.add_argument("--server", default="127.0.0.1")
    ap.add_argument("--port", type=int, default=5000)
    ap.add_argument("--udp-port", type=int, default=0)
    a = ap.parse_args()

    usock = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
    usock.bind(("0.0.0.0", a.udp_port))
    uport = usock.getsockname()[1]
    tsock = socket.create_connection((a.server, a.port))
    f = tsock.makefile("r")
    r = tcp_request(f, tsock, {"cmd": "LOGIN", "user": a.user, "udp_port": uport})
    apply_snapshot(r)
    # Les reponses TCP sont lues dans le thread principal; le SYNC du thread UDP
    # utilise un 2e canal pour eviter toute collision de lecture.
    ssock = socket.create_connection((a.server, a.port))
    sf = ssock.makefile("r")
    tcp_request(sf, ssock, {"cmd": "LOGIN", "user": a.user + "_sync"})
    threading.Thread(target=udp_listener, args=(usock, sf, ssock), daemon=True).start()

    draw()
    print("Commandes: hold A5 | buy A5 | release A5 | stats | quit")
    for line in sys.stdin:
        p = line.split()
        if not p: continue
        if p[0] == "quit": break
        cmd = {"cmd": p[0].upper()}
        if len(p) > 1: cmd["seat"] = p[1].upper()
        print("<-", tcp_request(f, tsock, cmd))
