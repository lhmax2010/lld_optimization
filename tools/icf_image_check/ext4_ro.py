"""Minimal read-only ext4 reader; no mount, journal replay, or target execution.
Supports extents and legacy block maps. Unsupported inode formats fail explicitly.
"""
import mmap, struct

def u16(b,o): return struct.unpack_from('<H',b,o)[0]
def u32(b,o): return struct.unpack_from('<I',b,o)[0]

class Ext4:
    def __init__(self,path):
        if isinstance(path,(bytes,bytearray)):
            self.file=None;self.data=path
        else:
            self.file=open(path,'rb');self.data=mmap.mmap(self.file.fileno(),0,access=mmap.ACCESS_READ)
        s=self.data[1024:2048]
        if len(s) != 1024 or u16(s,56) != 0xef53:
            raise ValueError('not ext4')
        self.bs=1024<<u32(s,24);self.ipg=u32(s,40);self.isize=u16(s,88)
        self.descsize=max(32,u16(s,254)) if u32(s,96)&0x80 else 32
        self.gdt=(u32(s,20)+1)*self.bs
        self.features={'compat':u32(s,92),'incompat':u32(s,96),'ro_compat':u32(s,100)}
        self.label=s[120:136].rstrip(b'\0').decode(errors='replace')

    def inode(self,n):
        group,index=divmod(n-1,self.ipg);gd=self.gdt+group*self.descsize
        table=u32(self.data,gd+8)
        if self.descsize>=64: table|=u32(self.data,gd+40)<<32
        off=table*self.bs+index*self.isize;b=self.data[off:off+self.isize]
        return {'ino':n,'mode':u16(b,0),'size':u32(b,4)+(u32(b,108)<<32),'flags':u32(b,32),'raw':b,'links':u16(b,26),'blocks':u32(b,28)}

    def extents(self,raw,depth_limit=5):
        if u16(raw,0) != 0xf30a or depth_limit < 0:
            raise ValueError('invalid extent header or depth')
        depth=u16(raw,6)
        for i in range(u16(raw,2)):
            off=12+i*12;logical=u32(raw,off)
            if depth:
                child=u32(raw,off+4)|(u16(raw,off+8)<<32)
                yield from self.extents(self.data[child*self.bs:(child+1)*self.bs], depth_limit-1)
            else:
                length=u16(raw,off+4);unwritten=length>32768
                if unwritten: length-=32768
                physical=u32(raw,off+8)|(u16(raw,off+6)<<32)
                yield logical,physical,length,unwritten

    def indirect(self,block,depth,logical):
        count=self.bs//4
        if not block: return
        if depth==0:
            yield logical,block,1,False;return
        raw=self.data[block*self.bs:(block+1)*self.bs]
        for i in range(count):
            p=u32(raw,i*4)
            if p: yield from self.indirect(p,depth-1,logical+i*count**(depth-1))

    def mappings(self,inode):
        if inode['flags']&0x10000000: raise ValueError('inline data not supported')
        raw=inode['raw'][40:100]
        if inode['flags']&0x80000: yield from self.extents(raw)
        else:
            for i in range(12): yield from self.indirect(u32(raw,i*4),0,i)
            logical=12
            for depth in range(1,4):
                yield from self.indirect(u32(raw,(11+depth)*4),depth,logical)
                logical+=(self.bs//4)**depth

    def read(self,inode,limit=None):
        size=inode['size'] if limit is None else min(limit,inode['size'])
        if inode['mode']&0xf000==0xa000 and inode['size']<=60 and not inode['blocks']:
            return inode['raw'][40:40+size]
        out=bytearray(size)
        for logical,physical,count,unwritten in self.mappings(inode):
            start=logical*self.bs
            if start>=size: continue
            n=min(count*self.bs,size-start)
            if not unwritten:
                offset = physical * self.bs
                if offset+n > len(self.data):
                    raise ValueError('block mapping extends beyond end of partition')
                out[start:start+n] = self.data[offset:offset+n]
        return bytes(out)

    def walk(self):
        todo=[('/',2)];seen=set()
        while todo:
            path,n=todo.pop();inode=self.inode(n)
            yield path,inode
            if inode['mode']&0xf000!=0x4000:continue
            if n in seen:raise ValueError('directory cycle')
            seen.add(n);data=self.read(inode);pos=0
            while pos+8<=len(data):
                child=u32(data,pos);length=u16(data,pos+4);nl=data[pos+6]
                if length<8 or pos+length>len(data):raise ValueError(f'bad dirent {path} {pos}')
                name=data[pos+8:pos+8+nl].decode('utf-8',errors='surrogateescape')
                if child and name not in ('.','..'):
                    todo.append((path.rstrip('/')+'/'+name,child))
                pos+=length
