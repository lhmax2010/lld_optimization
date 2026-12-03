#!/usr/bin/env python3
"""Prepare two isolated GBS source trees without changing original inputs."""
import copy, difflib, hashlib, io, json, shutil, tarfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
EXP = Path(__file__).resolve().parent
OLD = ROOT / 'experiments/relr_expansion/lwe'
INPUT = ROOT / 'experiments/relr_expansion/inputs/lightweight-web-engine-1.5.11-1.src'
TARGET = 'lightweight-web-engine-1.5.11/build/starfish.cmake'
ORIGINAL = INPUT / 'lightweight-web-engine-1.5.11.tar.gz'
SPEC = OLD / 'sources/lightweight-web-engine/packaging/lightweight-web-engine.spec'
OLD_ROOT = str(OLD)
needle = b'TARGET_COMPILE_OPTIONS (${STARFISH_OBJECT_LIBRARY} PUBLIC ${LWE_CXXFLAGS})\n'
replacement = needle + (b'IF (TARGETNAME STREQUAL "lightweight-web-engine.common")\n'
                        b'    TARGET_COMPILE_OPTIONS (${STARFISH_OBJECT_LIBRARY} PRIVATE -moutline)\n'
                        b'ENDIF ()\n')
sha = lambda p: hashlib.sha256(p.read_bytes()).hexdigest()
assert sha(ROOT / 'experiments/relr_expansion/inputs/lightweight-web-engine-1.5.11-1.src.rpm') == '0c39190450493279ecd3e719067df397f5ed5cf367ce3ef0b80234d8f6dfecc5'
assert sha(ORIGINAL) == 'f2912cf443a6e4b035ecd463a6d96faa76b600db190efa86fbcf9209453a1e35'
assert sha(SPEC) == 'f30155691b6545641573618c66eb6e1bfe31beb47e7f987496817861c661d941'
with tarfile.open(ORIGINAL, 'r:gz') as src:
    entry = src.getmember(TARGET)
    before = src.extractfile(entry).read()
assert before.count(needle) == 1
assert b'-Wl,-z,pack-relative-relocs' not in before
modified = before.replace(needle, replacement, 1)
(EXP / 'candidate.diff').write_text(''.join(difflib.unified_diff(before.decode().splitlines(keepends=True), modified.decode().splitlines(keepends=True), fromfile='baseline/build/starfish.cmake', tofile='candidate/build/starfish.cmake')))
for stage in ('baseline', 'candidate'):
    C = EXP / (stage + '_run')
    assert not C.exists(), C
    (C / 'sources/lightweight-web-engine/packaging').mkdir(parents=True)
    for d in ('logs','tmp','var-tmp','run','root-home','evidence',stage):
        (C/d).mkdir()
    shutil.copytree(OLD/'scripts', C/'scripts')
    shutil.copytree(OLD/'host-build', C/'host-build')
    shutil.copy2(OLD/'container-marker', C/'container-marker')
    shutil.copy2(OLD/'evidence/qemu-cross-package-scripts.txt', C/'evidence/qemu-cross-package-scripts.txt')
    (C/'host-build/build-vm').write_text((C/'host-build/build-vm').read_text().replace(OLD_ROOT, str(C)))
    (C/'config.json').write_text(json.dumps({'package':'lightweight-web-engine','NEVR':'lightweight-web-engine-1.5.11-1','stage':stage,'build_dir':'/home/abuild/rpmbuild/BUILD/lightweight-web-engine-1.5.11','target':'liblightweight-web-engine.common-impl.so'}, indent=2)+'\n')
    shutil.copy2(SPEC, C/'sources/lightweight-web-engine/packaging/lightweight-web-engine.spec')
    dest = C/'sources/lightweight-web-engine/packaging/lightweight-web-engine-1.5.11.tar.gz'
    if stage == 'baseline':
        shutil.copy2(ORIGINAL, dest)
    else:
        with tarfile.open(ORIGINAL, 'r:gz') as src, tarfile.open(dest, 'w:gz', compresslevel=6) as out:
            for item in src:
                info = copy.copy(item)
                if info.name == TARGET:
                    info.size = len(modified)
                    out.addfile(info, io.BytesIO(modified))
                elif item.isfile():
                    out.addfile(info, src.extractfile(item))
                else:
                    out.addfile(info)
    (C/'input-manifest.json').write_text(json.dumps({'original_srpm_sha256':'0c39190450493279ecd3e719067df397f5ed5cf367ce3ef0b80234d8f6dfecc5','source_tar_sha256':sha(dest),'spec_sha256':sha(C/'sources/lightweight-web-engine/packaging/lightweight-web-engine.spec'),'cmake_member_before_sha256':hashlib.sha256(before).hexdigest(),'cmake_member_after_sha256':hashlib.sha256(modified if stage=='candidate' else before).hexdigest()}, indent=2)+'\n')
print('Prepared source trees and auditable diff')
