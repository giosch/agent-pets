"""Compare baked Monke playback with the browser across every exposure and loop.

Run after export_device_art.py. This checks RGB565/material pixels from the
generated header, rather than only testing the authoring SVG or GIF previews.
"""
import argparse
from bisect import bisect_right
import json
from pathlib import Path
import re

from playwright.sync_api import sync_playwright

from export_device_art import ROOT, source, pixels
from agent_pets_habitat.themes import read_archive


def verify(browser_path, header):
    text = header.read_text()
    def table(name):
        return re.search(r'\b'+name+r'\[\] = \{(.*?)\};', text, re.S)[1]
    data = bytes(int(word,16) for word in re.findall(r'0x[0-9a-f]+',table('artData')))
    offsets = [int(word) for word in re.findall(r'\d+',table('artFrames'))]
    times = [int(word) for word in re.findall(r'\d+',table('artFrameTimes'))]
    assert len(offsets) == len(times)
    characters = re.findall(r'\{"([^"]+)","[^"]+",\d+,\{',table('artCharacters'))
    monke = characters.index('monke')
    animations = re.findall(r'\{(\d+),"([^"]+)",(\d+),(\d+),(\d+),(\d+)\}',table('artAnimations'))
    pack = read_archive(ROOT/'assets/monke/production/monke.zip')
    decoded = {}
    def frame(offset):
        if offset not in decoded:
            image = []
            position = offset
            while len(image) < 128*128:
                image.extend([data[position] | data[position+1]<<8]*data[position+2])
                position += 3
            assert len(image) == 128*128
            decoded[offset] = image
        return decoded[offset]
    checked, poses = 0, 0
    with sync_playwright() as runner:
        browser = runner.chromium.launch(executable_path=browser_path,headless=True)
        page = browser.new_page(viewport={'width':128,'height':128},device_scale_factor=1)
        for character, pose, first, count, period, intro in animations:
            if int(character) != monke:
                continue
            first,count,period,intro = map(int,(first,count,period,intro))
            folder = ROOT/'assets/monke/production/cuts'/pose
            if pose == 'approval':
                folder = ROOT/'assets/monke/plate-study/approval-v3'
            timing = json.loads((folder/'timing.json').read_text())
            schedule, authored_times, elapsed = [], [], 0
            for _,ms in timing['intro']+timing['waiting']:
                schedule.append((elapsed,ms))
                authored_times.append(elapsed)
                elapsed += ms
            assert (period,intro) == (elapsed,sum(ms for _,ms in timing['intro']))
            clock = times[first:first+count]
            assert clock == authored_times, pose
            page.set_content('<style>html,body{margin:0;background:transparent}svg{display:block}</style>'+source(pack,pose))
            page.evaluate("() => document.querySelector('svg').pauseAnimations()")
            # Inspect the start, middle and last millisecond of every initial
            # exposure, then two subsequent waiting cycles. The exact seam is
            # included; the old uniform sampler fails these checks.
            probes = [(start,ms) for start,ms in schedule]
            loop = period-intro
            for cycle in range(2):
                probes += [(period+cycle*loop+start-intro,ms)
                           for start,ms in schedule if start >= intro]
            for start,ms in probes:
                for tick in (start,start+ms//2,start+ms-1):
                    play = tick if tick < period else intro+(tick-intro)%loop
                    index = bisect_right(clock,play)-1
                    expected = frame(offsets[first+index])
                    page.evaluate("t=>document.querySelector('svg').setCurrentTime(t/1000)",tick+0.01)
                    actual = list(pixels(page.screenshot(omit_background=True,animations='allow'),True))
                    if actual != expected:
                        raise ValueError(f'{pose} at {tick}ms: native frame {index} differs from browser')
                    checked += 1
            poses += 1
            print(f'{pose}: initial playback and two repeats match',flush=True)
        browser.close()
    return {'poses':poses,'pixel_comparisons':checked,'result':'pass'}


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--browser',required=True)
    parser.add_argument('--header',type=Path,default=ROOT/'firmware/AgentPets_ES3C35P/device_art.h')
    args = parser.parse_args()
    print(json.dumps(verify(args.browser,args.header),indent=2))
