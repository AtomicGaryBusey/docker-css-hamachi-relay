"""Exercise datagram boundaries and stable flows through Docker's UDP publish."""
import argparse
import json
import signal
import socket
import struct
import subprocess
import threading


def fixture():
    echo = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
    echo.bind(('127.0.0.1', 27018))

    def echo_packets():
        while True:
            data, peer = echo.recvfrom(65535)
            echo.sendto(struct.pack('!H', peer[1]) + data, peer)

    threading.Thread(target=echo_packets, daemon=True).start()
    relay = subprocess.Popen([
        'socat', '-b', '65535', '-T', '20',
        'UDP4-LISTEN:27016,reuseaddr,fork', 'UDP4:127.0.0.1:27018',
    ])
    def stop(_signum, _frame):
        relay.terminate()
    signal.signal(signal.SIGTERM, stop)
    print('UDP smoke fixture started', flush=True)
    relay.wait()


def client(port):
    upstream_ports = [set(), set()]
    with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as first, \
            socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as second:
        clients = (first, second)
        for client_socket in clients:
            client_socket.settimeout(3)
            client_socket.connect(('127.0.0.1', port))
        messages = [b'CS:S relay test\x00\xff', bytes(range(256))*4 + b'\x00',
                    bytes(range(256))*16]
        for message in messages:
            for index, client_socket in enumerate(clients):
                payload = bytes([index]) + message
                client_socket.send(payload)
                response = client_socket.recv(65535)
                assert response[2:] == payload, 'UDP payload was changed or truncated'
                upstream_ports[index].add(struct.unpack('!H', response[:2])[0])
        assert all(len(ports) == 1 for ports in upstream_ports), 'Upstream source port changed'
        assert upstream_ports[0] != upstream_ports[1], 'Distinct clients shared an upstream flow'
    print(json.dumps({'result':'passed','clients':2,'datagrams':6,
                      'binary_payloads_preserved':True,'stable_upstream_source_ports':True,
                      'distinct_client_flows':True},indent=2))


if __name__ == '__main__':
    parser = argparse.ArgumentParser()
    parser.add_argument('mode', choices=['fixture','client'])
    parser.add_argument('--port', type=int, default=27017)
    args = parser.parse_args()
    fixture() if args.mode == 'fixture' else client(args.port)
