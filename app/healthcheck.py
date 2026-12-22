"""Hamachi's status command returns 1 even when it reports a healthy login."""
import os
import re
import subprocess
import sys

status = subprocess.run(['hamachi'], capture_output=True, text=True, timeout=3)
if not re.search(r'^\s*status\s*:\s*logged in\s*$', status.stdout, flags=re.MULTILINE):
    sys.exit(1)
port = int(os.environ.get('LOCAL_PORT', '27016'))
listeners = subprocess.run(['ss', '-H', '-lun', f'sport = :{port}'],
                           capture_output=True, text=True, timeout=3)
sys.exit(0 if listeners.returncode == 0 and listeners.stdout.strip() else 1)
