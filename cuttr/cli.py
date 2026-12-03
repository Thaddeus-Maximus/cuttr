"""`cuttr server`, run from inside the data root (as with grazr)."""
from __future__ import annotations

import argparse
import sys

from . import __version__
from .paths import data_root


def cmd_server(args) -> int:
    from .server import run
    run(data_root(args.root), host=args.host, port=args.port)
    return 0


def main(argv=None) -> int:
    for stream in (sys.stdout, sys.stderr):
        if hasattr(stream, "reconfigure"):
            stream.reconfigure(encoding="utf-8", errors="replace")
    ap = argparse.ArgumentParser(prog="cuttr", description="Cutsheets in Markdown files.")
    ap.add_argument("--version", action="version", version=f"cuttr {__version__}")
    ap.add_argument("--root", help="data root (default: current directory)")
    sub = ap.add_subparsers(dest="cmd", required=True)
    p = sub.add_parser("server", help="index, then run the web UI")
    p.add_argument("--port", type=int, default=8715)
    p.add_argument("--host", default="127.0.0.1")
    p.set_defaults(fn=cmd_server)
    args = ap.parse_args(argv)
    return args.fn(args)


if __name__ == "__main__":
    sys.exit(main())
