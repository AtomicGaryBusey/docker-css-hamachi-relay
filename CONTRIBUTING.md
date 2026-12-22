# Contributing

Bug reports, documentation improvements, focused fixes, and reproducible test
results are welcome. This project is experimental: Hamachi still aborts during
some longer sessions, and passing a short health check does not establish
long-term stability.

Please follow the [Code of Conduct](CODE_OF_CONDUCT.md). For suspected
vulnerabilities, use the private reporting path in [SECURITY.md](SECURITY.md).
Send conduct reports privately to [abuse@zebeth.org](mailto:abuse@zebeth.org).

## Issues and proposals

Check the README and existing issues first, then choose the bug report, feature
request, or connection-help form. Include the affected commit, Windows and CPU
architecture, Docker Desktop version, and steps needed to reproduce the problem.

Public reports must omit network passwords, real network IDs and addresses,
account details, private keys, complete `.env` files, and Hamachi state volumes.
Redact diagnostic output before posting it. Use an isolated network you control
when reproducing problems; do not test against someone else's server without
permission.

## Development setup

Use a recent Git version with SHA-256 repository support. Fork the repository,
clone your fork, and create a branch for your change. The supported development
target is Windows ARM64 with Docker Desktop's Linux containers and ARM32 execution
support. The password helper needs PowerShell 7.2 or later; probes and host-side
tests need Python 3 and use its standard library.

Copy `.env.example` to `.env` and supply your own network settings when you need a
real Hamachi connection. Keep that local file out of Git. Build the image with:

```powershell
docker compose build
```

Keep contributions focused. Preserve loopback-only publication, the fixed relay
destination, namespace isolation, and VPN-down route blocking. Explain changes to
these boundaries in the pull request. Vendor downloads must retain checksum
verification; do not commit vendor packages or Hamachi identity data.

## Validation

Run checks relevant to the change and report their results. Documentation-only
changes generally need a link and formatting review, rather than gameplay tests.
For Python changes, a syntax check that avoids writing bytecode is:

```powershell
python -c "import ast,pathlib; [ast.parse(p.read_text(),filename=str(p)) for p in pathlib.Path('.').rglob('*.py')]"
```

For UDP relay changes, the fixture below uses a separate container and localhost
port 27017. It does not start Hamachi or use the live identity volume. Use an
unused test container name and port.

```powershell
$testDirectory = (Resolve-Path .\tests).Path
docker run --rm --detach --name css-relay-udp-test --publish 127.0.0.1:27017:27016/udp --mount "type=bind,source=$testDirectory,target=/tests,readonly" --entrypoint python3 css-hamachi-relay:local /tests/udp_smoke.py fixture
if ($LASTEXITCODE -ne 0) { throw 'Could not start the UDP test fixture' }
try {
    $ready = $false
    for ($attempt = 0; $attempt -lt 20; $attempt++) {
        if ((docker logs css-relay-udp-test 2>&1 | Out-String) -match 'UDP smoke fixture started') {
            $ready = $true
            break
        }
        Start-Sleep -Milliseconds 250
    }
    if (-not $ready) { throw 'UDP fixture did not become ready' }
    python .\tests\udp_smoke.py client --port 27017
    if ($LASTEXITCODE -ne 0) { throw 'UDP smoke test failed' }
} finally {
    docker stop css-relay-udp-test
}
```

For vendor-runtime or startup changes, use a separate temporary Hamachi identity
and the soak test documented in the README. Never run copies of the same identity
simultaneously. Record the duration and any crashes; a successful short test is
not proof that the vendor abort is fixed. Only perform live gameplay testing with
the participants' permission.

Use the [sustained UDP procedure](docs/stability.md) with an owned echo peer for
tunnel changes. Record daemon identity/start time, restarts, memory use, packet
delivery, payload integrity and each client's longest reply gap. Reconnect stress
deliberately loses packets; it needs a separate uninterrupted phase with a stated
delivery threshold. Test any claimed TCP fallback separately and state its load.
Keep raw crash evidence and all Hamachi state outside Git and the build context.

## Pull requests and dependencies

Use the pull request template to explain the problem, resulting behavior, checks
performed, and remaining limitations. Update documentation when configuration or
usage changes. Maintainers review contributions before merging; no review or
release deadline is guaranteed.

Dependabot checks the pinned Docker base image weekly. Its pull requests still
need review. Packages installed by `apt` are selected during image builds, and the
proprietary Hamachi download requires manual version and checksum review; these
are not managed by the Docker Dependabot job. Python currently has no third-party
runtime packages.

Wrapper contributions are made under the repository's MIT license. Hamachi and
other third-party components keep their own terms; the adapted Contributor
Covenant keeps its stated attribution and license.
