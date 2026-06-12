#!/usr/bin/env python3
"""
ApplyForMe — Web Dashboard
Usage:  python dashboard.py
        python dashboard.py --port 8080
        python dashboard.py --no-browser
"""
import argparse
import sys
import threading
import webbrowser
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent))

from src.web.app import create_app


def main():
    parser = argparse.ArgumentParser(description="ApplyForMe Web Dashboard")
    parser.add_argument("--port",       type=int, default=5050)
    parser.add_argument("--host",       default="0.0.0.0")
    parser.add_argument("--no-browser", action="store_true")
    args = parser.parse_args()

    app = create_app()

    url = f"http://localhost:{args.port}"
    print(f"\n  ApplyForMe Dashboard →  {url}")
    print(f"  On same network →  http://<your-ip>:{args.port}")
    print(f"  Press Ctrl+C to stop.\n")

    if not args.no_browser:
        threading.Timer(1.2, lambda: webbrowser.open(url)).start()

    app.run(host=args.host, port=args.port, debug=False, threaded=True)


if __name__ == "__main__":
    main()
