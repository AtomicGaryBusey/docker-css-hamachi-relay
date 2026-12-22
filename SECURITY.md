# Security Policy

## Supported versions

This is an experimental project maintained on the `main` branch. There are no
tagged releases or separately maintained release branches. Use the latest `main`
commit as the reference for reproduction where possible, and include the affected
commit hash in your report. If you found a problem in an older checkout and are
unsure whether it still exists, please report it privately anyway.

## Reporting a vulnerability

Use GitHub's **[Report a vulnerability](https://github.com/AtomicGaryBusey/docker-css-hamachi-relay/security/advisories/new)**
form to report a suspected security issue privately to the repository maintainers.
Do not disclose an unfixed vulnerability through a public issue or pull request.

Include enough information to assess the issue:

- The affected commit, Windows architecture, and Docker Desktop version.
- A description of the security impact and the access an attacker would need.
- Minimal reproduction steps using a network and systems you are authorized to test.
- Relevant logs or configuration excerpts with credentials and identifying network details removed.

Never attach passwords, private keys, complete `.env` files, or Hamachi state
volumes. If the report involves an exposed credential, revoke or rotate it and
describe the exposure without including the credential itself.

Please coordinate public disclosure through the private report so the issue can
be assessed and any mitigation or fix can be discussed. This project does not
promise a fixed response or remediation deadline.

## System and scope

This repository maintains the MIT-licensed wrapper: the Docker build and Compose
configuration, supervisor, password-entry helpers, UDP relay integration, probes,
tests, and documentation. The intended deployment is Docker Desktop on Windows
ARM64, with the game using a Windows-loopback UDP endpoint.

Hamachi is proprietary third-party software maintained by its vendor. This
repository cannot patch or relicense its client. Report wrapper or integration
issues here, including problems involving a dependency that affect the wrapper's
security. For an issue solely within Hamachi, also contact the vendor through its
[support site](https://support.goto.com/hamachi). If the boundary is unclear, a
private report here is welcome.

## Threat model and intended security properties

The host administrator controls Docker, the local configuration, network
membership, and the selected destination. Hamachi peers, game servers, and network
traffic can supply untrusted data. A Hamachi network is not a substitute for
server authentication or host security.

The wrapper is intended to preserve these properties:

- Publish the game UDP endpoint on Windows loopback, forwarding to one configured
  destination rather than providing a general VPN gateway.
- Keep Hamachi adapters, routes, and DNS changes inside the container's network
  namespace. The supplied configuration uses no host networking, privileged mode,
  Docker socket mount, host filesystem bind mount, or IP forwarding.
- Block ordinary-gateway fallback for Hamachi destinations in `25.0.0.0/8` when
  the VPN route disappears.
- Receive the network password through the local prompt and stdin; do not persist
  it in project files, Docker environment variables, images, or wrapper logs.
- Keep real network settings and diagnostic logs out of Git and the build context.
  Treat the persistent Hamachi identity and membership volume as sensitive data.

Unexpected command execution, unintended relay exposure or destination access,
credential disclosure, and failures of these isolation properties are examples
of reportable security issues. Include the actual reachability and impact;
containers are not a guarantee that every host resource is isolated.

## Known limitations

The vendor client uses a TUN device and Docker's standard capabilities plus
`NET_ADMIN` inside its namespace. The Docker daemon, host administrators, and
processes with equivalent access are trusted; the wrapper does not protect
credentials from them. The vendor join CLI receives the password briefly as a
process argument inside the container.

Local tests captured memory lifetime errors inside both tested Hamachi client
architectures, including accesses after free and allocator corruption. The
engine uses a scoped jemalloc compatibility workaround; it does not repair the
vendor's memory safety defect. Container isolation does not make the proprietary
client memory-safe. A subsequent crash and container restart can still drop
active game sessions. See the [stability record](docs/stability.md) for validation
and its limits. Ordinary connection failures can be discussed in public issues,
but report crashes privately when untrusted input or another security impact may
be involved. Known instability does not exclude a new security-impacting crash
from review. Keep core dumps, state and detailed traces private.
