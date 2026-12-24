"""Index public build logs and retain target-level and package-level flag evidence."""

from collections import defaultdict
from pathlib import PurePosixPath
import re

DRIVER = re.compile(r'(?:^|\s)(?P<driver>(?:[^\s;=]*/)?(?:[\w.+-]+-)?'
                    r'(?:clang(?:\+\+)?(?:-[\d.]+)?|gcc|g\+\+|cc|c\+\+|gfortran|'
                    r'ld(?:\.(?:lld|bfd|gold|mold))?|lld|mold))(?=\s)')
PROBE = re.compile(r'conftest|sanitycheck|CMakeScratch|CompilerId|TryCompile', re.I)
OUTPUT = re.compile(r'(?:^|\s)-o\s+["\']?([^\s;"\']+)')
COMPILE = re.compile(r'(?:^|\s)-c(?:\s|$)')
SOURCE = re.compile(r'\.(?:c|cc|cpp|cxx|C|c\+\+)(?:\s|$)')
LINKER = re.compile(r'\b(?:ld\.lld|ld\.bfd|ld\.gold|GNU ld(?:\.bfd)?|GNU gold|LLD|mold)\b', re.I)
ASSIGN = re.compile(r'^\s*\+\s+(?:export\s+)?LDFLAGS=(.+)$')
PREFIX = re.compile(r'^\[\s*\d+(?:\.\d+)?s\]\s*')
VENDOR = re.compile(r'(?:third_party/llvm-build/|clang_base_path\s*=|'
                    r'(?<!\w)rustc (?:--version|\S*\.rs)|'
                    r'--(?:clang|toolchain)-path=\S*(?:bundled|prebuilt))', re.I)
PIN = re.compile(r'--(?:with-gnu-ld|with-ld=\S+)|\b(?:LD|CMAKE_LINKER)='
                 r'[^\s]*(?:ld\.gold|ld\.bfd|ld\.lld)|-fuse-ld=(?:bfd|gold|lld|mold)')
PREBUILT = re.compile(r'pre[- ]?built|binary[- ]only|(?:install|cp|unzip).*\.(?:tpk|wgt)(?:\s|$)', re.I)
VERSION = re.compile(r'(?:LLD|ld\.lld|ld\.bfd|GNU ld|GNU gold|mold)\s+(?:version\s+)?([\d.]+)', re.I)


def normalize_dso(name):
    return re.sub(r'\.so(?:\.[0-9]+)+$', '.so', name)


def kind_of(line):
    low = line.lower()
    if 'ld.gold' in low or 'gnu gold' in low or '-fuse-ld=gold' in low:
        return 'gold'
    if 'ld.bfd' in low or re.search(r'\bgnu ld\b', low) or '-fuse-ld=bfd' in low:
        return 'GNU-ld'
    if 'ld.lld' in low or re.search(r'\blld\b', low):
        return 'LLD'
    if re.search(r'\bmold\b|metaware linker', low):
        return 'other-writer'
    return ''


def version_of(line):
    match = VERSION.search(line)
    return match[1].rstrip('.') if match else ''


def target_output(line):
    """Use the rightmost driver before -o, omitting compiler and configure probes."""
    output = OUTPUT.search(line)
    if not output:
        return None
    matches = list(DRIVER.finditer(line, endpos=output.start() + 1))
    if not matches:
        return None
    driver = matches[-1]
    command = line[driver.start('driver'):].split(' && ', 1)[0].split(' || ', 1)[0]
    if PROBE.search(output[1]) or PROBE.search(command):
        return None
    return driver['driver'], output[1], command


def parse(path, trace, relevant):
    original = trace['log_records'](path)
    result = dict(original=original, final=defaultdict(list), compiles=CounterLike(),
                  override=[], vendor=[], pins=[], prebuilt=[], setup=[], kernel=set(),
                  kernel_llvm=[], initial_ldflags=None, gn_lld=None, gn_links={})
    for line_no, line in trace['read_log'](path):
        body = PREFIX.sub('', line, count=1).strip()
        if not body:
            continue
        if len(result['vendor']) < 4 and VENDOR.search(body):
            result['vendor'].append((line_no, body[:360]))
        if len(result['pins']) < 6 and PIN.search(body):
            result['pins'].append((line_no, body[:360]))
        if len(result['prebuilt']) < 5 and PREBUILT.search(body):
            result['prebuilt'].append((line_no, body[:440]))
        if len(result['setup']) < 8 and re.search(
                r'checking (?:for (?:the )?ld\b|version of .*bin/ld|if the linker.*GNU ld)|'
                r'\bGNU ld \(GNU Binutils\)|(?:--with-gnu-ld|--with-ld=)', body):
            result['setup'].append((line_no, body[:440]))
        if len(result['kernel_llvm']) < 2 and 'LLVM=1' in body:
            result['kernel_llvm'].append((line_no, body[:400]))
        if re.search(r'\buse_lld\s*=\s*true\b', body):
            result['gn_lld'] = line_no
        if match := re.search(r'\]\s+(?:SOLINK(?:_MODULE)?|LINK)\s+(\S+)', body):
            name = PurePosixPath(match[1]).name
            if name in relevant:
                result['gn_links'][name] = line_no
        if 'LD [M]' in body:
            target = PurePosixPath(body.split('LD [M]', 1)[1].strip()).name
            result['kernel'].add((target, line_no))
        if match := ASSIGN.match(body):
            value = match[1]
            dropped = tuple(flag for flag in ('--gc-sections', '--as-needed', 'max-page-size=4096',
                                              '--hash-style=gnu', 'relro') if flag not in value)
            if dropped and len(result['override']) < 16:
                result['override'].append((line_no, body[:460], dropped))
            elif not dropped and result['initial_ldflags'] is None:
                result['initial_ldflags'] = line_no
        target = target_output(body)
        if not target:
            continue
        executable, out, command = target
        if COMPILE.search(command):
            if SOURCE.search(command):
                result['compiles'].observe(line_no, command)
            continue
        basename = PurePosixPath(out).name
        if basename not in relevant and normalize_dso(basename) not in relevant:
            continue
        if re.search(r'\s-(?:S|E|c)(?:\s|$)', command) or re.search(r'\s-flto-only\b', command):
            continue
        # Preserve whether the final invocation carries everything needed to
        # observe argv. A response file or shell expansion makes absence open.
        incomplete = bool(re.search(r'(?:^|\s)@\S|\$[\w{]|\.\.\.\s*$', command))
        explicitly_picked = kind_of(executable)
        if not explicitly_picked:
            ld_args = ' '.join(re.findall(r'--ld-path[= ]\S+|-fuse-ld=\S+', command))
            explicitly_picked = kind_of(ld_args)
        options = re.findall(r'(?:[\s,])(--(?:no-)?gc-sections)(?=[\s,]|$)', command)
        result['final'][basename].append(dict(line=line_no, command=command[:2800], complete=not incomplete,
                                              linker=explicitly_picked, driver=executable,
                                              gc_sections=bool(options and options[-1] == '--gc-sections')))
    return result


class CounterLike:
    """Compact count and first matching source line per flag."""
    def __init__(self):
        self.total = 0
        self.missing = defaultdict(int)
        self.refs = {}
        self.incomplete = 0

    def observe(self, line, command):
        self.total += 1
        if re.search(r'(?:^|\s)@\S|\$[\w{]|\.\.\.\s*$', command):
            self.incomplete += 1
            return
        for flag in ('function_sections', 'data_sections'):
            name = flag.replace('_', '-')
            switches = re.findall(fr'(?:^|\s)(-f(?:no-)?{name})(?=\s|$)', command)
            if not switches or switches[-1] != '-f' + name:
                self.missing[flag] += 1
                self.refs.setdefault(flag, (line, command[:1000]))


def final_for(row, log):
    name = PurePosixPath(row['path']).name
    finals = log['final'].get(name, ())
    if not finals and name in log['original'][2]:
        finals = log['final'].get(normalize_dso(name), ())
    return finals


def ref(url, number):
    return url + '#L' + str(number) if url else ''


def identify(row, log, trace, url):
    finals = final_for(row, log)
    tags = {entry['linker'] for entry in finals if entry['linker']}
    if len(tags) == 1:
        tag, = tags
        line = next(item for item in reversed(finals) if item['linker'] == tag)
        meson = log['original'][0]
        version = next((item[1] for item in meson
                        if kind_of(item[0]) == tag and item[1]), '')
        return tag, version, ref(url, line['line']), 'final-command'
    if len(tags) > 1:
        return '', '', '', ''
    matched = trace['actual_target'](row, log['original'])
    if matched:
        _, description, numbers, _ = matched
        tag = kind_of(description)
        if tag:
            return tag, version_of(description), ';'.join(ref(url, n) for n in numbers), 'final-target'
    name = PurePosixPath(row['path']).name
    if row['type'] == 'kernel-module' and log['kernel_llvm']:
        for target, number in sorted(log['kernel']):
            if target == name:
                return ('LLD', '', ref(url, number) + ';' + ref(url, log['kernel_llvm'][0][0]),
                        'Kbuild-final-target')
    # Bind GNU ld configuration to the shipped target's recorded compiler
    # link. A compiler name by itself does not identify the final linker.
    if row['source_package'] in {'glibc', 'gcc', 'hdf5'} and finals and log['setup']:
        linker = next(((n, line) for n, line in log['setup'] if re.search(
            r'checking version of .*bin/ld|if the linker.*GNU ld.*yes|GNU ld \(GNU Binutils\)', line)), None)
        if linker and any(re.search(r'gcc|g\+\+|gfortran', item['driver']) for item in finals):
            ld_version = re.search(r'bin/ld\.\.\. ([\d.]+), ok', linker[1])
            return ('GNU-ld', ld_version[1] if ld_version else version_of(linker[1]),
                    ref(url, linker[0]) + ';' + ref(url, finals[-1]['line']),
                    'final-command+configure')
    return '', '', '', ''
