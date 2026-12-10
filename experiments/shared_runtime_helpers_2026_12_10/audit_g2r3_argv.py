#!/usr/bin/env python3
"""Audit G2r3 final Clang and LLD argv against the frozen Baseline trace."""
import argparse
import importlib.util
import json
from pathlib import Path


def load(path, name):
    spec = importlib.util.spec_from_file_location(name, path)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def one_shim_l(base, candidate):
    extra = [i for i, arg in enumerate(candidate) if arg.startswith('-L') and arg.endswith('/.gcc-shim')]
    if len(extra) != 1:
        return False, None
    at = extra[0]
    return candidate[:at] + candidate[at + 1:] == base, at


def main():
    p = argparse.ArgumentParser()
    p.add_argument('--baseline-trace', type=Path, required=True)
    p.add_argument('--candidate-trace', type=Path, required=True)
    p.add_argument('--argv-parser', type=Path, required=True)
    p.add_argument('--driver-parser', type=Path, required=True)
    p.add_argument('--output', type=Path, required=True)
    a = p.parse_args()
    parser = load(a.argv_parser, 'g2r3_lld_argv_reader')
    driver = load(a.driver_parser, 'g2r3_driver_argv_reader')
    bc, bl = parser.commands(a.baseline_trace)
    cc, cl = parser.commands(a.candidate_trace)
    # Meson configure probes use randomized temporary output names. Audit the
    # stable package targets, as the LLD and compile readers do above.
    bd = {k: v for k, v in driver.saved_drivers(a.baseline_trace).items()
          if k.startswith('subprojects/')}
    cd = {k: v for k, v in driver.saved_drivers(a.candidate_trace).items()
          if k.startswith('subprojects/')}
    shared_compiles = set(bc) & set(cc)
    shared_links = set(bl) & set(cl)
    shared_drivers = set(bd) & set(cd)
    link_match = {target: one_shim_l(bl[target], cl[target]) for target in shared_links}
    driver_match = {target: one_shim_l(bd[target], cd[target]) for target in shared_drivers}
    first_toolchain = lambda argv: next((i for i, token in enumerate(argv)
                                         if token.startswith('-L/usr/bin/../lib/gcc/')), None)
    before_toolchain = sum(ok and first_toolchain(cl[target]) is not None and at < first_toolchain(cl[target])
                           for target, (ok, at) in link_match.items())
    result = {
        'baseline_compiles': len(bc), 'candidate_compiles': len(cc),
        'compile_targets_match': set(bc) == set(cc),
        'compile_argv_exact': sum(bc[t] == cc[t] for t in shared_compiles),
        'baseline_lld_links': len(bl), 'candidate_lld_links': len(cl),
        'lld_target_set_match': set(bl) == set(cl),
        'lld_exact_one_shim_L': sum(ok for ok, _ in link_match.values()),
        'lld_shim_L_precedes_toolchain_L': before_toolchain,
        'baseline_driver_links': len(bd), 'candidate_driver_links': len(cd),
        'driver_target_set_match': set(bd) == set(cd),
        'driver_exact_one_shim_L': sum(ok for ok, _ in driver_match.values()),
        'compile_mismatch_examples': sorted(t for t in shared_compiles if bc[t] != cc[t])[:10],
        'lld_mismatch_examples': sorted(t for t, (ok, _) in link_match.items() if not ok)[:10],
        'driver_mismatch_examples': sorted(t for t, (ok, _) in driver_match.items() if not ok)[:10],
    }
    a.output.parent.mkdir(parents=True, exist_ok=True)
    a.output.write_text(json.dumps(result, indent=2) + '\n')
    print(json.dumps(result, indent=2))


if __name__ == '__main__':
    main()
