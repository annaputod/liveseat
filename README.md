# LiveSeat: real-time concert ticketing over TCP and UDP

Sejong University, Computer Networks, Fall 2026, Assignment No. 4.
Author: Anna PUTOD (26040188).
Full report: [`docs/report.md`](docs/report.md). AI usage: [`AI_LOG.md`](AI_LOG.md).

A server owns a seat map (10 × 10). Several clients connect, see the map update live, and try to hold and buy seats. **One seat can never be sold twice.**

| Function | Protocol | Why |
|---|---|---|
| `LOGIN`, `HOLD`, `BUY`, `RELEASE`, `SYNC`, `STATS` | TCP | reliable and ordered: no command is lost |
| Live seat updates (with a `seq` number) | UDP | light and fast; the next update corrects a loss |
| Gap in `seq` → `SYNC` | UDP + TCP | reliable repair after a loss |
| Heartbeat every 2 s with the current `seq` | UDP | a lost *last* update is also noticed |

## Requirements

* Python 3 (tested with 3.14). Only the standard library is used.
* Windows PowerShell commands are shown; on Linux or macOS use `python3` and `/` in paths.
* Wireshark with Npcap (only to reproduce the captures).

## Run

Open one PowerShell window per line. Go to the project folder first. If a window opens in `C:\Windows\system32`, leave it with `cd $HOME`. If the path contains spaces, use quotes:

```powershell
cd "C:\path with spaces\liveseat"
```

```powershell
python server\server.py                    # window 1: server (TCP port 5000)
python client\client.py anna               # window 2
python client\client.py irene              # window 3
```

Client commands: `hold A5`, `buy A5`, `release A5`, `sync`, `stats`, `quit`.

### Demo with a graphical client (tkinter)

```powershell
.\demo.bat                                  # server (40 % UDP loss) + two windows: anna and irene
python client\gui_client.py anna            # or one graphical client by hand (server must be running)
```

Click a seat, then Hold, Buy or Release. The log under the grid shows each message with its protocol (`TCP` or `UDP`), the `[gap]` and heartbeat `SYNC`s, and `Stats`.

![Graphical client: Anna and Irene](docs/screenshots/gui_anna_irene.png)
*Anna (left) and Irene (right). Irene's grid follows Anna's actions through UDP; the log shows each message with its protocol.*

Server options:

```powershell
python server\server.py --loss 0.4         # drop 40 % of the UDP datagrams (simulated loss)
python server\server.py --loss 0.5 --seed 0   # reproducible simulated loss (used by the tests)
```

## Message format

One JSON object per line.

```
Client -> Server (TCP)   {"cmd":"HOLD","seat":"A5"}
Server -> Client (TCP)   {"status":"OK","expires_in":120}
Server -> Client (TCP)   {"status":"ERR","reason":"SEAT_TAKEN"}
Server -> Clients (UDP)  {"seq":1042,"seat":"A5","state":"HELD"}
Server -> Clients (UDP)  {"type":"HB","seq":1042}      (heartbeat, every 2 seconds)
```

## Tests

```powershell
python server\server.py                    # window 1, needed only for load_test.py
python tests\load_test.py 30               # window 2: 30 clients on one seat, exactly 1 winner
python tests\test_udp_gap.py               # starts its own server (port 5100): gap detected, SYNC repairs the map
python tests\test_heartbeat.py             # starts its own server (port 5102): the client misses the last update and a heartbeat repairs it
```

Run the tests from the project root (the folder that contains `server`, `client` and `tests`). `test_heartbeat.py` takes about 10 seconds.

## Wireshark

Capture on the *Adapter for loopback traffic capture* (Npcap), because everything runs on `127.0.0.1`.

| Filter | Shows |
|---|---|
| `tcp.port == 5000` | TCP conversation (handshake, JSON commands, ACKs) |
| `tcp.port == 5000 && tcp.flags.syn == 1` | start of each TCP connection |
| `tcp.port == 5000 && (tcp.flags.fin == 1 \|\| tcp.flags.reset == 1)` | end of each TCP connection |
| `udp` | seat updates and heartbeats |

The saved capture is `docs/wireshark/liveseat_normal.pcapng`.

## Troubleshooting

| Message | Cause and fix |
|---|---|
| `WinError 10048` (address already in use) | An old server still runs. `netstat -ano \| findstr :5000`, then `taskkill /PID <pid> /F` |
| `ConnectionRefusedError [WinError 10061]` | The server is not running: start it first |
| `python` is not found | Use the full path to your `python.exe`, or install Python and tick "Add to PATH" |

## Project structure

```
liveseat/
├── README.md
├── demo.bat                 launches server + 2 graphical clients
├── AI_LOG.md
├── server/
│   └── server.py            asyncio server: TCP commands, UDP updates, heartbeat
├── client/
│   ├── client.py            console client (two TCP connections + UDP listener)
│   └── gui_client.py   graphical client (tkinter)           
├── tests/
│   ├── load_test.py         30 clients on one seat
│   ├── test_udp_gap.py      gap detection and SYNC
│   └── test_heartbeat.py    heartbeat recovery
└── docs/
    ├── report.md
    ├── screenshots/         PowerShell evidence
    └── wireshark/           Wireshark screenshots and the .pcapng capture
```

## Limits

State is kept in memory only, there is no authentication or encryption, and everything was tested on one machine (loopback). See section 6 of the report.