"""Receive a network password on stdin and return only a redacted result."""
import json
import os
import re
import subprocess
import sys

network = os.environ['HAMACHI_NETWORK_ID']
password = sys.stdin.readline().rstrip('\r\n')
if not password:
    print(json.dumps({'success':False,'message':'No password entered.'}))
    sys.exit(2)
try:
    result = subprocess.run(['hamachi','join',network,password], capture_output=True,
                            text=True, timeout=45)
    message = (result.stdout + result.stderr).replace(password,'[redacted]').strip()
    success = bool(re.search(r'\bok\b|already (?:joined|a member)|pending',message,re.I))
    if re.search(r'invalid password|network not found',message,re.I):
        success = False
    print(json.dumps({'success':success,'network':network,'message':message,
                      'vendor_exit_code':result.returncode}))
    sys.exit(0 if success else 2)
except subprocess.TimeoutExpired:
    print(json.dumps({'success':False,'message':'The network join timed out.'}))
    sys.exit(3)
