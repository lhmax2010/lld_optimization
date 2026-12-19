#!/usr/bin/env python3
"""Check the stock ICF default and EHABI fingerprints in the pinned SRPM source."""
import argparse
import hashlib
import json
from pathlib import Path
import re

DRIVER = 'lld/ELF/Driver.cpp'
ICF = 'lld/ELF/ICF.cpp'
TESTS = (
    'lld/test/ELF/tizen-arm-default-icf.s',
    'lld/test/ELF/arm-icf-ehabi-descriptors.s',
    'lld/test/ELF/icf-ehabi-non-arm.s',
    'lld/test/ELF/arm-icf-ehabi-negative.s',
    'lld/test/ELF/Inputs/arm-icf-ehabi-negative-mutate.py',
    'lld/test/ELF/Inputs/arm-icf-ehabi-negative-check.py',
)


def digest(filename):
    with filename.open('rb') as stream:
        return hashlib.file_digest(stream,'sha256').hexdigest()


def locations(path,text,pattern):
    return [f'{path}:{n}' for n,line in enumerate(text.splitlines(),1) if re.search(pattern,line)]


def main():
    p = argparse.ArgumentParser(description=__doc__)
    for name in ('source','arm-srpm-files','native-srpm-files','output'):
        p.add_argument('--'+name,type=Path,required=True)
    a = p.parse_args()
    arm,native = a.arm_srpm_files,a.native_srpm_files
    names = ('llvm-22.1.8.tar.gz',*sorted(f.name for f in arm.glob('*.patch')),
             *sorted(f.name for f in arm.glob('*.diff')))
    assert set(names[1:])=={f.name for kind in ('*.patch','*.diff') for f in native.glob(kind)}
    stack = {n:{'arm_sha256':digest(arm/n),'native_sha256':digest(native/n)} for n in names}
    assert all(x['arm_sha256']==x['native_sha256'] for x in stack.values())
    touches = {}
    for name in names[1:]:
        text = (arm/name).read_text(errors='replace')
        targets = set(re.findall(r'^(?:---|\+\+\+)\s+(?:a/|b/)?(lld/\S+)',text,re.M))
        touches[name] = sorted(targets & {DRIVER,ICF,*TESTS})
    assert not any(touches.values())
    driver = (a.source/DRIVER).read_text()
    icf = (a.source/ICF).read_text()
    default_off = 'if (!arg || arg->getOption().getID() == OPT_icf_none)\n    return ICFLevel::None;' in driver
    markers = {number:locations(path,text,pattern) for number,path,text,pattern in (
        ('03',DRIVER,driver,r'ctx\.arg\.icf\s*=\s*ICFLevel::Safe'),
        ('04',ICF,icf,r'ArmExidxSignature|armExidxSignatures|SHT_ARM_EXIDX'),
        ('05',ICF,icf,r'extabContent|extabRelocs|ArmExidxSignature'),
    )}
    result = dict(
        raw_source_and_patch_stack_equal=all(x['arm_sha256']==x['native_sha256'] for x in stack.values()),
        stack=stack,package_patches_touching_targets=touches,stock_default_off=default_off,
        patch_fingerprint_locations=markers,tests_present={name:(a.source/name).exists() for name in TESTS},
        anchors={DRIVER:locations(DRIVER,driver,r'getICF\(|static void setConfigs|return ICFLevel::None'),
                 ICF:locations(ICF,icf,r'equalsConstant\(|isEligible\(')})
    assert default_off and not any(markers.values()) and not any(result['tests_present'].values())
    (a.output/'source-audit.json').write_text(json.dumps(result,indent=2,sort_keys=True)+'\n')
    print(json.dumps(result['anchors'],sort_keys=True))


if __name__=='__main__':
    main()
