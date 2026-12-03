"""Build a pinned, board-specific gift image and its offline updater manifest."""
import argparse
import hashlib
import json
from pathlib import Path
import re
import shutil
import subprocess
import tempfile

ROOT = Path(__file__).resolve().parents[1]
FQBN = "esp32:esp32:esp32s3:FlashMode=qio,FlashSize=16M,PSRAM=opi,PartitionScheme=custom,USBMode=default,CDCOnBoot=default,UploadMode=default"


def manifest(image, version, build):
    fields = [image[i:i+24].split(b"\0", 1)[0].decode("ascii") for i in (296,320,344)]
    if image[0] != 0xe9 or image[288:296] != b"APGIFT1\0" or fields != ["es3c35p", "ab4m-v1", version]:
        raise ValueError("Compiled image identity or descriptor placement is wrong")
    if len(image) > 0x400000:
        raise ValueError("Gift firmware does not fit its 4 MiB slot")
    return {"file":"firmware.bin", "board":fields[0], "layout":fields[1], "version":version,
            "build":build, "size":len(image), "sha256":hashlib.sha256(image).hexdigest()}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--arduino-cli", default="arduino-cli")
    parser.add_argument("--version", required=True)
    parser.add_argument("--build-id", required=True)
    parser.add_argument("--out", type=Path, required=True)
    parser.add_argument("--config-file")
    parser.add_argument("--hardware-cdc", action="store_true", help="Build the accepted no-invitation fallback")
    args = parser.parse_args()
    if not re.fullmatch(r"\d+\.\d+\.\d+", args.version) or not re.fullmatch(r"[a-zA-Z0-9._-]{1,40}", args.build_id):
        parser.error("Use a semantic version and a simple build identifier")
    args.out.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(prefix="pet-firmware-") as temp:
        work = Path(temp)
        sketch = work/"AgentPets_ES3C35P"
        shutil.copytree(ROOT/"firmware/AgentPets_ES3C35P", sketch)
        header=sketch/"gift_build.h"
        text=header.read_text()
        text=re.sub(r'#define PET_VERSION .*', '#define PET_VERSION "'+args.version+'"', text)
        text=re.sub(r'#define PET_BUILD .*', '#define PET_BUILD "'+args.build_id+'"', text)
        header.write_text(text)
        fqbn=FQBN.replace("USBMode=default,CDCOnBoot=default", "USBMode=hwcdc,CDCOnBoot=cdc") if args.hardware_cdc else FQBN
        command=[args.arduino_cli,"compile","--fqbn",fqbn,"--build-path",str(work/"build"),"--jobs","4"]
        if args.config_file:
            command.extend(["--config-file",args.config_file])
        subprocess.run([*command,str(sketch)],check=True)
        output=work/"build"
        image=(output/"AgentPets_ES3C35P.ino.bin").read_bytes()
        (args.out/"firmware.bin").write_bytes(image)
        (args.out/"release.json").write_text(json.dumps(manifest(image,args.version,args.build_id),indent=2)+"\n")
        # These separate files are maker recovery artifacts, never normal OTA inputs.
        for suffix, name in [("bootloader.bin","bootloader.bin"),("partitions.bin","partitions.bin"),("elf","firmware.elf")]:
            shutil.copyfile(output/("AgentPets_ES3C35P.ino."+suffix),args.out/name)
        shutil.copyfile(sketch/"partitions.csv",args.out/"partitions.csv")


if __name__ == "__main__":
    main()
