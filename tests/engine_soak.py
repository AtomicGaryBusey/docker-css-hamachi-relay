"""Exercise the vendor control interface without printing private network data."""
import argparse
import json
import os
from pathlib import Path
import re
import subprocess
import time


def fingerprint(pid):
    # Field 22 is the process start time; also reject a zombie or reused PID.
    stat = Path(f'/proc/{pid}/stat').read_text()
    fields = stat[stat.rfind(')') + 2:].split()
    if fields[0] in ('Z', 'X'):
        raise RuntimeError('Hamachi daemon is no longer running')
    return fields[19]


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument('--checks', type=int, default=500)
    parser.add_argument('--interval', type=float, default=0.1)
    args = parser.parse_args()
    if args.checks < 1 or args.interval < 0:
        parser.error('checks must be positive and interval must be nonnegative')
    deadline = time.monotonic() + 45
    while True:
        try:
            pid = int(Path('/run/logmein-hamachi/hamachid.pid').read_text())
            initial = fingerprint(pid)
            break
        except (FileNotFoundError, ValueError):
            if time.monotonic() >= deadline:
                raise RuntimeError('Hamachi daemon did not start') from None
            time.sleep(0.5)
    start = time.monotonic()
    for check in range(args.checks):
        os.kill(pid, 0)
        if fingerprint(pid) != initial:
            raise RuntimeError('Hamachi daemon was replaced during the test')
        result = subprocess.run(['hamachi'], capture_output=True, text=True, timeout=5)
        # The vendor CLI returns 1 even when logged in; validate its text.
        if not re.search(r'^\s*status\s*:\s*logged in\s*$', result.stdout, re.M):
            raise RuntimeError(f'Hamachi is not logged in at check {check + 1}')
        if check + 1 < args.checks:
            time.sleep(args.interval)
    if fingerprint(pid) != initial:
        raise RuntimeError('Hamachi daemon was replaced during the test')
    print(json.dumps({'result': 'passed', 'checks': args.checks,
                      'same_live_daemon': True,
                      'elapsed_seconds': round(time.monotonic() - start, 1)}))


if __name__ == '__main__':
    main()
