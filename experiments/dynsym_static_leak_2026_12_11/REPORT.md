# O4 — dynamic exports with possible embedded-library origin

**Status: PARTIAL; evidence: E1.** The bounded top-30 static census is complete; archive provenance, consumer safety and byte savings remain unverified.

The top 30 ELF by the saved D7 no-direct-consumer export ranking were matched by basename and **30/30** SHA-256 values against the already extracted Baseline rootfs. No build, relink, device access or package scan occurred. A namespace/prefix match is only evidence that a foreign library's symbols appear in a DSO; it does **not** prove a static archive was the source. The screen recognizes `absl`, `google::protobuf`, `grpc` and `flatbuffers` manglings, and ignores a namespace owned by the DSO's own apparent package name.

| Screen across 30 ELF | Count or bytes |
|---|---:|
| Foreign-namespace exports in 8 ELF | 8,580 symbols |
| `.dynsym` entries associated with those exports | 137,280 B |
| Name strings associated with those exports | 1,571,233 B |
| Whole `.gnu.hash` sections of those 8 ELF | 638,740 B ceiling |
| Weak exported C++ FUNC/OBJECT entries | 123,019 symbols |
| Weak C++ `.dynsym` + name-string proxy | 20,718,259 B |

The namespace-symbol metadata proxy is **1,708,513 B**; adding the full GNU hash sections would give a loose **2,347,253 B** *screening ceiling*, not measured savings. GNU hash also covers other exports, and string suffix sharing, symbol versions, indexes, relocation references and remaining consumers may prevent most or all of that reduction. The weak C++ proxy is an independent, overlapping ceiling for a possible `-fvisibility-inlines-hidden` investigation; weak binding does not identify inline definitions, so its 20.72 MB is **not** a predicted saving and cannot be added to the namespace figure.

Largest foreign-namespace screens: `libgrpc.so.51.0.0` has 2,771 `absl` exports (682,000 B entry/name proxy), `libgrpc_unsecure.so.51.0.0` has 2,083 (505,702 B), and `libgrpc_authorization_provider.so.1.76.0` has 1,083 (237,318 B). TFLite inference and nnstreamer TFLite each have 964 `absl`/`flatbuffers` names (108,304 B each). Their symbols can be deliberately public or used through plugins or `dlsym`; rootfs direct imports are not a complete consumer inventory.

An `--exclude-libs=ALL` experiment requires exact R0 replay, proof of which input archives supply the symbols, and a whitelist of public exports and SDK/plugin consumers. Applying it to a whole DSO without that evidence risks ABI breakage. `-fvisibility-inlines-hidden` likewise needs symbol-version and consumer review and may change public C++ ABI. None of the top-30 inputs has a saved R0-exact link provenance *plus* identified static-archive origin in this task, so relink A/B is **NOT_TESTED**. The next step is a single owner-reviewed package with archived link argv and static archive map, then exact R0 before any candidate.

[Top-30 CSV](top30-namespace-screen.csv), [aggregate JSON](summary.json), and [read-only script](census.py) are the public evidence. Raw rootfs and original inventory stay local. These are file metadata bytes, not image compression, PSS, or runtime performance.
