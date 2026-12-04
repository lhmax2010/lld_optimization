#!/usr/bin/env python3
"""Offline exploratory A2-vs-ICF metrics from frozen G0 and LWE raw evidence."""
from pathlib import Path
import collections,csv,importlib.util,json,re,statistics
OUT=Path(__file__).resolve().parent
BASE=OUT.parents[1]/'device_baseline_a2'
SETS={'baseline':(BASE,'g0'),'icf':(OUT,'g0_repeat')}
CORE='/usr/share/dotnet/shared/Microsoft.NETCore.App/10.0.10/libcoreclr.so'
JIT='/usr/share/dotnet/shared/Microsoft.NETCore.App/10.0.10/libclrjit.so'
LWE='/usr/lib/lwe/common/liblightweight-web-engine.common-impl.so'
TARGETS=(CORE,JIT,LWE)
spec=importlib.util.spec_from_file_location('g0',BASE/'g0/analyze.py')
g0=importlib.util.module_from_spec(spec);spec.loader.exec_module(g0)
def readcsv(path):
 with path.open() as f:return list(csv.DictReader(f))
def write(name,rows):
 with (OUT/name).open('w',newline='') as f:
  fields=list(dict.fromkeys(key for row in rows for key in row))
  w=csv.DictWriter(f,fieldnames=fields,lineterminator='\n')
  w.writeheader();w.writerows(rows)
def md(rows,key):return statistics.median(float(x[key]) for x in rows)
def comp(metric,unit,base,cand):
 return dict(metric=metric,unit=unit,baseline=round(base,3),icf=round(cand,3),
             delta=round(cand-base,3),change_pct=round((cand-base)/base*100,3) if base else '')
def stable(g):
 records=readcsv(g/'process-snapshots.local.csv')
 groups=collections.defaultdict(list)
 for r in records:groups[(r['pid'],r['starttime'])].append(r)
 result={key:rows for key,rows in groups.items() if {r['snapshot'] for r in rows}=={'1','2','3'}}
 return result
def code_pss(g,paths):
 valid=stable(g)
 rows=[]
 for i in range(1,4):
  _,blocks=g0.read_blocks(g/f'snapshot-{i}.txt.gz')
  acc=collections.defaultdict(lambda:dict(code_rss_kib=0,code_pss_kib=0))
  for (pid,_),rs in valid.items():
   body,rc=blocks.get((pid,'smaps'),('',1))
   if rc:raise ValueError('stable process smaps missing')
   for e in g0.parse_smaps(body):
    h=e['header']
    if h[6] in paths and 'x' in h[2]:
     acc[h[6]]['code_rss_kib']+=e['metrics']['Rss']
     acc[h[6]]['code_pss_kib']+=e['metrics']['Pss']
  for path in paths:
   rows.append(dict(snapshot=i,path=path,**acc[path]))
 return rows
def block(text,key):
 m=re.search(r'^BEGIN_'+key+r' [^\n]*\n(.*?)^END_'+key+r'\s*$',text,re.M|re.S)
 if not m:raise ValueError('missing '+key)
 return m[1]
def probe_code(path):
 text=path.read_text().replace('\r','')
 smaps=g0.parse_smaps(block(text,'SMAPS'))
 e=[x for x in smaps if x['header'][6]==LWE and 'x' in x['header'][2]]
 if not e:raise ValueError('LWE code VMA absent')
 return dict(code_rss_kib=sum(x['metrics']['Rss'] for x in e),
             code_pss_kib=sum(x['metrics']['Pss'] for x in e),
             code_private_dirty_kib=sum(x['metrics']['Private_Dirty'] for x in e))
def main():
 aggregate=[];idmap={};target=[];lwe=[]
 for label,(root,which) in SETS.items():
  g=root/which
  idmap[label]=collections.Counter((v[0]['exe'],v[0]['name'],v[0]['uid']) for v in stable(g).values())
  data=json.loads((g/'aggregate.json').read_text())['snapshots']
  for s in data:
   aggregate.append(dict(leg=label,snapshot=s['snapshot'],stable_processes=s['stable_cohort_processes'],
                         mem_available_kib=s['mem_available_kib'],**s['stable_cohort_aggregate']))
  mapping=readcsv(g/'file-mapping-snapshots.local.csv')
  code={(r['snapshot'],r['path']):r for r in code_pss(g,TARGETS)}
  for i in range(1,4):
   for path in TARGETS:
    selected=[r for r in mapping if int(r['snapshot'])==i and r['path']==path]
    row=dict(leg=label,snapshot=i,path=path,mapped_processes=sum(int(r['mapped_processes']) for r in selected))
    for key in ('rss_kib','pss_kib','private_dirty_kib','shared_clean_kib','swap_pss_kib'):
     row[key]=sum(int(r[key]) for r in selected)
    row.update(code[(i,path)])
    target.append(row)
  for mode in ('performance','memory'):
   records=readcsv(root/f'lwe-{mode}.csv')
   for idx,r in enumerate(records):
    entry=dict(leg=label,mode=mode,trial=idx,load_us=r['load_us'],loader_cpu_us=r['loader_cpu_us'],
               minor_faults=r['minor_faults'],major_faults=r['major_faults'])
    if mode=='memory':
     entry.update(target_pss_kib=r['lwe_pss_kib'],target_rss_kib=r['lwe_rss_kib'],
                  target_private_dirty_kib=r['lwe_private_dirty_kib'],process_pss_kib=r['process_pss_kib'])
     entry.update(probe_code(root/r['raw_file']))
    lwe.append(entry)
 write('idle-ab-raw.csv',aggregate)
 write('target-idle-ab-raw.csv',target)
 write('lwe-ab-raw.csv',lwe)
 diff=[]
 for category,counter in [('only_baseline',idmap['baseline']-idmap['icf']),('only_icf',idmap['icf']-idmap['baseline'])]:
  for (exe,name,uid),n in counter.items():diff.append(dict(category=category,exe=exe,name=name,uid=uid,count=n))
 if diff:write('cohort-diff.csv',diff)
 else:(OUT/'cohort-diff.csv').write_text('category,exe,name,uid,count\n')
 comparisons=[]
 for key in ('pss_kib','private_dirty_kib','shared_clean_kib','code_rss_kib','swap_pss_kib','mem_available_kib'):
  comparisons.append(dict(scope='system_stable_cohort',path='',**comp(key,'KiB',md([r for r in aggregate if r['leg']=='baseline'],key),md([r for r in aggregate if r['leg']=='icf'],key))))
 for path in TARGETS:
  for key in ('pss_kib','rss_kib','private_dirty_kib','code_rss_kib','code_pss_kib'):
   x=[r for r in target if r['leg']=='baseline' and r['path']==path]
   y=[r for r in target if r['leg']=='icf' and r['path']==path]
   comparisons.append(dict(scope='idle_elf',path=path,**comp(key,'KiB',md(x,key),md(y,key))))
 for mode in ('performance','memory'):
  keys=('load_us','loader_cpu_us','minor_faults','major_faults') if mode=='performance' else ('target_pss_kib','target_rss_kib','target_private_dirty_kib','code_rss_kib','code_pss_kib','code_private_dirty_kib','process_pss_kib')
  for key in keys:
   x=[r for r in lwe if r['leg']=='baseline' and r['mode']==mode]
   y=[r for r in lwe if r['leg']=='icf' and r['mode']==mode]
   comparisons.append(dict(scope='lwe_'+mode,path=LWE,**comp(key,'us' if key.endswith('_us') else ('count' if 'faults' in key else 'KiB'),md(x,key),md(y,key))))
 write('ab-comparison.csv',comparisons)
 print(json.dumps({'cohort_diff':diff,'idle_median_pss':{k:md([r for r in aggregate if r['leg']==k],'pss_kib') for k in SETS},
                   'lwe_code_pss':{k:md([r for r in lwe if r['leg']==k and r['mode']=='memory'],'code_pss_kib') for k in SETS}},indent=2))
if __name__=='__main__':main()
