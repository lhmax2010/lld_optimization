%global debug_package %{nil}
%global __os_install_post %{nil}
%{!?of_mode:%global of_mode baseline}
%{!?of_h264:%global of_h264 0}
%{!?of_phase:%global of_phase 0}
%{!?of_entry:%global of_entry 0}
Name: ffmpeg
Version: 8.0.1
Release: 1
Summary: Minimal shared FFmpeg for a verified ARM orderfile experiment
License: LGPL-2.1-or-later
URL: https://ffmpeg.org/
Source0: ffmpeg-8.0.1.tar.xz
Source1: release.order
%if %{of_phase}
Source2: startup-phase.patch
%endif
%if %{of_entry}
Source3: entry-recorder.c
%endif
ExclusiveArch: armv7l
BuildRequires: clang
BuildRequires: llvm
BuildRequires: compiler-rt
BuildRequires: glibc-devel
BuildRequires: make
BuildRequires: binutils
BuildRequires: tar
BuildRequires: xz
%if %{of_phase}
BuildRequires: patch
%endif

%description
A minimal MPEG-2 decoder and software test-pattern generator built for
same-input comparison of an unordered and an ordered codec library.

%package evidence
Summary: Unstripped ELF, link closure and compilation evidence
%description evidence
Intermediate evidence for local exact identity and layout validation.

%prep
%setup -q -n ffmpeg-%{version}
%if %{of_phase}
test '%{of_mode}' = training
patch -p1 -i '%{SOURCE2}'
%endif
%if %{of_entry}
test '%{of_mode}' = training
test '%{of_phase}' = 1
cp '%{SOURCE3}' libavcodec/orderfile_phase_marker.c
%endif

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
case '%{of_h264}' in
  0) codecs= ;;
  1) codecs='--enable-demuxer=h264 --enable-decoder=h264 --enable-parser=h264' ;;
  *) exit 2 ;;
esac
./configure --prefix=%{_prefix} --libdir=%{_libdir} --arch=arm --cpu=armv7-a \
  --disable-autodetect --disable-everything --disable-static --enable-shared \
  --disable-doc --disable-ffplay --disable-ffprobe --disable-asm --disable-network \
  --enable-ffmpeg --enable-protocol=file --enable-indev=lavfi --enable-demuxer=mpegvideo \
  --enable-muxer=mpeg2video,rawvideo --enable-decoder=mpeg2video,wrapped_avframe \
  --enable-encoder=mpeg2video,rawvideo,wrapped_avframe --enable-parser=mpegvideo \
  --enable-filter=testsrc2,smptebars $codecs --cc=clang --cxx=clang++ --ld=clang --ar=llvm-ar --nm=llvm-nm \
  --ranlib=llvm-ranlib --optflags=-O2 \
  --extra-cflags="--no-default-config $target -g -ffunction-sections -funique-internal-linkage-names" \
  --extra-ldflags="--no-default-config $target $link"
profile=
order=
if test '%{of_mode}' = training; then
  if test '%{of_entry}' = 1; then
    printf '%s\n' 'libavcodec/%.o: private CFLAGS += -finstrument-function-entry-bare' \
      'libavcodec/libavcodec.so.62: private LDFLAGS += -ldl' > orderfile.mk
  else
    profile='-fprofile-generate -ftemporal-profile'
    echo 'libavcodec/%.o: private CFLAGS += -fprofile-generate -ftemporal-profile' > orderfile.mk
  fi
elif test '%{of_mode}' != baseline; then
  test -s '%{SOURCE1}'
  cp '%{SOURCE1}' evidence/selected.order
  order='-Wl,--symbol-ordering-file=evidence/selected.order'
fi
printf '%s\n' "libavcodec/libavcodec.so.62: private LD = clang $profile $order -Wl,-Map,evidence/final.map,--reproduce=evidence/link-inputs.tar" >> orderfile.mk
make -f Makefile -f orderfile.mk -j3 V=1 ffmpeg > evidence/compile.log 2>&1 || { tail -150 evidence/compile.log; exit 1; }
if test '%{of_mode}' = training && test '%{of_entry}' = 0; then
  sha256sum "$runtime" > evidence/profile-runtime.sha256
  grep -F "$runtime" evidence/final.map > evidence/profile-runtime.map
fi
cp libavcodec/libavcodec.so.62 evidence/
find libavcodec -type f \( -name '*.o' -o -name '*.d' -o -name '*.c' \) -exec cp --parents '{}' evidence/ \;
cp config.h config_components.h ffbuild/config.mak evidence/
if test '%{of_entry}' = 1; then
  grep -F -- '-finstrument-function-entry-bare' evidence/compile.log >/dev/null
  readelf --symbols --wide evidence/libavcodec.so.62 | grep ' __cyg_profile_func_enter_bare$' > evidence/entry-hook.txt
fi
pwd > evidence/build-cwd.txt
printf '%s\n' '%{of_mode}' > evidence/mode

%install
install -Dm755 ffmpeg %{buildroot}%{_bindir}/ffmpeg
for library in libavcodec libavdevice libavfilter libavformat libavutil libswresample libswscale; do
  soname=$(readelf -d "$library/$library.so" | sed -n 's/.*SONAME.*\[\([^]]*\)\].*/\1/p')
  test -n "$soname"
  install -Dm755 "$library/$soname" "%{buildroot}%{_libdir}/$soname"
done
install -d %{buildroot}%{_datadir}/ffmpeg-evidence
cp -r evidence/. %{buildroot}%{_datadir}/ffmpeg-evidence/

%files
%license COPYING.LGPLv2.1
%{_bindir}/ffmpeg
%{_libdir}/lib*.so.*

%files evidence
%{_datadir}/ffmpeg-evidence
