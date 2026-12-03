"""Recompute the published-input comparison matrix from frozen manifests."""
import hashlib
import json
import pathlib
import re
import xml.etree.ElementTree as ET

O = pathlib.Path(__file__).resolve().parents[1]
OLD = O.parents[1] / 'guarded_relr_image_validation' / '1245047' / 'raw'
paths = {
    'baseline': {'base': O/'raw/baseline-base-source-manifest.xml', 'unified': O/'raw/baseline-unified-source-manifest.xml',
                 'packages': O/'raw/baseline-images_tizen-headed-armv7l.packages', 'ks': O/'raw/baseline-images_tizen-headed-armv7l.ks',
                 'xml': O/'raw/baseline-images_tizen-headed-armv7l.xml'},
    'icf': {'base': O/'raw/icf-base-source-manifest.xml', 'unified': O/'raw/icf-unified-source-manifest.xml',
            'packages': O/'raw/icf-images_tizen-headed-armv7l.packages', 'ks': O/'raw/icf-images_tizen-headed-armv7l.ks',
            'xml': O/'raw/icf-images_tizen-headed-armv7l.xml'},
    'relr': {'base': OLD/'base-builddata_manifest_tizen-base-toolchain_20261201.012629_standard.xml',
             'unified': OLD/'candidate-builddata_manifest_tizen-unified-toolchain_20261201.090353_standard.xml',
             'packages': OLD/'candidate-images_standard_tizen-headed-armv7l_tizen-unified-toolchain_20261201.090353_tizen-headed-armv7l.packages',
             'ks': OLD/'candidate-images_standard_tizen-headed-armv7l_tizen-unified-toolchain_20261201.090353_tizen-headed-armv7l.ks',
             'xml': OLD/'candidate-images_standard_tizen-headed-armv7l_tizen-unified-toolchain_20261201.090353_tizen-headed-armv7l.xml'},
}

def sources(p):
    return {x.get('name'): x.get('revision') for x in ET.parse(p).getroot().iter('project')}

def packages(p):
    return {a: (b, c) for a, b, c in (line.split(maxsplit=2) for line in p.read_text().splitlines() if line.strip())}

def normalized(p):
    text = p.read_text()
    text = re.sub(r'tizen-(?:unified|base)-toolchain_\d{8}\.\d{6}', 'SNAPSHOT', text)
    text = re.sub(r'\b\d{8}\.\d{6}\b', 'SNAPSHOT_DATE', text)
    text = re.sub(r'\b[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}\b', 'UUID', text, flags=re.I)
    return text

data = {label: {'base': sources(p['base']), 'unified': sources(p['unified']),
                'packages': packages(p['packages'])} for label, p in paths.items()}
base = data['baseline']
result = {'project_counts': {'unified': len(base['unified']), 'base': len(base['base'])}, 'cases': {}}
for label, group in data.items():
    bdiff = {key: {'baseline': base['base'].get(key), 'candidate': group['base'].get(key)}
             for key in sorted(set(base['base']) | set(group['base'])) if base['base'].get(key) != group['base'].get(key)}
    udiff = {key: {'baseline': base['unified'].get(key), 'candidate': group['unified'].get(key)}
             for key in sorted(set(base['unified']) | set(group['unified'])) if base['unified'].get(key) != group['unified'].get(key)}
    pdiff = {key: {'baseline': base['packages'].get(key), 'candidate': group['packages'].get(key)}
             for key in sorted(set(base['packages']) | set(group['packages'])) if base['packages'].get(key) != group['packages'].get(key)}
    result['cases'][label] = {'base_source_differences': bdiff, 'unified_source_differences': udiff,
                              'rpm_manifest_entries': len(group['packages']), 'rpm_manifest_differences': pdiff,
                              'rpm_manifest_version_difference_count': sum(v['baseline'] and v['candidate'] and v['baseline'][0] != v['candidate'][0] for v in pdiff.values()),
                              'rpm_manifest_vcs_difference_count': sum(v['baseline'] and v['candidate'] and v['baseline'][1] != v['candidate'][1] for v in pdiff.values()),
                              'ks_normalized_equal_to_baseline': normalized(paths[label]['ks']) == normalized(paths['baseline']['ks']),
                              'xml_normalized_equal_to_baseline': normalized(paths[label]['xml']) == normalized(paths['baseline']['xml'])}
(O/'inputs-comparison.json').write_text(json.dumps(result, indent=2) + '\n')
print({label: {k: (len(v) if isinstance(v, dict) else v) for k, v in record.items()} for label, record in result['cases'].items()})
