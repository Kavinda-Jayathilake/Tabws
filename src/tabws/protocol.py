"""Message framing: a 4-byte length (native byte order), then UTF-8 JSON.

Firefox requires this on the host's stdin/stdout. We reuse it on the
CLI <-> host socket so there is only one format to understand.
"""
import json
import os
import struct
from pathlib import Path
from typing import BinaryIO


def socket_path() -> Path:
    base = os.environ.get("XDG_RUNTIME_DIR")
    directory = Path(base) if base else Path.home() / ".cache" / "tabws"
    directory.mkdir(mode=0o700, parents=True, exist_ok=True)
    return directory / "tabws.sock"


def _read_exact(stream: BinaryIO, size: int) -> bytes:
    data = b""
    while len(data) < size:  # one read() may return only part of a message
        chunk = stream.read(size - len(data))
        if not chunk:
            raise EOFError("connection closed")
        data += chunk
    return data


def read_message(stream: BinaryIO) -> dict:
    (length,) = struct.unpack("=I", _read_exact(stream, 4))
    return json.loads(_read_exact(stream, length))


def write_message(stream: BinaryIO, message: dict) -> None:
    body = json.dumps(message).encode("utf-8")
    data = memoryview(struct.pack("=I", len(body)) + body)
    while data:  # unbuffered streams may write only part
        data = data[stream.write(data):]
    stream.flush()
