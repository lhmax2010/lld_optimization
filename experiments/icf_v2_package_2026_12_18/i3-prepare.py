#!/usr/bin/env python3
"""Prepare the six detached I-3 commits and record their exact path boundary."""
import argparse
import hashlib
import json
from pathlib import Path
import subprocess

HERE = Path(__file__).resolve().parent
PATCHES = HERE.parent.parent/'patches'
START = '96bcbbe63379f1cb45e1c08f3ff7aa98abcb6a90'
SERIES = (
    ('03a-tizen-default-icf-pin-layout-tests.patch', 'Pin ICF off in two ARM layout tests', (
        'arm-bl-v6.s and arm-thunk-multipass-plt.s use symbol-less filler sections',
        'to force branch thunks. Default Safe ICF folds the identical filler and',
        'changes the expected layout. Pin those links to --icf=none.')),
    ('04-ehabi-icf-correctness.patch', 'Keep ARM sections with different EHABI unwind data apart in ICF', (
        'ICF skips SHF_LINK_ORDER .ARM.exidx, so only the surviving unwind entry',
        'is kept and a folded function can inherit CANTUNWIND or a different personality.',
        'Compare inline and CANTUNWIND descriptors and their personality.',
        'Keep sections referencing .ARM.extab unique.')),
    ('04a-ehabi-icf-exidx-prerequisite.patch', 'Require EHABI entries to describe the section start', (
        'Require a zero code symbol value and a zero implicit addend on the',
        'first R_ARM_PREL31. An entry starting inside a section describes',
        'a different range.')),
    ('05-ehabi-icf-v2.patch', 'Fold ARM sections with identical .ARM.extab data', (
        'Allow folding when the extab bytes and each relocation offset, type,',
        'target, and implicit addend are identical. Keep unknown encodings unique.')),
    ('05a-ehabi-icf-v2-narrowing-fix.patch', 'Avoid narrowing r_offset in the EHABI ICF signature', (
        'Make the uint32_t conversion in the signature explicit to avoid the',
        'host Clang narrowing error in the ELF64 template instantiation.')),
    ('05b-ehabi-icf-v2-negative-lit.patch', 'Add negative EHABI ICF test', (
        'Check that differences in type, personality, LSDA, offset, or relocation',
        'keep functions separate under both --icf=safe and --icf=all.')),
)


def git(directory, *args):
    return subprocess.check_output(['git','-C',directory,*args],text=True)


def main():
    p=argparse.ArgumentParser(description=__doc__)
    for name in ('bare','scratch','output'):
        p.add_argument('--'+name,type=Path,required=True)
    a=p.parse_args()
    if git(a.bare,'rev-parse','FETCH_HEAD').strip()!=START:
        raise ValueError('fresh Gerrit head does not match the authorized start')
    git(a.bare,'var','GIT_AUTHOR_IDENT')
    git(a.bare,'var','GIT_COMMITTER_IDENT')
    a.scratch.mkdir()
    work=a.scratch/'source'
    git(a.bare,'worktree','add','--detach',str(work.resolve()),START)
    permitted, commits = set(), []
    base=START
    for file,title,body in SERIES:
        patch=PATCHES/file
        paths={line.split('\t',2)[-1] for line in git(work,'apply','--numstat',patch).splitlines()}
        if not paths or any(x!='lld/ELF/ICF.cpp' and not x.startswith('lld/test/ELF/') for x in paths):
            raise ValueError(f'unexpected patch boundary: {file}')
        git(work,'apply','--index',patch)
        if set(git(work,'diff','--cached','--name-only').splitlines())!=paths:
            raise ValueError(f'index differs from patch boundary: {file}')
        permitted.update(paths)
        title='[LLD Optimization] '+title
        message=a.scratch/'commit-message.txt'
        message.write_text(title+'\n\n'+'\n'.join(body)+'\n')
        git(work,'commit','-F',message.resolve())
        head=git(work,'rev-parse','HEAD').strip()
        if git(work,'rev-parse','HEAD^').strip()!=base:
            raise ValueError('commit is outside the authorized linear series')
        commits.append(dict(patch=file,patch_sha256=hashlib.sha256(patch.read_bytes()).hexdigest(),
                            parent=base,commit=head,subject=title))
        base=head
    git(work,'diff','--check',f'{START}..HEAD')
    got=set(git(work,'diff','--name-only',f'{START}..HEAD').splitlines())
    if got!=permitted or git(work,'status','--porcelain'):
        raise ValueError('worktree or final changed-path list is unexpected')
    (a.output/'i3-diff-stat.txt').write_text(git(work,'diff','--stat',f'{START}..HEAD'))
    result=dict(initial_head=START,local_head=base,commits=commits,paths=sorted(got),boundary='PASS')
    (a.output/'i3-commits.json').write_text(json.dumps(result,indent=2)+'\n')
    print(json.dumps({k:result[k] for k in ('initial_head','local_head','boundary')},sort_keys=True))


if __name__=='__main__':
    main()
