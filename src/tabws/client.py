"""CLI side of the socket."""
import socket

from .protocol import read_message, socket_path, write_message


class TabwsError(Exception):
    pass


class FirefoxNotReachable(TabwsError):
    """The host's socket is missing or refuses connections."""


def request(command: str, **args) -> dict:
    try:
        with socket.socket(socket.AF_UNIX) as sock:
            sock.settimeout(70)
            sock.connect(str(socket_path()))
            with sock.makefile("rwb") as stream:
                write_message(stream, {"cmd": command, **args})
                reply = read_message(stream)
    except (FileNotFoundError, ConnectionRefusedError):
        raise FirefoxNotReachable("Cannot reach Firefox. Is it running with the tabws extension loaded?")
    except (OSError, EOFError) as error:
        raise TabwsError(f"Communication with the host failed: {error}")
    if not reply.get("ok"):
        raise TabwsError(reply.get("error", "Unknown extension error"))
    return reply
