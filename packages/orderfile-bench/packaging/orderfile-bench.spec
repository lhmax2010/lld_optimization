%global debug_package %{nil}
%global __os_install_post %{nil}
Name: orderfile-bench
Version: 0.1.0
Release: 1
Summary: Isolated ARM32 benchmark measurement harness
License: LicenseRef-Approval-Pending
Source0: orderfile-bench-0.1.0.tar.gz
ExclusiveArch: armv7l
BuildRequires: clang
BuildRequires: llvm
BuildRequires: glibc-devel
BuildRequires: binutils

%description
Per-file cache residency and child resource accounting for native decoding.

%prep
%setup -q

%build
clang --version | grep -F '22.1.8'
ld.lld --version | grep -F '22.1.8'
header=$(find /usr/lib/clang -path '*/include/stddef.h')
test -f "$header"
resource=$(dirname "$(dirname "$header")")
clang --no-default-config -resource-dir="$resource" --target=armv7l-tizen-linux-gnueabi -march=armv7-a -mthumb -mfpu=neon -mfloat-abi=softfp -O2 -Wall -Wextra -Werror -fuse-ld=lld -Wl,--build-id=sha1 measure.c -o orderfile-bench
clang --no-default-config -resource-dir="$resource" --target=armv7l-tizen-linux-gnueabi -march=armv7-a -mthumb -mfpu=neon -mfloat-abi=softfp -O2 -Wall -Wextra -Werror -fuse-ld=lld -Wl,--build-id=sha1 -fPIC -shared frame-clock.c -ldl -o frame-clock.so

%install
install -Dm755 orderfile-bench %{buildroot}%{_bindir}/orderfile-bench
install -Dm755 frame-clock.so %{buildroot}%{_libdir}/orderfile-tools/frame-clock.so

%files
%{_bindir}/orderfile-bench
%{_libdir}/orderfile-tools/frame-clock.so
