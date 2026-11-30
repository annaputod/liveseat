"""LiveSeat graphical client (tkinter). Same protocol as client.py: TCP = commands, UDP = live updates.

This file is separate from client.py: nothing existing is modified.
    python client\\gui_client.py anna
    python client\\gui_client.py irene
"""
import argparse, json, queue, socket, threading

ROWS, COLS = "ABCDEFGHIJ", 10
STATE_CHAR = {"FREE": ".", "HELD": "H", "SOLD": "S"}


class Net:
    """Network part (no GUI): same logic as client.py. Events are pushed to a queue."""

    def __init__(self, user, server="127.0.0.1", port=5000):
        self.user = user
        self.seats, self.last_seq = {}, 0
        self.events = queue.Queue()          # ("log", text) or ("redraw", None)
        self.lock = threading.Lock()

        self.usock = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
        self.usock.bind(("0.0.0.0", 0))
        uport = self.usock.getsockname()[1]

        self.tsock = socket.create_connection((server, port))
        self.tf = self.tsock.makefile("r")
        self._apply(self._request(self.tf, self.tsock,
                                  {"cmd": "LOGIN", "user": user, "udp_port": uport}))
        # second TCP connection, used only by the UDP thread for SYNC (no udp_port)
        self.ssock = socket.create_connection((server, port))
        self.sf = self.ssock.makefile("r")
        self._request(self.sf, self.ssock, {"cmd": "LOGIN", "user": user + "_sync"})
        threading.Thread(target=self._udp_listener, daemon=True).start()

    @staticmethod
    def _request(f, sock, obj):
        sock.sendall((json.dumps(obj) + "\n").encode())
        return json.loads(f.readline())

    def _apply(self, resp):
        with self.lock:
            self.seats = {k: ("." if v == "F" else v) for k, v in resp["seats"].items()}
            self.last_seq = resp["seq"]

    def command(self, cmd, seat=None):
        """TCP command from the user (main thread only)."""
        req = {"cmd": cmd}
        if seat:
            req["seat"] = seat
        resp = self._request(self.tf, self.tsock, req)
        self.events.put(("log", f"TCP  {cmd} {seat or ''} -> {resp}"))
        return resp

    def close(self):
        """Close both TCP connections explicitly (sends FIN, not RST) and the UDP socket."""
        for sk in (self.tsock, self.ssock):
            try:
                sk.shutdown(socket.SHUT_RDWR)
            except OSError:
                pass
            sk.close()
        self.usock.close()

    def _sync(self, why):
        self.events.put(("log", f"{why} -> SYNC via TCP"))
        self._apply(self._request(self.sf, self.ssock, {"cmd": "SYNC"}))

    def _udp_listener(self):
        while True:
            data, _ = self.usock.recvfrom(2048)
            m = json.loads(data)
            if m.get("type") == "HB":
                if m["seq"] > self.last_seq:
                    self._sync("UDP  heartbeat announces a missed update")
                    self.events.put(("redraw", None))
                continue
            with self.lock:
                gap = m["seq"] > self.last_seq + 1
                if m["seq"] > self.last_seq:
                    self.last_seq = m["seq"]
                if "seat" in m:
                    self.seats[m["seat"]] = STATE_CHAR[m["state"]]
            self.events.put(("log", f"UDP  seq={m['seq']} {m.get('seat', '')} {m.get('state', '')}"))
            if gap:
                self._sync("UDP  lost datagram(s) (gap in seq)")
            self.events.put(("redraw", None))


def run_gui(net):
    import tkinter as tk
    from tkinter import scrolledtext

    COLORS = {".": "#bde5b8", "H": "#ffd27f", "S": "#e57373", "?": "#dddddd"}
    root = tk.Tk()
    root.title(f"LiveSeat - {net.user}")
    selected = tk.StringVar(value="")
    status = tk.StringVar()
    buttons = {}

    top = tk.Frame(root)
    top.pack(padx=8, pady=8)
    for c in range(1, COLS + 1):
        tk.Label(top, text=str(c), width=3).grid(row=0, column=c)
    for i, r in enumerate(ROWS, start=1):
        tk.Label(top, text=r, width=2).grid(row=i, column=0)
        for c in range(1, COLS + 1):
            seat = f"{r}{c}"
            b = tk.Button(top, text=seat, width=4,
                          command=lambda s=seat: selected.set(s))
            b.grid(row=i, column=c, padx=1, pady=1)
            buttons[seat] = b

    bar = tk.Frame(root)
    bar.pack(pady=4)
    tk.Label(bar, text="Seat:").pack(side="left")
    tk.Label(bar, textvariable=selected, width=5, font=("Arial", 11, "bold")).pack(side="left")

    def act(cmd):
        if selected.get():
            try:
                net.command(cmd, selected.get())
            except (OSError, ValueError):
                net.events.put(("log", "TCP  connection lost (is the server running?)"))
            refresh()

    for label, cmd in (("Hold", "HOLD"), ("Buy", "BUY"), ("Release", "RELEASE")):
        tk.Button(bar, text=label, width=8, command=lambda c=cmd: act(c)).pack(side="left", padx=2)
    def stats():
        try:
            net.command("STATS")
        except (OSError, ValueError):
            net.events.put(("log", "TCP  connection lost (is the server running?)"))

    tk.Button(bar, text="Stats", width=8, command=stats).pack(side="left", padx=2)

    tk.Label(root, text=". free (green)   H held (orange)   S sold (red)").pack()
    tk.Label(root, textvariable=status).pack()
    log = scrolledtext.ScrolledText(root, height=10, width=70, state="disabled")
    log.pack(padx=8, pady=8)

    def refresh():
        with net.lock:
            seats, seq = dict(net.seats), net.last_seq
        for seat, b in buttons.items():
            ch = seats.get(seat, "?")
            b.config(bg=COLORS[ch])
        status.set(f"user: {net.user}   seq = {seq}")

    def poll():
        redraw = False
        while True:
            try:
                kind, text = net.events.get_nowait()
            except queue.Empty:
                break
            if kind == "log":
                log.config(state="normal")
                log.insert("end", text + "\n")
                log.see("end")
                log.config(state="disabled")
            else:
                redraw = True
        if redraw:
            refresh()
        root.after(100, poll)

    def on_close():
        net.close()
        root.destroy()

    root.protocol("WM_DELETE_WINDOW", on_close)
    refresh()
    poll()
    root.mainloop()


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("user")
    ap.add_argument("--server", default="127.0.0.1")
    ap.add_argument("--port", type=int, default=5000)
    a = ap.parse_args()
    run_gui(Net(a.user, a.server, a.port))
