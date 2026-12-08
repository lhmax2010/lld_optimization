#!/usr/bin/env python3
"""Hash all retained pilot evidence without accessing a device."""
import hashlib
from pathlib import Path

HERE=Path(__file__).resolve().parent
files=sorted(p for p in HERE.rglob("*") if p.is_file() and p.name!="SHA256SUMS"
             and "__pycache__" not in p.parts and p.suffix!=".pyc")
with (HERE/"SHA256SUMS").open("w") as out:
    for file in files:
        out.write(f"{hashlib.sha256(file.read_bytes()).hexdigest()}  {file.relative_to(HERE)}\n")
print(len(files),"files")
