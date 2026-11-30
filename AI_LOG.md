# AI_LOG

This log records how AI was used in the making of LiveSeat: what I asked, what came back, and what I corrected or understood myself.

**Tools used**

| Tool | Used for |
|---|---|
| Claude (chat assistant, with a sandbox to run code) | Project plan, architecture, first version of the code, debugging help, report drafting, review of the agent's work |
| GitHub Copilot, agent mode in VS Code (model: Copilot Fusion) | Coding agent working directly in my repository for the heartbeat feature (rows 9 and 10) |

 I ran everything on my own PC (Windows, PowerShell, Wireshark) before putting it in the report. Nothing in the report comes from the AI's sandbox alone.

## Prompts and results

| # | Step | What I asked | What the AI produced | What I corrected or understood |
|---|---|---|---|---|
| 1 | Idea | Pasted the Assignment No. 4 text and gave my idea: a concert ticketing system. Then asked the AI to help me turn the assignment requirements into a project. | A project plan that fits the requirements: TCP and UDP in the backend, a way to demonstrate them, and the deliverables. | The ticketing idea is mine, because ticket sales are my real pain point. I understood how the requirements apply to it and why one project can use both protocols. |
| 2 | Architecture | Asked the AI to help me design the architecture of my ticketing project. | The architecture: TCP for commands, UDP for live updates, `seq` field, `SYNC` repair, server `--loss` option. | I kept both protocols, each where it fits best (report section 3.3). |
| 3 | First code | Asked for the server, the client and the tests. | `server.py` (asyncio), `client.py` (console), `load_test.py`, `test_udp_gap.py`. | I created the folders, ran the code, and fixed my PowerShell problems (wrong folder `system32`, path with spaces, port 5000 already in use). |
| 4 | Concurrency bug | Pasted the load test output with 2 winners. | The explanation: the test closed connections too early, so the server released the seat. A second barrier fixed it. | I understood that the bug was in the test, not in the server, and why (report section 5.1). |
| 5 | Loss test | Sent the loss test screenshots. | Explanations of the `[!]` message, the `SYNC`, and the `stats` numbers. | I checked that 14 + 8 = 22 matches 11 changes × 2 clients (report section 4.3 a). |
| 6 | `FIN` / `RST` | Pasted the empty result of the `FIN` filter, then the `RST` one. | A wider filter and the explanation of `RST` against `FIN`. | I understood that the client never closes its sockets (report section 5.2). I kept the capture as it is and did not change the client. |
| 7 | Duplicate UDP | Not asked by me. The assistant found it while reviewing its own code before giving it to me. | A fix: `udp_port` optional in `LOGIN`, the sync connection logs in without it. | I verified it in Wireshark: 2 datagrams per change, and a 38-byte sync `LOGIN` (report section 5.3). |
| 8 | Report | Wrote my 7-point outline of the report in bullet points and asked the AI to format and draft it in English. | Drafts of the report, README and this log; a check of the course references against my slides. | I changed the text to match what I observed. The slide check found wrong references in the first draft, which were corrected. |
| 9 | Agent in my repository | Asked an AI coding agent (GitHub Copilot, agent mode in VS Code) to add a UDP heartbeat so that a lost last update is detected. I approved its plan with four extra requirements. | A plan, a `heartbeat_loop()` and a `--seed` option in `server.py`, heartbeat handling in `client.py`, a new `tests/test_heartbeat.py`; it ran commands in my terminal. | I questioned its first seed search before accepting it, and I reviewed the diff. The agent chose, without being asked, to exempt heartbeats from the simulated loss. |
| 10 | Review of the agent's test | Read the agent's test and asked the chat assistant to check it. | The chat assistant reproduced the problem in its sandbox: the test also passed with the heartbeat logic removed. I sent the finding to the agent; it rewrote the test (real `udp_listener`, stale check) and ran two mutation checks. | I re-ran the new test 10 times on my own Python and documented the problem (report section 5.4). |
| 11 | Graphical client | Asked the AI to do a tkinter client and a launcher, without touching the server or the console client. | `client/gui_client.py` and `demo.bat`. | I tested it by hand, and the AI also ran its network layer against the real server. I kept it as presentation only; the protocol evidence is unchanged. |

## Mistakes made by the AI

1. **A load test that failed for the wrong reason.** The test client closed its connection too early, so the server released the seat and a second client "won" it. It looked like a double reservation but the server was correct (report section 5.1).
2. **Duplicate UDP registration.** The sync connection sent `LOGIN` with the UDP port, so every datagram was delivered twice. Fixed with an optional `udp_port` (report section 5.3).
3. **A wrong claim about UDP.** The assistant said UDP gives no feedback when sending. My capture shows an ICMP "Port unreachable" (frame 54). I corrected the report (sections 4.3 b and 5.2).
4. **Wrong course references.** The first draft of the report cited weeks and slide titles that did not match my slides (for example the 8-byte UDP header, the 20-byte TCP header, fast retransmit, stateful protocols). I checked them against the slides and fixed them.
5. **A client that never closes its sockets.** The generated client ends without `shutdown()` or `close()`, so Wireshark shows `RST` instead of `FIN`. I kept it and documented it (report section 5.2).
6. **A test that passed for the wrong reason (the coding agent).** Its first heartbeat test passed 10/10 even without any heartbeat recovery, and its summary claimed it verified recovery. The chat assistant confirmed it by running the test with the heartbeat logic removed.
7. **The agent's terminal could not find my Python.** It used another interpreter (Anaconda) for all its runs and searched the whole `C:\` drive for `python.exe`, outside the project folder. I re-ran every test myself.
8. **A seed search in the wrong direction.** The agent's first search looked for a random seed where the last update is delivered, the opposite of what the test needs. I questioned it before accepting.

## What I learned

* UDP is "send and hope": the application must detect loss itself (`seq`), and a lost *last* message needs a timer-like mechanism (the heartbeat).
* TCP closes politely with `FIN` and abruptly with `RST`; Wireshark shows which one happened.
* A test proves nothing until I have seen it fail for the right reason.
* An AI summary describes what the code is meant to do. Running the code, capturing the packets and reading the diff is how I check what it really does.

## Evidence of the agent work

Screenshots in `docs/screenshots/`:

| File | Shows |
|---|---|
| `agent_01_plan.png` | The agent's plan before editing |
| `agent_02_approval.png` | My approval of the plan with four requirements |
| `agent_04_tests_10runs.png`, `agent_04bis_tests_10runs.png`, `agent_04bisbis_tests_10runs.png` | Test runs (10 in a row) |
| `agent_07_demo_heartbeat.png` | Demo: a heartbeat repairs a missed update |
| `agent_08_review_feedback.png`, `agent_08bis_review_feedback.png` | My review of the agent's first test, sent back to it |
| `agent_09_mutation_checks.png` | The two mutation checks |
