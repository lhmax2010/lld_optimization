"""Reuse Phase 2B/2D ARM REL implicit-addend semantics; do not compare raw VA."""
import collections,gzip,hashlib,json,pathlib,re,subprocess,sys
sys.dont_write_bytecode=True
O=pathlib.Path(__file__).resolve().parent;W=O.parents[2];RELR=W/'experiments/guarded_relr_image_validation/1245047'
sys.path.insert(0,str(W/'experiments/relr_expansion/scripts'))
from elf_support import ELF
A={x['path']:x for x in json.load(gzip.open(O/'baseline-elf-details.json.gz','rt'))}
B={x['path']:x for x in json.load(gzip.open(RELR/'candidate-elf-details.json.gz','rt'))}
targets=['/usr/lib/libgeocoding.so.7.0','/usr/lib/lwe/common/liblightweight-web-engine.common-impl.so','/usr/lib/libgrpc.so.51.0.0','/usr/lib/libinference-engine-tflite.so','/usr/bin/nsjail']
results=[];od=O/'focus_semantics_raw';od.mkdir(exist_ok=True)
for path in targets:
    a=ELF(O/A[path]['sample']);b=ELF(RELR/B[path]['sample'])
    sa=a.relative_semantics();sb=b.relative_semantics();ca=collections.Counter(sa);cb=collections.Counter(sb)
    issue={'path':path,'baseline_sha256':a.p['sha256'],'candidate_sha256':b.p['sha256'],
        'relative_count_equal':len(a.relative)==len(b.relative),'relative_section_offset_addend_semantics_equal':sa==sb,
        'only_baseline_semantics':sum((ca-cb).values()),'only_candidate_semantics':sum((cb-ca).values()),
        'baseline_only_examples':list((ca-cb).items())[:8],'candidate_only_examples':list((cb-ca).items())[:8],
        'baseline_semantic_sha256':hashlib.sha256(json.dumps(sa).encode()).hexdigest(),'candidate_semantic_sha256':hashlib.sha256(json.dumps(sb).encode()).hexdigest(),
        'baseline_issues':a.issues[:20],'candidate_issues':b.issues[:20],
        'nonrelative_semantics_equal':a.other_semantics()==b.other_semantics()}
    # Independent GNU readelf RELR decoder crosscheck, retaining full output.
    res=subprocess.run(['readelf','-Wr',str(b.path)],capture_output=True,check=True)
    (od/(pathlib.PurePosixPath(path).name+'-readelf-relocations.txt.gz')).write_bytes(gzip.compress(res.stdout,mtime=0))
    offsets=[int(m,16) for m in re.findall(rb'^\s*([0-9a-fA-F]{8})\s*$',res.stdout,re.M)]
    issue['readelf_decoded_relr_offsets_equal']=offsets==b.relrs
    # Count preservation alone cannot establish semantic equality when linkage changed.
    issue['status']='PASS' if sa==sb and issue['nonrelative_semantics_equal'] and not a.issues and not b.issues and offsets==b.relrs else 'NOT_VERIFIED'
    results.append(issue);print(path,issue['status'],issue['relative_section_offset_addend_semantics_equal'],flush=True)
(O/'matched-focus-relocation-semantics.json').write_text(json.dumps(results,indent=2))
