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
