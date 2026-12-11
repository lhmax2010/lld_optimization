# G-0 — gRPC build admission

**Status: BLOCKED for GBS; evidence E2.** No GBS build was started.

| Requirement | Observation |
|---|---|
| NVMe free space | 182 GiB; required ≥50 GiB |
| Host MemAvailable | 17.94 GiB; required ≥10 GiB |
| GBS command | 2.1.1 available |
| Isolation recipe | Existing GStreamer isolation entry and root are present; their repository snapshot identifiers are Base `20261203.022926` and Unified `20261203.094314`. |
| Exact gRPC Tizen SRPM/spec in local matched inputs | **Missing.** Bounded checks of the saved GStreamer and G2r3 local source entries found no `grpc*` source. The existing gRPC 1.76.0 build log documents a recipe, but does not supply its source payload or establish a matching local SRPM SHA. |
| Exact dependency root for gRPC | **Unverified.** The saved gRPC build log lists 158 dependencies; the existing GStreamer cache was built for a different 409-dependency package. No 158/158 NEVR and content match has been established for gRPC. |

For read-only preflight, a **different, later public Unified snapshot** supplied `grpc-1.76.0-0.src.rpm` (SHA-256 `3c409c07534ed8006c4bad8324711e3c01ca82077cf5809f6db8d409401474ed`), with `grpc.spec` SHA-256 `55aa3ab22c9f4297acf65eae55fbca6f8eea5ab9252a98ceab0ab68e83f02f9c`. This is **not admitted** as the exact `20261203.094314` input. The spec's VCS declaration and provider settings will be compared with the saved build log as provisional evidence only. The public SRPM and extracted payload remain local and are not committed.

## Gate interpretation

The task says to stop the GBS part if any G-0 input is missing. A public SRPM with the same NEVR from a later Unified snapshot does not prove source payload identity or dependency equivalence. Therefore the user-authorized GBS phase remains BLOCKED; the remaining work is the bounded read-only preflight. To unblock, provide or obtain the exact snapshot's gRPC SRPM/spec with a verifiable hash and a matched gRPC dependency root or repository manifest. Baseline must use the original spec. No sudo prompt is needed while GBS is blocked.
