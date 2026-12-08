"""Record the actual normal link inside the GBS worker."""
from collections import Counter
import hashlib
import json
import os
from pathlib import Path
import shutil
import subprocess
import sys


def sha(path):
    with open(path, "rb") as stream:
        h = hashlib.sha256()
        for data in iter(lambda: stream.read(1024 * 1024), b""):
            h.update(data)
        return h.hexdigest()


def put(path, value):
    Path(path).write_text(json.dumps(value, indent=2, sort_keys=True) + "\n")


def role(path):
    base = Path(path).name
    if base.startswith((".tmp_", ".btf.")) or base in ("version-timestamp.o", ".vmlinux.export.o"):
        return "generated"
    return "compiled"


def insert(path):
    source = path.read_text()
    anchor = '\t${ld} ${ldflags} -o ${output}'
    if source.count(anchor) != 1:
        raise ValueError("unexpected link-vmlinux.sh invocation")
    hook = r'''
k1_record_ld()
{
    if [ -n "${K1_LINK_LOG_DIR:-}" ]; then
        python3 "$K1_RECORD" "$K1_LINK_LOG_DIR" "$@" || exit 1
    fi
    "$@"
}
'''
    first = "vmlinux_link()"
    if source.count(first) != 1:
        raise ValueError("unexpected link-vmlinux.sh function")
    source = source.replace(first, hook + "\n" + first).replace(anchor, '\tk1_record_ld ${ld} ${ldflags} -o ${output}')
    path.write_text(source)


def input_files(argv):
    paths = []
    skip = False
    for value in argv[1:]:
        if skip:
            skip = False
            continue
        if value == "-o":
            skip = True
        elif value.startswith("@"):
            raise ValueError("unexpected response file in locked Kbuild link")
        elif not value.startswith("-") and value.endswith((".a", ".o")):
            paths.append(value)
    if not paths:
        raise ValueError("link evidence does not identify actual objects")
    return paths


def archive_rows(archive, ar, cwd):
    with archive.open("rb") as reader:
        magic = reader.read(8)
    labels = subprocess.check_output([ar, "t", archive.name], cwd=archive.parent, text=True).splitlines()
    if magic not in (b"!<thin>\n", b"!<arch>\n"):
        raise ValueError(f"unknown archive {archive}")
    if magic == b"!<arch>\n" and any(count != 1 for count in Counter(labels).values()):
        raise ValueError(f"ambiguous regular archive member {archive}")
    for label in labels:
        if magic == b"!<thin>\n":
            member = (archive.parent / label).resolve(strict=True)
            if not member.is_relative_to(cwd) or member.suffix != ".o":
                raise ValueError(f"unexpected thin archive member {archive}: {member}")
            name = str(member.relative_to(cwd))
            cmd = member.with_name("." + member.name + ".cmd")
            yield {"member": name, "sha256": sha(member),
                   "cmd_sha256": sha(cmd) if cmd.is_file() else None}
        else:
            data = subprocess.check_output([ar, "p", archive.name, label], cwd=archive.parent)
            yield {"member": label, "sha256": hashlib.sha256(data).hexdigest(), "cmd_sha256": None}


def record(directory, argv):
    base = Path.cwd().resolve()
    output = argv[argv.index("-o")+1]
    if Path(output).name != output:
        raise ValueError("unexpected Kbuild output path")
    if sha(shutil.which(argv[0])) != os.environ["K1_LD_SHA"]:
        raise ValueError("invoked Kbuild LD differs from the pinned linker")
    scripts = [arg.split("=", 1)[1] for arg in argv if arg.startswith("--script=")]
    if len(scripts) != 1:
        raise ValueError("no unique generated Kbuild link script")
    paths = input_files(argv)
    generated, compiled = {}, {}
    metadata_dir = directory / "generated" / output
    for token in paths:
        path = (base / token).resolve(strict=True)
        name = str(path.relative_to(base))
        if role(name) == "generated":
            artifact = metadata_dir / name
            artifact.parent.mkdir(parents=True, exist_ok=True)
            shutil.copyfile(path, artifact)
            generated[name] = sha(artifact)
            if generated[name] != sha(path):
                raise ValueError("generated input changed while recording")
        elif output == "vmlinux":
            item = {"sha256": sha(path)}
            if path.suffix == ".a":
                item["members"] = list(archive_rows(path, os.environ["K1_AR"], base))
            compiled[name] = item
    orderfiles = [arg.split("=", 1)[1] for arg in argv if arg.startswith("--symbol-ordering-file=")]
    if len(orderfiles) > 1:
        raise ValueError("multiple actual linker Orderfiles")
    order_sha = sha(orderfiles[0]) if orderfiles else None
    path = directory / ("link-" + output + ".json")
    put(path, {"argv": argv, "input_names": paths, "cwd": str(base), "generated": generated,
               "script_sha256": sha(scripts[0]), "order_sha256": order_sha, "compiled": compiled})


if __name__ == "__main__":
    if sys.argv[1] == "--inject":
        insert(Path(sys.argv[2]))
    else:
        record(Path(sys.argv[1]), sys.argv[2:])
