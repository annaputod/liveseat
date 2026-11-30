"""Heartbeat recovery with deterministic UDP loss."""
import json
import importlib.util
import socket
import subprocess
import sys
import time
import threading


PORT = 5102


def tcp_request(sock, stream, obj):
    sock.sendall((json.dumps(obj) + "\n").encode())
    return json.loads(stream.readline())


def connect_retry(host, port, timeout=3):
    deadline = time.time() + timeout
    while time.time() < deadline:
        try:
            return socket.create_connection((host, port), timeout=0.25)
        except OSError:
            time.sleep(0.05)
    raise AssertionError("Server did not accept TCP connections")


server = subprocess.Popen(
    [sys.executable, "server/server.py", "--port", str(PORT),
     "--loss", "0.5", "--seed", "0"],
    stdout=subprocess.PIPE,
    stderr=subprocess.PIPE,
    text=True,
)

try:
    udp = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
    udp.bind(("127.0.0.1", 0))
    udp.settimeout(None)

    tcp = connect_retry("127.0.0.1", PORT)
    stream = tcp.makefile("r")
    tcp_request(tcp, stream, {
        "cmd": "LOGIN",
        "user": "heartbeat-client",
        "udp_port": udp.getsockname()[1],
    })

    spec = importlib.util.spec_from_file_location("live_client", "client/client.py")
    live_client = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(live_client)
    live_client.draw = lambda: None

    sync_tcp = socket.create_connection(("127.0.0.1", PORT))
    sync_stream = sync_tcp.makefile("r")
    tcp_request(sync_tcp, sync_stream, {
        "cmd": "LOGIN",
        "user": "heartbeat-client_sync",
    })

    sync_reasons = []
    original_tcp_request = live_client.tcp_request

    def recording_tcp_request(stream_arg, socket_arg, obj):
        response = original_tcp_request(stream_arg, socket_arg, obj)
        if obj.get("cmd") == "SYNC":
            sync_reasons.append("HB" if response["seq"] == 8 else "GAP")
        return response

    live_client.tcp_request = recording_tcp_request
    listener = threading.Thread(
        target=live_client.udp_listener,
        args=(udp, sync_stream, sync_tcp),
        daemon=True,
    )
    listener.start()

    for seat in [f"A{i}" for i in range(1, 9)]:
        result = tcp_request(tcp, stream, {"cmd": "HOLD", "seat": seat})
        assert result["status"] == "OK", result
        time.sleep(0.12)

    deadline = time.time() + 1
    while time.time() < deadline:
        with live_client.lock:
            stale_seq = live_client.last_seq
            stale_a8 = live_client.seats.get("A8")
        if stale_seq == 7:
            break
        time.sleep(0.05)

    assert stale_seq == 7, stale_seq
    assert stale_a8 != "H"
    assert "HB" not in sync_reasons
    assert sync_reasons == ["GAP", "GAP"], sync_reasons

    deadline = time.time() + 6
    while "HB" not in sync_reasons and time.time() < deadline:
        time.sleep(0.05)

    assert "HB" in sync_reasons, (
        "Heartbeat did not trigger the repairing SYNC; reasons=" + repr(sync_reasons)
    )
    assert live_client.last_seq == 8, live_client.last_seq
    assert live_client.seats["A8"] == "H"
    assert sum(state == "H" for state in live_client.seats.values()) == 8
    print("OK: gap SYNCs reached seq 7; heartbeat SYNC recovered A8 at seq 8")
finally:
    server.terminate()
    try:
        server.wait(timeout=2)
    except subprocess.TimeoutExpired:
        server.kill()
