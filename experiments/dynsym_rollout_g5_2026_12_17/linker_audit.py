#!/usr/bin/env python3
"""Pair published WebAPI ELF and debuginfo, then correlate linker evidence."""
import argparse
import csv
import gzip
import hashlib
import json
from pathlib import Path
import re
import subprocess
import zlib

PACKAGE = 'webapi-plugins-profile_common.armv7l'


def sha(path):
    with path.open('rb') as stream:
        return hashlib.file_digest(stream,'sha256').hexdigest()


def readelf(path,*args):
    return subprocess.run(['readelf',*args,path],text=True,capture_output=True,check=True).stdout


def read_hex_section(path,section):
    result=bytearray()
    for line in readelf(path,'-x',section).splitlines():
        m=re.match(r'^\s*0x[0-9a-f]+\s+(.*)',line)
        if m:
            prefix=m[1][:35]
            result.extend(bytes.fromhex(prefix))
    return result


def build_id(path):
    m=re.search(r'Build ID: (\w+)',readelf(path,'-n'))
    return m[1] if m else ''


def main():
    p=argparse.ArgumentParser()
    for key in ('root','debug','image-index','build-log','output'):
        p.add_argument('--'+key,type=Path,required=True)
    a=p.parse_args()
    image=json.load(gzip.open(a.image_index,'rt'))
    published=sorted(path for path in (a.root/'usr/lib/tizen-extensions-crosswalk/common').glob('*.so')
                     if not path.is_symlink())
    log=a.build_log.read_text(errors='replace').splitlines()
    tool = [line.strip() for line in log if re.search(
        r'\b(?:clang|llvm|libllvm)-22\.1\.8-1\.7\b|clang-accel-x86_64-armv7l-0\.4-1\.2',line)]
    links={}
    for number,line in enumerate(log,1):
        m=re.search(r'SOLINK\(module\) (\S+\.so)',line)
        if m:
            links[Path(m[1]).name]=number
    rows=[]
    for path in published:
        rel='/'+str(path.relative_to(a.root))
        section=read_hex_section(path,'.gnu_debuglink')
        end=section.index(0)
        dbg=section[:end].decode()
        crc=int.from_bytes(section[(end+4)&~3:][:4],'little')
        debug=a.debug/'usr/lib/debug'/rel.lstrip('/')
        debug=debug.with_name(dbg)
        crc_ok=zlib.crc32(debug.read_bytes())==crc
        runtime_comment=readelf(path,'-p','.comment')
        comments=runtime_comment+'\n'+readelf(debug,'-p','.comment')
        linker=set(re.findall(r'Linker:\s*(.+)',comments))
        matched_image=sha(path)==image[rel]['sha256']
        ids=(build_id(path),build_id(debug))
        exact_marker=linker=={'LLD 22.1.8'}
        stop=bool(linker and not exact_marker)
        rows.append(dict(path=rel,sha256=sha(path),same_as_g2_image=matched_image,
                         debug_sha256=sha(debug),debuglink_crc=f'{crc:08x}',debug_crc_match=crc_ok,
                         runtime_build_id=ids[0] or 'ABSENT',debug_build_id=ids[1] or 'ABSENT',
                         marker=';'.join(sorted(linker)),marker_in_runtime=bool(runtime_comment.strip()),
                         published_solink_line=links.get(path.name,''),
                         status='STOP' if stop else 'TIZEN_PACKAGE_PROVENANCE' if (
                             crc_ok and exact_marker and path.name in links and len(tool)>=4) else 'UNKNOWN'))
    assert len(rows)==sum(r['package']==PACKAGE for r in image.values())==45
    with (a.output/'linker.csv').open('w',newline='') as f:
        w=csv.DictWriter(f,fieldnames=list(rows[0]),lineterminator='\n')
        w.writeheader()
        w.writerows(rows)
    summary=dict(elfs=len(rows),debug_crc_pairs=sum(r['debug_crc_match'] for r in rows),
                 published_link_actions=sum(bool(r['published_solink_line']) for r in rows),
                 image_sha_matches=sum(r['same_as_g2_image'] for r in rows),
                 runtime_build_ids=sum(r['runtime_build_id']!='ABSENT' for r in rows),
                 debug_build_ids=sum(r['debug_build_id']!='ABSENT' for r in rows),
                 toolchain_dependency_records=tool,build_log_sha256=sha(a.build_log),
                 package_provenance_count=sum(r['status']=='TIZEN_PACKAGE_PROVENANCE' for r in rows),
                 vendor_or_other_marker=sum(r['status']=='STOP' for r in rows),
                 exact_linker_execve='NOT_PUBLISHED')
    (a.output/'linker-summary.json').write_text(json.dumps(summary,indent=2,sort_keys=True)+'\n')
    print(json.dumps(summary,sort_keys=True))


if __name__=='__main__':
    main()
