"""LiveSeat server: TCP (commandes fiables) + UDP (diffusion de l'etat live)."""
import asyncio, json, random, socket, time, argparse

ROWS, COLS, HOLD_TTL = "ABCDEFGHIJ", 10, 120


class Hall:
    def __init__(self, loss=0.0):
        self.seats = {f"{r}{c}": {"state": "FREE", "owner": None, "exp": 0}
                      for r in ROWS for c in range(1, COLS + 1)}
        self.seq = 0
        self.udp_targets = {}          # user -> (ip, udp_port)
        self.udp = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
        self.loss = loss               # perte UDP simulee (0.0 - 1.0)
        self.stats = {"tcp_cmds": 0, "udp_sent": 0, "udp_dropped": 0, "hb_sent": 0}

    def snapshot(self):
        return {"seq": self.seq,
                "seats": {k: v["state"][0] for k, v in self.seats.items()}}

    def broadcast(self, seat):
        """Chaque changement => 1 datagramme UDP par client enregistre."""
        self.seq += 1
        msg = json.dumps({"seq": self.seq, "seat": seat,
                          "state": self.seats[seat]["state"]}).encode()
        for target in list(self.udp_targets.values()):
            if random.random() < self.loss:      # simulation de perte
                self.stats["udp_dropped"] += 1
                continue
            self.udp.sendto(msg, target)
            self.stats["udp_sent"] += 1

    def set(self, seat, state, owner=None, exp=0):
        self.seats[seat].update(state=state, owner=owner, exp=exp)
        self.broadcast(seat)

    def handle(self, user, req):
        cmd, seat = req.get("cmd"), req.get("seat")
        self.stats["tcp_cmds"] += 1
        if cmd in ("LIST", "SYNC"):
            return {"status": "OK", **self.snapshot()}
        if cmd == "STATS":
            return {"status": "OK", **self.stats, "seq": self.seq}
        if seat not in self.seats:
            return {"status": "ERR", "reason": "BAD_SEAT"}
        s = self.seats[seat]
        if cmd == "HOLD":
            if s["state"] != "FREE":
                return {"status": "ERR", "reason": "SEAT_TAKEN"}
            self.set(seat, "HELD", user, time.time() + HOLD_TTL)
            return {"status": "OK", "expires_in": HOLD_TTL}
        if cmd == "BUY":
            if s["state"] != "HELD" or s["owner"] != user:
                return {"status": "ERR", "reason": "NOT_HELD_BY_YOU"}
            self.set(seat, "SOLD", user)
            return {"status": "OK"}
        if cmd == "RELEASE":
            if s["state"] != "HELD" or s["owner"] != user:
                return {"status": "ERR", "reason": "NOT_HELD_BY_YOU"}
            self.set(seat, "FREE")
            return {"status": "OK"}
        return {"status": "ERR", "reason": "UNKNOWN_CMD"}

    def release_user(self, user):
        for k, s in self.seats.items():
            if s["state"] == "HELD" and s["owner"] == user:
                self.set(k, "FREE")
        self.udp_targets.pop(user, None)

    async def expiry_loop(self):
        while True:
            await asyncio.sleep(1)
            now = time.time()
            for k, s in self.seats.items():
                if s["state"] == "HELD" and s["exp"] < now:
                    self.set(k, "FREE")

    async def heartbeat_loop(self):
        while True:
            await asyncio.sleep(2)
            msg = json.dumps({"type": "HB", "seq": self.seq}).encode()
            for target in list(self.udp_targets.values()):
                self.udp.sendto(msg, target)
                self.stats["hb_sent"] += 1


async def client_task(hall, reader, writer):
    user = None
    peer = writer.get_extra_info("peername")
    send = lambda o: writer.write((json.dumps(o) + "\n").encode())
    try:
        while line := await reader.readline():
            try:
                req = json.loads(line)
            except json.JSONDecodeError:
                send({"status": "ERR", "reason": "BAD_JSON"}); continue
            if req.get("cmd") == "LOGIN":
                user = req.get("user", "anon")
                if req.get("udp_port"):   # canal sans UDP possible (ex: canal SYNC)
                    hall.udp_targets[user] = (peer[0], int(req["udp_port"]))
                send({"status": "OK", **hall.snapshot()})
            elif user is None:
                send({"status": "ERR", "reason": "LOGIN_FIRST"})
            else:
                send(hall.handle(user, req))
            await writer.drain()
    finally:
        if user:
            hall.release_user(user)
        writer.close()


async def main(host, port, loss, seed=None):
    hall = Hall(loss)
    asyncio.create_task(hall.expiry_loop())
    asyncio.create_task(hall.heartbeat_loop())
    srv = await asyncio.start_server(lambda r, w: client_task(hall, r, w), host, port)
    print(f"[LiveSeat] TCP {host}:{port} | perte UDP simulee = {loss:.0%}")
    async with srv:
        await srv.serve_forever()


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("--host", default="0.0.0.0")
    ap.add_argument("--port", type=int, default=5000)
    ap.add_argument("--loss", type=float, default=0.0, help="ex: 0.3 = 30%% de perte UDP")
    ap.add_argument("--seed", type=int, default=None, help="graine pour rendre les pertes UDP reproductibles")
    a = ap.parse_args()
    if a.seed is not None:
        random.seed(a.seed)
    asyncio.run(main(a.host, a.port, a.loss, a.seed))
