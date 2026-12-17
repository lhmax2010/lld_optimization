#!/usr/bin/env python3
"""Gate D-13a on installed package identity, tool hashes, and saved argv."""
import argparse
from collections import Counter
import csv
import json
from pathlib import Path
import re
import shlex

from audit_d10_partial_argv import read
from d11_verify import HERE, norm, run, sha
from d13a_local_repos import CONFIG_SHA, FIELDS, RPM_QUERY

REL_ROOT = Path('GBS-ROOT/local/BUILD-ROOTS/scratch.armv7l.0')


def driver_link_commands(path):
    commands = Counter()
    driver = re.compile(r'^\[\s*\d+s\]\s+(/bin/armv7l-tizen-linux-gnueabi-clang(?:\+\+)?\s.*)$')
    for line in path.open(errors='replace'):
        match = driver.match(line)
        if not match:
            continue
        argv = tuple(shlex.split(match[1]))
        if '-o' in argv and '-c' not in argv and (
                '-shared' in argv or re.fullmatch(r'grpc_\w+_plugin', argv[argv.index('-o') + 1])):
            commands[argv] += 1
    return commands


def main():
    p = argparse.ArgumentParser()
    for name in ('candidate', 'd11-logs', 'frozen', 'manifest', 'build-summary', 'output'):
        p.add_argument('--' + name, type=Path, required=True)
    a = p.parse_args()
    root = a.candidate / REL_ROOT
    expected = list(csv.DictReader(a.manifest.open()))
    installed = Counter(run('rpm', '--root', str(root), '--dbpath', '/var/lib/rpm',
                            '-qa', '--qf', RPM_QUERY).splitlines())
    expected_set = Counter('|'.join(row[key] for key in FIELDS) for row in expected)
    local_rpms = list(a.frozen.glob('*/*.rpm'))
    hashed = sum(sha(a.frozen / row['local_file']) == row['sha256'] for row in expected)
    digest_query = RPM_QUERY.rstrip() + '|%{SHA1HEADER}|%{PAYLOADDIGEST}\n'
    rpm_files = [str(a.frozen / row['local_file']) for row in expected]
    source_digests = Counter(run('rpm', '-qp', '--qf', digest_query, *rpm_files).splitlines())
    installed_digests = Counter(run('rpm', '--root', str(root), '--dbpath', '/var/lib/rpm',
                                    '-qa', '--qf', digest_query).splitlines())
    digest_matches = (source_digests & installed_digests).total()
    valid_digests = all(re.search(r'\|[0-9a-f]{40}\|[0-9a-f]{64}$', line)
                        for line in source_digests)

    saved = json.loads((HERE / 'd11-candidate-build-summary.json').read_text())
    current = json.loads(a.build_summary.read_text())
    tools = {key: current['tool_hashes'].get(key) == value
             for key, value in saved['tool_hashes'].items()}
    trace = [a.d11_logs / 'execve.log', a.candidate / 'logs/execve.log']
    bc, bl, bbad = read(trace[0])
    cc, cl, cbad = read(trace[1])

    def response(argv):
        return any(re.fullmatch(r'@/tmp/response-[a-f0-9]+\.txt', arg) for arg in argv)

    direct = [Counter({argv:n for argv,n in record.items() if not response(argv)}) for record in (bl, cl)]
    rsp = [Counter({tuple(re.sub(r'^@/tmp/response-[a-f0-9]+\.txt$', '@TEMP', arg) for arg in argv):n
                    for argv,n in record.items() if response(argv)}) for record in (bl, cl)]
    drivers = [driver_link_commands(x / 'build.log') for x in (a.d11_logs, a.candidate/'logs')]
    map_path = a.candidate / 'source-repo/packaging/d10-allowlist.map'
    map_matches = sha(map_path) == json.loads((HERE/'d13-preflight-summary.json').read_text())['map_sha256']
    source_files = sorted((a.candidate / 'source-repo/packaging').iterdir())
    saved_sources = a.candidate.parents[1] / 'grpc-d11-2026-12-11/candidate/source-repo/packaging'
    source_identity = [x.name for x in source_files if x.name != map_path.name and sha(x) == sha(saved_sources / x.name)]
    strict_deps = (installed == expected_set and valid_digests and
                   len(local_rpms) == hashed == digest_matches == len(expected) == 159)
    direct_ok = norm(direct[0]) == norm(direct[1])
    compile_ok = norm(bc) == norm(cc) and bc.total() == cc.total() == 1848
    driver_ok = norm(drivers[0]) == norm(drivers[1]) and drivers[0].total() == drivers[1].total() == 31
    result = dict(
        deps_pass=strict_deps, installed_count=installed.total(),
        installed_nevra_matches=(installed & expected_set).total(), local_rpm_sha_matches=hashed,
        installed_header_and_payload_digest_matches=digest_matches,
        project_config_matches=sha(a.frozen / 'frozen_project.conf') == CONFIG_SHA,
        tool_matches=tools, tool_gate=len(tools) == 3 and all(tools.values()),
        argv_gate=compile_ok and direct_ok and rsp[0] == rsp[1] and driver_ok and
            not (bbad + cbad) and map_matches and len(source_identity) == 6,
        compile_matches=compile_ok, exact_compile_argv=bc == cc,
        compile_count=[bc.total(), cc.total()], direct_links_match=direct_ok,
        direct_link_count=[x.total() for x in direct],
        links_using_temporary_response=[x.total() for x in rsp],
        response_command_skeleton_match=rsp[0] == rsp[1],
        verbose_final_driver_links_match=driver_ok, verbose_final_driver_links=[x.total() for x in drivers],
        approved_map_matches=map_matches, unchanged_packaging_inputs=source_identity)
    a.output.write_text(json.dumps(result, indent=2, sort_keys=True) + '\n')
    print(json.dumps(result, sort_keys=True))


if __name__ == '__main__':
    main()
