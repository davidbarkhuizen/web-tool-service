"""Starts the service, and tells clients where it is."""

import argparse
import contextlib
import json
import logging
import os
import re
import secrets
import signal
import socket
import sys
import tempfile
from pathlib import Path

import uvicorn

from .keys import BadKeys, default_path, read_keys
from .net import Fetcher
from .pdf import LANGUAGES, Reader
from .search import ADDRESS, Searcher
from .server import make_app
from .tools import INFO, VERSION, Tools

PORT = 7392


def folder() -> Path:
    """Where clients look for servers. Only for the user."""
    runtime = os.environ.get("XDG_RUNTIME_DIR")
    if not runtime:
        sys.exit("XDG_RUNTIME_DIR is not set, so clients could not find the service")
    path = Path(runtime) / "tool-servers"
    path.mkdir(mode=0o700, exist_ok=True)
    found = path.lstat()
    if not path.is_dir() or path.is_symlink() or found.st_uid != os.getuid():
        sys.exit(f"{path} is not a folder of yours")
    if found.st_mode & 0o077:
        sys.exit(f"others can use {path}: chmod 700 it")
    return path


@contextlib.contextmanager
def announced(path: Path, port: int, secret: str):
    """Writes the file for clients, whole or not at all, and deletes it at the end."""
    text = json.dumps(
        {
            "interface": INFO["interface"],
            "name": INFO["name"],
            "address": f"http://127.0.0.1:{port}",
            "secret": secret,
        }
    )
    target = path / f"{INFO['name']}.json"
    # mkstemp gives mode 0600.
    handle, name = tempfile.mkstemp(dir=path, prefix=".new-")
    try:
        with os.fdopen(handle, "w") as file:
            file.write(text)
        os.replace(name, target)
    except BaseException:
        Path(name).unlink(missing_ok=True)
        raise
    try:
        yield
    finally:
        with contextlib.suppress(OSError):
            # Another one may have been started meanwhile.
            if target.read_text() == text:
                target.unlink()


def main() -> None:
    parser = argparse.ArgumentParser(prog="web-tool-service", description=__doc__)
    parser.add_argument("--port", type=int, default=PORT, help=f"on 127.0.0.1. Default: {PORT}")
    parser.add_argument("--version", action="version", version=VERSION)
    parser.add_argument(
        "--searxng", default=ADDRESS, metavar="ADDRESS",
        help=f"where SearXNG is, on this machine. Default: {ADDRESS}",
    )  # fmt: skip
    parser.add_argument(
        "--languages", default=LANGUAGES, metavar="LANGUAGES",
        help="for OCR, such as deu+eng, each with its package. Default: eng",
    )  # fmt: skip
    parser.add_argument(
        "--keys", type=Path, metavar="FILE",
        help=f"with keys for single sites. Default: {default_path()}, if it is there",
    )  # fmt: skip
    options = parser.parse_args()
    port = options.port
    if not re.fullmatch(r"[A-Za-z][A-Za-z_]*(\+[A-Za-z][A-Za-z_]*)*", options.languages):
        parser.error("--languages must be names such as deu+eng")
    try:
        searcher = Searcher(options.searxng)
    except ValueError as error:
        parser.error(f"--searxng {error}")
    try:
        keys = read_keys(options.keys or default_path(), needed=options.keys is not None)
    except BadKeys as error:
        sys.exit(f"cannot use the keys: {error}")
    tools = Tools(Fetcher(keys=keys), searcher=searcher, reader=Reader(languages=options.languages))
    logging.basicConfig(level=logging.INFO, format="%(message)s")
    # uvicorn ends by sending itself the signal again. Without this, that would leave the file.
    signal.signal(signal.SIGTERM, lambda *_: sys.exit(0))
    where = folder()
    with socket.socket() as listener:
        listener.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
        try:
            listener.bind(("127.0.0.1", port))
        except (OSError, OverflowError) as error:
            sys.exit(f"cannot use port {port}: {error}")
        port = listener.getsockname()[1]
        listener.listen(128)
        secret = secrets.token_hex(32)
        config = uvicorn.Config(
            make_app(secret, port, tools),
            log_level="warning",
            access_log=False,
            server_header=False,
            ws="none",
            timeout_graceful_shutdown=2,
        )
        with announced(where, port, secret):
            logging.info("web-tool-service %s at http://127.0.0.1:%s", VERSION, port)
            with contextlib.suppress(KeyboardInterrupt):
                uvicorn.Server(config).run(sockets=[listener])


if __name__ == "__main__":
    main()
