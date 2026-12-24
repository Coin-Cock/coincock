"""Send bounded update requests to the local privileged server updater."""

import json
import os
import socket


EVENTS = frozenset({"verifying", "verified", "applying", "applied", "restoring", "restored", "committed"})


def configured():
    return bool(os.environ.get("COINCOCK_SYSTEM_UPDATE_SOCKET"))


def request(action, job, report=None):
    endpoint = os.environ["COINCOCK_SYSTEM_UPDATE_SOCKET"]
    payload = {"action": action, "id": job["id"], "tag": job["tag"], "version": job["backend_version"]}
    with socket.socket(socket.AF_UNIX, socket.SOCK_STREAM) as channel:
        channel.settimeout(300 if action in {"stage", "apply"} else 90)
        channel.connect(endpoint)
        channel.sendall(json.dumps(payload).encode("utf-8") + b"\n")
        with channel.makefile("rb") as stream:
            for _ in range(16):
                line = stream.readline(4096)
                if not line:
                    break
                message = json.loads(line)
                if message.get("ok") is True:
                    return message.get("result")
                if message.get("ok") is False:
                    break
                event = message.get("event")
                if report is not None and event in EVENTS:
                    report(f"server_{event}")
    raise RuntimeError("SERVER_COMPONENT_UPDATE_FAILED")
