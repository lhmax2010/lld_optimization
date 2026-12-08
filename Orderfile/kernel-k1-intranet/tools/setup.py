"""Initialize a K1 workspace using the pinned public Common checkout."""
import argparse
import json
import os
from pathlib import Path
import subprocess
import sys
from tempfile import TemporaryDirectory

from handoff import (BUILD_MODES, COMMON_MODES, CONTENT_COMMON, FRESH, PACKAGE, PINS, SAFE_PATH, STRICT_COMMON,
                     admit_common, build_mode, need, put, read, run, verify_tree)
from validate import common_modules


def config_path(workspace, name):
    relative = Path(name)
    need(relative.parts == (relative.name,) and relative.suffix == ".json",
         "configuration must be a .json filename directly under the workspace")
    path = workspace / relative
    need(not path.is_symlink(), "configuration must not be a symlink")
    return path


def check_imports(dependency):
    with common_modules(dependency):
        from elf import ELF
        from layout import parse_map
        from provenance import need as common_need
        need(all(map(callable, (ELF, parse_map, common_need))), "Common dependency imports failed")


def install_common(workspace, checkout, mode):
    need(mode in COMMON_MODES, f"unsupported Common dependency mode: {mode}")
    need(SAFE_PATH.fullmatch(str(checkout.resolve())), "invalid Common checkout path")
    need(not checkout.is_symlink(), "Common checkout must not be a symlink")
    if checkout.exists() or mode == STRICT_COMMON:
        dependency = admit_common(checkout, mode)
        check_imports(dependency)
        return dependency
    need(checkout.resolve().is_relative_to(workspace), "new Common checkout must be under the workspace")
    checkout.parent.mkdir(parents=True, exist_ok=True)
    pin = PINS["common_delivery"]
    with TemporaryDirectory(prefix=".k1-common-", dir=checkout.parent) as folder:
        staging = Path(folder) / "checkout"
        run(["git", "-c", "credential.helper=", "-c", "core.hooksPath=/dev/null", "clone",
             "--no-tags", "--no-local", "--single-branch", "--branch", pin["branch"],
             "--", pin["repository"], staging], env={**os.environ, "GIT_TERMINAL_PROMPT": "0"})
        run(["git", "-C", staging, "config", "remote.origin.pushurl", "/dev/null"])
        dependency = admit_common(staging, mode)
        check_imports(dependency)
        run(["mv", "-T", "--no-clobber", "--", staging, checkout])
        need(not staging.exists(), "Common destination appeared while setting up")
    return admit_common(checkout, mode)


def setup(workspace, config_name, from_config, mode, common_checkout, source_mode=None):
    workspace.mkdir(parents=True, exist_ok=True)
    workspace = workspace.resolve()
    need(SAFE_PATH.fullmatch(str(workspace)), "workspace path is incompatible with GBS and Kbuild")
    config = config_path(workspace, config_name)
    existing = config.exists()
    if existing:
        need(from_config is None and common_checkout is None, "existing configuration is read-only during setup")
        raw = read(config)
        configured_mode = raw.get("common_dependency_mode", STRICT_COMMON)
        need(mode is None or mode == configured_mode,
             "Common mode of an existing configuration cannot be changed by setup")
        mode = configured_mode
        need(source_mode is None or source_mode == build_mode(raw),
             "build mode of an existing configuration cannot be changed by setup")
    else:
        raw = read(config_path(workspace, from_config)) if from_config else read(PACKAGE / "pins/handoff.example.json")
        mode = mode or CONTENT_COMMON
        raw["common_dependency_mode"] = mode
        raw["build_mode"] = source_mode or FRESH
        raw["common_checkout"] = common_checkout or (
            "inputs/common-git" if mode == STRICT_COMMON else "common-delivery")
    for directory in ("inputs", "results", "gbs-roots"):
        (workspace / directory).mkdir(exist_ok=True)
    dependency = install_common(workspace, workspace / raw["common_checkout"], mode)
    if not existing:
        with TemporaryDirectory(prefix=".k1-config-", dir=workspace) as folder:
            staged = Path(folder) / config.name
            put(staged, raw)
            os.link(staged, config)
    return config, dependency


def main():
    os.umask(0o077)
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--workspace", type=Path, default=Path.home() / "orderfile-kernel-k1")
    parser.add_argument("--config", default="handoff.json", help="JSON filename under the workspace")
    parser.add_argument("--from-config", help="reuse settings from an existing JSON without changing it")
    parser.add_argument("--mode", choices=COMMON_MODES)
    parser.add_argument("--build-mode", choices=BUILD_MODES)
    parser.add_argument("--common-checkout", help="workspace-relative path or an existing absolute checkout")
    args = parser.parse_args()
    verify_tree(PACKAGE, PACKAGE / "SHA256SUMS", omit={"SHA256SUMS"})
    config, dependency = setup(args.workspace, args.config, args.from_config, args.mode, args.common_checkout,
                               args.build_mode)
    print(json.dumps({"config": str(config), "common_checkout": str(dependency.checkout),
                      "common_dependency": dependency.receipt}, indent=2, sort_keys=True))


if __name__ == "__main__":
    try:
        main()
    except (OSError, ValueError, KeyError, RuntimeError, subprocess.CalledProcessError) as error:
        sys.exit(f"K1 setup: {error}")
