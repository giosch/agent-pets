"""Atomic persistence shared by the companion and its installer."""
import json
import os
from pathlib import Path
import tempfile


def write_json_atomic(path: Path, value: dict) -> None:
    """Replace a JSON file only after its complete contents have been written."""
    path.parent.mkdir(parents=True, exist_ok=True)
    fd, tmp_path = tempfile.mkstemp(dir=path.parent, suffix=".tmp")
    try:
        with os.fdopen(fd, "w", encoding="utf-8") as f:
            json.dump(value, f, indent=2)
            f.write("\n")
        os.replace(tmp_path, path)
    finally:
        Path(tmp_path).unlink(missing_ok=True)

def atomic(path, content, mode=None):
    fd, tmp = tempfile.mkstemp(dir=path.parent)
    try:
        with os.fdopen(fd, "wb") as f:
            f.write(content)
            f.flush()
            os.fsync(f.fileno())
        if mode:
            os.chmod(tmp, mode)
        os.replace(tmp, path)
    finally:
        Path(tmp).unlink(missing_ok=True)
