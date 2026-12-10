import os
import shutil
import signal
import subprocess
import sys
import time
from pathlib import Path
from types import FrameType


ROOT = Path(__file__).resolve().parents[1]


def start_service(command: list[str], cwd: Path) -> subprocess.Popen[bytes]:
    # Keep terminal interrupts in the launcher so both servers can finish cleanup.
    return subprocess.Popen(
        command,
        cwd=cwd,
        stdin=subprocess.PIPE,
        start_new_session=os.name != "nt",
        creationflags=subprocess.CREATE_NEW_PROCESS_GROUP if os.name == "nt" else 0,
    )


def main() -> int:
    node = shutil.which("node")
    client = ROOT / "client"
    if node is None or not (client / "node_modules" / "vite").is_dir():
        print("Install Node.js and run npm ci in client/ before starting development.", file=sys.stderr)
        return 1

    stopping = False

    def request_stop(_signal: int, _frame: FrameType | None) -> None:
        nonlocal stopping
        stopping = True

    signal.signal(signal.SIGINT, request_stop)
    signal.signal(signal.SIGTERM, request_stop)
    if os.name == "nt":
        signal.signal(signal.SIGBREAK, request_stop)

    services: dict[str, subprocess.Popen[bytes]] = {}
    try:
        services["API"] = start_service([
            sys.executable, "-m", "twitch_spy.main", "--output-dir", "./data",
            "--port", "5000", "--no-browser", "--dev", "--shutdown-on-stdin-close",
        ], ROOT)
        services["Vite"] = start_service([node, "scripts/dev.mjs"], client)

        while not stopping:
            for name, process in services.items():
                if (code := process.poll()) is not None:
                    print(f"{name} exited with status {code}.", file=sys.stderr)
                    return code if code > 0 else 1
            time.sleep(0.1)
        return 0
    except OSError as error:
        print(f"Could not start development servers: {error}", file=sys.stderr)
        return 1
    finally:
        if services:
            print("Stopping development servers…", flush=True)
        for process in services.values():
            if process.stdin is not None:
                process.stdin.close()
        for process in services.values():
            process.wait()


if __name__ == "__main__":
    raise SystemExit(main())
