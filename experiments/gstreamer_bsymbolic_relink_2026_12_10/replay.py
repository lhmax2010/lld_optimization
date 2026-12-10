#!/usr/bin/env python3
"""Serial GStreamer exact R0 replay and one-option -Bsymbolic-functions link."""
import argparse
from collections import Counter
import csv
import hashlib
import importlib.util
import json
from pathlib import Path


def load(path, name):
    spec = importlib.util.spec_from_file_location(name, path)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


def sha(path):
    with path.open('rb') as stream:
        return hashlib.file_digest(stream, 'sha256').hexdigest()


def info(path, elf_module):
    with path.open('rb') as stream:
        elf = elf_module.ELFFile(stream)
        sections = {name: int(elf.get_section_by_name(name)['sh_size'])
                    if elf.get_section_by_name(name) else 0
                    for name in ('.text', '.rel.dyn', '.rel.plt', '.got', '.got.plt')}
        writable = [(int(s['p_vaddr']), int(s['p_vaddr']) + int(s['p_memsz']))
                    for s in elf.iter_segments()
                    if s['p_type'] == 'PT_LOAD' and int(s['p_flags']) & 2]
        dynamic = next((s for s in elf.iter_segments() if s['p_type'] == 'PT_DYNAMIC'), None)
        bind_now = False
        if dynamic:
            raw = dynamic.data()
            endian = 'little' if elf.little_endian else 'big'
            for at in range(0, len(raw) - 7, 8):
                tag = int.from_bytes(raw[at:at + 4], endian)
                val = int.from_bytes(raw[at + 4:at + 8], endian)
                if tag == 0:
                    break
                bind_now |= tag == 24 or (tag == 30 and val & 8 != 0) or (
                    tag == 0x6ffffffb and val & 1 != 0)
        dynsym = elf.get_section_by_name('.dynsym')
        own = {s.name for s in dynsym.iter_symbols()
               if s.name and s['st_shndx'] != 'SHN_UNDEF' and s['st_info']['type'] == 'STT_FUNC'} if dynsym else set()
        pages_all, pages_eager = set(), set()
        types = Counter()
        symbolic_refs = Counter()
        for section in elf.iter_sections():
            if not isinstance(section, elf_module.RelocationSection) or not int(section['sh_flags']) & 2:
                continue
            symbols = elf.get_section(section['sh_link'])
            for rel in section.iter_relocations():
                typ = int(rel['r_info_type'])
                if typ == 0:
                    continue
                off = int(rel['r_offset'])
                if not any(lo <= off and off + 4 <= hi for lo, hi in writable):
                    continue
                pages_all.add(off // 4096)
                if typ != 22 or bind_now:
                    pages_eager.add(off // 4096)
                types[typ] += 1
                if typ in (21, 22) and symbols and rel['r_info_sym']:
                    name = symbols.get_symbol(rel['r_info_sym']).name
                    if name in own:
                        symbolic_refs[name] += 1
        return {'sections': sections, 'types': types, 'pages_all': len(pages_all),
                'pages_eager': len(pages_eager), 'own_symbolic_refs': symbolic_refs}


def main():
    p = argparse.ArgumentParser()
    for name in ('root', 'trace', 'targets-csv', 'relinker', 'elf-reader', 'output'):
        p.add_argument('--' + name, type=Path, required=True)
    p.add_argument('--cwd', required=True)
    a = p.parse_args()
    a.output.mkdir(parents=True, exist_ok=True)
    relinker = load(a.relinker, 'saved_relinker_b1')
    reader = load(a.elf_reader, 'saved_reader_b1')
    # Reader imports its vendored pyelftools before this module is loaded.
    from elftools.elf.relocation import RelocationSection
    elf_module = type('ELFModule', (), {'ELFFile': reader.ELFFile,
                                       'RelocationSection': RelocationSection})
    links = relinker.links(a.trace)
    targets = list(csv.DictReader(a.targets_csv.open()))
    if len(targets) != 157:
        raise SystemExit('expected frozen 157 target list')
    rows = []
    for i, target in enumerate(targets, 1):
        name = target['target']
        directory = a.output / hashlib.sha256(name.encode()).hexdigest()[:12]
        directory.mkdir(exist_ok=True)
        original = a.root / a.cwd.lstrip('/') / name
        row = {'target': name, 'status': 'R0_UNVERIFIED'}
        argv = links.get(name)
        if argv is None or not original.is_file() or '-lgcc' not in argv:
            row['status'] = 'INPUT_MISSING'
        else:
            original_sha = sha(original)
            rc = relinker.invoke(a.root, a.cwd, directory, argv[1:], 'R0')
            r0 = directory / 'R0.elf'
            row.update(r0_returncode=rc, original_sha256=original_sha,
                       r0_sha256=sha(r0) if r0.is_file() else '')
            if rc != 0 or row['r0_sha256'] != original_sha:
                row['status'] = 'R0_MISMATCH'
            else:
                # Saved LLD argv expresses -Wl,-Bsymbolic-functions as one
                # linker token. Place it where the D6 link variant was inserted.
                at = argv.index('-lgcc')
                candidate = argv[1:at] + ['-Bsymbolic-functions'] + argv[at:]
                rc = relinker.invoke(a.root, a.cwd, directory, candidate, 'R1')
                r1 = directory / 'R1.elf'
                row['candidate_returncode'] = rc
                if rc != 0 or not r1.is_file():
                    row['status'] = 'CANDIDATE_LINK_FAIL'
                else:
                    x, y = reader.elf_record(r0), reader.elf_record(r1)
                    ix, iy = info(r0, elf_module), info(r1, elf_module)
                    row.update(status='AUDITED', candidate_sha256=sha(r1),
                               elf_bytes_r0=x['bytes'], elf_bytes_r1=y['bytes'],
                               load_bytes_r0=x['load_filesz_sum'], load_bytes_r1=y['load_filesz_sum'],
                               writable_reloc_pages_r0=ix['pages_all'], writable_reloc_pages_r1=iy['pages_all'],
                               eager_reloc_pages_r0=ix['pages_eager'], eager_reloc_pages_r1=iy['pages_eager'],
                               jump_slot_r0=ix['types'][22], jump_slot_r1=iy['types'][22],
                               glob_dat_r0=ix['types'][21], glob_dat_r1=iy['types'][21],
                               exported_symbols_equal=Counter(map(tuple, x['exported_symbols'])) == Counter(map(tuple, y['exported_symbols'])),
                               needed_equal=x['needed'] == y['needed'], soname_equal=x['soname'] == y['soname'],
                               security_equal=all(x[k] == y[k] for k in ('has_gnu_relro', 'has_exec_stack', 'has_wx_load', 'has_textrel', 'dynamic_flags')),
                               removed_own_symbolic_refs=';'.join(sorted(set(ix['own_symbolic_refs']) - set(iy['own_symbolic_refs']))))
                    for section in ix['sections']:
                        row[section + '_r0'] = ix['sections'][section]
                        row[section + '_r1'] = iy['sections'][section]
        rows.append(row)
        print(f'{i}/157 {row["status"]} {name}', flush=True)
        (a.output / 'progress.local.json').write_text(json.dumps(rows, indent=2) + '\n')
    fields = sorted({key for r in rows for key in r})
    with (a.output / 'paired.local.csv').open('w', newline='') as stream:
        writer = csv.DictWriter(stream, fieldnames=fields, lineterminator='\n')
        writer.writeheader()
        writer.writerows(rows)


if __name__ == '__main__':
    main()
