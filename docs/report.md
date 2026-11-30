# LiveSeat: a Real-Time Concert Ticketing System over TCP and UDP

**Course :** Computer Networks, Fall 2026, Sejong University
**Assignment:** No. 4, "Build Something"
**Name :** Anna PUTOD
**Student ID :** 26040188
**GitHub link:** https://github.com/annaputod/liveseat.git

---

## 1. Objective

### What LiveSeat does

So LiveSeat is a small concert ticketing system. A central server owns the seat map of a concert hall (10 rows × 10 seats). Several clients connect at the same time, see the seat map update live, and try to reserve and buy seats. The server guarantees that **one seat can never be sold to two people**.

A client can do the following:

| Command | Meaning |
|---|---|
| `LOGIN` | Join the hall and announce its UDP port |
| `HOLD A5` | Temporarily lock a seat (it expires automatically) |
| `BUY A5` | Turn a seat that I hold into a sold seat |
| `RELEASE A5` | Give a held seat back |
| `SYNC` | Download the full seat map |

### Why I chose this project

I am a big concert fan, and buying tickets online is always painful. The same three problems come back every time:

1. **Tickets disappear too fast.** Thousands of people click at the same moment and nobody understands who "won".
2. **The page refreshes too slowly.** You keep reloading and always see an outdated map.
3. **Ghost tickets.** A seat looks available, you click it, and it turns out it was already taken.

I wanted to see whether these problems can be explained, and partly solved, by choosing the right transport protocol for each kind of message:

| Pain point | How LiveSeat addresses it |
|---|---|
| Tickets vanish, unclear winner | The server decides, one request at a time. The first valid `HOLD` wins, everyone else gets `SEAT_TAKEN` (TCP). Test: 30 clients on one seat, exactly 1 winner. |
| Slow refresh | The server *pushes* every change to every client in a small UDP datagram, so clients never have to poll. |
| Ghost tickets | Every datagram has a sequence number. If a client misses one, it detects the gap and downloads the full map over TCP. A stale view is repaired automatically. |

The assignment requires TCP and/or UDP in the backend and a real demonstration of how they work. LiveSeat uses both, each where it fits best.

---

## 2. Architecture

```
                         ┌──────────────────────────────────────┐
                         │               SERVER                 │
                         │  TCP :5000  (asyncio, one task per   │
                         │              client connection)      │
   ┌──────────┐  TCP     │                                      │
   │ Client A │◄────────►│  Hall state: 100 seats               │
   └────▲─────┘ commands │   FREE / HELD / SOLD                 │
        │  UDP           │   owner, expiry time                 │
        │  updates       │  Global counter: seq                 │
   ┌────┴─────┐  TCP     │  Expiry loop (every 1 s)             │
   │ Client B │◄────────►│                                      │
   └────▲─────┘          │  UDP socket: sends one datagram      │
        │                │  per change to every registered      │
        └────────────────┤  client  {seq, seat, state}          │
                         └──────────────────────────────────────┘
```

**Two channels per client**

| Channel | Direction | Carries |
|---|---|---|
| TCP connection to port 5000 | client ↔ server | commands and replies (`LOGIN`, `HOLD`, `BUY`, `RELEASE`, `SYNC`, `STATS`) |
| UDP socket on a port chosen by the OS | server → client | seat-change notifications |

(The client actually opens two TCP connections: one for commands and one reserved for `SYNC`, so that the UDP thread and the command loop never read from the same socket. See section 5.3.)

**Message format.** Application messages are one JSON object per line.

```
Client → Server (TCP)   {"cmd":"HOLD","seat":"A5"}
Server → Client (TCP)   {"status":"OK","expires_in":120}
Server → Client (TCP)   {"status":"ERR","reason":"SEAT_TAKEN"}
Server → Clients (UDP)  {"seq":1042,"seat":"A5","state":"HELD"}
```

**Typical sequence**

```
Anna                      Server                      Irene
 │── TCP: HOLD A5 ───────►│                              │
 │◄─ TCP: OK ─────────────│                              │
 │                        │── UDP: seq=1 A5 HELD ───────►│  Irene's map updates
 │◄─ UDP: seq=1 A5 HELD ──│                              │
 │                        │◄──────── TCP: HOLD A5 ───────│
 │                        │──────── TCP: SEAT_TAKEN ────►│
```

**Other design rules**

* A `HOLD` expires automatically (45 s by default, 120 s in my demos to make it easier). An expiry loop runs every second and releases the seat, which also produces a UDP notification.
* When a client disconnects, the server releases every seat it was holding.
* Loss can be *simulated* with `--loss 0.4`: the server then randomly drops 40 % of its UDP datagrams before sending them, which makes the recovery mechanism easy to demonstrate.
* Datagrams are sent to each registered client individually (unicast). The client announces its UDP port in `LOGIN`.

---

## 3. Choice of protocols

### 3.1 Function-by-function table

| Function | Protocol | Why | Course reference |
|---|---|---|---|
| Connection and `LOGIN` | **TCP** | TCP is connection-oriented: a handshake initializes the state of sender and receiver *before* any data is exchanged. The server needs to know who is who. | Week 9, "TCP overview"; Week 10, TCP socket flow (`bind`, `listen`, `accept`, `connect`) |
| `HOLD`, `BUY`, `RELEASE` | **TCP** | These commands change money-related state. A lost or reordered command would corrupt the seat map (a `BUY` arriving before its `HOLD` makes no sense). TCP gives a reliable, in-order byte stream with ACKs and retransmission. | Week 9, "TCP overview", "sequence numbers, ACKs", "retransmission scenarios"; Week 6-2, "Two principal Internet transport protocols" |
| `SYNC` (full seat map) | **TCP** | The reply is 1148 bytes in the capture (100 seats) and must arrive complete and correct. TCP is a byte stream with *no message boundaries*, so I end each message with a newline. | Week 9, "TCP overview" (reliable, in-order byte stream, no message boundaries) |
| Live seat updates | **UDP** | Small, frequent, one-way messages. UDP has no handshake, no connection state, and a small 8-byte header (TCP: 20 bytes). If one datagram is lost, the next one carries newer information, so retransmitting an old update would even be useless. | Week 7, "UDP: User Datagram Protocol" (no connection establishment, small header, "best effort"); Week 11, TCP segment 20 B vs UDP segment 8 B |
| Loss detection (`seq`) and repair | **UDP + TCP** | UDP provides no sequence numbers and no ACKs, so I add reliability *in the application*: a sequence number in each datagram, and a TCP `SYNC` when a gap is seen. | Week 7, "if reliable transfer needed over UDP (e.g., HTTP/3): add needed reliability at application layer"; Week 9, "TCP fast retransmit" |
| `STATS` | **TCP** | Request/response query, must be reliable. | Week 9 |

### 3.2 The two ideas I took from the course

**1. UDP + application-level reliability.** Week 7 says that UDP is a "no frills" protocol and that if reliability is needed over UDP, it must be added at the application layer (HTTP/3 is the example). LiveSeat does exactly that, in a very small way: the `seq` field.

**2. Detecting loss from a gap, not from a timeout.** In Week 9, TCP *fast retransmit* infers that a segment is lost when three duplicate ACKs arrive, without waiting for the timeout. LiveSeat uses the same intuition. When a client receives `seq=5` after `seq=3`, it knows that `seq=4` is missing and reacts immediately.

Differences to be aware of: TCP sequence numbers count **bytes** and the receiver acknowledges; my `seq` counts **events** and there are no acknowledgements. Also, instead of retransmitting the missing datagram, the client downloads the *entire current state* over TCP. That is simpler and more robust, because the old update may already be obsolete.

### 3.3 Why not use only one protocol?

* **Only UDP:** buying a seat would need its own acknowledgements, retransmissions, ordering and duplicate detection, in other words a re-implementation of TCP, with a real risk of double bookings.
* **Only TCP:** it would work, but every update would go through TCP's retransmission and in-order delivery. A single lost segment delays everything queued behind it (a standard TCP behavior). For an efficient live view, the most recent state is worth more than a delayed old one.

Using both lets each protocol do the job it is designed for.

### 3.4 Other course concepts used in the project

| Concept | Where it appears in LiveSeat | Course reference |
|---|---|---|
| Client-server paradigm | One always-on server, several clients that do not talk to each other | Week 4, "Client-server paradigm" |
| Sockets, IP address + port | `SOCK_STREAM` for TCP, `SOCK_DGRAM` for UDP; each UDP client is identified by its (IP, port) | Week 4/5, "Sockets", "Addressing processes"; Week 10, "Socket types" |
| Ports | Server on port 5000; clients get ephemeral ports from the OS (for example 57748 and 57749 in my capture) | Week 9, "Source & Destination Port" |
| An application-layer protocol defines message types, syntax, semantics and rules | My JSON command set and its error codes (`SEAT_TAKEN`, `NOT_HELD_BY_YOU`, ...) | Week 4/5, "An application-layer protocol defines" |
| Stateful protocols are harder: if one side crashes, the views of the state may become inconsistent and must be reconciled | The server is *stateful* (holds, owners, expiry). Disconnect-release and `SYNC` are my reconciliation mechanisms. | Week 5–6, "HTTP is stateless" |
| Packet loss | Simulated with `--loss` | Week 3, "Packet loss" (a lost packet may be retransmitted by the previous node, by the source, or not at all) |
| Packet sniffer | Wireshark captures in section 4.3 | Week 6, "Network Traffic Analyzer", "Packet sniffer" |
| Loopback address 127.0.0.1 | Everything was tested on one machine, so Wireshark captures the loopback adapter | Week 12, "What about 127.0.0.1?" |

---

## 4. Evidence

All tests were run on my Windows PC with three PowerShell windows (server, Anna, Irene), Python 3.14, and Wireshark 4.6.10 on the loopback adapter.

### 4.1 Test 1: Basic scenario (TCP commands + UDP updates), PowerShell

**What I did.** Server running. Anna and Irene connected. Anna typed `hold A5`; then Irene typed `hold A5` and `buy A5`; then Anna typed `buy A5`.

![Initial state](screenshots/01_etat_initial.png)
*Figure 1: Server started, both clients connected, empty maps (`seq=0`).*

![Hold by Anna](screenshots/02_hold_anna_udp_irene.png)
*Figure 2: Anna gets `{'status': 'OK', 'expires_in': ...}` as the TCP reply. Irene typed nothing, yet an `H` appears on A5 on her map: it arrived in a UDP datagram.*

![Seat taken](screenshots/03_seat_taken.png)
*Figure 3: Irene tries the same seat and receives `SEAT_TAKEN` (TCP reply).*

![Buy refused](screenshots/04_buy_refuse.png)
*Figure 4: Irene tries to buy a seat she does not hold and receives `NOT_HELD_BY_YOU`.*

![Buy OK](screenshots/05_buy_ok_sold.png)
*Figure 5: Anna buys her seat and it becomes `S` (sold) on both maps.*

**What it proves**

| Observation | Conclusion |
|---|---|
| Anna receives an explicit reply to each command | TCP request/response: every command is answered |
| Irene's map changes without her doing anything | The server pushes updates in UDP datagrams |
| Only the holder can buy | The server enforces ownership |
| Seats can also expire: in one of my runs the `H` went back to `.` on both maps and a later `buy` returned `NOT_HELD_BY_YOU` | The expiry loop works (I understood this after thinking about why `buy` failed: the allowed time had passed) |

### 4.2 Test 2: Many clients on the same seat (concurrency)

**What I did.** `python tests\load_test.py 30` starts 30 clients. They connect, wait on a barrier, then all send `HOLD E5` at the same instant.

![Load test](screenshots/07_load_test.png)
*Figure 6: Output of the load test.*

**Result.** The test printed `30 clients -> 1 winner(s): [29]` and `OK : there are no double reservation`: exactly one client (number 29) obtained seat E5.

**What it proves.** The server decides on one request at a time. Inside `Hall.handle()` there is no `await` between checking that the seat is free and marking it as held, so with asyncio's single event loop two requests can never interleave. The *first* request to be processed wins; all others receive `SEAT_TAKEN`. This addresses the first pain point from section 1.

The first version of this test failed. That is described in section 5.1.

### 4.3 Test 3: Wireshark and PowerShell, with simulated UDP loss and packet captures

#### a) UDP loss recovered by TCP

The server was started with `python server\server.py --loss 0.4`, so it silently drops 40 % of its UDP datagrams. Anna then sent `hold A1` ... `hold A6`.

![Loss and sync](screenshots/loss_sync_irene.png)
*Figure 7: Irene's window. She starts at `seq=0`, detects a gap, prints `[!] Paquet(s) UDP perdu(s) -> SYNC via TCP`, and her map jumps to `seq=2` with `A1` and `A2` held.*

![Live updates](screenshots/udp_live_updates.png)
*Figure 8: When datagrams do arrive, the map advances `seq=3`, `seq=4`, `seq=5` and one more `H` appears each time.*

![TCP replies](screenshots/tcp_hold_anna.png)
*Figure 9: Anna's window. Every `hold` receives a TCP reply `OK`, even while UDP datagrams are being lost. Anna's own client also printed `[!]`, since the sender also receives UDP notifications and is subject to the same loss.*

![Server statistics](screenshots/udp_stats.png)
*Figure 9b: The `stats` command (answered over TCP) reports `tcp_cmds: 10`, `udp_sent: 14`, `udp_dropped: 8`, `seq: 11`.*

The server tried to send 14 + 8 = 22 datagrams and dropped 8 of them (36 %), close to the configured 40 % (the drop is random, so the exact rate varies). The total of 22 is also consistent with 11 sequence numbers × 2 registered clients (Anna and Irene), so each change produces one datagram per client and the duplicate-registration bug of section 5.3 is fixed.

**What it proves.** UDP gives no delivery guarantee (Week 7). The commands, carried by TCP, were never lost. The *views*, carried by UDP, did lose updates, but the sequence number let the client notice and repair its map through TCP. This is the answer to the "ghost ticket" pain point.

#### b) Packets seen in Wireshark

Wireshark captured the *Adapter for loopback traffic capture*. The saved capture is `docs/wireshark/liveseat_normal.pcapng` (55 packets: 46 TCP, 8 UDP, 1 ICMP). Scenario recorded: Anna connects (t = 0 s), Irene connects (t ≈ 23.5 s), Anna sends `hold A1` (t ≈ 51.5 s) and `hold A2` (t ≈ 55.1 s), Irene's `buy A1` is refused (t ≈ 128.3 s), Anna's `buy A1` succeeds (t ≈ 134.0 s), and Anna quits (t ≈ 156.9 s).

**Filter `tcp.port == 5000 && tcp.flags.syn == 1`** isolates the start of each TCP connection.

![TCP handshake](wireshark/01_tcp_handshake.png)
*Figure 10: Four connections, each opened with `[SYN]` then `[SYN, ACK]`. Each client opens two connections (ports 57748 and 57749 for Anna, 50157 and 50158 for Irene): one for commands and one for SYNC.*

The `[SYN]` packets also negotiate options (`MSS=65495`, `WS=256`, `SACK_PERM`). This proves that TCP sets up a connection and agrees on parameters before any data flows (Week 9, "handshaking initializes sender, receiver state").

**Filter `tcp.port == 5000`** shows the whole conversation.

![TCP conversation, part 1](wireshark/02_tcp_complet.png)
*Figure 11a: Handshake (`[SYN]`, `[SYN, ACK]`, `[ACK]`), then the `LOGIN` message (52 bytes), its acknowledgement, and the server's reply of 1148 bytes (the seat map), also acknowledged.*

![TCP conversation, part 2](wireshark/02bis_tcp_complet.png)
*Figure 11b: Later commands and replies, each followed by an ACK, ending with the two `[RST, ACK]` packets.*

Every data segment is acknowledged, and the ACK number is the next expected byte: after a 52-byte message starting at sequence 1, the acknowledgement is `Ack=53` (Week 9, cumulative ACKs). The packet lengths match the JSON messages exactly:

| Frame | Direction | Payload | Content |
|---|---|---|---|
| 4 | Anna → server | 52 bytes | `LOGIN` with `udp_port` |
| 6 | server → Anna | 1148 bytes | the seat map |
| 11 | Anna (sync channel) → server | 38 bytes | `LOGIN` **without** `udp_port` |
| 29 | Anna → server | 30 bytes | `HOLD A1` |
| 33 | server → Anna | 36 bytes | `{"status": "OK", "expires_in": 120}` |
| 41 | Irene → server | 29 bytes | a `BUY` command |
| 43 | server → Irene | 47 bytes | `{"status": "ERR", "reason": "NOT_HELD_BY_YOU"}` |
| 45 | Anna → server | 29 bytes | a `BUY` command |
| 49 | server → Anna | 17 bytes | `{"status": "OK"}` |

The 38-byte sync `LOGIN` (against 52 bytes for the main one) shows that the fix of section 5.3 is in place.

**Follow TCP Stream** shows the application messages.

![TCP stream](wireshark/05_tcp_stream_json.png)
*Figure 12: The readable JSON commands and replies. The traffic is not encrypted (see limits).*

**Filter `udp`** shows the datagrams sent by the server.

![UDP datagrams](wireshark/03_udp_datagrammes.png)
*Figure 13: Eight UDP datagrams from the server's UDP socket (port 64383) to the two clients' ports (54169 and 64382). The selected datagram carries `{"seq": 1, "seat": "A1", "state": "HELD"}` (41 bytes of data, 8 bytes of UDP header). The `seq` field is my own addition, because UDP has no sequence numbers.*

What the capture shows:

* There is no handshake before the datagrams and no acknowledgement after them.
* Datagrams come in **pairs**, one per registered client: frames 31/32 (`hold A1`), 37/38 (`hold A2`), 47/48 (`buy A1`), 53/55 (release of A2 when Anna disconnects). With the duplicate-registration bug of section 5.3 there would be four per change.
* For `hold A1`, the UDP datagrams (frames 31 and 32) leave the server **before** the TCP reply (frame 33). The two channels are independent and no ordering between them is guaranteed.
* **Frame 54** is an ICMP message "Destination unreachable (Port unreachable)", sent right after frame 53. The datagram of frame 53 went to port 54169, which most likely belonged to Anna's client, whose UDP socket had just been closed. UDP itself reports nothing to the sender; only the network layer (ICMP) notices. My server ignores it.


Wireshark captured the *Adapter for loopback traffic capture* (the program and server talk through 127.0.0.1). The saved capture is `docs/wireshark/liveseat_normal.pcapng` (55 packets).

**Filter `tcp.port == 5000 && tcp.flags.syn == 1`** isolates the beginning of each TCP connection.

![TCP handshake](wireshark/01_tcp_handshake.png)
*Figure 10: `[SYN]` from the client to port 5000, then `[SYN, ACK]` from the server. The final `[ACK]` completes the three-way handshake.*

Proves: TCP establishes a connection before any data flows (Week 9, "handshaking initializes sender, receiver state").

**Filter `tcp.port == 5000`** shows the whole conversation.

![TCP conversation](wireshark/02_tcp_complet.png)
*Figure 11: Handshake, then data packets for each command, each acknowledged.*

**Follow TCP Stream** shows the application messages.

![TCP stream](wireshark/05_tcp_stream_json.png)
*Figure 12: The readable JSON commands and replies, for example `{"cmd": "HOLD", "seat": "A1"}` followed by the server's answer.*

Proves: the application protocol is exactly the one defined in section 2. It also shows that the traffic is **not encrypted** (see limits).

**Filter `udp`** shows the datagrams sent by the server.

![UDP datagrams](wireshark/03_udp_datagrammes.png)
*Figure 13: UDP datagrams from the server to the clients' ephemeral ports. There is no handshake before them and no acknowledgement after them.*

![UDP payload](wireshark/06_udp_payload_seq.png)
*Figure 14: The payload of one datagram in the bottom pane: `{"seq": ..., "seat": "A1", "state": "HELD"}`. The `seq` field is my own addition, because UDP itself has no sequence numbers.*

![TCP and UDP together](wireshark/07_tcp_et_udp.png)
*Figure 15: Both protocols in the same capture, visible in the Protocol column.*

#### c) Connection teardown

Filter `tcp.port == 5000 && tcp.flags.fin == 1` returned **nothing**. The explanation is in section 5.2.

![RST packets](wireshark/04_tcp_rst_fermeture_brutale.png)
*Figure 16: Filter `tcp.port == 5000 && (tcp.flags.fin == 1 || tcp.flags.reset == 1)`. Two packets, frames 51 and 52: `[RST, ACK]` from ports 57748 and 57749 to port 5000, 0.0003 s apart.*

---

## 5. Problems encountered

This section is the most important one for me: each problem taught me something about the protocols.

### 5.1 The double reservation in the load test

**Symptom.** Running the load test with 30 clients printed:

```
30 clients -> 2 winner(s): [29, 10]
AssertionError: DOUBLE RESERVATION !
```

**First reaction.** Two winners on one seat means the server is broken.

**Investigation.** The server's `handle()` has no `await` between the check and the update, so the two `HOLD`s cannot have been simultaneous. Then I remembered a rule I had designed myself: *when a client disconnects, the server releases every seat it holds.*

The test client closed its TCP connection right after receiving its reply. So:

1. Client 29 won seat E5 and disconnected immediately.
2. The server saw the disconnect and released E5.
3. Client 10, slightly later, sent its `HOLD` on a now-free seat and won as well.

These were two *successive* reservations, not two simultaneous ones. The bug was in the **test**, not in the server.

**Fix.** A second barrier keeps every connection open until all clients have received an answer.

```python
start = threading.Barrier(N)   # everyone sends HOLD at the same time
done  = threading.Barrier(N)   # nobody disconnects before the end
...
r = req({"cmd": "HOLD", "seat": "E5"})
done.wait()                    # keep the TCP connection open
s.close()
```

After the fix, the test was repeated with 30 and always produced exactly one winner.

**Lessons.**

* The server's state is tied to TCP connections. This is the "stateful protocols are complex" point from Week 5–6: when a peer disappears, the other side must reconcile its view of the state.
* The first version of the test had passed once by pure timing luck. A test that passes by luck is not a proof.

### 5.2 `RST` instead of `FIN`: reading the Wireshark capture

**Purpose of the filter.** `tcp.port == 5000 && tcp.flags.fin == 1` displays the packets that carry the **FIN** flag on the LiveSeat port. A FIN means "I have no more data to send": it is the *polite* way to close a TCP connection (FIN, ACK, FIN, ACK). I wanted a screenshot of a clean teardown to complete the handshake screenshot.

**Symptom.** The filter turned green (valid syntax), the status bar said `Packets: 55 · Displayed: 0`. No FIN at all.

**Investigation.** I widened the filter to `tcp.port == 5000 && (tcp.flags.fin == 1 || tcp.flags.reset == 1)`. Two packets appeared:

| Frame | Time | Packet |
|---|---|---|
| 51 | 156.888436 s | `57748 → 5000 [RST, ACK]` |
| 52 | 156.888686 s | `57749 → 5000 [RST, ACK]` |

**What it means.**

* `RST` aborts a connection immediately, with no negotiation. Week 9 lists RST, SYN and FIN as the connection-management flags in the TCP header.
* The client ended without explicitly closing its sockets, so the connections were torn down abruptly (I did not prove the exact cause inside Windows; the code simply never called `shutdown()` or `close()`).
* There are **two** packets because each client opens **two** TCP connections (commands and sync), each with its own ephemeral port.
* The server still noticed the disconnection and released the seats of that client, so the application behaved correctly. Only the *style* of closing was not clean.

**Fix.** At the end of `client/client.py`, after the input loop, the client now closes both connections explicitly:

```python
    for sk in (tsock, ssock):
        try:
            sk.shutdown(socket.SHUT_RDWR)   # sends FIN
        except OSError:
            pass
        sk.close()
```

**TODO** after applying the fix, capture again and insert the `[FIN, ACK]` screenshot here (`wireshark/04b_tcp_fin.png`), or delete this line if you keep only the RST capture.

**Side observation.** Earlier, while the server was not running, my client failed with `ConnectionRefusedError [WinError 10061]`. At the packet level this is a `[SYN]` answered by `[RST]`: the operating system tells the client that nobody listens on that port. UDP would give no such feedback at send time.

### 5.3 The duplicate UDP datagrams from the SYNC channel

**Design reason.** The client has two threads: the main thread reads commands and waits for TCP replies; the UDP thread receives datagrams and may need to call `SYNC` at any time. If both used the same TCP socket, a `SYNC` reply could be read by the wrong thread. So the client opens a **second TCP connection**, used only for `SYNC`.

**Bug.** In the first version, the second connection also sent `LOGIN` with the client's UDP port. The server therefore registered **two** UDP targets with the same address and port, and every datagram was delivered **twice** to the same client.

**How it was found.** While reviewing the code and testing with simulated loss, I noticed that the number of datagrams sent by the server was larger than expected.

**Fix.**

* Server: the `udp_port` field of `LOGIN` is now optional, and the UDP target is registered only if it is present.
* Client: the sync connection logs in **without** `udp_port`.

**Lesson.** UDP has no connection: the server cannot tell that two registrations are the same receiver, so duplicates are silently accepted. Handling duplicates and ordering is the application's job when using UDP (Week 7).


## 6. Limits of the project

* **State in memory only.** If the server restarts, all holds and sales are lost. A database would be needed for a real system.
* **No authentication.** `LOGIN` accepts any name. Two clients with the same name would share one UDP registration, and anyone can claim any identity.
* **No encryption.** Wireshark shows the JSON in clear text (Figure 12). A real system would use TLS.
* **A lost last packet is not detected until the next one arrives.** A client notices a loss only when a *later* `seq` shows a gap. If the very last update is lost and nothing follows, the client keeps a stale map. I could see a map one seat behind in my loss test.
* **Simulated loss is not network loss.** `--loss` drops datagrams randomly on the sender side. Real networks lose packets in bursts, reorder them, and add delay. Everything was tested on the loopback interface of one machine.
* **Unicast, not broadcast or multicast.** The server sends one datagram per client, so the work grows with the number of clients.
* **Single process, single hall.** One server process and one hall of 100 seats. The load test only attacks a single seat.
* **Console client only.** Easy to test and capture, but not user-friendly.
* **Coarse expiry.** The expiry loop runs once per second.

---

## 7. Possible improvements

| Improvement | Problem it solves |
|---|---|
| **Periodic `SYNC`** (for example every 5 s) or a heartbeat datagram with the current `seq` | Detects a lost *last* packet; about 10 lines of code |
| **Database** (SQLite) | State survives a restart |
| **Web interface** (WebSocket gateway, colored seat map) | Much more usable and a better demo |
| **Authentication and TLS** | Identity and confidentiality |
| **Virtual waiting room** (queue limiting active buyers to N) | Fairness and protection against the "everyone clicks at once" problem |
| **Multicast** for updates | One datagram for all clients |
| **Several concerts and price categories** | Closer to a real product |
| **Real network testing** (two machines, Linux `tc netem`) | Real loss, delay and reordering |

---

## 8. Use of Agentic AI

AI assistance was used to propose the architecture, generate the first version of the server, client and tests, and review the code. The details (prompts, mistakes made by the AI, and what I corrected or understood myself) are in [`AI_LOG.md`](../AI_LOG.md).

Two errors made by the AI are described in this report: the load test that closed connections too early (section 5.1), and the sync channel that registered a second UDP target (section 5.3).

**TODO** write two or three sentences in your own words: which tool(s) you used, and what you understood and changed yourself.

---

## 9. How to run

```powershell
python server\server.py                  # terminal 1
python client\client.py anna             # terminal 2
python client\client.py irene            # terminal 3
python tests\load_test.py 30             # terminal 4 (30 clients, one seat)
python server\server.py --loss 0.4       # restart server with 40 % UDP loss
```

Wireshark: capture *Adapter for loopback traffic capture*, filters `tcp.port == 5000` and `udp`.
