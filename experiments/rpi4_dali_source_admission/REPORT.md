# Dali3 adaptor RPi4 source admission — PASS for SRPM identity, build pending

Development Baseline: headed RPi4 QuickBuild 1247737, Unified snapshot `20261203.094314`, Base `20261203.022926`. The saved Unified source manifest pins `platform/core/uifw/dali-adaptor` to `d83b5df23341f62d9860d1fd5eff81c8a8f592d9`, and the saved Baseline RPM pair lists `dali3-adaptor` 3.0.0-1.

The [official Unified source repository](https://download.tizen.org/RBS/TIZEN/Tizen/Tizen-Unified-Toolchain/tizen-unified-toolchain_20261203.094314/repos/standard/source/) `repomd.xml` points to Primary SHA-256 `1f37405054c5f98b6df0b7625a5d716eed4444c026f30a1ce851d1816a52ac56`. Its `dali3-adaptor` entry lists `dali3-adaptor-3.0.0-1.src.rpm`, VCS at the same commit, size 3,758,710 bytes and SHA-256 `a0a4d21721b77f4115091f8d3bd4c6488403055e81124565068d59e07b14376a`. The downloaded SRPM matches that SHA and its RPM header repeats the name, version and VCS. The source package contains `dali-adaptor.spec` (SHA-256 `0e90dc833e28318f9fb65e142c4df23208d894c7bd7c0e87816f57a6821a30c3`) and `dali3-adaptor-3.0.0.tar.gz`.

The original spec's `%build` uses `-Os`, `-fvisibility-inlines-hidden`, `-fdata-sections`, `-ffunction-sections`, `-Wl,--gc-sections`, `--as-needed` and `-Bsymbolic-functions`. These are Baseline behavior, **not new candidate gains**. An available later experimental Dali buildlog adds Guarded GC flags and is **not** used as the 1247737 final linker argv. The exact Baseline build root, dependency NEVR lock, complete final argv and actual Clang/LLD binaries remain unverified.

Status: SOURCE_SNAPSHOT=PASS; SRPM_CHECKSUM=PASS; BASELINE_BUILD=NOT_TESTED; CANDIDATE_BUILD=NOT_TESTED; ABI/EHABI/FUNCTIONAL/PERFORMANCE=NOT_TESTED. Next step is an isolated `-j1` GBS Baseline or a rigorously matched existing Baseline on a resource-suitable machine, then one independently named Candidate. This report contains hashes and public source links only; the SRPM and extracted source stay in the local workspace and are **not** committed to GitHub.

Evidence commands (read-only except download/extract into the isolated experiment directory):

```text
curl -fsSL <official source repo>/repodata/repomd.xml -o raw/repomd.xml
curl -fsSL <Primary href from repomd> -o raw/primary.xml.gz
sha256sum raw/primary.xml.gz
curl -fsSL <dali3-adaptor href from verified Primary> -o raw/dali3-adaptor-3.0.0-1.src.rpm
sha256sum raw/dali3-adaptor-3.0.0-1.src.rpm
rpm -qp --qf '%{NAME} %{VERSION}-%{RELEASE} %{VCS}\n' raw/dali3-adaptor-3.0.0-1.src.rpm
rpm -qpl raw/dali3-adaptor-3.0.0-1.src.rpm
```
