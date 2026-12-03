"""Generate Pages metadata pointing at a specific published gift release."""
import argparse
import hashlib
import json
from pathlib import Path
import re

parser=argparse.ArgumentParser()
parser.add_argument("--version",required=True)
parser.add_argument("--package",type=Path,required=True)
parser.add_argument("--out",type=Path,required=True)
args=parser.parse_args()
if not re.fullmatch(r"\d+\.\d+\.\d+",args.version) or args.package.name != f"Agent-Pets-{args.version}-darwin-arm64.dmg":
    parser.error("Expected the Apple-silicon gift DMG")
args.out.write_text(json.dumps({"version":args.version,"url":f"https://github.com/giosch/agent-pets/releases/download/gift-v{args.version}/{args.package.name}",
                                "sha256":hashlib.sha256(args.package.read_bytes()).hexdigest()},indent=2)+"\n")
