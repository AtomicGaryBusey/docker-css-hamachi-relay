# CS:S through an isolated Hamachi container

The Windows game connects to `127.0.0.1:27016` by default. Docker publishes only that localhost UDP port. Inside the container, socat forwards each client's UDP flow to the server and Hamachi network configured in your local `.env`. Hamachi's adapter, addresses, DNS changes, and routes stay in the container's network namespace.

This image targets ARM64 Windows with Docker Desktop's Linux containers. Python, socat, and the system tools run natively on ARM64. Hamachi uses the vendor's 32-bit ARM HF client through Docker Desktop's existing ARM32 binfmt emulator, with Debian's ARM HF runtime libraries. The package is Hamachi 2.1.0.203, from [the vendor's Linux downloads](https://vpn.net/linux), with SHA-256 `ee7789f14ce012483ba24cffd8bdd341985abc925f49a114866ecb50bb59e83b`. The vendor labels its ARM client beta. Docker must support executing ARM32 Linux binaries; no Windows Hamachi driver is installed.

The relay is experimental. Local reproductions captured invalid accesses to freed memory inside the proprietary Hamachi client, followed by allocator corruption and crashes. Both x64 and ARM HF were affected; changing architecture alone did not resolve this. The image now loads Debian's ARM HF jemalloc library only into the Hamachi engine as a compatibility workaround. Python, socat and the CLI helpers keep their normal allocator. This does not repair the vendor's memory lifetime bug or guarantee future stability. A Hamachi crash still restarts the container and drops active game connections. See the [investigation and validation record](docs/stability.md).

Requires Docker Desktop on ARM64 with Linux containers and ARM32 execution support, PowerShell 7.2 or later for the password helper, and Python 3 for the optional probe. The Docker build downloads the vendor package and verifies its pinned SHA-256; no vendor binary or credential is stored in Git.

From this folder, copy the example configuration and edit `.env` with your server's Hamachi IP and network ID. Keep the network password out of this file. `.env` is ignored by Git and excluded from the Docker build context.

```powershell
Copy-Item .env.example .env
notepad .env
```

Then start the relay:

```powershell
docker compose up -d --build
.\Join-Relay.ps1
```

The helper prompts for the network password locally and sends it over stdin to the container. It is not saved in the project, Docker environment, image, or compose configuration. The vendor CLI receives it briefly as an argument inside the container. The helper saves only a redacted result to the Git-ignored `join-result.json`. The network owner may also need to approve `CSS Local Relay` after the request succeeds.

Get the container's client ID and Hamachi address with `docker compose exec relay hamachi`. A new state volume creates a new identity; keep the existing volume to retain membership across restarts.

Once joined, enter both commands in the CS:S console:

```text
net_usesocketsforloopback 1
connect 127.0.0.1:27016
```

The loopback setting is required: Source otherwise uses its internal loopback path instead of sending the connection to Docker's UDP socket. Re-enter it after restarting CS:S, or add `+net_usesocketsforloopback 1` to this game's Steam launch options. This is a game setting and does not change Windows routes or adapters.

Useful commands:

```powershell
docker compose ps
docker compose logs --tail 40
docker compose exec relay hamachi
docker compose exec relay hamachi list
docker compose exec relay sh -c 'hamachi network "$HAMACHI_NETWORK_ID"'
docker compose exec relay sh -c 'ip route get "$TARGET_HOST"'
python .\Probe-Relay.py
docker compose stop
docker compose start
```

Hamachi's identity and network membership persist in the Docker volume `css-hamachi-relay_hamachi-state`. Keep that volume private. Stopping the container stops the VPN and localhost relay. A VPN process exit triggers a container restart and loses active UDP sessions; reconnect from the game after the relay recovers. If you change `LOCAL_PORT`, use that port in the game and status probe as well.

The container receives `/dev/net/tun` and `NET_ADMIN` within its own network namespace, in addition to Docker's standard container capabilities needed by the vendor client. It uses a read-only root filesystem, has no host-network mode, no privileged mode, no Docker socket, no Windows filesystem mounts, and no IP forwarding. Its relay binds to the container's Docker-facing address rather than its Hamachi address. The Docker-published port is bound to Windows loopback. A high-metric blackhole route for `25.0.0.0/8` prevents game traffic from falling back to the container's ordinary Internet gateway if Hamachi is down; the live Hamachi route takes precedence.

Only the game UDP port is forwarded. Server-side Windows Firewall permissions and server listening settings still apply. Separate HTTP content-download URLs are outside this relay; install any required mod assets separately.

Validated on Windows 11 ARM64: TUN access, two simultaneous UDP client flows with stable upstream ports, binary datagram preservation, localhost binding unavailable through the LAN address, VPN-down route blocking, Source server status queries, and an actual CS:S game connection using the loopback setting above. The UDP integration test is in `tests/udp_smoke.py`. A runtime soak test verifies repeated Hamachi status requests while requiring the same live daemon process throughout:

```powershell
Get-Content .\tests\engine_soak.py -Raw | docker compose exec -T relay python3 - --checks 500
```

Run a candidate image with a separate, temporary state directory when testing startup. Never run two containers simultaneously with copies of the same Hamachi identity.

The status-request soak above does not establish tunnel or gameplay stability.
For sustained traffic validation, `tests/udp_soak.py` checks two independent
client flows, exact binary payloads, delivery and upstream ports through an owned
echo peer. The [stability notes](docs/stability.md) describe that procedure and
the distinction between deliberate reconnect stress and uninterrupted delivery.

## Contributing

See the [contribution guidelines](CONTRIBUTING.md) for development and validation
instructions, and follow the [Code of Conduct](CODE_OF_CONDUCT.md). Use the issue
forms for bugs, feature requests, or connection help. For private vulnerability
reporting and the intended security boundaries, see the [security policy](SECURITY.md).

## License

Except where otherwise noted, the wrapper code, scripts, tests, build configuration, and documentation in this repository are licensed under the [MIT License](LICENSE). The adapted Contributor Covenant [Code of Conduct](CODE_OF_CONDUCT.md) retains its CC BY 4.0 license and attribution.

[LogMeIn Hamachi](https://vpn.net/linux) remains proprietary third-party software and is not covered by this repository's MIT license. No Hamachi binaries are committed here; the Docker build downloads the client from the vendor. Hamachi and other third-party dependencies retain their respective licenses and terms.
