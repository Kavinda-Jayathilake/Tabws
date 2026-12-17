import io

import pytest

from tabws.protocol import read_message, write_message


def test_round_trip():
    stream = io.BytesIO()
    write_message(stream, {"title": "Réseaux ✓"})
    stream.seek(0)
    assert read_message(stream) == {"title": "Réseaux ✓"}


def test_truncated_message():
    stream = io.BytesIO()
    write_message(stream, {"cmd": "list_tabs"})
    with pytest.raises(EOFError):
        read_message(io.BytesIO(stream.getvalue()[:-1]))
