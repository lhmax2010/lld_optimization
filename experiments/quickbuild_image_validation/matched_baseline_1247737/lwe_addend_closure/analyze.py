#!/usr/bin/env python3
"""Reclassify LWE RELR addend differences by pointed-to mergeable string.

Reads only frozen ELF and matching baseline debuginfo. No target code is run.
"""
import bisect
import collections
import csv
import hashlib
import json
from pathlib import Path
import re
import subprocess
import sys
import zlib

OUT=Path(__file__).resolve().parent
W=OUT.parents[3]
sys.path.insert(0,str(W/'experiments/relr_expansion/scripts'))
from elf_support import ELF

BASE=W/'experiments/quickbuild_image_validation/matched_baseline_1247737/samples/baseline/17477-liblightweight-web-engine.common-impl.so'
CAND=W/'experiments/guarded_relr_image_validation/1245047/samples/candidate/17477-liblightweight-web-engine.common-impl.so'
DEBUG=W/'experiments/quickbuild_image_validation/matched_baseline_1247737/debug_extract/usr/lib/debug/usr/lib/lwe/common/liblightweight-web-engine.common-impl.so.debug'

def nul_string(elf, addr):
    sec=elf.owner(addr)
    if sec is None or sec['name']!='.rodata':return None
    start=sec['offset']+addr-sec['addr']
    stop=min(sec['offset']+sec['size'],start+4096)
    data=elf.b[start:stop]
    end=data.find(b'\0')
    return data[:end] if end>=0 else None

def object_owners(debug, targets):
    """Assign narrowest enclosing OBJECT symbol, if available."""
    all_targets=sorted(targets)
    found={}
    output=subprocess.check_output(['readelf','-Ws',str(debug)],text=True)
    for line in output.splitlines():
        cols=line.split(maxsplit=7)
        if len(cols)!=8 or cols[3]!='OBJECT':continue
        try:start=int(cols[1],16);size=int(cols[2])
        except ValueError:continue
        if size<=0:continue
        lo=bisect.bisect_left(all_targets,start)
        hi=bisect.bisect_left(all_targets,start+size)
        for addr in all_targets[lo:hi]:
            prior=found.get(addr)
            if prior is None or size<prior[0]:found[addr]=(size,cols[7])
    return {k:v[1] for k,v in found.items()}

def main():
    a,b=ELF(BASE),ELF(CAND)
    if a.p['sha256']!='82fc3cd6ba1f7b2dbf40b35fba072b61a4a6734039dc1f663ae5fd5121aec391':raise ValueError('baseline identity')
    if b.p['sha256']!='9a0a2097a62f4b167fbb35d29b25c4c1565e9315f50d1d100e33024aca2998cd':raise ValueError('candidate identity')
    link=a.raw('.gnu_debuglink')
    end=link.index(b'\0')
    crc_off=(end+4)&~3
    expected_crc=int.from_bytes(link[crc_off:crc_off+4],'little')
    actual_crc=zlib.crc32(DEBUG.read_bytes())
    if expected_crc!=actual_crc:raise ValueError('baseline debuginfo CRC mismatch')
    left={a.location(r,4):(r,a.word(r)) for r in a.relative}
    right={b.location(r,4):(r,b.word(r)) for r in b.relative}
    if len(left)!=len(a.relative) or len(right)!=len(b.relative):raise ValueError('duplicate target location')
    if left.keys()!=right.keys():raise ValueError('relative target location set changed')
    shifted=[];all_rodata=[];no_nul=[]
    for key in sorted(left):
        old_target,old_add=left[key];new_target,new_add=right[key]
        old_loc,new_loc=a.location(old_add),b.location(new_add)
        if old_loc[0]==new_loc[0]=='.rodata':
            x,y=nul_string(a,old_add),nul_string(b,new_add)
            all_rodata.append((key,old_add,new_add,x,y))
            if x is None or y is None:no_nul.append(key)
        if old_loc!=new_loc:
            shifted.append(dict(target_section=key[0],target_section_offset=key[1],
                                baseline_target_va=old_target,candidate_target_va=new_target,
                                baseline_addend=old_add,candidate_addend=new_add,
                                baseline_addend_section=old_loc[0],candidate_addend_section=new_loc[0],
                                baseline_rodata_offset=old_loc[1] if old_loc[0]=='.rodata' else '',
                                candidate_rodata_offset=new_loc[1] if new_loc[0]=='.rodata' else '',
                                string_bytes_equal=(nul_string(a,old_add)==nul_string(b,new_add)
                                                    if old_loc[0]==new_loc[0]=='.rodata' else False),
                                string_length=len(nul_string(a,old_add)) if nul_string(a,old_add) is not None else '',
                                string_sha256=hashlib.sha256(nul_string(a,old_add)).hexdigest()
                                              if nul_string(a,old_add) is not None else '',
                                baseline_object_symbol=''))
    owners=object_owners(DEBUG,[x['baseline_target_va'] for x in shifted])
    for x in shifted:x['baseline_object_symbol']=owners.get(x['baseline_target_va'],'UNKNOWN')
    forward=collections.defaultdict(set);backward=collections.defaultdict(set)
    for _,old,new,_,_ in all_rodata:forward[old].add(new);backward[new].add(old)
    old_segments=a.raw('.rodata').split(b'\0')
    new_segments=b.raw('.rodata').split(b'\0')
    normalize=lambda segments:collections.Counter(re.sub(rb'build_\d{8}',b'build_TOKEN',x) for x in segments)
    old_counter,new_counter=collections.Counter(old_segments),collections.Counter(new_segments)
    old_only,new_only=old_counter-new_counter,new_counter-old_counter
    summary=dict(baseline_sha256=a.p['sha256'],candidate_sha256=b.p['sha256'],
                 baseline_debuglink_crc32=f'{actual_crc:08x}',baseline_debuglink_verified=True,
                 relative_target_count=len(left),target_locations_equal=True,
                 shifted_addend_count=len(shifted),shifted_target_sections=dict(collections.Counter(x['target_section'] for x in shifted)),
                 shifted_addend_section_pairs={str(k):v for k,v in collections.Counter((x['baseline_addend_section'],x['candidate_addend_section']) for x in shifted).items()},
                 shifted_nul_strings_equal=sum(x['string_bytes_equal'] for x in shifted),
                 all_rodata_pointer_count=len(all_rodata),all_rodata_nul_strings_equal=sum(x==y and x is not None for _,_,_,x,y in all_rodata),
                 all_rodata_without_nul=len(no_nul),
                 rodata_old_unique_addresses=len(forward),rodata_new_unique_addresses=len(backward),
                 rodata_one_to_many=sum(len(v)>1 for v in forward.values()),
                 rodata_many_to_one=sum(len(v)>1 for v in backward.values()),
                 shifted_with_object_owner=sum(x['baseline_object_symbol']!='UNKNOWN' for x in shifted),
                 baseline_rodata_flags=a.s['.rodata']['flags'],candidate_rodata_flags=b.s['.rodata']['flags'],
                 baseline_rodata_sha256=hashlib.sha256(a.raw('.rodata')).hexdigest(),
                 candidate_rodata_sha256=hashlib.sha256(b.raw('.rodata')).hexdigest(),
                 baseline_rodata_size=len(a.raw('.rodata')),candidate_rodata_size=len(b.raw('.rodata')),
                 rodata_nul_segment_count_baseline=len(old_segments),rodata_nul_segment_count_candidate=len(new_segments),
                 rodata_unmatched_segments_each_side=sum(old_only.values()),
                 rodata_unmatched_baseline_segments_with_build_token=sum(n for x,n in old_only.items() if re.search(rb'build_\d{8}',x)),
                 rodata_unmatched_candidate_segments_with_build_token=sum(n for x,n in new_only.items() if re.search(rb'build_\d{8}',x)),
                 rodata_multiset_equal_after_build_token_normalization=normalize(old_segments)==normalize(new_segments),
                 baseline_relocation_issues=a.issues,candidate_relocation_issues=b.issues)
    summary['static_string_addend_status']='PASS' if (len(shifted)==1180 and
        summary['shifted_nul_strings_equal']==len(shifted) and
        summary['all_rodata_nul_strings_equal']==len(all_rodata) and
        not no_nul and not summary['rodata_one_to_many'] and not summary['rodata_many_to_one'] and
        not a.issues and not b.issues) else 'NOT_VERIFIED'
    (OUT/'classification.json').write_text(json.dumps(summary,indent=2)+'\n')
    with (OUT/'shifted-addends.csv').open('w',newline='') as f:
        w=csv.DictWriter(f,fieldnames=list(shifted[0]));w.writeheader();w.writerows(shifted)
    print(json.dumps(summary,indent=2))
    if summary['static_string_addend_status']!='PASS':raise ValueError('string addend semantics NOT_VERIFIED')

if __name__=='__main__':main()
