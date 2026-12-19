#!/usr/bin/env python3
"""Compare both generations with the frozen 46-map manifest."""
import argparse
from collections import Counter
import csv
import hashlib
import json
from pathlib import Path
import re


def sha(data):
    return hashlib.sha256(data).hexdigest()


def names(map_bytes):
    return set(re.findall(rb'^    "([^"]+)";$',map_bytes,re.M))


def main():
    a=argparse.ArgumentParser(description=__doc__)
    for key in ('maps','first','second','output','private'):
        a.add_argument('--'+key,type=Path,required=True)
    p=a.parse_args()
    maps={}
    for line in (p.maps/'SHA256SUMS').read_text().splitlines():
        digest,rel=line.split(maxsplit=1)
        if rel.endswith('.map'):
            name=Path(rel).relative_to(p.maps.name).as_posix()
            maps[name]=digest
    if len(maps)!=46:
        raise ValueError('expected 46 published maps')
    rows,private=[],[]
    package_good=Counter()
    for rel,digest in sorted(maps.items()):
        published=(p.maps/rel).read_bytes()
        if sha(published)!=digest:
            raise ValueError(f'published manifest mismatch for {rel}')
        files=[base/rel for base in (p.first,p.second)]
        first,second=[f.read_bytes() if f.is_file() else None for f in files]
        expected=names(published)
        missing=expected-(names(first) if first is not None else set())
        added=(names(first) if first is not None else set())-expected
        if first!=published:
            rules_path=files[0].with_name(files[0].name+'.rules.json')
            rules=json.loads(rules_path.read_text()) if rules_path.is_file() else {}
            extra={n.decode():[r for r,kept in rules.items() if n.decode() in kept] for n in sorted(added)}
            prior_rules=sorted(set(rules))
            private.append(dict(target=rel,added=extra,missing=[n.decode() for n in sorted(missing)],
                                evaluated_rules=prior_rules))
        pkg,_,name=rel.partition('/')
        equal=first==published
        package_good[pkg]+=equal
        rows.append(dict(package=pkg,target=name,published_sha256=digest,
                         first_sha256=sha(first) if first is not None else '',
                         second_sha256=sha(second) if second is not None else '',
                         reference_equal=equal,repeat_equal=first is not None and first==second,
                         added_names=len(added),missing_names=len(missing)))
    (p.private/'mismatches.local.json').write_text(json.dumps(private,indent=2)+'\n')
    with (p.output/'y1-comparison.csv').open('w',newline='') as stream:
        writer=csv.DictWriter(stream,fieldnames=list(rows[0]),lineterminator='\n')
        writer.writeheader()
        writer.writerows(rows)
    evidence={}
    for pkg in sorted(package_good):
        a,b=[root/pkg/'summary.json' for root in (p.first,p.second)]
        if a.is_file():
            result=json.loads(a.read_text())
            if Path(result.pop('llvm_readelf_path')).name not in {'llvm-readelf','llvm-readobj'}:
                raise ValueError('unexpected LLVM readelf executable')
            result['llvm_readelf_tool']='llvm-readelf'
            result['inputs']={k:{'count':v['count'],'sha256':v['sha256']}
                              for k,v in result['inputs'].items()}
            result['private_summaries_identical']=b.is_file() and a.read_bytes()==b.read_bytes()
            evidence[pkg]=result
    packages=sum(1 for item in evidence.values() if item['private_summaries_identical'])
    reference=sum(r['reference_equal'] for r in rows)
    repeat=sum(r['repeat_equal'] for r in rows)
    result=dict(status='PASS' if reference==repeat==46 and packages==5 else 'PARTIAL',
                reference_equal=reference,repeat_equal=repeat,total=46,
                repeat_identical_summaries=packages,package_equal=package_good,evidence=evidence)
    (p.output/'y1-summary.json').write_text(json.dumps(result,indent=2,sort_keys=True)+'\n')
    print(json.dumps({k:v for k,v in result.items() if k!='evidence'},sort_keys=True))
    raise SystemExit(result['status']!='PASS')


if __name__=='__main__':
    main()
