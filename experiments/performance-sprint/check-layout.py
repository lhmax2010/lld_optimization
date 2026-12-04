#!/usr/bin/env python3
"""Validate the GBS startup replay and its independent QEMU oracle."""
import argparse
import hashlib
import json
from pathlib import Path
import shlex
import subprocess
import sys
import tarfile

if not __debug__:
    raise RuntimeError("Do not disable experimental admission checks")

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT/"workflow/generic"))
sys.path.insert(0, str(ROOT/"workflow"))
from arm_gate import arm_attributes, compare, states_for_file
from identity import image
from provenance import sha
from replay import abi, layout, places


def closure(path, selection=None):
    replay_root = "home/abuild/rpmbuild/BUILD/orderfile-layout-0.1.0/link-inputs/" if selection else ""
    response = None
    entries = {}
    with tarfile.open(path) as stream:
        for item in stream.getmembers():
            if not item.isfile():
                continue
            key = item.name.split("/", maxsplit=1)[1]
            with stream.extractfile(item) as data:
                if key == "response.txt":
                    response = shlex.split(data.read().decode())
                else:
                    if replay_root and key != "version.txt":
                        assert key.startswith(replay_root), key
                        key = key.removeprefix(replay_root)
                    assert key not in entries
                    entries[key] = hashlib.file_digest(data, "sha256").hexdigest()
    assert response and entries
    assert response[:2] == ["--chroot", "."]
    if replay_root:
        assert response[2:4] == ["--chroot", "."]
        response = response[2:]
    normalized = []
    options = iter(response)
    encountered = []
    for arg in options:
        if arg in ("-Map", "--Map", "-o"):
            next(options)
        elif arg.startswith(("-Map=", "--Map=", "--reproduce=")):
            continue
        elif arg == "--no-demangle":
            continue
        elif arg.startswith("--symbol-ordering-file="):
            encountered.append(arg.split("=",1)[1].removeprefix(replay_root))
        elif arg == "--symbol-ordering-file":
            encountered.append(next(options).removeprefix(replay_root))
        else:
            normalized.append(arg.removeprefix(replay_root))
    if selection is not None:
        actual, = encountered
        assert entries.pop(actual) == selection
    else:
        assert not encountered
    assert "--icf=none" in normalized and "--call-graph-profile-sort=none" in normalized
    return normalized, entries


def unpack(rpm, destination):
    destination.mkdir(parents=True)
    with subprocess.Popen(["rpm2cpio", rpm], stdout=subprocess.PIPE) as raw:
        subprocess.run(["cpio","-idu","--quiet","--no-absolute-filenames"], cwd=destination,
                       stdin=raw.stdout, check=True)
        assert raw.wait() == 0


def page_count(spans, size):
    return len({p for _, address, count in spans for p in range(address//size, (address+count-1)//size+1)})


def decode(sysroot, executable, original_libraries, folder, media, name, expected_frames, overlay=None):
    outfile = folder / (name+".i420")
    runtime = str(original_libraries)
    if overlay is not None:
        runtime = f"{overlay}:{runtime}"
    cmd = ["qemu-arm-static","-cpu","cortex-a15","-L",sysroot,"-E",f"LD_LIBRARY_PATH={runtime}",
           "-E","LD_DEBUG=libs",executable,"-nostdin","-v","error","-threads","1","-i",media,
           "-pix_fmt","yuv420p","-threads","1","-c:v","rawvideo","-f","rawvideo","-y",outfile]
    log = folder/(name+".loader.log")
    with log.open("w") as output:
        subprocess.run(cmd, stderr=output, check=True)
    loaded = [line.split("calling init:",1)[1].strip() for line in log.read_text().splitlines()
              if "calling init:" in line and line.strip().endswith("/libavcodec.so.62")]
    expected_codec = ((overlay or original_libraries)/"libavcodec.so.62").resolve()
    assert [Path(path).resolve() for path in loaded] == [expected_codec]
    assert outfile.stat().st_size == expected_frames*160*96*3//2
    return sha(outfile)


def main():
    p = argparse.ArgumentParser()
    for name in ("lane","frozen_evidence","frozen_extracted","google","google_order","generation","candidate_order","media","sysroot"):
        p.add_argument(name, type=Path)
    args = p.parse_args()
    for k in vars(args):
        setattr(args,k,getattr(args,k).resolve())
    codec = "libavcodec.so.62"
    evidence_rpm, = (args.lane/"rpms").glob("orderfile-layout-[0-9]*.armv7l.rpm")
    rpms = {k:next((args.lane/"rpms").glob(f"orderfile-layout-{k}-*.armv7l.rpm")) for k in ("baseline","candidate")}
    for label, rpm in {**rpms, "evidence":evidence_rpm}.items():
        unpack(rpm,args.lane/"extracted"/label)
    evidence = args.lane/"extracted/evidence/usr/share/orderfile-layout"
    assert sha(evidence/"startup.order") == sha(args.candidate_order)
    assert closure(args.frozen_evidence/"link-inputs.tar") == closure(evidence/"candidate-link.tar",sha(args.candidate_order))
    selected = args.candidate_order.read_text().splitlines()
    assert len(selected) == len(set(selected)) == 198
    assert set(selected) == set(args.google_order.read_text().splitlines())
    paths = {}
    for flavor in ("baseline","candidate"):
        real = args.lane/"extracted"/flavor/"usr/lib"/f"orderfile-{flavor}"/codec
        folder = args.lane/"verification"/("ordered" if flavor=="candidate" else "baseline")
        folder.mkdir(parents=True)
        (folder/codec).symlink_to(real)
        (folder/"link.map").symlink_to(evidence/(flavor+".map"))
        paths[flavor] = folder
        assert arm_attributes(real,"readelf")["Tag_THUMB_ISA_use"] == "Thumb-2"
        image(real,3)
    baseline = paths["baseline"]/codec
    candidate = paths["candidate"]/codec
    assert sha(baseline) == sha(args.frozen_evidence/codec)
    assert sha(baseline) != sha(candidate) and sha(candidate) != sha(args.google/codec)
    assert states_for_file(baseline,set(selected)) == states_for_file(candidate,set(selected))
    assert abi(baseline,"readelf") == abi(candidate,"readelf")
    layout_receipt = layout(args.lane/"verification",codec,selected,"readelf")
    architecture = compare((baseline,paths["baseline"]/"link.map"),
                           (candidate,paths["candidate"]/"link.map"),selected,"readelf")
    generation = json.loads(args.generation.read_text())
    observed = generation["dev_symbols"]
    development = {name:{str(size):page_count(places(path,codec,observed),size) for size in (4096,65536)}
                   for name,path in (("baseline",paths["baseline"]),("google",args.google),("candidate",paths["candidate"]))}
    candidate_obj = architecture["candidate"]
    baseline_obj = architecture["baseline"]
    gates = {
        "development_pages": all(development["candidate"][key] <= development["google"][key] for key in ("4096","65536")),
        "ranked_pages": layout_receipt["ranked_virtual_pages"]["ordered"]["4096"] <= 20
                        and layout_receipt["ranked_virtual_pages"]["ordered"]["65536"] <= 2,
        "thunks": candidate_obj["thunks"]["count"] <= 15 and candidate_obj["thunks"]["bytes"] <= 180,
        "text": candidate_obj["text_bytes"] <= baseline_obj["text_bytes"]*1.005,
        "codec_only_rpm": rpms["candidate"].stat().st_size <= rpms["baseline"].stat().st_size*1.01,
    }
    original_libraries = args.frozen_extracted/"usr/lib"
    results = {}
    for key, frames in (("training-a",24),("training-b",18),("prior-held-out",30),("dev",36)):
        path = args.media/(key+".m2v")
        first = decode(args.sysroot,args.frozen_extracted/"usr/bin/ffmpeg",original_libraries,paths["baseline"],path,key,frames)
        second = decode(args.sysroot,args.frozen_extracted/"usr/bin/ffmpeg",original_libraries,paths["candidate"],path,key,frames,
                        paths["candidate"])
        assert first == second, key
        results[key] = {"frames":frames,"i420_sha256":second}
    receipt = {"gates":gates, "formal_eligible":all(gates.values()),"layout":layout_receipt,"architecture":architecture,
        "development_prefix_pages":development,"oracles":results,
        "rpm":{name:{"sha256":sha(rpm),"size":rpm.stat().st_size} for name,rpm in rpms.items()}}
    (args.lane/"LAYOUT_ADMISSION.json").write_text(json.dumps(receipt,indent=2)+"\n")


if __name__ == "__main__":
    main()
