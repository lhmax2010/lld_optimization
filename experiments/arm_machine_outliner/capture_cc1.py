#!/usr/bin/env python3
import ast,hashlib,json,re,subprocess,sys
from pathlib import Path
E=Path(__file__).resolve().parent
assert len(sys.argv)==2 and sys.argv[1] in ('baseline','candidate')
stage=sys.argv[1];C=E/(stage+'_run');root=(C/'GBS-ROOT/local/BUILD-ROOTS/scratch.armv7l.0').resolve();p=C/'logs/execve.log'
rows=[]
for line in p.open(errors='replace'):
 if 'starfish_object_library.dir' not in line or '/emul//usr/bin/clang-22' not in line or 'execve(' not in line:continue
 m=re.search(r'execve\("([^"]+)", (\[.*\]), 0x',line)
 if not m or m[1]!='/emul//usr/bin/clang-22':continue
 try:a=ast.literal_eval(m[2])
 except Exception:continue
 if '-c' not in a or '-o' not in a:continue
 rows.append(a)
assert rows, 'no common object-library compiler invocations'
uniq={tuple(a) for a in rows}
chosen=next((a for a in rows if '-moutline' in a and 'src/Starfish.cpp' in a[-1]),None)
if chosen is None:chosen=next((a for a in rows if 'src/Starfish.cpp' in a[-1]),rows[0])
build_dirs=list((root/'home/abuild/rpmbuild/BUILD/lightweight-web-engine-1.5.11/out_tizen').glob('build_*/unified_common/release'))
assert build_dirs,build_dirs
build_dir=max(build_dirs,key=lambda p:p.stat().st_mtime)
work='/'+str(build_dir.relative_to(root))
cmd=['bwrap','--unshare-user','--uid','0','--gid','0','--ro-bind',str(root),'/', '--proc','/proc','--dev','/dev','--tmpfs','/tmp','--chdir',work,'--argv0',chosen[0],'/emul/usr/bin/clang-22','-###',*chosen[1:]]
r=subprocess.run(cmd,capture_output=True,text=True,timeout=90)
out=E/'results'/stage;out.mkdir(parents=True,exist_ok=True)
(out/'cc1-dry-run.txt').write_text(r.stdout+r.stderr)
graph_cmd=['bwrap','--unshare-user','--uid','0','--gid','0','--ro-bind',str(root),'/', '--proc','/proc','--dev','/dev','--tmpfs','/tmp','/usr/bin/ninja','-C',work,'-t','commands','starfish_object_library']
graph=subprocess.run(graph_cmd,capture_output=True,text=True,timeout=120)
(out/'common-target-commands.txt').write_text(graph.stdout+graph.stderr)
common_commands=[s for s in graph.stdout.splitlines() if 'starfish_object_library.dir/' in s and ' -c ' in s]
result={'stage':stage,'trace_sha256':hashlib.sha256(p.read_bytes()).hexdigest(),'object_library_compiler_invocations_all_profiles':len(rows),'unique_argv':len(uniq),'invocations_with_moutline':sum('-moutline' in a for a in rows),'common_graph_compile_commands':len(common_commands),'common_graph_outlined_commands':sum(' -moutline' in s for s in common_commands),'common_graph_exit':graph.returncode,'driver_sample':{'argv':chosen,'sha256':hashlib.sha256(json.dumps(chosen).encode()).hexdigest()},'cc1_dry_run_exit':r.returncode,'cc1_present':'-cc1' in r.stderr,'outliner_backend_flag_present':'-enable-machine-outliner' in r.stderr,'cc1_output_sha256':hashlib.sha256((r.stdout+r.stderr).encode()).hexdigest()}
(out/'compile-evidence.json').write_text(json.dumps(result,indent=2)+'\n')
print(json.dumps({k:v for k,v in result.items() if k!='driver_sample'},indent=2))
assert r.returncode==0
assert graph.returncode==0 and common_commands
