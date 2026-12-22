"""Check the public iPhone and iPad entry point after it starts."""

from contextlib import closing
from http.client import HTTPException, HTTPSConnection
from itertools import cycle
import json
import socket
import ssl
import subprocess
import sys
from threading import Event, Thread
from time import monotonic, sleep


DNS_WAIT = 120
HTTPS_WAIT = 180
RETRY_INTERVAL = 3
PROBE_TIMEOUT = 3
FRAME_POLICY = "frame-ancestors 'none'"
FRAME_OPTIONS = "DENY"


def check_dns(domain, port, public_ip, messages):
    try:
        addresses = {result[4][0] for result in socket.getaddrinfo(domain, port, type=socket.SOCK_STREAM)}
    except socket.gaierror:
        addresses = set()
    if addresses != {public_ip}:
        return "web_check_dns", messages["web_dns_mismatch"].format(domain=domain, ip=public_ip)
    return None


def check_web(domain, port, service, index, context):
    phase = "web_check_service"
    try:
        result = subprocess.run(
            ["systemctl", "is-active", service],
            capture_output=True, encoding="utf-8", timeout=PROBE_TIMEOUT,
        )
        if result.returncode:
            return phase, result.stdout.strip() or result.stderr.strip()
        phase = "web_check_https"
        with closing(HTTPSConnection(domain, port, timeout=PROBE_TIMEOUT, context=context)) as connection:
            connection.connect()
            phase = "web_check_page"
            connection.request("GET", "/app/")
            with connection.getresponse() as response:
                if response.status != 200:
                    return phase, f"HTTP {response.status}"
                if (response.headers.get_content_type() != "text/html"
                        or response.getheader("Content-Security-Policy") != FRAME_POLICY
                        or response.getheader("X-Frame-Options") != FRAME_OPTIONS
                        or response.read(len(index) + 1) != index):
                    return phase, ""
            phase = "web_check_backend"
            connection.request("GET", "/ready")
            with connection.getresponse() as response:
                if response.status != 200:
                    return phase, f"HTTP {response.status}"
                body = response.read(1025)
                if len(body) > 1024:
                    return phase, ""
                result = json.loads(body)
                if not isinstance(result, dict) or result.get("ready") is not True:
                    return phase, ""
    except (OSError, HTTPException, ValueError, subprocess.TimeoutExpired) as exc:
        return phase, str(exc)
    return None


def wait_for(probe, initial_phase, timeout, messages):
    deadline = monotonic() + timeout
    phase = initial_phase
    terminal = sys.stderr.isatty()
    stop = Event()

    def spin():
        for frame in cycle(("/", "-", "\\", "|")):
            if stop.wait(0.12):
                return
            print(f"\r\033[2K{frame} {messages[phase]}", end="", file=sys.stderr, flush=True)

    spinner = Thread(target=spin) if terminal else None
    if spinner:
        spinner.start()
    try:
        reported = None
        while True:
            pending = probe()
            if pending is None:
                return
            phase, detail = pending
            remaining = deadline - monotonic()
            if remaining <= 0:
                reason = messages["web_check_timeout"].format(phase=messages[phase])
                hint = messages[f"{phase}_hint"]
                raise RuntimeError("\n".join(part for part in (reason, detail, hint) if part))
            if not terminal and reported != phase:
                print(messages[phase], file=sys.stderr, flush=True)
                reported = phase
            sleep(min(RETRY_INTERVAL, remaining))
    finally:
        if spinner:
            stop.set()
            spinner.join()
            print("\r\033[2K", end="", file=sys.stderr, flush=True)


def wait_for_https(domain, port, public_ip, service, index, messages):
    context = ssl.create_default_context()
    wait_for(
        lambda: check_dns(domain, port, public_ip, messages) or check_web(domain, port, service, index, context),
        "web_check_service", HTTPS_WAIT, messages,
    )
