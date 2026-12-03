"""Current approval source drawings and shared SVG/prop primitives."""
from xml.etree import ElementTree as ET
from PIL import Image, ImageDraw
from .art import IDS
from .pipeline import ROOT, paths_for_frame

SOURCE = ROOT / "assets/monke/source/approval"
NEAREST = Image.Resampling.NEAREST
KEYS = ("neutral", "idea", "swing", "reach", "cuff", "plead", "blink")

def prop():
    # Extract the stationary T2 pedestal from its isolated prop-library entry.
    sheet = Image.open(ROOT/"assets/concepts/monke/master-reference-v1.png")
    rgb = sheet.crop((374, 618, 494, 702)).resize((20, 17), NEAREST).convert("RGB")
    # Only remove the cream paper connected to the crop boundary.
    img = rgb.copy()
    for x in range(rgb.width):
        for y in (0, rgb.height-1):
            if min(img.getpixel((x,y))) > 142:
                ImageDraw.floodfill(img,(x,y),(0,255,255),thresh=75)
    indices = Image.new("L", rgb.size)
    for y in range(rgb.height):
        for x in range(rgb.width):
            r,g,b = img.getpixel((x,y))
            if (r,g,b) == (0,255,255):
                continue
            m = ("outline" if r < 75 else "alert" if r > g*1.6 and g < 138
                 else "yellow" if r > 155 and g > 120 and b < 85
                 else "white" if y < 9 and r > 213 else "beige" if r > 188 else "beige.shadow")
            indices.putpixel((x,y), IDS[m])
    return indices

def enlarged(image, scale=4):
    base = Image.new("RGB", image.size, "#EDE4D2")
    base.paste(image, mask=image.getchannel("A"))
    return base.resize((base.width*scale,base.height*scale), NEAREST)

def state_svg(drawings, timing, palettes):
    # Each intro exposure plays once. The waiting exposures alone repeat.
    # A static held pose also represents this state under reduced motion.
    defs = "".join(f'<g id="pose-{key}">{paths_for_frame(frame,palettes)}</g>'
                   for key,frame in drawings.items())
    intro = []
    elapsed = 0
    for key, duration in timing["intro"]:
        intro.append(f'<use href="#pose-{key}" visibility="hidden"><set attributeName="visibility" '
                     f'to="visible" begin="{elapsed}ms" dur="{duration}ms"/></use>')
        elapsed += duration
    waiting = timing["waiting"]
    cycle = sum(duration for _, duration in waiting)
    start = 0
    holds = []
    for key, duration in waiting:
        # A repeating discrete opacity sequence per interval, all on the same clock.
        stops = {0: 0, cycle: 0, start: 1, start+duration: 0}
        stops[cycle] = int(start+duration == cycle)
        times = ";".join(f"{t/cycle:.8f}" for t in sorted(stops))
        values = ";".join(str(stops[t]) for t in sorted(stops))
        holds.append(f'<use href="#pose-{key}" opacity="0"><animate attributeName="opacity" '
                     f'begin="{elapsed}ms" dur="{cycle}ms" repeatCount="indefinite" calcMode="discrete" '
                     f'keyTimes="{times}" values="{values}"/></use>')
        start += duration
    svg = ('<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 80 64" width="80" height="64" '
           'shape-rendering="crispEdges"><style>.still{display:none}@media(prefers-reduced-motion:reduce)'
           '{.moving{display:none}.still{display:inline}}</style><defs>'+defs+'</defs>'
           '<g class="moving">'+''.join(intro+holds)+'</g><use class="still" href="#pose-plead"/></svg>')
    ET.fromstring(svg)
    return svg
