#!/usr/bin/env python3
"""Launch the job-radar web dashboard:  python3 serve.py [--port 8765]"""
import argparse

from jobradar.web import serve

if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("--host", default="127.0.0.1")
    ap.add_argument("--port", type=int, default=8765)
    args = ap.parse_args()
    serve(args.host, args.port)
