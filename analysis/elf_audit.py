"""Static ELF inventory from ext4 image files. No execution of image binaries."""
import collections, csv, hashlib, json, struct, subprocess, tarfile, io
from pathlib import Path
from ext4_ro import Ext4

ROOT=Path(__file__).resolve().parents[1]
def cstr(b,o=0):return b[o:].split(b'\0',1)[0].decode(errors='replace')

def parse_elf(b):
    cls=b[4];end='<' if b[5]==1 else '>';is32=cls==1
    def unpack(fmt,off):return struct.unpack_from(end+fmt,b,off)
    h=unpack('HHIIIIIHHHHHH' if is32 else 'HHIQQQIHHHHHH',16)
    typ,machine,_,entry,phoff,shoff,flags,_,phent,phnum,shent,shnum,shstr=h
    sections=[]
    for i in range(shnum):
        values=unpack('IIIIIIIIII' if is32 else 'IIQQQQIIQQ',shoff+i*shent)
        sections.append(dict(zip(('name_off','type','flags','addr','offset','size','link','info','align','entsize'),values)))
    if sections:
        names=sections[shstr];strings=b[names['offset']:names['offset']+names['size']]
        for s in sections:s['name']=cstr(strings,s['name_off'])
    def content(s):return b[s['offset']:s['offset']+s['size']]
    seg=[]
    for i in range(phnum):
        v=unpack('IIIIIIII' if is32 else 'IIQQQQQQ',phoff+i*phent)
        if is32: t,o,va,pa,fs,ms,fl,al=v
        else:t,fl,o,va,pa,fs,ms,al=v
        seg.append(dict(type=t,offset=o,vaddr=va,filesz=fs,memsz=ms,flags=fl,align=al))
    sizes={s['name']:s['size'] for s in sections}
    dynsym=next((s for s in sections if s['type']==11),None)
    defined=undefined=exports=0
    if dynsym:
        for pos in range(dynsym['offset'],dynsym['offset']+dynsym['size'],dynsym['entsize']):
            if is32: name,value,size,info,other,ndx=unpack('IIIBBH',pos)
            else:name,info,other,ndx,value,size=unpack('IBBHQQ',pos)
            if ndx==0:undefined+=1
            else:
                defined+=1
                if info>>4 in (1,2,10) and other&3 in (0,3):exports+=1
    reloc_sections=[];reloc_types=collections.Counter();relative=0;dynrel_bytes=0;relr_targets=0;relative_targets=[]
    for s in sections:
        if s['type'] not in (4,9,19) or not s['flags']&2:continue
        count=s['size']//s['entsize'] if s['entsize'] else 0
        reloc_sections.append(dict(name=s['name'],type=s['type'],size=s['size'],entry_size=s['entsize'],entries=count))
        dynrel_bytes+=s['size']
        if s['type'] in (4,9):
            for pos in range(s['offset'],s['offset']+s['size'],s['entsize']):
                off,info=unpack('II' if is32 else 'QQ',pos)
                rt=info&255 if is32 else info&0xffffffff
                reloc_types[str(rt)]+=1
                if machine==40 and rt==23:relative+=1;relative_targets.append(off)
        elif s['type']==19:
            where=0;word=4 if is32 else 8;bits=word*8
            for pos in range(s['offset'],s['offset']+s['size'],word):
                val=unpack('I' if is32 else 'Q',pos)[0]
                if not val&1:
                    relative_targets.append(val);where=val+word;relr_targets+=1
                else:
                    for bit in range(1,bits):
                        if val&(1<<bit):relative_targets.append(where+(bit-1)*word);relr_targets+=1
                    where+=(bits-1)*word
    dynamic=[]
    for s in sections:
        if s['type']==6:
            for pos in range(s['offset'],s['offset']+s['size'],s['entsize']):
                tag,val=unpack('iI' if is32 else 'qQ',pos)
                if tag==0:break
                dynamic.append((tag,val))
    tags=dict(dynamic)
    relro=[s for s in seg if s['type']==0x6474e552]
    loads=[s for s in seg if s['type']==1]
    def union(intervals):
        total=0;right=0
        for a,z in sorted(intervals):total+=max(0,z-max(a,right));right=max(right,z)
        return total
    load_file_span=sum(s['filesz'] for s in loads)
    mapped_pages=union([(s['vaddr']//4096,(s['vaddr']+s['memsz']+4095)//4096) for s in loads])
    gaps=[]
    for a,z in zip(loads,loads[1:]):
        gaps.append(dict(file_gap=z['offset']-(a['offset']+a['filesz']),virtual_gap=z['vaddr']-(a['vaddr']+a['memsz'])))
    comment=next((content(s).replace(b'\0',b' | ').decode(errors='replace').strip(' |') for s in sections if s['name']=='.comment'),'')
    stored_sizes={s['name']:s['size'] for s in sections if s['type']!=8}
    return dict(elf_class=32 if is32 else 64,endian='little' if b[5]==1 else 'big',machine=machine,type=typ,flags=flags,
        size=len(b),text=sizes.get('.text',0),rodata=sizes.get('.rodata',0),dynsym_bytes=sizes.get('.dynsym',0),dynstr_bytes=sizes.get('.dynstr',0),
        text_file_bytes=stored_sizes.get('.text',0),rodata_file_bytes=stored_sizes.get('.rodata',0),debug_bytes=sum(s['size'] for s in sections if s['name'].startswith(('.debug','.zdebug')) and s['type']!=8),
        dynsym_entries=dynsym['size']//dynsym['entsize'] if dynsym else 0,defined_dynamic_symbols=defined,undefined_dynamic_symbols=undefined,dynamic_exports=exports,
        dynamic_relocation_bytes=dynrel_bytes,relative_relocations=relative,relr_targets=relr_targets,relative_target_pages_4k=len({a//4096 for a in relative_targets}),relocation_types=dict(reloc_types),relocation_sections=reloc_sections,
        relr=36 in tags or any(s['type']==19 for s in sections),bind_now=24 in tags or bool(tags.get(30,0)&8) or bool(tags.get(0x6ffffffb,0)&1),
        loads=loads,relro=relro,load_count=len(loads),relro_count=len(relro),load_filesz_sum=load_file_span,mapped_pages_4k=mapped_pages,load_gaps=gaps,
        relro_rounding_4k=sum((-s['vaddr']-s['memsz'])%4096 for s in relro),
        interpreter=next((cstr(b[s['offset']:s['offset']+s['filesz']]) for s in seg if s['type']==3),None),
        dynamic_tags=dynamic,sections=sections,comment=comment,sha256=hashlib.sha256(b).hexdigest())

def main():
    ownership={};current=None
    for line in next((ROOT/'evidence/images/standard/tizen-headed-armv7l').glob('*.files')).read_text().splitlines():
        if line and not line.startswith(' '):current=line
        elif line.strip().startswith('/'):ownership[line.strip()]=current
    records=[];inventory=[];errors=[];aliases=[];fsinfo=[];archive_inventory=[]
    archive=next((ROOT/'downloads').glob('*.tar.gz'))
    checksums=(ROOT/'evidence/images/standard/tizen-headed-armv7l/SHA256SUMS').read_text()
    expected=next(line.split()[0] for line in checksums.splitlines() if line.split()[-1].lstrip('*')==archive.name)
    digest=hashlib.file_digest(archive.open('rb'),'sha256').hexdigest()
    assert digest==expected,(digest,expected)
    (ROOT/'evidence/image-sha256.txt').write_text(f'{digest}  {archive.name}\nMATCH published SHA256SUMS\n')
    (ROOT/'evidence/readelf').mkdir(exist_ok=True)
    tar=tarfile.open(archive,'r|gz')
    for member in tar:
        image=Path(member.name).name
        archive_inventory.append(dict(name=member.name,size=member.size))
        if image not in ('rootfs.img','system-data.img'):continue
        prefix='' if image=='rootfs.img' else '/opt'
        raw=tar.extractfile(member).read();fs=Ext4(raw);del raw
        seen={};fsinfo.append(dict(image=image,block_size=fs.bs,label=fs.label,features=fs.features,sha256=hashlib.sha256(fs.data).hexdigest()))
        for path,inode in fs.walk():
            path=prefix+path;mode=inode['mode']&0xf000
            item=dict(image=image,path=path,inode=inode['ino'],mode=oct(inode['mode']),size=inode['size'])
            inventory.append(item)
            if mode!=0x8000:continue
            if inode['ino'] in seen:
                aliases.append(dict(image=image,path=path,target=seen[inode['ino']]))
                continue
            seen[inode['ino']]=path
            try:
                if fs.read(inode,4)!=b'\x7fELF':continue
                b=fs.read(inode);r=parse_elf(b)
                r.update(path=path,image=image,inode=inode['ino'],package=ownership.get(path),separate_debug='/lib/debug/' in path)
                if r['separate_debug']:
                    # objcopy debug companions preserve PHDR values while their
                    # allocated sections become NOBITS; offsets are not loadable.
                    r['interpreter']=None
                    r['program_headers_are_debug_copy']=True
                records.append(r)
                # Independently validate the parser with GNU readelf for substantial
                # ELFs plus the target libc/loader. Scratch file never executed.
                if len(b)>3*1024*1024 or path in ('/lib/libc.so.6','/lib/ld-linux.so.3'):
                    scratch=ROOT/'analysis/readelf-input.elf'
                    scratch.write_bytes(b)
                    result=subprocess.run(['readelf','-W','-h','-S','-l','-d','-A',str(scratch)],capture_output=True)
                    dest=ROOT/'evidence/readelf'/(image+'-'+str(inode['ino'])+'.txt')
                    dest.write_bytes(result.stdout+result.stderr)
                    scratch.unlink()
                    r['readelf_evidence']=str(dest.relative_to(ROOT))
                    if result.returncode:errors.append(dict(path=path,error='readelf exit '+str(result.returncode)))
            except Exception as exc:errors.append(dict(path=path,error=repr(exc)))
        print(image,'ELFs',len(records),'entries',len(inventory),'errors',len(errors),flush=True)
        del fs
    records.sort(key=lambda r:-r['size'])
    out=ROOT/'reports'
    (out/'elf-details.json').write_text(json.dumps(records,indent=2))
    (out/'filesystem-inventory.json').write_text(json.dumps(dict(files=inventory,hardlinks=aliases,errors=errors,filesystems=fsinfo),indent=2))
    (ROOT/'evidence/archive-inventory.json').write_text(json.dumps(archive_inventory,indent=2))
    keys=['path','package','image','inode','elf_class','endian','machine','type','flags','size','text','rodata','text_file_bytes','rodata_file_bytes','debug_bytes','separate_debug','dynsym_bytes','dynstr_bytes','dynsym_entries','dynamic_exports','dynamic_relocation_bytes','relative_relocations','relr_targets','relative_target_pages_4k','relr','bind_now','load_count','relro_count','mapped_pages_4k','relro_rounding_4k','sha256']
    with (out/'elf-inventory.csv').open('w') as f:
        w=csv.DictWriter(f,fieldnames=keys,extrasaction='ignore');w.writeheader();w.writerows(records)
    print('ELF count',len(records),'bytes',sum(r['size'] for r in records),'errors',errors,flush=True)

if __name__=='__main__':main()
