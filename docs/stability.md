# Hamachi stability investigation

Local reproductions identified invalid accesses after free inside Hamachi, with
subsequent allocator corruption. The wrapper now uses Debian's ARM HF jemalloc
library **only for the vendor engine**. This is a compatibility workaround for
the observed crash path, not a source repair or a memory safety guarantee.
The sustained tests below completed without a candidate engine failure. Their
loads, durations and transport limits are recorded explicitly.

## Captured failure

Hamachi 2.1.0.203 ARM HF corrupted allocator state with glibc
2.36-9+deb12u15 under Docker Desktop on Windows ARM64. Two normal daemon-mode
tests ended with `SIGABRT` and:

```text
malloc(): unaligned tcache chunk detected
```

Those failures followed 30 and 35 leave/join cycles on an owned test network.
Docker reported no OOM kill. A separate foreground reproduction faulted inside
glibc's allocation path. Its stack and guest core were captured locally.

This establishes allocator corruption inside the Hamachi process. Later
instrumented runs captured use-after-free as described below. Changing from the
x64 client to ARM HF alone did not resolve the instability. Foreground debugging
also did not eliminate the fault.

Separate local Valgrind runs of the x64 client subsequently captured reads and
writes after free, with allocation and deallocation stacks. These include
accesses through freed objects and writes that can corrupt allocator bookkeeping.
A normal-mode ARM HF guarded-memory run also trapped a bad access in vendor code
after 37 completed network cycles. These tests run without CS:S or the mod.
Detailed traces and allocation layouts remain in the private evidence bundle.

## Rejected cache experiment

An experiment set `GLIBC_TUNABLES=glibc.malloc.tcache_count=0` only for the
Hamachi engine child. The [glibc tunables documentation](https://sourceware.org/glibc/manual/latest/html_node/Memory-Allocation-Tunables.html)
describes zero as disabling the per-thread cache. Python, socat and helper
processes retain their normal environment.

A timing-matched run then aborted after 15 cycles with
`malloc(): unsorted double linked list corrupted`. The setting changes the
allocator path that fails; it does not solve the corruption and was not applied
to the production entrypoint.

## Engine-scoped workaround

The image installs `libjemalloc2:armhf` from Debian. The supervisor sets
`LD_PRELOAD=/usr/lib/arm-linux-gnueabihf/libjemalloc.so.2` and
`MALLOC_CONF=abort_conf:true` in the environment passed to the Hamachi engine
child. They are not image-wide environment variables; Python, socat and CLI
helpers retain their normal allocator. The vendor package, current glibc,
container limits, health checks and network boundaries remain in place.

A different allocator changes the layout and reuse of freed allocations. It can
avoid the observed corruption of glibc bookkeeping while the vendor's invalid
accesses remain. It cannot establish that all data stays correct or that a later
crash is impossible. No vendor binary patch, custom allocator shim, old libc,
or blanket allocation-zeroing workaround is included.

## Validation record

Tests run on Windows 11 ARM64 with Docker Desktop Linux containers, Hamachi
2.1.0.203 ARM HF, Debian glibc 2.36-9+deb12u15 and jemalloc 5.3.0-1. All network
churn targets an owned test network. Copies of a Hamachi identity are never run
simultaneously. The production-mode candidates use a 256 MiB limit, normal
background daemon mode, the standard health check and no debugger or tracer.

Completed failure controls:

- The same normal-mode identity aborted after 30 cycles and again after 35.
- Another default-allocator identity survived an initial 40-cycle interval,
  then aborted after 51 further cycles. A short clean interval was misleading.
- Disabling glibc's per-thread cache then failed on that second identity after
  15 cycles, with unsorted-list corruption. Earlier cache-disabled runs had
  extra recovery pauses and were not timing-matched evidence of improvement.
- Local x64 Valgrind captured invalid reads and writes with allocation/free
  stacks. An ARM HF guarded-memory run trapped a vendor fault after 37 complete
  cycles. One earlier guarded run stopped at its mapping budget; that stop was
  not a vendor crash. ARM HF Valgrind was too slow for useful tunnel tests.

Completed candidate reconnect stress uses three seconds between leave and join
commands, without periodic recovery pauses:

- A fresh jemalloc identity completed 159 full cycles. One additional initial
  setup action failed, so it is not counted as a successful full cycle.
- A crossover on the exact identity that failed at 30/35 cycles completed
  140 full cycles, with no command failures and the same live engine throughout.
- Their concurrent two-client UDP probes recorded no payload corruption or
  socket errors and retained distinct, stable upstream ports. These phases
  intentionally interrupt transport and use a relaxed delivery threshold;
  their substantial packet loss is not acceptable uninterrupted delivery.

Forced-TCP fallback completed 20 minutes at 10 packets/second total across two
clients, with 64/160/576-byte payloads: 12,000/12,000 returned, zero socket errors,
altered payloads or duplicates, and stable distinct upstream ports. Maximum
per-client reply gaps were 1.14 and 0.86 seconds. Both endpoints still reported
TCP carrier at completion, with the same live engines and zero restarts/OOM
kills. Their peak cgroup memory was 44.59 and 40.65 MiB. This tests light-load
fallback functionality; it is not a gaming-bandwidth claim.

The real saved identity also completed 40 owned-network disconnect/rejoin cycles
without a command failure or engine replacement. Its original gaming network
was not the churn target.

The real saved identity completed a separate 20-minute uninterrupted phase at
10 packets/second, with payloads up to 1200 bytes: 11,971/12,000 returned
(99.76%), no socket errors, altered payloads or duplicates, stable distinct
upstream ports and the same live engine. Maximum per-client reply gaps were
1.03 and 1.16 seconds. The original destination was restored afterward; identity,
original membership and local configuration were preserved.

The previously failing identity then completed a 45-minute uninterrupted UDP
phase at 50 packets/second, using 64/160/576/1200/1400/4096-byte payloads:
135,000/135,000 returned, with zero socket errors, altered payloads or duplicates,
and stable distinct upstream ports. Maximum per-client reply gaps were both
0.72 seconds. The engine remained unchanged through its 140 reconnect cycles
and the entire uninterrupted phase, about 68 minutes total. Peak cgroup memory
was 48.85 MiB; sampled engine RSS ranged from 18,232 to 18,376 KiB. It also
survived leaving the owned test network at cleanup.

The clean phases passed their preset criteria: at least 99% delivery, no socket
errors or altered payloads, distinct stable upstream ports, each client's maximum
reply gap below 20 seconds, and no engine exit or container restart. Temporary
owned networks were deleted and test containers stopped and removed. Original
configuration, network membership and identity were preserved. Actual CS:S
gameplay has not been retested with this workaround.

An initial real-identity phase at 20 packets/second with payloads up to 1200 bytes
showed persistent loss on a vendor-relayed UDP path and was stopped early:
2,042 of 2,400 probes returned at its last 120-second progress sample. There was
no engine failure, socket error or payload corruption. This phase is not accepted
as a clean transport pass. Separate 60-second comparisons on the same live engine
then measured:

| Total rate | Maximum payload | Returned / sent |
| --- | --- | --- |
| 20 packets/second | 576 bytes | 1,199 / 1,200 |
| 10 packets/second | 1200 bytes | 600 / 600 |
| 20 packets/second | 1200 bytes | 1,024 / 1,200 |

All 176 missing replies in the repeated high-load phase were 1200-byte packets;
that size passed at the lower rate. This establishes load-dependent loss on that
owned peer's relayed path, rather than a fixed payload-size failure. The exact
limiting mechanism is unproven. The real-identity long test therefore uses
10 packets/second with payloads up to 1200 bytes. Passing that lower-load profile
would not establish acceptable delivery at the original higher load or to a
different peer. The allocator workaround does not solve this transport limit.

A passing health check or repeated CLI queries are insufficient. Record daemon
continuity, restarts and memory use alongside the traffic results. Synthetic
tests do not cover every real game session or peer event. The proprietary vendor
client still needs a source-level lifetime fix.

## Repeatable UDP traffic test

Use an owned echo peer and a disposable relay identity/network. Configure that
test relay's fixed upstream destination to the echo peer and port. Publish the
test relay on a spare **localhost-only** UDP port; preserve the real relay's
configuration and volume. Never run two containers with the same Hamachi identity.

On the echo peer, bind its Hamachi address and allow only the test relay's
Hamachi source address:

```text
python udp_soak.py echo --bind <echo-peer-Hamachi-IP> --allow-source <test-relay-Hamachi-IP> --port 27021 --seconds 5400
```

On Windows, assuming the disposable relay publishes localhost port 27018:

```powershell
python .\tests\udp_soak.py client --port 27018 --seconds 2700 --pps 50 --min-delivery 0.99
```

The test uses two clients and 64-4096-byte binary datagrams. It fails on socket
errors, altered payloads, changing upstream ports, shared client flows or delivery
below the selected fraction. It prints aggregate JSON, including each client's
longest reply gap, and drains replies for two seconds at the end. Check those
gaps against your stated acceptance threshold; the CLI delivery fraction alone
does not enforce a gap limit. Keep daemon/restart observations alongside output.

`--pps` is the total rate across both clients. `--max-payload 576` selects
64/160/576-byte payloads for a small-datagram TCP fallback test. Record whether
the actual Hamachi carrier is UDP or TCP; successful CLI status alone does not
establish bidirectional readiness. Final per-size sent/received counts help
distinguish payload-size effects from load-dependent loss.

Leave/join stress intentionally interrupts transport. An explicit
`--min-delivery 0` can record that phase while still checking payloads and ports;
passing that relaxed phase does not establish acceptable uninterrupted delivery.

## Keep failure evidence private

Hamachi state, core dumps, packet captures and detailed traces can contain
credentials, identities and peer details. Keep them local, outside Git and the
build context. Ignoring common dump names is an extra safeguard, not sanitization.
Publish only reviewed, sanitized aggregates. Delete owned temporary networks and
stop disposable clients after validation; preserve the real identity and config.
