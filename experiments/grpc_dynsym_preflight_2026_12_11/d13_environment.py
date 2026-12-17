#!/usr/bin/env python3
"""Read D-12's saved CMake and current namespace evidence without mounting."""
import argparse
import csv
from pathlib import Path, PurePosixPath
import re
import shlex
import stat


def in_root(root, path):
    """Check an absolute guest path, resolving guest rather than host links."""
    todo = list(PurePosixPath(path).parts[1:])
    done = []
    hops = 0
    while todo:
        word = todo.pop(0)
        if word == '..':
            done = done[:-1]
            continue
        full = root.joinpath(*done, word)
        try:
            metadata = full.lstat()
        except (FileNotFoundError, NotADirectoryError):
            return 'NO', '/' + '/'.join([*done, word])
        except OSError:
            return 'UNKNOWN', ''
        if stat.S_ISLNK(metadata.st_mode):
            hops += 1
            if hops > 40:
                return 'UNKNOWN', ''
            target = full.readlink()
            if target.is_absolute():
                done = []
            todo = list(target.parts[1:] if target.is_absolute() else target.parts) + todo
        else:
            done.append(word)
    return 'YES', '/' + '/'.join(done)


def main():
    p = argparse.ArgumentParser()
    p.add_argument('--root', type=Path, required=True)
    p.add_argument('--cmake', type=Path, required=True)
    p.add_argument('--output', type=Path, required=True)
    a = p.parse_args()
    rows = []
    def add(check, path, status, note):
        rows.append(dict(check=check, path=path, status=status, note=note))

    contents = a.cmake.read_text().splitlines()
    commands = {}
    for i, message in enumerate(contents):
        if 'Error running link command:' not in message:
            continue
        line = contents[i - 1].strip() if i else ''
        argv = shlex.split(line)
        if (argv and argv[0].startswith('/') and '-o' in argv and '-c' not in argv
                and any('testCCompiler.c.o' in x for x in argv)):
            commands[tuple(argv)] = i
    if len(commands) == 1:
        argv = next(iter(commands))
        state, resolved = in_root(a.root, argv[0])
        add('failing CMake test argv[0]', argv[0], state,
            f'CMakeConfigureLog.yaml line {commands[argv]}. Guest resolution {resolved or "UNKNOWN"}')
    else:
        add('failing CMake test argv[0]', 'UNKNOWN', 'UNKNOWN', 'No unique command found')

    arm = Path('/proc/sys/fs/binfmt_misc/arm')
    try:
        fields = arm.read_text()
    except OSError:
        fields = ''
    interpreter = re.search(r'^interpreter (\S+)', fields, re.M)
    flags = re.search(r'^flags:\s*(\S*)', fields, re.M)
    if interpreter:
        path = interpreter[1]
        state, resolved = in_root(a.root, path)
        add('host ARM binfmt interpreter in guest', path, state,
            f'Host flags {flags[1] if flags else "UNKNOWN"}. Guest resolution {resolved or "UNKNOWN"}')
    else:
        add('host ARM binfmt interpreter in guest', 'UNKNOWN', 'UNKNOWN', 'ARM entry unavailable')
    mountpoints = {line.split()[4] for line in Path('/proc/self/mountinfo').read_text().splitlines()}
    for name in ('proc', 'dev'):
        current = str(a.root.resolve() / name) in mountpoints
        add(f'guest /{name} mount in current namespace', '/' + name, 'YES' if current else 'NO',
            'The failed build mount namespace has exited. Its mount state is UNKNOWN.')
    add('exact path responsible for failed exec', 'UNKNOWN', 'UNKNOWN',
        'CMake reported ENOENT without a pathname. Host binfmt and current mount state do not prove job-time state.')
    with a.output.open('w', newline='') as stream:
        writer = csv.DictWriter(stream, fieldnames=list(rows[0]), lineterminator='\n')
        writer.writeheader()
        writer.writerows(rows)
    for row in rows:
        print(row['check'], row['status'], row['path'], row['note'], sep=' | ')


if __name__ == '__main__':
    main()
