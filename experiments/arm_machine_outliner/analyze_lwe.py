#!/usr/bin/env python3
"""Compare completed LWE package builds; retain raw readelf and driver evidence."""
import ast, hashlib, json, re, subprocess
from pathlib import Path

E=Path(__file__).resolve().parent
sha=lambda p: hashlib.file_digest(p.open('rb'),'sha256').hexdigest()
SECTS=('.text','.rodata','.data','.bss','.ARM.exidx','.ARM.extab','.dynsym','.dynstr','.rel.dyn','.relr.dyn','.rel.plt')

def cmd(args):
 r=subprocess.run(args,capture_output=True,text=True,timeout=120)
 if r.returncode: raise RuntimeError(f'{args}: {r.stderr[:300]}')
 return r.stdout

def read_sections(t):
 out={}
 for line in t.splitlines():
  m=re.match(r'^\s*\[\s*\d+\]\s+(\S+)\s+\S+\s+[0-9a-fA-F]+\s+[0-9a-fA-F]+\s+([0-9a-fA-F]+)\s+',line)
  if m:out[m[1]]=int(m[2],16)
 return {s:out.get(s,0) for s in SECTS}

def programs(t):
 rows=[]
 for line in t.splitlines():
  fields=line.split()
  if not fields or fields[0] not in ('LOAD','GNU_RELRO','GNU_STACK'):continue
  if len(fields)<8:continue
  try:row={'type':fields[0],'offset':int(fields[1],16),'vaddr':int(fields[2],16),'filesz':int(fields[4],16),'memsz':int(fields[5],16),'flags':' '.join(fields[6:-1]),'align':int(fields[-1],16)}
  except ValueError:continue
  rows.append(row)
 return rows

def dynamic(t):
 needed=re.findall(r'\(NEEDED\).*?\[(.*?)\]',t)
 soname=re.findall(r'\(SONAME\).*?\[(.*?)\]',t)
 flags=[x.strip() for x in t.splitlines() if any(k in x for k in ('BIND_NOW','TEXTREL','RELR','RELRSZ','RELRENT'))]
 return {'needed':needed,'soname':soname,'special_tags':flags}

def dynsym(t):
 rows=[]
 for s in t.splitlines():
  m=re.match(r'^\s*\d+:\s+[0-9a-fA-F]+\s+\d+\s+(\S+)\s+(\S+)\s+(\S+)\s+(\S+)\s+(.+)$',s)
  if not m:continue
  typ,bind,vis,ndx,name=m.groups()
  if bind in ('GLOBAL','WEAK') and ndx!='UND':rows.append((name,typ,bind,vis))
 return sorted(rows)

def extract_driver(C):
 p=C/'logs/execve.log'; r={'trace_sha256':sha(p),'target_driver_count':0,'outline_count':0,'example':None}
 for s in p.open(errors='replace'):
  if 'starfish_object_library.dir' not in s or 'execve(' not in s:continue
  m=re.search(r'execve\("([^"]+)", (\[.*\]), 0x',s)
  if not m:continue
  try:argv=ast.literal_eval(m[2])
  except Exception:continue
  if m[1]!='/emul//usr/bin/clang-22' or '-c' not in argv:continue
  r['target_driver_count']+=1
  if '-moutline' in argv:r['outline_count']+=1
  if r['example'] is None:r['example']={'executable':m[1],'argv':argv,'source_line_sha256':hashlib.sha256(s.encode()).hexdigest()}
 return r

def inspect(stage):
 C=E/(stage+'_run');D=C/stage; assert (C/'build-exit.json').exists()
 out=E/'results'/stage;out.mkdir(parents=True,exist_ok=True)
 target=list((D/'unstripped').rglob('liblightweight-web-engine.common-impl.so'))
 assert len(target)==1,target
 unstripped=target[0]
 stripped=D/'liblightweight-web-engine.common-impl.so'
 assert stripped.is_file()
 rpms=list((D/'RPMS').rglob('lightweight-web-engine-profile_common-*.rpm'))
 assert len(rpms)==1,rpms
 args={'sections':['readelf','-SW',str(stripped)],'programs':['readelf','-lW',str(stripped)],'dynamic':['readelf','-dW',str(stripped)],'dynsym':['readelf','--dyn-syms','-W',str(stripped)],'versions':['readelf','-VW',str(stripped)],'unwind':['readelf','-uW',str(stripped)],'attributes':['readelf','-AW',str(stripped)],'symbols':['readelf','-sW',str(unstripped)]}
 raw={}
 for key,argv in args.items():
  text=cmd(argv);(out/(key+'.txt')).write_text(text);raw[key]=text
 symbols=raw['symbols'];helpers=sorted(set(re.findall(r'OUTLINED_FUNCTION_[A-Za-z0-9_.$]+',symbols)))
 row={'stage':stage,'elf_bytes':stripped.stat().st_size,'elf_sha256':sha(stripped),'unstripped_sha256':sha(unstripped),'rpm_bytes':rpms[0].stat().st_size,'rpm_sha256':sha(rpms[0]),'sections':read_sections(raw['sections']),'programs':programs(raw['programs']),'dynamic':dynamic(raw['dynamic']),'exported_symbols':dynsym(raw['dynsym']),'version_text_sha256':hashlib.sha256(raw['versions'].encode()).hexdigest(),'unwind_text_sha256':hashlib.sha256(raw['unwind'].encode()).hexdigest(),'unwind_entries':len(re.findall(r'^0x[0-9a-fA-F]+ <',raw['unwind'],re.M)),'outlined_helpers':helpers,'outlined_helper_count':len(helpers),'driver':extract_driver(C)}
 (out/'metrics.json').write_text(json.dumps(row,indent=2)+'\n')
 return row

if __name__=='__main__':
 rows={s:inspect(s) for s in ('baseline','candidate')}
 a,b=rows['baseline'],rows['candidate']
 comparison={'size_delta':{k:b[k]-a[k] for k in ('elf_bytes','rpm_bytes')},'section_delta':{k:b['sections'][k]-a['sections'][k] for k in SECTS},'pt_load_file_bytes_delta':sum(p['filesz'] for p in b['programs'] if p['type']=='LOAD')-sum(p['filesz'] for p in a['programs'] if p['type']=='LOAD'),'exported_symbols_equal':a['exported_symbols']==b['exported_symbols'],'soname_equal':a['dynamic']['soname']==b['dynamic']['soname'],'needed_equal':a['dynamic']['needed']==b['dynamic']['needed'],'candidate_new_helpers':sorted(set(b['outlined_helpers'])-set(a['outlined_helpers'])),'driver_outliner_counts':{s:rows[s]['driver']['outline_count'] for s in rows}}
 (E/'results/comparison.json').write_text(json.dumps(comparison,indent=2)+'\n')
 print(json.dumps(comparison,indent=2))
