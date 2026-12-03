"""One-shot read-only check of the parent Base QuickBuild and published identity."""
import datetime
import json
import pathlib
import re
import requests
import xml.etree.ElementTree as ET
from bs4 import BeautifulSoup

O = pathlib.Path(__file__).resolve().parent
ID = 1247057
PARENT = '2c661e1c3976c8108987e05049af5cafd665a18d'
BASE = 'https://download.tizen.org/snapshots/TIZEN/Tizen/Tizen-Base-Toolchain/'
response = requests.get(f'https://quickbuild.tizen.org/build/{ID}/overview', timeout=25)
response.raise_for_status()
soup = BeautifulSoup(response.text, 'html.parser')
title = soup.title.get_text(' ', strip=True)
match = re.search(r'TIZEN_Tizen_Tizen-Base-Toolchain_RBS_TRIGGER_(\d{8}\.\d{6})', title)
if not match:
    raise ValueError('Unexpected QuickBuild identity')
snapshot = f'tizen-base-toolchain_{match.group(1)}'
text = soup.get_text(' ', strip=True)
match_status = re.search(rf'Link Summary Id Status Begin Date Duration Triggered By.*?{ID} (Running|Successful|Failed|Queued|Cancelled)\b', text)
status = match_status.group(1) if match_status else 'UNKNOWN'
record = {'build_id': ID, 'url': f'https://quickbuild.tizen.org/build/{ID}',
          'snapshot': snapshot, 'status': status,
          'checked_utc': datetime.datetime.now(datetime.timezone.utc).isoformat()}
previous_path = O / 'base-build-status.json'
if previous_path.exists():
    previous = json.loads(previous_path.read_text())
    if previous.get('build_id') == ID and 'variables' in previous:
        record['variables'] = previous['variables']
if status == 'Successful':
    root = BASE + snapshot + '/'
    manifest_url = root + f'builddata/manifest/{snapshot}_standard.xml'
    manifest = requests.get(manifest_url, timeout=30)
    manifest.raise_for_status()
    source = {p.get('name'): p.get('revision') for p in ET.fromstring(manifest.content).iter('project')}
    record.update(llvm_vcs=source.get('platform/upstream/llvm'),
                  project_count=len(source), manifest_url=manifest_url,
                  parent_vcs_matches=source.get('platform/upstream/llvm') == PARENT)
    build = requests.get(root + 'build.xml', timeout=30)
    build.raise_for_status()
    tree = ET.fromstring(build.content)
    record['base_id'] = tree.findtext('base_id')
    record['ready_for_unified_precheck'] = bool(record['parent_vcs_matches'] and
        record['base_id'] == 'tizen-base-toolchain_20261030.061318')
previous_path.write_text(json.dumps(record, indent=2) + '\n')
print(json.dumps(record, indent=2))
