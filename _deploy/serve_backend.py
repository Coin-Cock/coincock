"""Run Uvicorn with an in-process graceful shutdown entry point."""

import json
import os
import sys
from pathlib import Path


def main(port):
    base = Path.cwd()
    update = None
    selected_context = os.environ.pop("COINCOCK_UPDATE_BOOT_CONTEXT", None)
    if selected_context is not None:
        update = json.loads(selected_context)
    elif "COINCOCK_UPDATE_ROOT" in os.environ:
        sys.path.insert(0, str(base))
        from main_app.update_state import select_backend

        selected, update = select_backend(base)
        if update:
            record_update_boot("update_boot_attempt", update)
        if selected != base:
            os.chdir(selected)
            os.environ["COINCOCK_UPDATE_BOOT_CONTEXT"] = json.dumps(update)
            python = selected / ".venv/bin/python"
            os.execv(python, [str(python), "-B", __file__, port])

    sys.path.insert(0, os.getcwd())
    import uvicorn
    config = uvicorn.Config("main:app", host="127.0.0.1", port=int(port), timeout_graceful_shutdown=15)
    from main import app

    class BackendServer(uvicorn.Server):
        async def startup(self, sockets=None):
            await super().startup(sockets)
            if self.started and update:
                record_update_boot("update_boot_ready", update)

    server = BackendServer(config)

    on_exit = None

    def request_shutdown(write_exit_record):
        nonlocal on_exit
        on_exit = write_exit_record
        app.state.standard_service_restart = True
        server.should_exit = True

    app.state.request_service_shutdown = request_shutdown
    server.run()
    if not server.started:
        raise SystemExit(1)
    if on_exit is not None:
        on_exit()


def record_update_boot(event, update):
    from lifecycle_log import write_record

    log_path = Path(os.environ["COINCOCK_LIFECYCLE_LOG"])
    try:
        write_record(
            log_path.stem, os.environ["COINCOCK_LIFECYCLE_LANGUAGE"], event,
            **update,
        )
    except OSError as exc:
        print(exc, file=sys.stderr)


if __name__ == "__main__":
    main(sys.argv[1])
