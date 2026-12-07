Name: thinlto-macro-probe
%global _lto_disable 1
Version: 1
Release: 1
Summary: spec timing probe
License: MIT
%description
Macro expansion timing probe.
%prep
:
%build
printf 'RPM_OPTFLAGS=%s\n' '%{optflags}'
printf 'RPM_LDFLAGS=%s\n' '%{build_ldflags}'
%install
:
%files
