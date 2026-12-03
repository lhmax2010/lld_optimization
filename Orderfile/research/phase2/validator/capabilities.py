"""Keep linker help, recorded settings, and observed effects independent."""

import re
from pathlib import Path

FEATURES = {
    "orderfile": "--symbol-ordering-file",
    "cdsort": "--call-graph-profile-sort",
    "bp_startup": "--bp-startup-sort",
    "bp_compression": "--bp-compression-sort",
    "temporal_profile": "--irpgo-profile",
    "print_symbol_order": "--print-symbol-order",
}
PLATFORM_HASH = "8b078d75bfd4a07f8e713ccd714b90091690393b7d2f5183f2a5f1ae49e19a65"
SOURCE_SEMANTICS = "tizen-llvm-22.1.8-de305f2"


def last_option(argv, option, aliases=None):
    aliases = aliases or {}
    result = None
    for i, arg in enumerate(argv):
        if arg in aliases:
            result = aliases[arg]
        elif arg == option and i + 1 < len(argv):
            result = argv[i + 1]
        elif arg.startswith(option + "="):
            result = arg[len(option) + 1:]
    return result


def read_argv(path, load_json):
    if path is None:
        return None
    if path.suffix == ".json":
        args = load_json(path)
        if isinstance(args, dict):
            args = args.get("argv")
    else:
        args = path.read_text(encoding="utf-8", errors="surrogateescape").splitlines()
    if not isinstance(args, list) or not all(isinstance(a, str) for a in args):
        raise ValueError("argv must be an array of strings or one argument per line")
    return args


def stated_path_matches(value, artifact, cwd):
    path = Path(value)
    if not path.is_absolute():
        if cwd is None:
            return False
        path = cwd / path
    return path.resolve() == artifact.resolve()


def evaluate(profile, paths, hashes, argv, cwd):
    known = profile.get("semantics") == SOURCE_SEMANTICS and hashes.get("linker") == PLATFORM_HASH
    if profile.get("semantics") and not known:
        raise ValueError("Source semantics are not bound to the registered linker payload")
    if "linker_version" in paths:
        version = paths["linker_version"].read_text().strip()
        expectation = profile.get("version_contains")
        if expectation and expectation not in version:
            raise ValueError("Linker version receipt mismatch")
    else:
        version = None
    has_help = "linker_help" in paths
    help_text = paths["linker_help"].read_text() if has_help else ""
    if (has_help or version is not None) and "linker" not in paths:
        raise ValueError("Linker probe receipts require the corresponding payload hash")
    complete = argv is not None and bool(argv) and not any(
        a.startswith("@") or a.startswith("-Wl,") or a == "-Xlinker" for a in argv)
    args = argv if complete else []
    values = {key: last_option(args, option) for key, option in FEATURES.items()}
    values["cdsort"] = last_option(args, FEATURES["cdsort"], {"--no-call-graph-profile-sort": "none"})
    values["symbol_order_warnings"] = None
    for arg in args:
        if arg == "--warn-symbol-ordering":
            values["symbol_order_warnings"] = True
        elif arg == "--no-warn-symbol-ordering":
            values["symbol_order_warnings"] = False
    features = {}
    for feature, name in FEATURES.items():
        # Help may hide accepted options. Silence is not evidence of rejection.
        option_line = re.search(r"(?m)^\s*" + re.escape(name) + r"(?=[=\s\[<])[^\n]*", help_text)
        advertised = bool(option_line)
        if feature == "cdsort" and option_line:
            # Older help may advertise a call-graph switch without a CDSort mode.
            advertised = bool(re.search(r"\bcdsort\b", option_line[0]))
        explicit = values[feature]
        configuration = {"value": explicit, "evidence": "DIRECT"} if explicit is not None else {
            "value": None, "evidence": "UNKNOWN"}
        if complete and explicit is None and known:
            defaults = {"orderfile": "none", "cdsort": "cdsort", "bp_startup": "none",
                        "bp_compression": "none", "temporal_profile": "none",
                        "print_symbol_order": "none"}
            configuration = {"value": defaults[feature], "evidence": "DERIVED"}
        supported = {"status": "ADVERTISED", "evidence": "DIRECT"} if advertised else {
            "status": "SUPPORTED" if known else "UNKNOWN",
            "evidence": "DERIVED" if known else "UNKNOWN"}
        features[feature] = {
            "support": supported, "configuration": configuration,
            "effect": {"status": "UNKNOWN", "evidence": "UNKNOWN"},
            "option_listed_in_help": True if option_line else None,
        }
    if known and complete:
        for feature in ("orderfile", "bp_startup", "bp_compression", "cdsort"):
            value = features[feature]["configuration"]["value"]
            if value == "none" and (feature != "orderfile" or values["orderfile"] is None):
                features[feature]["effect"] = {"status": "DISABLED_BY_CONFIGURATION", "evidence": "DERIVED"}
        if (values["bp_startup"] == "function"
                or values["bp_compression"] in {"function", "data", "both"}):
            if values["cdsort"] != "none":
                features["cdsort"]["effect"] = {"status": "BYPASSED_BY_BP_BRANCH", "evidence": "DERIVED"}
    selected = values["orderfile"]
    binding = ("UNKNOWN" if not complete or not selected else
               "DIRECT" if stated_path_matches(selected, paths["orderfile"], cwd) else "UNKNOWN")
    return {
        "id": profile["id"], "version": version, "linker_sha256": hashes.get("linker"),
        "semantics": profile.get("semantics"), "argv_complete": complete, "features": features,
        "orderfile_binding": binding,
        "print_symbol_order_scope": {"value": "hfsort", "evidence": "DERIVED"} if known else
                                    {"value": None, "evidence": "UNKNOWN"},
        "symbol_order_warnings": {
            "value": values["symbol_order_warnings"] if values["symbol_order_warnings"] is not None else
            True if known and complete else None,
            "evidence": ("DIRECT" if values["symbol_order_warnings"] is not None else
                         "DERIVED" if known and complete else "UNKNOWN"),
        },
    }


def uses_explicit_script(argv):
    return any(a.startswith(("-T", "--script", "--default-script", "--just-symbols", "-dT"))
               for a in argv)
