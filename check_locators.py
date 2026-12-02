#!/usr/bin/env python3
"""
LOCATOR HEALTH CHECK.  Usage:   python check_locators.py recordings/<date_time>

Replays a saved recording and tells you which locators no longer match exactly one element.
Add --show to watch the browser. Exit code is 1 if any locator is broken (handy for CI).
"""

import argparse
import asyncio
import sys

from recorder_app.health_check import check_recording


def main():
    """Read the recording folder from the command line and run the check."""
    parser = argparse.ArgumentParser(description="Check that recorded locators still work.")
    parser.add_argument("folder", help="a recording folder that contains steps.json")
    parser.add_argument("--show", action="store_true", help="show the browser while checking")
    args = parser.parse_args()
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(errors="replace")
    counts = asyncio.run(check_recording(args.folder, args.show))
    sys.exit(1 if counts["BROKEN"] or counts["NOT UNIQUE"] else 0)


if __name__ == "__main__":
    main()
