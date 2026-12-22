"""Ask the fixed localhost relay for a normal Source server status response."""
import json
import socket
import struct
import sys
import time

request = b'\xff\xff\xff\xffTSource Engine Query\x00'
attempts = []
for attempt in range(1, 4):
    start = time.monotonic()
    with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as client:
        client.settimeout(3)
        try:
            client.connect(('127.0.0.1', 27016))
            client.send(request)
            data = client.recv(65535)
            if len(data) >= 9 and data[:5] == b'\xff\xff\xff\xffA':
                client.send(request + data[5:9])
                data = client.recv(65535)
            result = {'reply_received': True, 'reply_bytes': len(data),
                      'round_trip_ms': round((time.monotonic()-start)*1000, 1)}
            if len(data) > 6 and data[:5] == b'\xff\xff\xff\xffI':
                offset = 6
                for name in ['server_name','map','folder','game']:
                    end = data.index(b'\0',offset)
                    result[name] = data[offset:end].decode('utf-8',errors='replace')
                    offset = end+1
                result['app_id'] = struct.unpack_from('<H',data,offset)[0]
                result['players'] = data[offset+2]
                result['max_players'] = data[offset+3]
                result['source_server_verified'] = True
            else:
                result['source_server_verified'] = False
                result['response_header'] = data[:8].hex()
            print(json.dumps(result,indent=2))
            sys.exit(0 if result['source_server_verified'] else 2)
        except socket.timeout:
            attempts.append({'attempt':attempt,'status':'No UDP reply within 3 seconds'})
        except OSError as error:
            attempts.append({'attempt':attempt,'status':'Socket error','error':str(error)})
print(json.dumps({'source_server_verified':False,'attempts':attempts},indent=2))
sys.exit(1)
