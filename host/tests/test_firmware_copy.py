import json
from pathlib import Path
import re
import unittest


ROOT = Path(__file__).resolve().parents[2]
SKETCH = ROOT / "firmware" / "AgentPets_ES3C35P"
# Header names and comments are source metadata, including notes about OS drivers.
CPP_TEXT = re.compile(
    r'^\s*#\s*include\b[^\n]*|//[^\n]*|/\*.*?\*/|"((?:\\.|[^"\\])*)"',
    re.MULTILINE | re.DOTALL,
)
PLATFORM = re.compile(
    r"\b(?:Windows|WINDOWS|windows(?=\s+\d)|(?i:macs?|macOS|OS X|MacBooks?|iMacs?|"
    r"Macintosh|Apple|Microsoft|Linux|Ubuntu|Android|iPhones?|iPads?|iOS|iPadOS|"
    r"Chrome\s?OS|Chromebooks?))\b"
)


class FirmwareCopyTests(unittest.TestCase):
    def test_on_device_text_is_platform_neutral(self):
        for path in SKETCH.rglob("*"):
            if path.suffix not in {".ino", ".cpp", ".h"}:
                continue
            for match in CPP_TEXT.finditer(path.read_text(encoding="utf-8")):
                literal = match.group(1)
                if literal is not None:
                    self.assertNotRegex(literal, PLATFORM, path.name)

    def test_spoken_prompts_are_platform_neutral(self):
        voice = ROOT / "assets" / "device" / "voice" / "phrases.json"
        for phrase in json.loads(voice.read_bytes())["phrases"].values():
            self.assertNotRegex(phrase, PLATFORM)
