# K-1 — Link-flag gap census (offline, read-only)

Goal: find every ELF in the current official image that does not get our LLD with Tizen's default link flags, explain why, and quantify what can be recovered. The output is a ranked candidate list for later package A/B builds. This round runs no builds.

Why: RELR, ICF and dynsym trimming only help ELFs that our LLD links with the default flags. The coverage numbers we have are old or partial:
- IMG-1123: whole image 63.4% LLD. At that time Base was GCC/BFD.
- IMG-1209 candidate, headed armv7l: 82.4% LLD (2,637/3,200), GNU ld.bfd 304, unknown 243.
- Known non-LLD cases: glibc and gcc (intentional), ANGLE (gold, 8 targets), HDF5 Fortran (gfortran + BFD). OpenBLAS, LAPACK, yaca, nntrainer and Toybox are unproven.
- Known LDFLAGS overrides: dbus (`export LDFLAGS=-pie`), libphonenumber, Bluetooth GYP.
- 326 ELFs carry 64 KiB `p_align`. Tizen default LDFLAGS: `-Wl,-z,relro,--as-needed,-O1,--hash-style=gnu,-z,max-page-size=4096 -Wl,--gc-sections`.

## Inputs (PM-verified live on 2026-12-23)

| Input | Location |
|---|---|
| Image | `https://download.tizen.org/RBS/TIZEN/Tizen/Tizen-Unified-Toolchain/tizen-unified-toolchain_20261214.135307/images/standard/tizen-headed-armv7l/tizen-unified-toolchain_20261214.135307_tizen-headed-armv7l.tar.gz`. SHA-256 `7fbd235901946633417de0aa4e3f0eca3035a258ce26e61b8b2f331f3dec8382`. The `.packages`, `.files` and `.ks` files are in the same directory and listed in its `SHA256SUMS`. |
| Unified repo + logs | `…/tizen-unified-toolchain_20261214.135307/repos/standard/packages/`. 1,005 logs in `builddata/buildlogs/standard/armv7l/succeeded/*.buildlog.txt`. |
| Base repo + logs | `https://download.tizen.org/RBS/TIZEN/Tizen/Tizen-Base-Toolchain/tizen-base-toolchain_20261214.053108/`, same layout. 258 armv7l succeeded logs. llvm `67192b4e` = official LLD 22.1.8, ICF off. |
| Existing tools | `/home/linhao/lss/LLD_Image_Check/scripts/` (`probe-linkers.py`, `audit-snapshot.py`, `trace-linkers.py`, `check-importers.py`) and `METHODS.md`. Reuse them; do not rewrite equivalent logic. |

## Steps

0. **Freeze the inputs.** Download the image and its manifests, check the SHA, and extract rootfs and system-data read-only (`tools/icf_image_check/ext4_ro.py` can be reused). Map each ELF to its RPM via `.files` and repo filelists. Download build logs only as needed. Record URL and SHA for every input.

1. **Classify the linker for every ELF.** Count executables, DSOs and kernel modules in rootfs and system-data. Classes:
   - `LLD-22.1.8` (ours);
   - `LLD-other` (Chromium vendor, Rust, …, with version);
   - `GNU-ld`;
   - `gold`;
   - `other-writer`;
   - `prebuilt`;
   - `unknown`.

   Evidence, strongest first: `.comment` linker string; the package build log's final link command; layout fingerprint, which is the weakest and must be labeled as a fingerprint.

   Gate: class counts sum to the ELF total, and the per-class ELF bytes are reported. Compare with IMG-1209 (2,637 / 304 / 243 of 3,200) and explain each difference larger than 2% in one line.

2. **Explain why the non-our-LLD ELFs are not ours.** For every ELF outside `LLD-22.1.8`, assign one source-package reason, with log or spec `file:line` evidence:
   - (a) intentional toolchain package (glibc, gcc family);
   - (b) the package pins another linker (`-fuse-ld=`, `LD=`, a build-system default);
   - (c) a prebuilt binary is shipped;
   - (d) a vendor toolchain is used (Chromium, Rust);
   - (e) unknown.

   Per reason, report ELF count, packages and ELF bytes. Also report the RELR potential: the `R_ARM_RELATIVE` entry bytes today versus a RELR encoding of the same offsets, computed exactly from the ELF. ICF potential is NOT_TESTED because it needs objects.

3. **Check each our-LLD ELF against the default link flags.** For every `LLD-22.1.8` ELF, check each default and quantify the gap:
   - `max-page-size`: is any PT_LOAD `p_align` greater than 4096? Count the file bytes in alignment gaps between PT_LOADs that 4096 alignment would remove.
   - `--as-needed`: list DT_NEEDED entries that supply no symbol the ELF imports, resolved against image providers with symbol versions. Report the count per ELF. Libraries kept only for constructors are noted, not judged.
   - `--hash-style=gnu`: is a SysV `.hash` present? Report its bytes.
   - `-z relro`: is PT_GNU_RELRO missing?
   - `--gc-sections` / `-ffunction-sections`: from the package's build log, do final link lines lack `--gc-sections`, or do compile lines lack `-ffunction-sections -fdata-sections`? Report the package and its ELF bytes. Do not estimate bytes, because that needs a rebuild.
   - Default LDFLAGS override: does the log show the distro LDFLAGS replaced or dropped (`export LDFLAGS=`, a build system that ignores LDFLAGS)? Give the `file:line`.

4. **Rank the gaps.** Make one row per source package, with columns:
   - gap types;
   - affected ELFs and bytes;
   - static recoverable bytes, only where computable: `p_align` gaps, `.hash`, RELR potential;
   - the runtime-only items: unneeded DT_NEEDED count;
   - the likely one-line fix (spec/LDFLAGS, linker choice);
   - the owner if it is not our package;
   - confidence.

   Then pick the top 10 candidates for a later package A/B. Prefer packages we can change through the spec and that pass the same admission as dynsym: the published RPM is rebuildable byte-identically. No A/B builds this round.

5. **Write `k1-REPORT.md`** (≤ 1.5 pages). Include the coverage table, reason table, flag-gap table, top 10 candidates and what is NOT_TESTED.

## Rules

Follow `pm/CODEX_TOKEN_RULES.md`.

- Offline only. Use read-only downloads from download.tizen.org and record URL + SHA. Do not download debuginfo.
- No GBS builds, no QB, no device, no Gerrit, no uploads.
- Large files go to scratch. Keep the per-ELF evidence and replay commands in `/home/linhao/lss/LLD_Image_Check/results/2026-12-23-link-gap-census/` (local; do not push that repo).
- The research repo gets scripts, CSV/JSON summaries and the report under `experiments/link_gap_census_2026_12_23/k1-*`.
- Do not touch Orderfile directories or locks. Do not edit HQ reports, weekly reports, matrices or research summaries.
- If a gate fails, report FAIL.
- One commit, push to research main. Final report ≤ 6 lines.

## Report back

- ELF total and coverage by class, vs IMG-1209.
- Top 5 non-LLD reasons with bytes.
- For each default-flag gap: ELFs / packages / static recoverable bytes.
- Top 10 candidates (package, gap, bytes).
- Commit SHA.

## PM audit — K-1 (`f8d1be7`), accepted

Checked `k1-*.csv` and `k1-summary.json`, and the per-ELF `elf-evidence.csv` (2,838 rows) in LLD_Image_Check.

**Gate and counts**
- The gate passes: class counts sum to 2,838 ELFs / 634,528,708 B.
- Coverage by count is 77.27%. By bytes, our LLD links only 327.2 MB / 634.5 MB, i.e. **51.6%**.
- The reason table and the coverage table differ by 7,133,020 B because the groupings cross:
  - 4 GNU-ld ELFs (8,194,036 B) have reason `unknown`;
  - 4 `unknown`-linker ELFs (1,061,016 B) are intentional-toolchain.
  - This is consistent, not an error.

**PM finding: RELR is the dominant remaining lever**
- No ELF in the official image has RELR: `has_relr` is False for all 2,838. Plain relative-relocation tables total **18,429,984 B**:
  - our-LLD ELFs 7,164,632 B. Guarded RELR targets these; the matched image gave −6.78 MB.
  - non-our-LLD ELFs 11,265,352 B, which would encode to 287,980 B as RELR.
- Of the non-our-LLD potential, **Chromium (vendor LLD 22.0.0, 15 ELFs) alone is 7,716,964 B**. Unknown ELFs add 2,913,504 B, mainly:
  - lightweight-web-engine 1,238,688 B;
  - tts-engine 842,924 B;
  - openssl3 241,620 B.
- 296/339 unknown ELFs have an LLD-like layout without a marker. Examples are dali3-adaptor and dali3-toolkit, which I-1b showed are LLD-linked. Many "unknown" ELFs are therefore probably ours, without a marker string.

**Default-flag gaps are low-yield**
- 64 KiB alignment recovers 0 B: LLD does not pad file offsets.
- SysV `.hash` is 48,792 B in total (≤ 6.3 KB per package).
- The 920 no-direct-import DT_NEEDED edges are almost all transitively satisfied (913) and touch init code. They are runtime-only and their removal safety is unknown.
- GC, sections and LDFLAGS gaps are in small libraries (dbus, zlib, sqlcipher, libphonenumber); their bytes are NOT_TESTED.
- Do not spend A/B builds on `.hash`. One cheap A/B (dbus or zlib LDFLAGS) is optional.

**Next.** Fold Chromium RELR into Chromium step 1 (offline):
- GN args (`chromium-efl.buildlog.txt:1763`);
- whether vendor LLD 22.0 + Tizen glibc 2.40 support DT_RELR;
- exact per-ELF RELR bytes;
- the dirty-page classification.

A rebuild needs the intranet machine.
