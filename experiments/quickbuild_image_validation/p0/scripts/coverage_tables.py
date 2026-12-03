"""Produce coverage tables without treating ELF shape as linker-argv proof."""
import csv
import pathlib

O = pathlib.Path(__file__).resolve().parents[1]
for label in ('icf', 'relr'):
    with (O / f'{label}-elf-pairs.csv').open(newline='') as inp:
        pairs = list(csv.DictReader(inp))
    rows = []
    for p in pairs:
        common = {'path': p['path'], 'rpm': p['package'], 'pair_status': p['pair_status'],
                  'baseline_sha256': p['baseline_sha256'], 'candidate_sha256': p['candidate_sha256'],
                  'delta_elf_bytes': p['delta_elf_bytes'], 'delta_text_bytes': p['delta_text'],
                  'delta_dynamic_relocation_bytes': p['delta_dynamic_relocation_bytes'],
                  'guard_eligibility': 'UNKNOWN_FINAL_LINK_INPUTS',
                  'actual_linker_process_hash': 'UNKNOWN_NOT_IN_BUILD_LOG'}
        if label == 'relr':
            common.update(baseline_relr=p['baseline_relr'], candidate_relr=p['candidate_relr'],
                          baseline_ordinary_relative=p['baseline_ordinary_relative'],
                          candidate_ordinary_relative=p['candidate_ordinary_relative'],
                          candidate_decoded_relr_targets=p['candidate_decoded_relr_targets'],
                          count_conserved=str(int(p['baseline_ordinary_relative']) + int(p['baseline_decoded_relr_targets']) ==
                                              int(p['candidate_ordinary_relative']) + int(p['candidate_decoded_relr_targets'])))
        else:
            common.update(text_shrink_observed=str(int(p['delta_text']) < 0),
                          direct_folding_proof='PASS_DEBUG_SYMBOL_ADDRESS' if p['path'] == '/usr/lib/lwe/common/liblightweight-web-engine.common-impl.so' else 'NOT_VERIFIED')
        rows.append(common)
    with (O / f'{label}-coverage.csv').open('w', newline='') as out:
        writer = csv.DictWriter(out, fieldnames=list(rows[0]))
        writer.writeheader()
        writer.writerows(rows)
