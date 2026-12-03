#!/usr/bin/env python3
"""Compare rootless regenerated commands with prior verified GBS graph."""
import hashlib
import json
from pathlib import Path

E = Path(__file__).resolve().parent
W = E.parents[1]
old = W / 'experiments/relr_expansion/lwe/GBS-ROOT/local/BUILD-ROOTS/scratch.armv7l.0/home/abuild/rpmbuild/BUILD/lightweight-web-engine-1.5.11/out_tizen/build_29810086/unified_common/release/build.ninja'
new = E / 'rootless/baseline/build.ninja'
assert new.is_file()


def block(path, prefix):
    text = path.read_text()
    i = text.index(prefix)
    return text[i:text.find('\nbuild ', i + 1)]


def property_value(text, key):
    return next(line.removeprefix('  ' + key + ' = ') for line in text.splitlines() if line.startswith('  ' + key + ' = '))


compile_prefix = 'build CMakeFiles/starfish_object_library.dir/src/Starfish.cpp.obj:'
link_prefix = 'build lib/liblightweight-web-engine.common-impl.so:'
a, b = (block(p, compile_prefix) for p in (old, new))
c, d = (block(p, link_prefix) for p in (old, new))
old_link = property_value(c, 'LINK_FLAGS')
new_link = property_value(d, 'LINK_FLAGS')
result = {
    'prior_graph_sha256': hashlib.sha256(old.read_bytes()).hexdigest(),
    'reconstructed_graph_sha256': hashlib.sha256(new.read_bytes()).hexdigest(),
    'target_compile_flags_equal': property_value(a, 'FLAGS') == property_value(b, 'FLAGS'),
    'target_compile_defines_equal': property_value(a, 'DEFINES') == property_value(b, 'DEFINES'),
    'target_compile_includes_equal': property_value(a, 'INCLUDES') == property_value(b, 'INCLUDES'),
    'link_flags_equal_after_removing_prior_relr': [x for x in old_link.split() if x != '-Wl,-z,pack-relative-relocs'] == new_link.split(),
    'link_libraries_equal': property_value(c, 'LINK_LIBRARIES') == property_value(d, 'LINK_LIBRARIES'),
    'link_paths_equal': property_value(c, 'LINK_PATH') == property_value(d, 'LINK_PATH'),
    'prior_link_flags': old_link,
    'reconstructed_link_flags': new_link,
}
(E / 'rootless/prior-build-graph-identity.json').write_text(json.dumps(result, indent=2) + '\n')
print(json.dumps({k: v for k, v in result.items() if not k.endswith('_flags')}, indent=2))
raise SystemExit(0 if all(result[k] for k in (
    'target_compile_flags_equal', 'target_compile_defines_equal',
    'target_compile_includes_equal', 'link_flags_equal_after_removing_prior_relr',
    'link_libraries_equal', 'link_paths_equal')) else 1)
