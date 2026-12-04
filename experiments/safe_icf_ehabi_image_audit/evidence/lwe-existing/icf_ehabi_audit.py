#!/usr/bin/env python3
"""Read-only: compare ARM EHABI unwind entries of Baseline functions that Safe ICF folded together.
Usage: icf_ehabi_audit.py BASELINE_ELF FOLD_GROUPS_CSV OUT_CSV"""
import csv, struct, sys, bisect, collections

elf_path, groups_csv, out_csv = sys.argv[1:4]
data = open(elf_path, 'rb').read()
u32 = lambda o: struct.unpack_from('<I', data, o)[0]
assert data[:4] == b'\x7fELF' and data[4] == 1 and data[5] == 1
e_phoff, = struct.unpack_from('<I', data, 0x1c)
e_shoff, = struct.unpack_from('<I', data, 0x20)
e_phentsize, e_phnum, e_shentsize, e_shnum, e_shstrndx = struct.unpack_from('<HHHHH', data, 0x2a)
loads = []
for i in range(e_phnum):
    p_type, p_off, p_vaddr, _, p_filesz, _, _, _ = struct.unpack_from('<8I', data, e_phoff + i * e_phentsize)
    if p_type == 1:
        loads.append((p_vaddr, p_off, p_filesz))
def v2o(v):
    for va, off, sz in loads:
        if va <= v < va + sz:
            return off + (v - va)
    raise ValueError(hex(v))
rd = lambda v: u32(v2o(v))
rb = lambda v: data[v2o(v)]
shs = [struct.unpack_from('<10I', data, e_shoff + i * e_shentsize) for i in range(e_shnum)]
strtab_off = shs[e_shstrndx][4]
def sname(i):
    s = strtab_off + i; return data[s:data.index(b'\0', s)].decode()
sec = {sname(s[0]): s for s in shs}
exidx = sec['.ARM.exidx']; ex_addr, ex_size = exidx[3], exidx[5]
def prel31(w, place):
    w &= 0x7fffffff
    if w & 0x40000000: w -= 0x80000000
    return (place + w) & 0xffffffff
entries = []
for k in range(ex_size // 8):
    a = ex_addr + 8 * k
    entries.append((prel31(rd(a), a), a, rd(a + 4)))
entries.sort()
starts = [e[0] for e in entries]

def uleb(v):
    r = s = 0
    while True:
        b = rb(v); v += 1; r |= (b & 0x7f) << s; s += 7
        if not b & 0x80: return r, v
def sleb(v):
    r = s = 0
    while True:
        b = rb(v); v += 1; r |= (b & 0x7f) << s; s += 7
        if not b & 0x80:
            if b & 0x40: r -= 1 << s
            return r, v
def enc_read(enc, v):
    fmt = enc & 0x0f
    if fmt == 0x01: return uleb(v)
    if fmt in (0x00, 0x03): return rd(v), v + 4
    if fmt == 0x0b: x = rd(v); return (x - (1 << 32) if x & 0x80000000 else x), v + 4
    raise ValueError('enc %x' % enc)

def lsda_sig(v):
    lp_enc = rb(v); v += 1
    if lp_enc != 0xff: raise ValueError('lpstart')
    tt_enc = rb(v); v += 1; tt_base = None
    if tt_enc != 0xff:
        off, v = uleb(v); tt_base = v + off
    cs_enc = rb(v); v += 1
    cs_len, v = uleb(v); cs_end = v + cs_len; act_base = cs_end
    cs = []
    while v < cs_end:
        st, v = enc_read(cs_enc, v); ln, v = enc_read(cs_enc, v); lp, v = enc_read(cs_enc, v); ac, v = uleb(v)
        chain = []
        if ac:
            p = act_base + ac - 1
            for _ in range(64):
                f, q = sleb(p); nx, q2 = sleb(q)
                if f > 0 and tt_base is not None:
                    ea = tt_base - 4 * f; w = rd(ea)
                    tgt = ((ea + w) & 0xffffffff) if (tt_enc & 0x70) == 0x10 else ('abs', w)
                    chain.append(('catch', tgt))
                elif f < 0:
                    chain.append(('spec', f))  # spec index: rare; kept as raw marker
                else:
                    chain.append(('cleanup',))
                if nx == 0: break
                p = q + nx
        cs.append((st, ln, lp, tuple(chain)))
    return (lp_enc, tt_enc, cs_enc, tuple(cs))

def unwind_sig(fn):
    i = bisect.bisect_right(starts, fn) - 1
    if i < 0: return ('NOENTRY',)
    fstart, ea, w1 = entries[i]
    exact = fstart == fn
    if w1 == 1: return ('CANTUNWIND',)
    if w1 & 0x80000000: return ('INLINE', w1)
    x = prel31(w1, ea + 4); w0 = rd(x)
    if w0 & 0x80000000:
        idx = (w0 >> 24) & 0xf; n = 0 if idx == 0 else (w0 >> 16) & 0xff
        return ('EXTAB_COMPACT', tuple(rd(x + 4 * j) for j in range(n + 1)))
    pers = prel31(w0, x); w1b = rd(x + 4); n = (w1b >> 24) & 0xff
    ops = tuple(rd(x + 4 + 4 * j) for j in range(n + 1))
    lsda = x + 4 + 4 * (n + 1)
    try:
        ls = lsda_sig(lsda)
    except Exception as e:  # unparsed LSDA kept distinct but flagged
        ls = ('LSDA_PARSE_ERROR', str(e))
    return ('EXTAB_GENERIC', pers, ops, ls)

rows = []; stats = collections.Counter()
for g in csv.DictReader(open(groups_csv)):
    addrs = [int(a, 16) & ~1 for a in g['baseline_addresses_hex'].split()]
    sigs = collections.Counter()
    kinds = collections.Counter()
    for a in addrs:
        s = unwind_sig(a); sigs[repr(s)] += 1; kinds[s[0]] += 1
    nsig = len(sigs)
    has_lsda = any("EXTAB_GENERIC" in k and "(255," in k and "()" not in k.split("(255,")[1][:5] for k in sigs)
    status = 'SAME' if nsig == 1 else 'DIFFERENT'
    stats[status] += 1
    rows.append(dict(icf_address=g['icf_address_hex'], members=len(addrs), distinct_unwind_signatures=nsig,
                     kinds=';'.join(f'{k}={v}' for k, v in sorted(kinds.items())), status=status,
                     sample_symbols=g['symbols'][:300]))
with open(out_csv, 'w', newline='') as f:
    w = csv.DictWriter(f, fieldnames=list(rows[0])); w.writeheader(); w.writerows(rows)
print('groups', len(rows), dict(stats))
kindmix = collections.Counter(r['kinds'] for r in rows if r['status'] == 'DIFFERENT')
for k, v in kindmix.most_common(15): print(' DIFFERENT kinds:', v, k)
lsda_groups = [r for r in rows if 'EXTAB_GENERIC' in r['kinds']]
print('groups with generic-personality extab members:', len(lsda_groups), ' of which DIFFERENT:', sum(r['status']=='DIFFERENT' for r in lsda_groups))
