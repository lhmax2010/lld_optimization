"""Phase 1 command-vs-config heuristic reused; occurrence is not execution proof."""
import collections,csv,gzip,json,pathlib,re
O=pathlib.Path(__file__).resolve().parents[1]
compiler=re.compile(r'(?<![\w=\x27\x22])(?:[\w./+-]*[-/])?(?:clang\+\+|clang|gcc|g\+\+|cc|c\+\+|ld\.lld|ld\.gold|ld\.bfd|ld|rustc)(?=\s)')
patterns={'linker':r'-fuse-ld=[\w/.-]+|(?<!\w)ld\.(?:lld|gold|bfd)\b','relr':r'--pack-dyn-relocs(?:[=, ][\w+-]+)?|(?:-z[ ,]+|,z,)(?:no)?pack-relative-relocs','guard_option':r'--(?:emit-relocs|dynamic-linker|no-dynamic-linker|use-android-relr-tags)|(?:^|\s)-T\S*|(?:-z[ ,]+|,z,)(?:notext|rodynamic)','gc':r'--(?:no-)?gc-sections','icf':r'--icf[=, ]\w+','lto':r'-f(?:no-)?lto(?:=\w+)?','relro':r'(?:-z[ ,]+|,z,)(?:no)?relro','pages':r'(?:max|common)-page-size[=, ][0-9xa-fA-F]+'}
rx={k:re.compile(v) for k,v in patterns.items()};stats=[];diagnostics={};flagrecords=0
with gzip.open(O/'log-command-evidence.jsonl.gz','wt') as out:
 for label in ['baseline','icf']:
  diagnostics[label]={}
  for p in sorted((O/'logs'/label).glob('*.gz')):
   pkg=p.name.removesuffix('.buildlog.txt.gz');counts=collections.Counter();warn=[];linkwarn=[];commands=collections.Counter();flags=collections.defaultdict(collections.Counter);toolpkgs=set()
   with gzip.open(p,'rt',errors='replace') as f:
    for num,line in enumerate(f,1):
     body=re.sub(r'^\[\s*\d+s\]\s*','',line).strip();body=re.sub(r'^\[\d+/\d+\]\s*','',body).lstrip('+ ')
     if re.search(r'(?:keeping|installing|updating) (?:llvm|clang|binutils)-',body):toolpkgs.add(body)
     if re.search(r'(?:warning:|error:|undefined reference|undefined symbol|relocation.*out of range)',body,re.I):
      counts['diagnostic_lines']+=1
      if len(warn)<10:warn.append(dict(line=num,text=body[:1800]))
      if re.search(r'(?:ld\.lld:|ld\.gold:|ld\.bfd:|/ld:|linker|RELR|DT_RELR)',body,re.I):
       linkwarn.append(dict(line=num,text=body[:2000]));counts['linker_diagnostic_lines']+=1
     cm=compiler.search(body);actual=bool(cm and (cm.start()==0 or body[:cm.start()].rstrip().endswith(('&&',':','--mode=link','--mode=compile',' --'))) and re.search(r'(?:^|\s)-(?:c\s|o\s|shared\b)',body))
     kind='configuration_or_other'
     if actual:
      kind='compile_command' if re.search(r'(?:^|\s)-c\s',body) else 'link_command'
      if 'conftest' in body or 'cmTC_' in body:kind='probe_command'
      commands[kind]+=1
     found={k:r.findall(body) for k,r in rx.items() if r.search(body)}
     if found:
      for k in found:flags[k][kind]+=1
      out.write(json.dumps(dict(label=label,package=pkg,log=str(p.relative_to(O)),line=num,kind=kind,flags=found,text=body))+'\n');flagrecords+=1
   stats.append(dict(label=label,package=pkg,commands=dict(commands),flags={k:dict(v) for k,v in flags.items()},counts=dict(counts),tool_packages=sorted(toolpkgs)))
   diagnostics[label][pkg]=dict(counts=dict(counts),examples=warn,linker_examples=linkwarn)
(O/'log-analysis.json').write_text(json.dumps(dict(packages=stats,flag_records=flagrecords),indent=2))
(O/'build-diagnostics.json').write_text(json.dumps(diagnostics,indent=2))
print('logs',len(stats),'flag records',flagrecords,'linker diagnostics',{k:sum(v['counts'].get('linker_diagnostic_lines',0) for v in d.values()) for k,d in diagnostics.items()})
