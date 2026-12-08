#!/usr/bin/env python3
"""Compare only the two links of the same retained LWE object graph."""
import hashlib,json,re,subprocess
from pathlib import Path
HERE=Path(__file__).resolve().parent
out={}
for v in ('parent','corrected'):
 p=HERE/'relink'/v/'lwe.so';raw={}
 raw['bytes']=p.stat().st_size;raw['sha256']=hashlib.sha256(p.read_bytes()).hexdigest()
 sec=subprocess.check_output(['readelf','-SW',str(p)],text=True)
 raw['sections']={}
 for line in sec.splitlines():
  m=re.search(r'\[\s*\d+\]\s+(\S+)\s+\S+\s+[0-9a-f]+\s+[0-9a-f]+\s+([0-9a-f]+)',line)
  if m:raw['sections'][m.group(1)]=int(m.group(2),16)
 ph=subprocess.check_output(['readelf','-lW',str(p)],text=True)
 raw['load_filesz_sum']=sum(int(m.group(1),16) for m in (re.search(r'^\s*LOAD\s+0x[0-9a-f]+\s+0x[0-9a-f]+\s+0x[0-9a-f]+\s+0x([0-9a-f]+)',line) for line in ph.splitlines()) if m)
 dyn=subprocess.check_output(['readelf','-dW',str(p)],text=True)
 raw['dynamic_identity']=sorted(line.split('[',1)[1].split(']',1)[0] for line in dyn.splitlines() if '(NEEDED)' in line or '(SONAME)' in line)
 sym=subprocess.check_output(['readelf','--dyn-syms','-W',str(p)],text=True)
 raw['exports']=sorted(tuple(cols[3:8]) for line in sym.splitlines() if (cols:=line.split()) and len(cols)>=8 and cols[3] in ('FUNC','OBJECT','IFUNC','TLS') and cols[4] in ('GLOBAL','WEAK') and cols[6]!='UND')
 fold=(HERE/'relink'/v/'link.log').read_text().splitlines()
 raw['removed_icf_sections']=sum('removing identical section' in line for line in fold)
 raw['selected_icf_sections']=sum(line.startswith('selected section') for line in fold)
 raw['elf_class_machine']=subprocess.check_output(['readelf','-h',str(p)],text=True).split('Machine:')[1].splitlines()[0].strip()
 out[v]=raw
metrics={key:{'parent':out['parent'][key],'corrected':out['corrected'][key],'delta':out['corrected'][key]-out['parent'][key]} for key in ('bytes','load_filesz_sum','removed_icf_sections','selected_icf_sections')}
for name in ('.text','.ARM.exidx','.ARM.extab','.data.rel.ro'):
 a=out['parent']['sections'].get(name,0);b=out['corrected']['sections'].get(name,0);metrics[name]={'parent':a,'corrected':b,'delta':b-a}
summary={'metrics':metrics,'soname_needed_equal':out['parent']['dynamic_identity']==out['corrected']['dynamic_identity'],'export_signatures_equal':out['parent']['exports']==out['corrected']['exports'],'sha256':{v:out[v]['sha256'] for v in out}}
(HERE/'relink-summary.json').write_text(json.dumps(summary,indent=2)+'\n')
print(json.dumps(summary,indent=2))
