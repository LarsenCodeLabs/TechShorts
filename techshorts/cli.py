from __future__ import annotations

import argparse
import logging
import signal
import time

import uvicorn
from alembic.config import Config

from alembic import command
from techshorts.config import get_settings
from techshorts.database import SessionLocal
from techshorts.pipeline import Worker


def run_migrations() -> None:
    get_settings().ensure_directories()
    command.upgrade(Config("alembic.ini"), "head")


def run_worker() -> None:
    settings = get_settings()
    settings.ensure_directories()
    run_migrations()
    worker = Worker(settings, SessionLocal)
    stopping = False

    def stop(_signum: int, _frame: object) -> None:
        nonlocal stopping
        stopping = True

    signal.signal(signal.SIGINT, stop)
    signal.signal(signal.SIGTERM, stop)
    while not stopping:
        worked = worker.run_once()
        if not worked:
            time.sleep(settings.worker_poll_seconds)


def doctor() -> int:
    settings = get_settings()
    media = __import__("techshorts.services.media", fromlist=["MediaService"]).MediaService(
        settings
    )
    checks = {
        "style_bible": settings.style_bible_path.is_file(),
        "style_frame": settings.style_frame_path.is_file(),
        "grid_plate": settings.grid_plate_path.is_file(),
        "openai": bool(settings.openai_api_key),
        **media.availability(),
    }
    for name, passed in checks.items():
        print(f"{'OK' if passed else 'MISSING'}  {name}")
    return 0 if all(checks.values()) else 1


def main() -> None:
    parser = argparse.ArgumentParser(prog="techshorts")
    subcommands = parser.add_subparsers(dest="command", required=True)
    serve = subcommands.add_parser("serve")
    serve.add_argument("--host", default="127.0.0.1")
    serve.add_argument("--port", type=int, default=8000)
    subcommands.add_parser("worker")
    subcommands.add_parser("init-db")
    subcommands.add_parser("doctor")
    args = parser.parse_args()
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(name)s %(message)s")
    if args.command == "serve":
        run_migrations()
        uvicorn.run("techshorts.web.app:app", host=args.host, port=args.port, reload=False)
    elif args.command == "worker":
        run_worker()
    elif args.command == "init-db":
        run_migrations()
    elif args.command == "doctor":
        raise SystemExit(doctor())


if __name__ == "__main__":
    main()
