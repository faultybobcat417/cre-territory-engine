"""Execute the daily command while Python network connection attempts are blocked."""

from __future__ import annotations

import socket
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))


def blocked(*args, **kwargs):
    raise AssertionError("daily offline path attempted a network connection")


class OfflineSocket(socket.socket):
    def connect(self, *args, **kwargs):
        blocked(*args, **kwargs)

    def connect_ex(self, *args, **kwargs):
        blocked(*args, **kwargs)


socket.socket = OfflineSocket
socket.create_connection = blocked
sys.argv = ["run.py", "--config", "config.yaml"]

from run import main


status = main()
assert status == 0
print("offline_python_network_guard=passed")
