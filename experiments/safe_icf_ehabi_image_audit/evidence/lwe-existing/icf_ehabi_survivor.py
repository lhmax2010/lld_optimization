#!/usr/bin/env python3
"""Read-only: for ICF fold groups whose Baseline members have different EHABI kinds,
report the surviving entry kind in the ICF ELF and whether the folded code contains calls.
Usage: icf_ehabi_survivor.py BASELINE_ELF ICF_ELF GROUPS_CSV AUDIT_CSV OUT_CSV"""
import csv, struct, sys, bisect, collections

class Elf:
    def __init__(self, path):
        d = self.d = open(path, 'rb').read()
        phoff, = struct.unpack_from('<I', d, 0x1c); shoff, = struct.unpack_from('<I', d, 0x20)
        phes, phn, shes, shn, shx = struct.unpack_from('<HHHHH', d, 0x2a)
        self.loads = []
        for i in range(phn):
            t, off, va, _, fs, _, _, _ = struct.unpack_from('<8I', d, phoff + i * phes)
            if t == 1: self.loads.append((va, off, fs))
        shs = [struct.unpack_from('<10I', d, shoff + i * shes) for i in range(shn)]
        so = shs[shx][4]
        name = lambda i: d[so + i:d.index(b'\0', so + i)].decode()
        ex = [s for s in shs if name(s[0]) == '.ARM.exidx'][0]
        self.ent = []
        for k in range(ex[5] // 8):
            a = ex[3] + 8 * k
            self.ent.append((self.prel31(self.rd(a), a), self.rd(a + 4)))
        self.ent.sort(); self.st = [e[0] for e in self.ent]
    def o(self, v):
        for va, off, fs in self.loads:
            if va <= v < va + fs: return off + v - va
        raise ValueError(hex(v))
    def rd(self, v): return struct.unpack_from('<I', self.d, self.o(v))[0]
    def rh(self, v): return struct.unpack_from('<H', self.d, self.o(v))[0]
    @staticmethod
    def prel31(w, p):
        w &= 0x7fffffff
        if w & 0x40000000: w -= 0x80000000
        return (p + w) & 0xffffffff
    def kind(self, fn):
        i = bisect.bisect_right(self.st, fn) - 1
        w1 = self.ent[i][1]
        if w1 == 1: return 'CANTUNWIND'
        return 'INLINE' if w1 & 0x80000000 else 'EXTAB'
    def thumb_calls(self, start, size):
        bl = blx_reg = 0; p = start; end = start + size
        while p + 2 <= end:
            h = self.rh(p)
            if (h >> 11) in (0x1d, 0x1e, 0x1f) and p + 4 <= end:
                h2 = self.rh(p + 2)
                if (h >> 11) == 0x1e and (h2 & 0xc000) == 0xc000: bl += 1  # BL / BLX imm
                p += 4
            else:
                if (h & 0xff87) == 0x4780: blx_reg += 1  # BLX Rm
                p += 2
        return bl, blx_reg

base, icf, groups_csv, audit_csv, out_csv = sys.argv[1:6]
B, I = Elf(base), Elf(icf)
audit = {r['icf_address']: r for r in csv.DictReader(open(audit_csv))}
rows = []; summ = collections.Counter()
for g in csv.DictReader(open(groups_csv)):
    a = audit[g['icf_address_hex']]
    if a['status'] != 'DIFFERENT': continue
    addr = int(g['icf_address_hex'], 16); thumb = addr & 1; fn = addr & ~1
    size = max(int(x) for x in g['candidate_symbol_sizes'].split())
    surv = I.kind(fn)
    kinds = collections.Counter(B.kind(int(x, 16) & ~1) for x in g['baseline_addresses_hex'].split())
    bl, blxr = I.thumb_calls(fn, size) if thumb else (None, None)
    lost = surv == 'CANTUNWIND' and (kinds['INLINE'] + kinds['EXTAB']) > 0
    calls = (bl or 0) + (blxr or 0)
    cls = 'UNWIND_LOST_WITH_CALLS' if lost and calls else ('UNWIND_LOST_LEAF' if lost else 'SURVIVOR_UNWINDABLE')
    summ[cls] += 1
    rows.append(dict(icf_address=g['icf_address_hex'], size=size, thumb=thumb, survivor=surv,
                     baseline_kinds=';'.join(f'{k}={v}' for k, v in sorted(kinds.items())),
                     bl_imm=bl, blx_reg=blxr, classification=cls, symbols=g['symbols'][:400]))
with open(out_csv, 'w', newline='') as f:
    w = csv.DictWriter(f, fieldnames=list(rows[0])); w.writeheader(); w.writerows(rows)
print(dict(summ))
for r in rows:
    if r['classification'] == 'UNWIND_LOST_WITH_CALLS':
        print(r['icf_address'], r['size'], r['baseline_kinds'], 'bl', r['bl_imm'], 'blxr', r['blx_reg'], r['symbols'][:160])
