"""Standalone entry point for the bundled Voinalyzer Python Sidecar (Tauri v2)."""

from __future__ import annotations

import argparse
import multiprocessing
import sys

import uvicorn

from voinalyzer.server import app


def main() -> None:
    multiprocessing.freeze_support()
    parser = argparse.ArgumentParser(description="Voinalyzer Local Sidecar Engine")
    parser.add_argument("--host", default="127.0.0.1")
    parser.add_argument("--port", type=int, default=18765)
    args = parser.parse_args()

    # Pass the imported ASGI app object directly so PyInstaller bundles never fail on string imports
    uvicorn.run(app, host=args.host, port=args.port, log_level="warning")


if __name__ == "__main__":
    try:
        main()
    except KeyboardInterrupt:
        sys.exit(0)
