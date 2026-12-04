%global debug_package %{nil}
%global __os_install_post %{nil}
Name: orderfile-layout
Version: 0.1.0
Release: 1
Summary: Frozen ARM32 FFmpeg orderfile replay evidence
License: LGPL-2.1-or-later
Source0: release-inputs.tar
Source1: startup.order
Source2: INPUTS.sha256
Source3: BASELINE_ELF.sha256
ExclusiveArch: armv7l
BuildRequires: clang
BuildRequires: llvm
BuildRequires: binutils
BuildRequires: tar

%description
Verifiable replay of a sealed FFmpeg codec release link for the startup experiment.

%package baseline
Summary: Frozen codec baseline for the experimental replay
%description baseline
Codec-only reference payload, byte-matched to the frozen baseline.

%package candidate
Summary: Startup-ranked codec from the same frozen link inputs
%description candidate
Codec-only payload for isolated comparison with the frozen baseline.

%prep
%setup -c -T
(cd '%{_sourcedir}' && sha256sum -c INPUTS.sha256)
tar -xf '%{SOURCE0}'
test "$(find . -maxdepth 2 -name response.txt -type f | wc -l)" = 1

%build
cd "$(dirname "$(find . -maxdepth 2 -name response.txt -type f)")"
ld.lld --version | grep -F '22.1.8'
grep -q -- --call-graph-profile-sort=none response.txt
grep -q -- --icf=none response.txt
if grep -q -- --symbol-ordering-file response.txt; then exit 1; fi
mkdir baseline candidate
cp '%{SOURCE1}' startup.order
base_start=$(date +%%s%%N)
ld.lld @response.txt --no-demangle -Map=baseline/link.map -o baseline/libavcodec.so.62
base_end=$(date +%%s%%N)
(cd baseline && sha256sum -c '%{SOURCE3}')
candidate_start=$(date +%%s%%N)
ld.lld @response.txt --no-demangle --symbol-ordering-file=startup.order -Map=candidate/link.map \
  --reproduce=candidate-link.tar -o candidate/libavcodec.so.62 >candidate/link.log 2>&1
candidate_end=$(date +%%s%%N)
printf 'baseline_ns=%s\ncandidate_ns_with_reproducer=%s\n' "$((base_end-base_start))" \
  "$((candidate_end-candidate_start))" > link-timing.txt
if grep -Ei 'warning:.*(order|undefined)' candidate/link.log; then exit 1; fi

%install
cd "$(dirname "$(find . -maxdepth 2 -name response.txt -type f)")"
install -Dm755 baseline/libavcodec.so.62 %{buildroot}%{_libdir}/orderfile-baseline/libavcodec.so.62
install -Dm755 candidate/libavcodec.so.62 %{buildroot}%{_libdir}/orderfile-candidate/libavcodec.so.62
install -Dm644 baseline/link.map %{buildroot}%{_datadir}/orderfile-layout/baseline.map
install -Dm644 candidate/link.map %{buildroot}%{_datadir}/orderfile-layout/candidate.map
install -Dm644 candidate/link.log %{buildroot}%{_datadir}/orderfile-layout/candidate.log
install -Dm644 candidate-link.tar %{buildroot}%{_datadir}/orderfile-layout/candidate-link.tar
install -Dm644 startup.order %{buildroot}%{_datadir}/orderfile-layout/startup.order
install -Dm644 link-timing.txt %{buildroot}%{_datadir}/orderfile-layout/link-timing.txt

%files
%{_datadir}/orderfile-layout/

%files baseline
%{_libdir}/orderfile-baseline/

%files candidate
%{_libdir}/orderfile-candidate/
