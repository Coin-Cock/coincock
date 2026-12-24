"""Operator commands for a single Coincock backend."""

import argparse
from base64 import urlsafe_b64encode
from contextlib import suppress
from dataclasses import dataclass
from datetime import datetime, timezone
from functools import partial
import ipaddress
import json
import os
from pathlib import Path
from pwd import getpwnam
import re
import ssl
import stat
import subprocess
import sys
import time
import tomllib
from textwrap import wrap
from unicodedata import east_asian_width
import urllib.request
from urllib.parse import urlsplit
from uuid import uuid4

sys.path.insert(0, str(Path(__file__).resolve().parent))
import lifecycle_log
import apple_web


APP = Path("/opt/coincock")
STATE = Path("/var/lib/coincock")


@dataclass(frozen=True)
class Service:
    unit: str
    directory: Path
    home: Path
    public_url: str
    backend_port: int
    certificate: Path
    public_certificate: Path
    account: str = "coincock-app"
    python: Path = APP / "venv/bin/python"
    language: str = "zh"
    uninstall_command: tuple[str, ...] = ()
    elevated_command: str = "/usr/local/bin/coincock"


def installed_service():
    with Path("/etc/coincock/installation.toml").open("rb") as stream:
        installation = tomllib.load(stream)
    address = ipaddress.ip_address(installation["address"])
    host = f"[{address}]" if address.version == 6 else str(address)
    return Service(
        "coincock.service", APP / "backend", STATE / "backend", f"https://{host}:27841", 27941,
        STATE / "proxy/caddy/pki/authorities/local/root.crt", STATE / "coincock-ca.crt",
        language=installation["language"],
        uninstall_command=(str(APP / "deploy/uninstall.sh"), "--purge")
        if (STATE / "installation").is_file() else (),
    )


def check(service, messages, wait=False):
    deadline = time.monotonic() + (120 if wait else 0)
    backend = f"http://127.0.0.1:{service.backend_port}/ready"
    public = f"{service.public_url}/ready"
    while True:
        endpoint = backend
        try:
            with urllib.request.urlopen(endpoint, timeout=3) as response:
                if json.load(response) != {"ready": True}:
                    raise RuntimeError(messages["backend_not_ready"])
            endpoint = public
            context = ssl.create_default_context(cafile=str(service.certificate))
            with urllib.request.urlopen(endpoint, context=context, timeout=3) as response:
                if json.load(response) != {"ready": True}:
                    raise RuntimeError(messages["https_not_ready"])
            print(messages["ready"].format(url=service.public_url))
            return
        except (OSError, ValueError, RuntimeError) as exc:
            remaining = deadline - time.monotonic()
            if remaining <= 0:
                raise RuntimeError(f"{endpoint}: {exc}") from exc
            time.sleep(min(1, remaining))


def display_width(text):
    return len(text) + sum(east_asian_width(char) in ("W", "F") for char in text)


def auth_runtime(service):
    profile = "main" if service.directory == APP / "backend" else (
        "stable" if service.unit == "coincock-stable.service" else "test"
    )
    profile_path = Path(f"/etc/coincock/updaters/{profile}.json")
    if profile_path.is_file():
        settings = json.loads(profile_path.read_text(encoding="utf-8"))
        update_root = Path(settings["download"]).parent
        pointer = update_root / "active.json"
        with suppress(FileNotFoundError):
            fd = os.open(pointer, os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK)
            with os.fdopen(fd, encoding="utf-8") as stream:
                info = os.fstat(fd)
                if not stat.S_ISREG(info.st_mode) or info.st_uid != getpwnam(service.account).pw_uid:
                    raise ValueError("INVALID_ACTIVE_UPDATE_POINTER")
                tag = json.loads(stream.read(4096)).get("tag", "")
                if re.fullmatch(r"v[0-9]+\.[0-9]+\.[0-9]+", tag):
                    directory = update_root / "releases" / tag
                    return directory, directory / ".venv/bin/python"
    return service.directory, service.python


def auth_operation(service, command, *args):
    script = Path(__file__).with_name("auth_admin.py").resolve()
    argument = "import runpy, sys; runpy.run_path(sys.argv.pop(1), run_name='__main__')"
    directory, python = auth_runtime(service)
    output = subprocess.check_output(
        ["/usr/sbin/runuser", "-u", service.account, "--", "/usr/bin/env", f"HOME={service.home}",
         str(python), "-B", "-X", "utf8", "-c", argument, str(script), command, *map(str, args)],
        cwd=directory,
        env={"PATH": "/usr/bin:/bin"},
        stdin=subprocess.DEVNULL,
        text=True,
        encoding="utf-8",
    )
    return json.loads(output.splitlines()[-1])


def issue(service, messages):
    endpoint = urlsplit(service.public_url)
    certificate = service.certificate.read_text(encoding="utf-8").strip()
    ca = urlsafe_b64encode(ssl.PEM_cert_to_DER_cert(certificate)).decode("ascii").rstrip("=")
    web_site = apple_web.SITE if service.uninstall_command else ""
    auth = auth_operation(service, "get", service.public_url, ca, web_site)
    code_lines = wrap(auth["code"], width=64, break_on_hyphens=False)
    fields = [
        f'{messages["auth_server"]}: {endpoint.hostname}',
        f'{messages["auth_port"]}: {endpoint.port or 443}',
    ]
    if auth["web_origin"]:
        fields.append(f'{messages["auth_web_address"]}: {auth["web_origin"]}/app/')
    fields.append(f'{messages["auth_code"]}:')
    notice = messages["auth_notice"]
    width = max(64, display_width(notice), *(display_width(field) for field in fields))
    separator = "-" * width
    notice = " " * ((width - display_width(notice)) // 2) + notice
    print(separator)
    for line in (notice, *fields, *code_lines):
        print(line)
    print(separator)


def list_auth(service, messages):
    grants = auth_operation(service, "list")
    if not grants:
        print(messages["auth_list_empty"])
        return
    rows = [(messages["auth_number"], messages["auth_time_utc"], messages["auth_alias"])]
    for grant in grants:
        authorized_at = datetime.fromtimestamp(grant["authorized_at"], timezone.utc)
        alias = "".join(char if char.isprintable() else " " for char in grant["alias"])
        rows.append((f"{grant['id']:02d}", authorized_at.strftime("%Y-%m-%d %H:%M:%S"), alias))
    number_width = max(display_width(number) for number, _, _ in rows) + 3
    time_width = max(display_width(when) for _, when, _ in rows) + 3
    for number, when, alias in rows:
        print(number + " " * (number_width - display_width(number))
              + when + " " * (time_width - display_width(when)) + alias)


def revoke_auth(service, messages, grant_id):
    if not auth_operation(service, "revoke", grant_id):
        print(messages["auth_not_found"].format(id=grant_id), file=sys.stderr)
        raise SystemExit(1)
    print(messages["auth_revoked"].format(id=grant_id))


def wipe_auth(service, messages):
    print(messages["auth_wipe_confirm"])
    try:
        answer = input()
    except (EOFError, KeyboardInterrupt):
        answer = ""
    if answer.lower() != "y":
        print(messages["auth_wipe_cancelled"])
        return
    count = auth_operation(service, "wipe")
    print(messages["auth_wiped"].format(count=count))


def uninstall(service, messages):
    print(messages["uninstall_confirm"])
    try:
        answer = input()
    except (EOFError, KeyboardInterrupt):
        answer = ""
    if answer.strip().lower() != "y":
        print(messages["uninstall_cancelled"])
        return
    log_id = f"coincock-uninstall-{uuid4().hex}"
    print(messages["uninstall_started"], flush=True)
    with subprocess.Popen(
        ["/usr/bin/systemd-run", "--quiet", "--wait", "--collect",
         f"--unit={service.unit.removesuffix('.service')}-uninstall",
         "--property=Type=exec", f"--property=SyslogIdentifier={log_id}",
         "/bin/bash", *service.uninstall_command],
        stdin=subprocess.DEVNULL,
    ) as job:
        displayed = 0
        while True:
            try:
                status = job.wait(timeout=0.5)
            except subprocess.TimeoutExpired:
                status = None
            lines = subprocess.check_output(
                ["/usr/bin/journalctl", "--quiet", "--no-pager", "--output=cat",
                 f"SYSLOG_IDENTIFIER={log_id}"],
                encoding="utf-8", errors="replace",
            ).splitlines()
            for line in lines[displayed:]:
                print(line, flush=True)
            displayed = len(lines)
            if status is not None:
                if status:
                    raise SystemExit(status)
                return


HELP_ROWS = (
    ("coincock", "help"),
    ("coincock help", "help"),
    ("coincock -h", "help"),
    ("coincock --help", "help"),
    ("coincock status", "status"),
    ("coincock start", "start"),
    ("coincock stop", "stop"),
    ("coincock restart", "restart"),
    ("coincock enable", "enable"),
    ("coincock disable", "disable"),
    ("coincock ca", "ca"),
    ("coincock check", "check"),
    ("coincock check --wait", "check_wait"),
    ("coincock get auth", "get_auth"),
    ("coincock list auth", "list_auth"),
    ("coincock revoke auth n", "revoke_auth"),
    ("coincock wipe auth", "wipe_auth"),
    ("coincock remove totp", "remove_totp"),
    ("coincock jnl", "jnl"),
    ("coincock jnl --lines 50", "jnl_lines"),
    ("coincock jnl --since '1 hour ago'", "jnl_since"),
    ("coincock jnl --tag AUTH", "jnl_auth"),
    ("coincock life", "life"),
    ("coincock life full", "life_full"),
)


class CommandParser(argparse.ArgumentParser):
    def __init__(self, *args, messages, can_uninstall, **kwargs):
        super().__init__(*args, **kwargs)
        self.messages = messages
        self.help_rows = HELP_ROWS
        if can_uninstall:
            self.help_rows += (
                ("coincock ios install [DOMAIN]", "ios_install"),
                ("coincock uninstall", "uninstall"),
            )

    def print_help(self, file=None):
        width = max(len(command) for command, _ in self.help_rows) + 2
        border = "+" + "=" * 70 + "+"
        print(f"\n{border}\n{self.messages['alias_note']}\n", file=file)
        rows = [(self.messages["command"], self.messages["description"])]
        rows.extend((command, self.messages[key]) for command, key in self.help_rows)
        for command, description in rows:
            print(command + " " * (width - display_width(command)) + description, file=file)
        print(f"{border}\n", file=file)

    def error(self, message):
        print(self.messages["invalid"], file=sys.stderr)
        self.print_help(sys.stderr)
        self.exit(2)


def parser(messages, can_uninstall):
    parser_class = partial(CommandParser, messages=messages, can_uninstall=can_uninstall)
    cli = parser_class(prog="coincock")
    commands = cli.add_subparsers(dest="command", parser_class=parser_class)
    for name in ("status", "start", "stop", "restart", "enable", "disable", "ca", "help"):
        commands.add_parser(name)
    if can_uninstall:
        commands.add_parser("uninstall")
        ios = commands.add_parser("ios")
        ios.add_argument("action", choices=["install"])
        ios.add_argument("domain", nargs="?")
    commands.add_parser("check").add_argument("--wait", action="store_true")
    for name in ("get", "list", "wipe"):
        commands.add_parser(name).add_argument("kind", choices=["auth"])
    commands.add_parser("remove").add_argument("kind", choices=["totp"])
    revoke = commands.add_parser("revoke")
    revoke.add_argument("kind", choices=["auth"])
    revoke.add_argument("id", type=int)
    journal = commands.add_parser("jnl")
    journal.add_argument("--lines", type=int)
    journal.add_argument("--since")
    journal.add_argument("--tag", choices=["AUTH"])
    commands.add_parser("life").add_argument("scope", nargs="?", choices=["full"])
    return cli


def main(argv=None, service=None):
    if service is None:
        service = installed_service()
    catalog = Path(__file__).with_name("i18n") / f"{service.language}.json"
    messages = json.loads(catalog.read_text(encoding="utf-8"))["cli"]
    cli = parser(messages, bool(service.uninstall_command))
    args = cli.parse_args(argv)
    command = args.command
    if command == "revoke" and not 1 <= args.id <= 2**63 - 1:
        cli.error("id")
    if command in {None, "help"}:
        cli.print_help()
        return
    if command == "ca":
        print(service.public_certificate.read_text(encoding="utf-8"), end="")
        return
    if os.geteuid() != 0:
        lifecycle_log.elevate(service, service.elevated_command, command, sys.argv[1:])
    if command == "uninstall":
        uninstall(service, messages)
    elif command == "get":
        issue(service, messages)
    elif command == "ios":
        apple_web.setup(args.domain, urlsplit(service.public_url).hostname, messages)
    elif command == "list":
        list_auth(service, messages)
    elif command == "revoke":
        revoke_auth(service, messages, args.id)
    elif command == "wipe":
        wipe_auth(service, messages)
    elif command == "remove":
        removed = auth_operation(service, "remove_totp")
        print(messages["totp_removed" if removed else "totp_already_disabled"])
    elif command == "check":
        check(service, messages, args.wait)
    elif command == "life":
        lifecycle_log.show(service.unit, service.language, full=args.scope == "full")
    elif command == "jnl":
        options = ["/usr/bin/journalctl", "-u", service.unit, "--no-pager"]
        if args.lines is not None:
            options += ["--lines", str(args.lines)]
        if args.since is not None:
            options.append(f"--since={args.since}")
        if args.lines is None and args.since is None:
            options += ["--follow"]
        if args.tag:
            options += ["--grep", r"\[AUTH\]"]
        os.execv(options[0], options)
    elif command in {"start", "stop", "restart"}:
        lifecycle_log.control(service, command)
        if command != "stop":
            check(service, messages, wait=True)
    else:
        subprocess.run(["/usr/bin/systemctl", "--no-pager", command, service.unit], check=True)


if __name__ == "__main__":
    try:
        main()
    except (OSError, ValueError, RuntimeError, subprocess.SubprocessError) as exc:
        sys.exit(str(exc))
