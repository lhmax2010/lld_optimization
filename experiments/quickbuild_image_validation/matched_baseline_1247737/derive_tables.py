#!/usr/bin/env python3
"""Create bounded paired summaries and G0 exposure without rerunning image scans."""
import csv
import gzip
import json
from pathlib import Path

H=Path(__file__).resolve().parent;W=H.parents[2]
G=W/'experiments/system_runtime_memory_hotspots/g0/run_20261203_root'
def rows(path):
    with path.open(newline='') as f:return list(csv.DictReader(f))
def write(path, data):
    if not data:return
    with path.open('w',newline='') as f:
        w=csv.DictWriter(f,list(data[0]));w.writeheader();w.writerows(data)
def main():
    full={}
    for label in ('icf','relr'):
        a=rows(H/f'{label}-elf-pairs.csv')
        for x in a:
            x['delta_elf_bytes']=int(x['delta_elf_bytes'])
            x['delta_text']=int(x['delta_text'])
            x['delta_datarelro']=int(x['delta_datarelro'])
            x['delta_dynamic_relocation_bytes']=int(x['delta_dynamic_relocation_bytes'])
        full[label]={x['path']:x for x in a}
        changed=[x for x in a if x['same_elf_hash']=='False']
        ranked=sorted(changed,key=lambda x:x['delta_elf_bytes'])
        write(H/f'{label}-top30-elf-decreases.csv',ranked[:30])
        write(H/f'{label}-top30-elf-increases.csv',ranked[-30:][::-1])
    g=[]
    for x in rows(G/'elf-hotspots-top30.csv'):
        path=x['path'];r=full['relr'].get(path);i=full['icf'].get(path)
        if not r or not i:continue
        g.append(dict(path=path,device_pss_kib=x['pss_kib_median'],device_code_rss_kib=x['code_rss_kib_median'],
                      mapped_processes=x['mapped_processes_max'],device_sha256=x['device_sha256'],
                      device_matches_new_baseline=x['device_sha256']==r['baseline_sha256'],
                      device_matches_relr=x['device_sha256']==r['candidate_sha256'],
                      device_matches_icf=x['device_sha256']==i['candidate_sha256'],
                      relr_elf_delta_bytes=r['delta_elf_bytes'],relr_table_delta_bytes=r['delta_dynamic_relocation_bytes'],
                      icf_text_delta_bytes=i['delta_text'],icf_datarelro_delta_bytes=i['delta_datarelro'],
                      interpretation='G0_CURRENT_IMAGE_ONLY; no measured A/B effect'))
    write(H/'g0-exposure-top30.csv',g)
    relr=list(full['relr'].values()); icf=list(full['icf'].values())
    gained=[x for x in relr if x['baseline_relr']=='False' and x['candidate_relr']=='True']
    drift=[x for x in relr if x['same_elf_hash']=='False' and x not in gained]
    summary=dict(relr_new_elf_count=len(gained),relr_new_elf_delta_bytes=sum(x['delta_elf_bytes'] for x in gained),
                 relr_new_elf_table_delta_bytes=sum(x['delta_dynamic_relocation_bytes'] for x in gained),
                 relr_changed_without_new_relr_count=len(drift),relr_changed_without_new_relr_delta_bytes=sum(x['delta_elf_bytes'] for x in drift),
                 relr_changed_without_new_relr_paths=[x['path'] for x in drift],
                 icf_changed_elf_count=sum(x['same_elf_hash']=='False' for x in icf),
                 icf_text_reduced_elf_count=sum(x['delta_text']<0 for x in icf),
                 icf_text_increased_elf_count=sum(x['delta_text']>0 for x in icf),
                 g0_top30_paired=len(g))
    (H/'derived-summary.json').write_text(json.dumps(summary,indent=2)+'\n')
    print(json.dumps(summary,indent=2))
if __name__=='__main__':main()
