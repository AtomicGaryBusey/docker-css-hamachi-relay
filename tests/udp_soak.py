"""Check sustained UDP delivery, payloads and flow ports against an owned echo peer."""
import argparse
import ipaddress
import json
import secrets
import select
import signal
import socket
import struct
import time


PREFIX = b'CSSRELAYPROBE1'
SIZES = (64, 160, 576, 1200, 1400, 4096)
HEADER_SIZE = len(PREFIX) + 17
stopping = False


def stop(_signum, _frame):
    global stopping
    stopping = True


def report(started, **values):
    values['elapsed'] = round(time.monotonic() - started, 1)
    print(json.dumps(values), flush=True)


def echo(args):
    if not args.bind or not args.allow_source:
        raise ValueError('echo requires --bind and --allow-source IPv4 addresses')
    bind = str(ipaddress.IPv4Address(args.bind))
    allowed = str(ipaddress.IPv4Address(args.allow_source))
    started = time.monotonic()
    next_report = started + 30
    count = 0
    with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as sock:
        sock.bind((bind, args.port))
        sock.settimeout(1)
        report(started, event='ready')
        while not stopping and time.monotonic() - started < args.seconds:
            try:
                data, peer = sock.recvfrom(65535)
                if peer[0] == allowed and data.startswith(PREFIX):
                    sock.sendto(struct.pack('!H', peer[1]) + data, peer)
                    count += 1
            except socket.timeout:
                pass
            if time.monotonic() >= next_report:
                report(started, event='progress', echoed=count)
                next_report = time.monotonic() + 30
    report(started, event='finished', echoed=count)
    return 0


def client(args):
    nonce = secrets.token_bytes(8)
    started = time.monotonic()
    deadline = started + args.seconds
    next_send = next_report = started
    sent = received = duplicates = errors = corrupt = 0
    sent_by_size = {size: 0 for size in SIZES}
    received_by_size = {size: 0 for size in SIZES}
    ports = [set(), set()]
    seen = set()
    last_received = None
    longest_gap = 0
    last_by_client = [None, None]
    gaps_by_client = [0, 0]
    socks = [socket.socket(socket.AF_INET, socket.SOCK_DGRAM) for _ in range(2)]
    try:
        for sock in socks:
            sock.connect(('127.0.0.1', args.port))
            sock.setblocking(False)
        # A short drain interval avoids counting the last in-flight replies as loss.
        while not stopping and time.monotonic() < deadline + 2:
            now = time.monotonic()
            if now < deadline and now >= next_send:
                index = sent % 2
                header = PREFIX + nonce + bytes([index]) + struct.pack('!Q', sent)
                size = SIZES[(sent // 2) % len(SIZES)]
                payload = header + bytes([sent % 251]) * (size - len(header))
                try:
                    socks[index].send(payload)
                except OSError:
                    errors += 1
                sent_by_size[size] += 1
                sent += 1
                next_send = max(next_send + 1 / args.pps, now - 0.1)
            timeout = 0.02 if now >= deadline else max(0, min(0.02, next_send - time.monotonic()))
            ready, _, _ = select.select(socks, [], [], timeout)
            for sock in ready:
                try:
                    response = sock.recv(65535)
                except OSError:
                    errors += 1
                    continue
                index = socks.index(sock)
                data = response[2:]
                if (len(data) < HEADER_SIZE or not data.startswith(PREFIX + nonce)
                        or data[len(PREFIX) + 8] != index):
                    corrupt += 1
                    continue
                sequence = struct.unpack('!Q', data[len(PREFIX) + 9:HEADER_SIZE])[0]
                size = SIZES[(sequence // 2) % len(SIZES)]
                if (sequence >= sent or sequence % 2 != index or len(data) != size
                        or data[HEADER_SIZE:] != bytes([sequence % 251]) * (size - HEADER_SIZE)):
                    corrupt += 1
                    continue
                ports[index].add(struct.unpack('!H', response[:2])[0])
                if sequence in seen:
                    duplicates += 1
                else:
                    received += 1
                    received_by_size[size] += 1
                    seen.add(sequence)
                now = time.monotonic()
                longest_gap = max(longest_gap, now - (last_received or started))
                last_received = now
                gaps_by_client[index] = max(gaps_by_client[index],
                                            now - (last_by_client[index] or started))
                last_by_client[index] = now
            if time.monotonic() >= next_report:
                report(started, event='progress', sent=sent, received=received,
                       errors=errors, corrupt=corrupt,
                       upstream_ports=[len(values) for values in ports])
                next_report = time.monotonic() + 30
    finally:
        for sock in socks:
            sock.close()
    if last_received is not None:
        longest_gap = max(longest_gap, max(0, min(time.monotonic(), deadline) - last_received))
    else:
        longest_gap = min(time.monotonic(), deadline) - started
    for index, last in enumerate(last_by_client):
        gaps_by_client[index] = max(gaps_by_client[index],
                                    max(0, min(time.monotonic(), deadline) - (last or started)))
    stable = all(len(values) == 1 for values in ports)
    distinct = not bool(ports[0] & ports[1])
    delivery = received / sent if sent else 0
    passed = (not stopping and sent > 0 and errors == corrupt == 0
              and stable and distinct and delivery >= args.min_delivery)
    report(started, event='finished', result='passed' if passed else 'failed',
           sent=sent, received=received, duplicates=duplicates, errors=errors,
           corrupt=corrupt, delivery=round(delivery, 6),
           upstream_ports=[len(values) for values in ports],
           distinct_client_flows=distinct, longest_reply_gap=round(longest_gap, 2),
           longest_reply_gaps=[round(gap, 2) for gap in gaps_by_client],
           payload_counts={size: {'sent': sent_by_size[size],
                                  'received': received_by_size[size]} for size in SIZES},
           payload_sizes=list(SIZES), rate_pps=args.pps)
    return 0 if passed else 1


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('mode', choices=['echo', 'client'])
    parser.add_argument('--port', type=int, default=27017)
    parser.add_argument('--seconds', type=int, default=1800)
    parser.add_argument('--pps', type=int, default=50, help='total packets/second across two clients')
    parser.add_argument('--max-payload', type=int, default=4096,
                        help='client: include fixed test payload sizes up to this byte count')
    parser.add_argument('--min-delivery', type=float, default=0.99)
    parser.add_argument('--bind', help='echo: bind only this peer IPv4 address')
    parser.add_argument('--allow-source', help='echo: accept only this relay IPv4 source')
    args = parser.parse_args()
    if not (1 <= args.port <= 65535 and args.seconds > 0 and args.pps > 0
            and 0 <= args.min_delivery <= 1 and 64 <= args.max_payload <= 4096):
        parser.error('invalid port, duration, rate, delivery fraction, or payload limit')
    SIZES = tuple(size for size in SIZES if size <= args.max_payload)
    signal.signal(signal.SIGTERM, stop)
    signal.signal(signal.SIGINT, stop)
    raise SystemExit(echo(args) if args.mode == 'echo' else client(args))
