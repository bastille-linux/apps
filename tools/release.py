#!/usr/bin/env python3
"""Bump app versions (minor) and regenerate index.json checksums.

usage: tools/release.py [--bump app ...]   # no --bump: only refresh checksums
The installer (bastille-apps) verifies the sha256 of main.py and icon.svg listed here.
"""
import hashlib, json, pathlib, sys

ROOT = pathlib.Path(__file__).resolve().parent.parent
IDX = ROOT / "index.json"


def sha(p):
    return hashlib.sha256(p.read_bytes()).hexdigest()


def main(bump):
    idx = json.loads(IDX.read_text())
    for name, entry in idx["apps"].items():
        d = ROOT / name
        mf_path = d / "manifest.json"
        mf = json.loads(mf_path.read_text())
        if name in bump:
            a, b, _c = (int(x) for x in mf["version"].split("."))
            mf["version"] = f"{a}.{b + 1}.0"
            mf_path.write_text(json.dumps(mf, indent=2) + "\n")
        entry["version"] = mf["version"]
        entry["description"] = mf.get("description", entry.get("description", ""))
        entry["files"] = {"main.py": sha(d / "main.py"), "icon.svg": sha(d / "icon.svg")}
    IDX.write_text(json.dumps(idx, indent=1, sort_keys=True) + "\n")
    print("index.json updated for", len(idx["apps"]), "apps")


if __name__ == "__main__":
    args = sys.argv[1:]
    main(set(args[1:]) if args and args[0] == "--bump" else set())
