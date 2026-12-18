# G-6 WebAPI common-profile leaf A/B

## Step 1. Frozen inputs — PASS

The G-5 Base `20261214.053108` and Unified `20261214.135307` pair
supplies the 637-package build closure. 140 RPMs were reused by
SHA-256 and 497 were downloaded from the two official snapshot
repositories. All 637 matched their public SHA-256. Regenerating
local metadata with createrepo_c and resolving the original spec from
the two local repos returned the same 637 package identities.
The original source RPM and published reference RPM are retained
from G-5. The local build keeps the snapshot project configuration
and the publication's eight Ninja jobs.

[URL and SHA ledger](frozen-inputs.csv) · [Freeze summary](freeze-summary.json)

## Step 2. Unmodified Baseline — PASS

The first isolated GBS build exited 0. All **45/45 ELF** in the common
runtime RPM are byte-identical to the selected snapshot's publication.
The execve trace shows every target's `/usr/bin/ld.lld` invocation
and the corresponding accelerated `/emul//usr/bin/lld` invocation.
The target LLD SHA-256 is
`f31dd87b1262de96c418cb6cbfb1459279312d59afd79c25af454224044b4342`.
Both target and accelerated Clang/LLD identities are recorded.

The actual `desc_gentool` input list, 45 input ELF, binary, argv and
generated output are retained locally. The generated and packaged
`plugins.json` are byte-identical, SHA-256
`6391fea94b3fe32fb2921134df711ca11250a82731c7126621a5dda769787193`.

[Payload comparison](baseline-elf.csv) · [Execve and descriptor summary](baseline-summary.json)
