"""Native messaging host. Firefox starts it; it relays CLI requests.

stdout belongs to the protocol: never print() to it. Log to stderr.
"""
import itertools
import json
import os
import select
import socket
import sys

from .protocol import read_message, socket_path, write_message

TIMEOUT = 60  # seconds; restoring many tabs is slow
_ids = itertools.count(1)


def ask_extension(request: dict, stdin, stdout) -> dict:
    if len(json.dumps(request).encode()) > 1_000_000:  # Firefox's limit
        return {"ok": False, "error": "Workspace is too large to send to Firefox."}
    request_id = next(_ids)
    write_message(stdout, {**request, "id": request_id})
    while True:
        if not select.select([stdin], [], [], TIMEOUT)[0]:
            return {"ok": False, "error": "The extension did not reply in time."}
        reply = read_message(stdin)
        if reply.get("id") == request_id:  # skip late replies to old requests
            return reply


def open_server() -> socket.socket:
    path = socket_path()
    with socket.socket(socket.AF_UNIX) as probe:
        try:
            probe.connect(str(path))
        except OSError:
            path.unlink(missing_ok=True)  # stale file left by a crash
        else:
            sys.exit("tabws: another host is already running")
    server = socket.socket(socket.AF_UNIX)
    os.umask(0o077)  # only this user may connect
    server.bind(str(path))
    server.listen()
    return server


def main() -> None:
    # Unbuffered, so select() sees exactly what is left to read.
    stdin, stdout = sys.stdin.buffer.raw, sys.stdout.buffer.raw
    server = open_server()
    try:
        while True:
            ready = select.select([server, stdin], [], [])[0]
            if stdin in ready:
                read_message(stdin)  # raises EOFError when Firefox disconnects
                continue
            connection, _ = server.accept()
            connection.settimeout(TIMEOUT)
            with connection, connection.makefile("rwb") as stream:
                try:
                    request = read_message(stream)
                    write_message(stream, ask_extension(request, stdin, stdout))
                except (OSError, ValueError) as error:
                    print(f"tabws: bad client: {error}", file=sys.stderr)
                except EOFError:
                    print("tabws: connection closed early", file=sys.stderr)
    except EOFError:
        pass  # Firefox closed the pipe: exit quietly
    finally:
        server.close()
        socket_path().unlink(missing_ok=True)
