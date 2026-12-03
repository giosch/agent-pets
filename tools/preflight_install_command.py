"""Generate a reviewable, hash-pinned command for the exact tested wheel."""
import argparse
import hashlib
from pathlib import Path
import re

parser = argparse.ArgumentParser()
parser.add_argument("folder", type=Path)
args = parser.parse_args()
wheels = list(args.folder.glob("agent_pets_habitat-*-py3-none-any.whl"))
if len(wheels) != 1:
    parser.error("Expected exactly one candidate wheel")
wheel = wheels[0]
version = wheel.name.removeprefix("agent_pets_habitat-").removesuffix("-py3-none-any.whl")
if not re.fullmatch(r"\d+\.\d+\.\d+(?:(?:a|b|rc)\d+)?", version):
    parser.error("Expected a versioned companion wheel")
digest = hashlib.sha256(wheel.read_bytes()).hexdigest()
tag = 'gift-test-python-v' + version if re.search(r'(?:a|b|rc)\d+$',version) else 'companion-v' + version
url = f"https://github.com/giosch/agent-pets/releases/download/{tag}/{wheel.name}#sha256={digest}"
command = (f"uv tool install --force --python 3.14 --no-python-downloads 'agent-pets-habitat @ {url}' && "
           f'"$(uv tool dir)/agent-pets-habitat/bin/agent-pets" setup --sha256 {digest}')
(args.folder / "INSTALL.txt").write_text(command + "\n", encoding="utf-8")
(args.folder / "SHA256SUMS").write_text(f"{digest}  {wheel.name}\n", encoding="utf-8")
print(command)
