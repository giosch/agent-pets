"""Package the one browser updater and matching firmware in an immutable directory."""
import argparse
import hashlib
import json
from pathlib import Path
import re
import shutil

ROOT=Path(__file__).resolve().parents[1]
UI=("index.html","app.css","app.mjs","protocol.mjs","sw.mjs")


def package(firmware, out):
    meta=json.loads((firmware/"release.json").read_text())
    from build_gift_firmware import manifest
    data=(firmware/"firmware.bin").read_bytes()
    if manifest(data,meta["version"],meta["build"]) != meta:
        raise ValueError("Release metadata and image differ")
    if not re.fullmatch(r"[a-zA-Z0-9._-]{1,40}",meta["build"]):
        raise ValueError("Invalid release directory")
    if out.exists():
        raise FileExistsError("Use a new immutable release directory")
    out.mkdir(parents=True)
    for name in UI:
        shutil.copyfile(ROOT/"site/device"/name,out/name)
    (out/"firmware").mkdir()
    for name in ("release.json","firmware.bin"):
        shutil.copyfile(firmware/name,out/"firmware"/name)
    files={p.relative_to(out).as_posix():hashlib.sha256(p.read_bytes()).hexdigest()
           for p in out.rglob("*") if p.is_file()}
    (out/"bundle.json").write_text(json.dumps({"build":meta["build"],"files":files},indent=2)+"\n")
    return meta


if __name__=="__main__":
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--firmware",type=Path,required=True)
    parser.add_argument("--out",type=Path,required=True)
    args=parser.parse_args()
    print(json.dumps(package(args.firmware,args.out)))
