%global debug_package %{nil}
%global __os_install_post %{nil}
%{!?of_mode:%global of_mode baseline}
Name: orderfile-demo
Version: 0.1.0
Release: 1
Summary: Two-translation-unit ARM orderfile demonstration
License: LicenseRef-Approval-Pending
Source0: orderfile-demo-0.1.0.tar.gz
Source1: release.order
ExclusiveArch: armv7l
BuildRequires: clang
BuildRequires: llvm
BuildRequires: compiler-rt
BuildRequires: glibc-devel
BuildRequires: make
BuildRequires: binutils
BuildRequires: tar

%description
A small shared library and an independent decode-style workload driver.

%package evidence
Summary: Unstripped ELF, link evidence and original object files
%description evidence
Intermediate evidence for local layout and identity verification.

%prep
%setup -q

%build
case '%{of_mode}' in training|baseline|llvm-bp|google) ;; *) exit 2 ;; esac
clang --version | grep -F '22.1.8'
ld.lld --version | grep -F '22.1.8'
llvm-profdata --version | grep -F '22.1.8'
mkdir -p evidence
clang --version > evidence/clang.txt
ld.lld --version > evidence/lld.txt
llvm-profdata --version > evidence/llvm-profdata.txt
rpm -q clang llvm compiler-rt glibc-devel > evidence/packages.txt
runtime=$(rpm -ql compiler-rt | grep '/lib/linux/libclang_rt.profile-arm.a$')
test -f "$runtime"
resource=$(dirname "$(dirname "$(dirname "$runtime")")")
target="--target=armv7l-tizen-linux-gnueabi -march=armv7-a -mthumb -mfpu=neon -mfloat-abi=softfp -resource-dir=$resource"
link='-fuse-ld=lld -Wl,--build-id=sha1,--icf=none,--call-graph-profile-sort=none,--no-demangle'
profile=
order=
if test '%{of_mode}' = training; then
  profile='-fprofile-generate -ftemporal-profile'
elif test '%{of_mode}' != baseline; then
  test -s '%{SOURCE1}'
  cp '%{SOURCE1}' evidence/selected.order
  order='-Wl,--symbol-ordering-file=evidence/selected.order'
fi
set -x
for source in east west; do
  clang --no-default-config $target -O2 -g -fPIC -ffunction-sections -funique-internal-linkage-names $profile \
    -MMD -MF "$source.d" -MT "$source.o" -c "src/$source.c" -o "$source.o"
done
clang --no-default-config $target $link $profile $order -shared -Wl,-soname,liborderfile-demo.so.1 \
  -Wl,-Map,evidence/final.map,--reproduce=evidence/link-inputs.tar east.o west.o -o evidence/liborderfile-demo.so.1
clang --no-default-config $target $link src/driver.c -ldl -o orderfile-demo
if test '%{of_mode}' = training; then
  sha256sum "$runtime" > evidence/profile-runtime.sha256
  grep -F "$runtime" evidence/final.map > evidence/profile-runtime.map
fi
cp -r src ./*.o ./*.d evidence/
pwd > evidence/build-cwd.txt
printf '%s\n' '%{of_mode}' > evidence/mode

%install
install -Dm755 orderfile-demo %{buildroot}%{_bindir}/orderfile-demo
install -Dm755 evidence/liborderfile-demo.so.1 %{buildroot}%{_libdir}/liborderfile-demo.so.1
install -d %{buildroot}%{_datadir}/orderfile-demo-evidence
cp -r evidence/. %{buildroot}%{_datadir}/orderfile-demo-evidence/

%files
%{_bindir}/orderfile-demo
%{_libdir}/liborderfile-demo.so.1

%files evidence
%{_datadir}/orderfile-demo-evidence
