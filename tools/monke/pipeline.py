"""Shared material/SVG primitives used by production artwork and its frozen reviewer."""
import json
from pathlib import Path
from xml.etree import ElementTree as ET
from PIL import Image, ImageDraw
from .art import MATERIALS

ROOT = Path(__file__).resolve().parents[2]
SOURCE = ROOT / "assets/monke/source"
XMLNS = "http://www.w3.org/2000/svg"

def load_sources():
    return ({},
            json.loads((SOURCE / "palettes.json").read_text()))

def colorize(materials, palettes, name="brown"):
    colors = {**palettes["fixed"], **palettes["fur"][name]}
    rgba = [(0, 0, 0, 0)] + [tuple(bytes.fromhex(colors[m][1:])) + (255,) for m in MATERIALS[1:]]
    output = Image.new("RGBA", materials.size)
    output.putdata([rgba[p] for p in materials.get_flattened_data()])
    return output

def paths_for_frame(frame, palettes):
    """Lossless row-run SVG paths: one path per material, integer coordinates."""
    commands = {m: [] for m in MATERIALS[1:]}
    pixels = frame.load()
    for y in range(frame.height):
        x = 0
        while x < frame.width:
            index, start = pixels[x, y], x
            while x < frame.width and pixels[x, y] == index:
                x += 1
            if index:
                length = x - start
                commands[MATERIALS[index]].append(f"M{start},{y}h{length}v1h-{length}z")
    colors = {**palettes["fixed"], **palettes["fur"]["brown"]}
    return "".join(f'<path data-material="{m}" fill="{colors[m]}" d="{"".join(runs)}"/>'
                   for m, runs in commands.items() if runs)
