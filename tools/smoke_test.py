"""Post-deployment smoke test: checks a running ConqChat server from the outside.

    python tools/smoke_test.py --host <server-ip> [--http-port 80] [--tcp-port 5000]

1. HTTP:  GET /health must return {"status": "healthy"}.
2. TCP:   open a raw TCP connection to the chat port, expect the framed 'welcome'
          message, send a 'ping' and expect the matching 'pong' (measures the RTT).
Exits with status 1 if anything fails, so CI/CD stops and reports the failure.
Standard library only."""
import argparse
import json
import socket
import sys
import time
import urllib.request


def check_http(host, port):
    url = f"http://{host}:{port}/health"
    with urllib.request.urlopen(url, timeout=10) as r:
        body = json.loads(r.read())
    assert body == {"status": "healthy"}, body
    print(f"OK  HTTP  {url} -> {body}")


def check_tcp(host, port):
    start = time.perf_counter()
    sock = socket.create_connection((host, port), timeout=10)   # TCP 3-way handshake
    connect_ms = (time.perf_counter() - start) * 1000
    buffer = b""

    def read_message():
        nonlocal buffer
        while b"\n" not in buffer:                                # newline framing
            chunk = sock.recv(4096)
            assert chunk, "server closed the connection"
            buffer += chunk
        line, buffer = buffer.split(b"\n", 1)
        return json.loads(line)

    welcome = read_message()
    assert welcome.get("type") == "welcome", welcome
    sent = time.perf_counter()
    sock.sendall(b'{"type": "ping", "id": "smoke"}\n')
    pong = read_message()
    assert pong == {"type": "pong", "id": "smoke"}, pong
    rtt_ms = (time.perf_counter() - sent) * 1000
    sock.sendall(b'{"type": "quit"}\n')
    sock.close()
    print(f"OK  TCP   {host}:{port} connect {connect_ms:.1f} ms, ping RTT {rtt_ms:.1f} ms")


def main():
    parser = argparse.ArgumentParser(description="ConqChat smoke test")
    parser.add_argument("--host", required=True)
    parser.add_argument("--http-port", type=int, default=80)
    parser.add_argument("--tcp-port", type=int, default=5000)
    parser.add_argument("--retries", type=int, default=10, help="attempts while the service restarts")
    args = parser.parse_args()

    for attempt in range(1, args.retries + 1):
        try:
            check_http(args.host, args.http_port)
            check_tcp(args.host, args.tcp_port)
            print("Smoke test passed.")
            return
        except Exception as error:
            print(f"attempt {attempt}/{args.retries} failed: {error}")
            time.sleep(3)
    sys.exit("Smoke test FAILED")


if __name__ == "__main__":
    main()
