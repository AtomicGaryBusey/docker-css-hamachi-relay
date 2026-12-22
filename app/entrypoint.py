"""Run the vendor VPN engine and a fixed-destination, stateful UDP relay."""
import json
import os
from pathlib import Path
import signal
import subprocess
import time

stopping = False


def stop(_signum, _frame):
    global stopping
    stopping = True


def main():
    signal.signal(signal.SIGTERM, stop)
    signal.signal(signal.SIGINT, stop)
    os.makedirs('/run/logmein-hamachi', exist_ok=True)
    # The real ham0 /8 route has a lower metric. This fallback blocks this
    # destination range if the VPN disappears, rather than using eth0's gateway.
    subprocess.run(['ip', 'route', 'replace', 'blackhole', '25.0.0.0/8',
                    'metric', '32760'], check=True)
    # Compatibility workaround for the vendor's writes through freed objects.
    # Scope the alternative allocator to this child; see docs/stability.md.
    engine_env = os.environ.copy()
    engine_env['LD_PRELOAD'] = '/usr/lib/arm-linux-gnueabihf/libjemalloc.so.2'
    engine_env['MALLOC_CONF'] = 'abort_conf:true'
    launcher = subprocess.Popen(['/opt/logmein-hamachi/bin/hamachid'], env=engine_env)
    engine_pid = None
    relay = None
    try:
        for _ in range(40):
            if launcher.poll() not in (None, 0):
                raise RuntimeError(f'Hamachi launcher exited: {launcher.returncode}')
            try:
                status = subprocess.run(['hamachi'], capture_output=True, text=True, timeout=3)
                if 'version' in status.stdout.lower():
                    engine_pid = int(Path('/run/logmein-hamachi/hamachid.pid').read_text().strip())
                    break
            except subprocess.TimeoutExpired:
                pass
            time.sleep(0.5)
        else:
            raise RuntimeError('Hamachi control interface did not become ready')
        login_deadline = time.monotonic() + 60
        while time.monotonic() < login_deadline and not stopping:
            try:
                login = subprocess.run(['hamachi', 'login'], capture_output=True, text=True, timeout=15)
                message = (login.stdout + login.stderr).strip()
                status = subprocess.run(['hamachi'], capture_output=True, text=True, timeout=5)
                if 'logged in' in status.stdout.lower():
                    print(message or 'Hamachi logged in.', flush=True)
                    break
            except subprocess.TimeoutExpired:
                pass
            time.sleep(1)
        else:
            raise RuntimeError('Hamachi did not log in within one minute')
        subprocess.run(['hamachi', 'set-nick', 'CSS Local Relay'], capture_output=True, timeout=5)
        interfaces = json.loads(subprocess.check_output(['ip', '-j', '-4', 'address', 'show', 'dev', 'eth0']))
        bridge_ip = next(info['local'] for interface in interfaces
                         for info in interface['addr_info'] if info.get('scope') == 'global')
        local_port = int(os.environ.get('LOCAL_PORT', '27016'))
        target = os.environ['TARGET_HOST']
        target_port = int(os.environ.get('TARGET_PORT', '27016'))
        # UDP-LISTEN creates one connected flow per client, preserving its
        # upstream source port for Source engine challenges and game traffic.
        relay = subprocess.Popen([
            'socat', '-d', '-d', '-b', '65535', '-T', '600',
            f'UDP4-LISTEN:{local_port},bind={bridge_ip},reuseaddr,fork',
            f'UDP4:{target}:{target_port}',
        ])
        print(f'UDP relay ready: container {bridge_ip}:{local_port} -> {target}:{target_port}', flush=True)
        print('Join using Join-Relay.ps1. In CS:S: net_usesocketsforloopback 1; connect 127.0.0.1:27016', flush=True)
        while not stopping:
            os.kill(engine_pid, 0)
            if relay.poll() is not None:
                raise RuntimeError('UDP relay exited')
            time.sleep(0.5)
    finally:
        if engine_pid is not None:
            try:
                os.kill(engine_pid, signal.SIGTERM)
            except ProcessLookupError:
                pass
        for process in (relay, launcher):
            if process is not None and process.poll() is None:
                process.terminate()
        for process in (relay, launcher):
            if process is not None:
                try:
                    process.wait(timeout=8)
                except subprocess.TimeoutExpired:
                    process.kill()


if __name__ == '__main__':
    main()
