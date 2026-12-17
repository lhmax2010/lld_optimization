# G-2 dynamic export screen

## Step 1. Package rollup

All 2,837 primary rootfs ELF match the saved D7 per-file SHA, the image
inventory, and the extracted files. The D7 per-file CSV itself matches the
archived SHA. Rows with O4 matches also match the O4 file SHA. The 11 ELF
without a recorded package owner appear in an UNKNOWN bucket and are
excluded from package feasibility ranking.

Package rows use installed RPM ownership. The size ranking counts dynamic
FUNC and OBJECT entries with no same-name undefined entry anywhere in the
D7 scope. It excludes PIE executables from the DSO pool. The proxy sums
symbol entries, distinct candidate name offsets, and up to four hash bytes
per name capped by each DSO's GNU hash size. String table suffix sharing,
remaining dynamic strings, and link-time GC make these proxies approximate.

A direct importer needs a recorded SONAME or basename from the package and
has at least one same-name import. The edge table also retains DT_NEEDED
edges with zero name matches. In-package and external importer counts
are separate. Lookup evidence means that the same ELF imports a lookup
API and contains the exact DSO name in a file-backed allocated data section.
It establishes co-occurrence. Computed names, manifests, and lookup
wrappers can escape this census.

A private path, plugin directory, O4 namespace hit, exact ELF linker
record, and SDK evidence are recorded independently. Header-confirmed SDK
uses retained metadata or a cached RPM with matching SHA and header paths
listed by RPM. A matching devel name without header evidence remains
unverified. Plugin paths are structural indications. O4 namespace matches
do not establish archive provenance.

[Package rollup](packages.csv) · [Per-ELF proxies](elf-proxies.csv) ·
[Direct dependency and import edges](needed-consumers.csv) ·
[Lookup candidates](dynamic-lookup-literals.csv) · [Identity hashes](census-summary.json)
