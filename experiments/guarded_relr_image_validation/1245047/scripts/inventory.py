"""Reuse Phase 1 read-only ext4/ELF parsers; all writes stay in this experiment.
Never extract archive paths, mount filesystems, or execute image programs.
"""
import collections,csv,gzip,hashlib,json,pathlib,posixpath,struct,sys,tarfile
sys.dont_write_bytecode=True
OUT=pathlib.Path(__file__).resolve().parents[1]; W=OUT.parents[2]
sys.path.insert(0,str(W/'analysis'))
from elf_audit import parse_elf,cstr
from ext4_ro import Ext4

def sha(b):return hashlib.sha256(b).hexdigest()
def writecsv(path,rows):
    with path.open('w') as f:
        w=csv.DictWriter(f,fieldnames=list(rows[0]));w.writeheader();w.writerows(rows)

def enrich(b,p):
    ss=p['sections'];by={s['name']:s for s in ss}; tags=dict(p['dynamic_tags'])
    end='<' if p['endian']=='little' else '>';word=p['elf_class']//8
    def raw(s):return b[s['offset']:s['offset']+s['size']] if s and s['type']!=8 else b''
    strs=raw(by.get('.dynstr'));versions={0:'LOCAL',1:'GLOBAL'};needs=[];defs=[]
    v=raw(by.get('.gnu.version_r'));pos=0;seen=set()
    while pos<len(v):
        if pos in seen:raise ValueError('version need cycle')
        seen.add(pos);ver,count,file,aux,nxt=struct.unpack_from(end+'HHIII',v,pos);j=pos+aux
        for _ in range(count):
            h,fl,other,name,anext=struct.unpack_from(end+'IHHII',v,j)
            node=(cstr(strs,file),cstr(strs,name),fl);needs.append(node);versions[other&32767]=node;j+=anext
        if not nxt:break
        pos+=nxt
    v=raw(by.get('.gnu.version_d'));pos=0;seen=set()
    while pos<len(v):
        if pos in seen:raise ValueError('version definition cycle')
        seen.add(pos);ver,fl,ndx,count,h,aux,nxt=struct.unpack_from(end+'HHHHIII',v,pos)
        name,_=struct.unpack_from(end+'II',v,pos+aux);node=(cstr(strs,name),fl);defs.append(node);versions[ndx]=node
        if not nxt:break
        pos+=nxt
    exports=[];symbols=[];ds=by.get('.dynsym');vs=raw(by.get('.gnu.version'))
    if ds:
        for i,at in enumerate(range(ds['offset'],ds['offset']+ds['size'],ds['entsize'])):
            if word==4:name,value,size,info,other,ndx=struct.unpack_from(end+'IIIBBH',b,at)
            else:name,info,other,ndx,value,size=struct.unpack_from(end+'IBBHQQ',b,at)
            version=struct.unpack_from(end+'H',vs,2*i)[0] if vs else 1
            node=[cstr(strs,name),size,info,other&3,versions.get(version&32767,['UNKNOWN',version&32767]),bool(version&32768),ndx!=0]
            symbols.append(node)
            if ndx and info>>4 in (1,2,10) and other&3 in (0,3):exports.append(node)
    issues=[];relrs=[];regular=[];types=collections.Counter();rs=by.get('.relr.dyn')
    for s in ss:
        if not s['flags']&2:continue
        if s['type'] in (4,9):
            expected=word*(3 if s['type']==4 else 2)
            if s['entsize']!=expected or s['size']%expected:issues.append('invalid REL/RELA entry size');continue
            for at in range(s['offset'],s['offset']+s['size'],expected):
                off,info=struct.unpack_from(end+('II' if word==4 else 'QQ'),b,at);ty=info&(255 if word==4 else 0xffffffff)
                regular.append((off,ty));types[str(ty)]+=1
        elif s['type']==19:
            if s['entsize']!=word or s['size']%word:issues.append('invalid RELR entry size');continue
            where=None;limit=1<<(word*8)
            for at in range(s['offset'],s['offset']+s['size'],word):
                val=struct.unpack_from(end+('I' if word==4 else 'Q'),b,at)[0]
                if not val&1:
                    if val%word:issues.append('unaligned RELR base')
                    if relrs and val<=relrs[-1]:issues.append('nonmonotonic RELR base')
                    relrs.append(val);where=val+word
                elif where is None:issues.append('RELR bitmap without base')
                else:
                    relrs.extend(where+(bit-1)*word for bit in range(1,word*8) if val&(1<<bit));where+=(word*8-1)*word
                if where is not None and where>limit:issues.append('RELR address overflow')
    if len(relrs)!=len(set(relrs)):issues.append('duplicate RELR target')
    if set(relrs)&{r for r,t in regular}:issues.append('RELR/ordinary target collision')
    for r in relrs:
        if r%word or not any(x['vaddr']<=r and r+word<=x['vaddr']+x['memsz'] for x in p['loads']):issues.append('RELR outside LOAD/unaligned')
        elif not any(x['vaddr']<=r and r+word<=x['vaddr']+x['memsz'] and x['flags']&2 for x in p['loads']):issues.append('RELR target not writable')
    if rs or any(t in tags for t in (35,36,37)):
        if not rs or not (tags.get(35)==rs['size'] and tags.get(36)==rs['addr'] and tags.get(37)==word):issues.append('RELR dynamic tags mismatch')
    # Program headers are parsed directly for GNU_STACK/security; no ELF execution.
    if word==4:phoff=struct.unpack_from(end+'I',b,28)[0];phent,phnum=struct.unpack_from(end+'HH',b,42)
    else:phoff=struct.unpack_from(end+'Q',b,32)[0];phent,phnum=struct.unpack_from(end+'HH',b,54)
    stacks=[]
    for i in range(phnum):
        at=phoff+i*phent;t=struct.unpack_from(end+'I',b,at)[0]
        if t==0x6474e551:stacks.append(struct.unpack_from(end+'I',b,at+(24 if word==4 else 4))[0])
    p.update(section_sizes={s['name']:s['size'] for s in ss},soname=cstr(strs,tags[14]) if 14 in tags else None,
        needed=[cstr(strs,v) for t,v in p['dynamic_tags'] if t==1],version_needs=sorted(needs),version_defs=sorted(defs),
        export_signature=sha(json.dumps(sorted(exports,key=lambda x:json.dumps(x)),sort_keys=True).encode()),
        symbol_signature=sha(json.dumps(sorted(symbols,key=lambda x:json.dumps(x)),sort_keys=True).encode()),
        abi_relr_need=any(x[1]=='GLIBC_ABI_DT_RELR' for x in needs),gnu_stack_flags=stacks,
        wx=any(x['flags']&3==3 for x in p['loads']),textrel=22 in tags or bool(tags.get(30,0)&4),
        relr_format_issues=sorted(set(issues)),relr_format_status='FAIL' if issues else ('PASS' if rs else 'NOT_APPLICABLE'),
        decoded_relr_targets=len(relrs),relocation_types=dict(types),
        relr_target_pages_4k=len({r//4096 for r in relrs}))
    return p

def main(label,snap):
    pref='reference' if label=='baseline' else label
    archive=OUT/'downloads'/f'tizen-unified-toolchain_{snap}_tizen-headed-armv7l.tar.gz'
    expected=json.loads((OUT/'raw'/f'{pref}-download.json').read_text())['sha256']
    assert hashlib.file_digest(archive.open('rb'),'sha256').hexdigest()==expected
    pkgfile=next((OUT/'raw').glob(pref+'-images_*.packages'));pkgs={}
    for line in pkgfile.read_text().splitlines():
        x=line.split();pkgs[x[0]]={'version':x[1],'source':x[2] if len(x)>2 else 'UNKNOWN'}
    owners={};current=None
    for line in next((OUT/'raw').glob(pref+'-images_*.files')).read_text().splitlines():
        if line and not line.startswith(' '):current=line.split()[0]
        elif line.strip().startswith('/'):owners[line.strip()]=current
    records=[];files=[];aliases=[];errors=[];parts=[];samples=OUT/'samples'/label;samples.mkdir(parents=True,exist_ok=True)
    with tarfile.open(archive,'r|gz') as tar:
        for m in tar:
            name=pathlib.PurePosixPath(m.name).name
            if not m.isfile():raise ValueError('nonregular archive member')
            if m.size>8*1024**3:raise ValueError('oversize member')
            data=tar.extractfile(m).read();part={'name':m.name,'size':m.size,'sha256':sha(data)};parts.append(part)
            if name not in ('rootfs.img','system-data.img'):
                part['raw_ELF_magic_count']=data.count(b'\x7fELF');part['scope']='raw scan only; not filesystem traversal';continue
            fs=Ext4(data);part['ext4_block_size']=fs.bs;seen={};prefix='/opt' if name=='system-data.img' else ''
            for path,inode in fs.walk():
                path=prefix+path;mode=inode['mode']&0xf000;item=dict(image=name,path=path,inode=inode['ino'],size=inode['size'],mode=oct(inode['mode']))
                if mode==0xa000:item['symlink_target']=fs.read(inode).decode(errors='replace')
                files.append(item)
                if mode!=0x8000:continue
                if inode['ino'] in seen:aliases.append(dict(image=name,path=path,target=seen[inode['ino']]));continue
                seen[inode['ino']]=path
                if fs.read(inode,4)!=b'\x7fELF':continue
                try:
                    b=fs.read(inode);p=enrich(b,parse_elf(b));pkg=owners.get(path,'UNKNOWN')
                    p.update(path=path,image=name,inode=inode['ino'],package=pkg,package_version=pkgs.get(pkg,{}).get('version','UNKNOWN'),source=pkgs.get(pkg,{}).get('source','UNKNOWN'),separate_debug='/lib/debug/' in path)
                    if p['separate_debug']:
                        p['program_headers_are_debug_copy']=True;p['loads']=[];p['relro']=[];p['load_filesz_sum']=0;p['load_count']=0;p['relro_count']=0;p['interpreter']=None;p['wx']=False;p['gnu_stack_flags']=[]
                    if any(s in path.lower() for s in ['geocoding','lightweight','nsjail','libsmt','chromium','grpc','tflite','libc.so.6','ld-linux.so.3']):
                        dest=samples/(str(inode['ino'])+'-'+pathlib.PurePosixPath(path).name);dest.write_bytes(b);p['sample']=str(dest.relative_to(OUT))
                    records.append(p)
                except Exception as e:errors.append(dict(path=path,error=repr(e)))
            del fs,data
            print(label,name,len(records),'ELFs',len(errors),'errors',flush=True)
    # Resolve image-owned symlinks only, never host paths. Canonicalize hardlinks
    # so traversal order cannot create false additions/removals across images.
    symlinks={f['path']:f['symlink_target'] for f in files if 'symlink_target' in f}
    def resolve(path):
        for _ in range(40):
            parts=path.strip('/').split('/');changed=False
            # A debug-package build-id symlink does not own its runtime target.
            # Resolve ancestor directory links only, not the final file link.
            for i in range(len(parts)-1):
                pre='/'+('/'.join(parts[:i+1]))
                if pre in symlinks:
                    target=symlinks[pre]
                    if not target.startswith('/'):target=posixpath.join(posixpath.dirname(pre),target)
                    path=posixpath.normpath(posixpath.join(target,*parts[i+1:]));changed=True;break
            if not changed:return path
        raise ValueError('image symlink cycle')
    normalized_owners=collections.defaultdict(set)
    for path,pkg in owners.items():normalized_owners[resolve(path)].add(pkg)
    paths=collections.defaultdict(list)
    for f in files:
        if int(f['mode'],8)&0xf000==0x8000:paths[(f['image'],f['inode'])].append(f['path'])
    for p in records:
        names=sorted(paths[(p['image'],p['inode'])]);p['path']=names[0];p['hardlink_paths']=names
        candidates=set().union(*(normalized_owners.get(n,set()) for n in names))
        if len(candidates)==1:
            pkg=next(iter(candidates));p.update(package=pkg,package_version=pkgs.get(pkg,{}).get('version','UNKNOWN'),source=pkgs.get(pkg,{}).get('source','UNKNOWN'))
    records.sort(key=lambda p:p['path'])
    with gzip.open(OUT/(label+'-elf-details.json.gz'),'wt') as f:json.dump(records,f)
    with gzip.open(OUT/(label+'-rootfs-inventory.json.gz'),'wt') as f:json.dump(dict(files=files,hardlinks=aliases,errors=errors,partitions=parts),f)
    rows=[]
    for p in records:
        row={k:p[k] for k in ['path','package','package_version','source','image','inode','elf_class','endian','machine','type','flags','size','sha256','relr','relative_relocations','decoded_relr_targets','dynamic_relocation_bytes','load_filesz_sum','relro_count','bind_now','wx','textrel','abi_relr_need','relr_format_status']}
        for n in ['.text','.rodata','.data','.bss','.dynsym','.dynstr','.rel.dyn','.rela.dyn','.relr.dyn','.rel.plt']:row[n]=p['section_sizes'].get(n,0)
        for tag,n in [(36,'DT_RELR'),(35,'DT_RELRSZ'),(37,'DT_RELRENT')]:row[n]=dict(p['dynamic_tags']).get(tag,'')
        rows.append(row)
    writecsv(OUT/(label+'-elf-inventory.csv'),rows)
    (OUT/(label+'-scan-summary.json')).write_text(json.dumps(dict(elf_count=len(records),errors=errors,partitions=parts,hardlink_aliases=len(aliases),relr_count=sum(p['relr'] for p in records)),indent=2))
    if errors:raise SystemExit('inventory errors: see summary')
if __name__=='__main__':main(*sys.argv[1:])
