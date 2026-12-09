#!/usr/bin/env python3
"""Join pinned image, G0, source repodata and five selected build logs."""
import csv
import gzip
import hashlib
import json
import re
from pathlib import Path
import xml.etree.ElementTree as ET

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]
BASE = ROOT / 'experiments/quickbuild_image_validation/matched_baseline_1247737'
G0 = ROOT / 'experiments/system_runtime_memory_hotspots/g0/run_20261203_root'
UNIFIED_SOURCE = ROOT / 'experiments/thinlto_public_perf/inputs/metadata/toolchain-source-primary.xml.gz'
BASE_SOURCE = HERE / 'raw/source-metadata/base-primary.xml.gz'
OLD_ROOT = ROOT / 'experiments/thinlto_runtime_rpm/analysis/buildroot-nevra.txt'


def read_csv(path):
    with path.open(newline='') as f:
        return list(csv.DictReader(f))


def write_csv(path, fields, rows):
    with path.open('w', newline='') as f:
        w = csv.DictWriter(f, fieldnames=fields, extrasaction='ignore', lineterminator='\n')
        w.writeheader()
        w.writerows(rows)


inventory = {r['path']: r for r in read_csv(BASE / 'baseline-elf-inventory.csv')}
details = json.load(gzip.open(HERE / 'raw/needed-index.json.gz', 'rt'))
by_path = {r['path']: r for r in details}
files = set(json.loads((HERE / 'raw/rootfs-selected-paths.json').read_text())['paths'])
g0 = {r['path']: r for r in read_csv(HERE / 'raw/g0-selected.csv')}
g0_hashed = {r['path']: r for r in read_csv(G0 / 'elf-hotspots-top30.csv')}

paths = [
    ('HarfBuzz','/usr/lib/libharfbuzz.so.0.60822.0'),
    ('HarfBuzz','/usr/lib/libharfbuzz-subset.so.0.60822.0'),
    ('RE2','/usr/lib/libre2.so.11.0.0'),
    ('FFmpeg','/usr/lib/libavcodec.so.62.11.100'),
    ('FFmpeg','/usr/lib/libavformat.so.62.3.100'),
    ('FFmpeg','/usr/lib/libavutil.so.60.8.100'),
    ('GStreamer','/usr/lib/libgstreamer-1.0.so.0.2411.0'),
    ('GStreamer','/usr/lib/libgstbase-1.0.so.0.2411.0'),
    ('GStreamer','/usr/bin/gst-launch-1.0'),
    ('EFL','/usr/lib/libevas.so.1.25.1'),
    ('EFL','/usr/lib/libecore.so.1.25.1'),
    ('Dali','/usr/lib/libdali3-adaptor.so.3.0.0'),
    ('CoreCLR','/usr/share/dotnet/shared/Microsoft.NETCore.App/10.0.10/libcoreclr.so'),
    ('CoreCLR','/usr/share/dotnet/shared/Microsoft.NETCore.App/10.0.10/libclrjit.so'),
    ('SQLite-excluded','/usr/lib/libsqlite3.so.3.51.0'),
    ('GLib-excluded','/usr/lib/libgio-2.0.so.0.8000.5'),
    ('Chromium-excluded','/usr/share/chromium-efl/lib/libchromium-impl.so'),
]
rows = []
for component, path in paths:
    a = inventory.get(path, {})
    d = by_path.get(path, {})
    m = g0.get(path, {})
    h = g0_hashed.get(path, {})
    soname = d.get('soname')
    consumers = [r['path'] for r in details if soname and soname in r.get('needed', [])]
    rows.append(dict(component=component, path=path, installed_in_1247737=path in files,
                     package=a.get('package', 'UNKNOWN'), version=a.get('package_version','UNKNOWN'),
                     source_vcs=a.get('source','UNKNOWN'), elf_sha256=a.get('sha256','UNKNOWN'),
                     elf_bytes=a.get('size','UNKNOWN'), text_bytes=a.get('.text','UNKNOWN'),
                     soname=soname or 'NONE', direct_dt_needed_consumers=len(consumers),
                     g0_20261127_mapped=bool(m), g0_pss_kib=m.get('pss_kib_median','UNKNOWN'),
                     g0_code_rss_kib=m.get('code_rss_kib_median','UNKNOWN'),
                     g0_mapped_processes=m.get('mapped_processes_max','UNKNOWN'),
                     g0_device_hash_matches_1247737=(h.get('device_sha256')==a.get('sha256') if h and a else 'UNKNOWN')))
for component,path in [('HarfBuzz','/usr/bin/hb-shape'),('HarfBuzz','/usr/bin/hb-subset'),
                       ('FFmpeg','/usr/bin/ffmpeg'),('SQLite-excluded','/usr/bin/sqlite3')]:
    a=inventory.get(path,{})
    rows.append(dict(component=component,path=path,installed_in_1247737=path in files,
                     package=a.get('package','NONE'),version=a.get('package_version','NONE'),
                     source_vcs=a.get('source','NONE'),elf_sha256=a.get('sha256','NONE'),
                     elf_bytes=a.get('size','NONE'),text_bytes=a.get('.text','NONE'),
                     soname='NONE',direct_dt_needed_consumers=0,g0_20261127_mapped=False,
                     g0_pss_kib='UNKNOWN',g0_code_rss_kib='UNKNOWN',g0_mapped_processes='UNKNOWN',
                     g0_device_hash_matches_1247737='UNKNOWN'))
write_csv(HERE/'image-installation-and-g0.csv', list(rows[0]), rows)

consumer_rows=[]
for component,path in paths:
    soname=by_path.get(path,{}).get('soname')
    if soname:
        for r in details:
            if soname in r.get('needed',[]):
                consumer_rows.append(dict(component=component,provider_path=path,
                                          provider_soname=soname,consumer_path=r['path'],
                                          consumer_package=r.get('package','UNKNOWN')))
write_csv(HERE/'reverse-needed.csv', ['component','provider_path','provider_soname','consumer_path','consumer_package'], consumer_rows)

ns={'c':'http://linux.duke.edu/metadata/common'}
source_rows=[]
for repo, path, names in [('Unified',UNIFIED_SOURCE,{'chromium-efl','dali3-adaptor','coreclr','efl','gstreamer','glib2'}),
                          ('Base',BASE_SOURCE,{'sqlite'})]:
    root=ET.parse(gzip.open(path,'rb')).getroot()
    for pkg in root.findall('c:package',ns):
        name=pkg.findtext('c:name',default='',namespaces=ns)
        if name not in names: continue
        v=pkg.find('c:version',ns).attrib
        if name=='sqlite' and v['rel']!='1.17': continue
        source_rows.append(dict(repo=repo,name=name,version=v['ver']+'-'+v['rel'],
                                vcs=v.get('vcs','UNKNOWN'),
                                srpm=pkg.find('c:location',ns).attrib['href'],
                                official_srpm_sha256=pkg.find('c:checksum',ns).text,
                                source_repodata_sha256=hashlib.sha256(path.read_bytes()).hexdigest()))
write_csv(HERE/'source-rpm-evidence.csv',list(source_rows[0]),source_rows)

local={s.rsplit('.',1)[0] for s in OLD_ROOT.read_text().splitlines()}
log_rows=[]
dependency_rows=[]
for name in ['chromium-efl','dali-adaptor','gstreamer','efl','coreclr','sqlite']:
    p=HERE/'raw/buildlogs'/f'{name}.buildlog.txt.gz'
    lines=gzip.open(p,'rt',errors='replace').read().splitlines()
    nevr={m.group(3) for l in lines if (m:=re.search(r'\[(\d+)/(\d+)\] (?:keeping|cumulate) ([^\s]+)',l))}
    dependency_rows.extend(dict(job=name,nevr=n,present_in_old_local_root=n in local)
                           for n in sorted(nevr))
    log_rows.append(dict(job=name,buildlog_sha256=hashlib.sha256(p.read_bytes()).hexdigest(),
                         buildroot_nevr_count=len(nevr),local_old_root_exact_nevr_overlap=len(nevr&local),
                         clang_intent=any('CC=armv7l-tizen-linux-gnueabi-clang' in l for l in lines),
                         printed_lld_version=any('ld.lld 22.1.8' in l for l in lines),
                         printed_thinlto_request=any('-flto=thin' in l for l in lines),
                         printed_thinlto_disable=any('-fno-lto' in l for l in lines),
                         gn_use_thin_lto_true=any('use_thin_lto=true' in l for l in lines),
                         gn_lto_level_z=any('lto_level="z"' in l for l in lines)))
write_csv(HERE/'buildlog-evidence.csv',list(log_rows[0]),log_rows)
write_csv(HERE/'buildroot-dependencies.csv',list(dependency_rows[0]),dependency_rows)

selected = [
    dict(rank=1, source_package='gstreamer-1.24.11-42.src.rpm', focus='libgstreamer + libgstbase',
         product_use='media pipeline; 206 / 99 direct ELF consumers',
         benchmark='installed gst-launch-1.0, fixed local audio/video pipeline',
         cross_tu='Meson multi-library/plugin graph',
         first_gate='pin one core DSO and pipeline; restore matching 409-entry build root',
         status='CONDITIONAL_CANDIDATE'),
    dict(rank=2, source_package='efl-1.25.1-0.src.rpm', focus='libevas + libecore',
         product_use='UI/rendering; 64 / 84 direct ELF consumers',
         benchmark='installed elementary_test; deterministic UI workload not yet frozen',
         cross_tu='Meson multi-DSO C/C++ graph',
         first_gate='freeze UI oracle/frame workload; restore matching 286-entry build root',
         status='CONDITIONAL_CANDIDATE'),
    dict(rank=3, source_package='dali3-adaptor-3.0.0-1.src.rpm', focus='libdali3-adaptor',
         product_use='UI adaptor; 34 direct ELF consumers',
         benchmark='boot-animation/ISE path present; deterministic frame harness missing',
         cross_tu='CMake C++ adaptor/plugins',
         first_gate='component owner freezes frame/launch test; restore matching 459-entry build root',
         status='OWNER_GATED'),
    dict(rank=4, source_package='coreclr-10.0.10-0.src.rpm', focus='libcoreclr + libclrjit',
         product_use='.NET runtime/JIT; G0 exact ELF hashes, 3 mapped processes each',
         benchmark='installed corerun; managed fixed workload fixture missing',
         cross_tu='large CMake native runtime/JIT',
         first_gate='preserve public native archive contract and EHABI; owner builds controlled pair',
         status='OWNER_GATED'),
]
source_by_name={r['name']:r for r in source_rows}
log_by_name={r['job']:r for r in log_rows}
extra={
    'gstreamer-1.24.11-42.src.rpm': ('gstreamer','gstreamer','520 KiB / 2 PIDs, core DSO; hash UNKNOWN','206 core / 99 base','plugin ABI and full monorepo build'),
    'efl-1.25.1-0.src.rpm': ('efl','efl','evas 384 KiB / 2; ecore 224 KiB / 6; hashes UNKNOWN','64 evas / 84 ecore','UI and plugin behavior'),
    'dali3-adaptor-3.0.0-1.src.rpm': ('dali3-adaptor','dali-adaptor','1189 KiB / 4 PIDs; G0 hash differs','34 adaptor','C++ ABI, frame timing and G0 version drift'),
    'coreclr-10.0.10-0.src.rpm': ('coreclr','coreclr','coreclr 2546 KiB / 3; clrjit 1345 KiB / 3; both hashes match','dynamic host load, zero direct DT_NEEDED','public static archives, EHABI, runtime ABI'),
}
for row in selected:
    source_name,log_name,g0_evidence,consumer_evidence,risk=extra[row['source_package']]
    source=source_by_name[source_name]
    log=log_by_name[log_name]
    row.update(source_vcs=source['vcs'],official_srpm_sha256=source['official_srpm_sha256'],
               g0_20261127_evidence=g0_evidence,direct_consumer_evidence=consumer_evidence,
               buildroot_nevr_count=log['buildroot_nevr_count'],
               old_local_root_exact_overlap=log['local_old_root_exact_nevr_overlap'],risk=risk)
write_csv(HERE/'candidate-priority.csv',list(selected[0]),selected)

samples={}
sample=None
for line in (HERE/'raw/device-admission.txt').read_text().splitlines():
    if line.startswith('SAMPLE='):
        sample=int(line.partition('=')[2]);samples[sample]={}
    elif sample and re.match(r'^cpu[0-3] ',line):
        key,*fields=line.split()
        samples[sample][key]=[int(n) for n in fields]
cpu_rows=[]
for first,second in ((1,2),(2,3)):
    for cpu in ('cpu0','cpu1','cpu2','cpu3'):
        a=samples[first][cpu];b=samples[second][cpu]
        delta=[y-x for x,y in zip(a,b)]
        idle=delta[3]+delta[4]
        total=sum(delta)
        cpu_rows.append(dict(interval=f'{first}-{second}',cpu=cpu,total_jiffies=total,
                             idle_iowait_jiffies=idle,busy_percent=round(100*(total-idle)/total,2)))
write_csv(HERE/'admission-cpu.csv',list(cpu_rows[0]),cpu_rows)
