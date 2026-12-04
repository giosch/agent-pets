"""Native demo navigation, hit regions and complete activity-label coverage."""
from pathlib import Path
import re
import shutil
import subprocess

import pytest

ROOT = Path(__file__).resolve().parents[2]
SKETCH = ROOT/'firmware/AgentPets_ES3C35P'


def test_every_exported_animation_has_a_short_meaning():
    poses = set(re.findall(r'\{\d+,"([^"]+)",\d+,\d+,\d+,\d+\}',(SKETCH/'device_art.h').read_text()))
    entries = re.findall(r'\{"([^"]+)", "([^"]+)"\}',(SKETCH/'demo_viewer.h').read_text())
    labels = dict(entries)
    assert len(entries) == len(labels)
    assert set(labels) == poses
    assert all(1 <= len(label.split()) <= 2 for label in labels.values())
    assert labels['working'] == 'General work'
    assert labels['executing'] == 'Running commands'
    assert labels['external'] == 'Connected tool'
    assert labels['approval'] == 'Needs approval'


def test_native_demo_navigation_and_touch_regions(tmp_path):
    compiler = shutil.which('g++') or shutil.which('clang++')
    if not compiler:
        compilers = sorted((Path.home()/'AppData/Local/Arduino15/packages/esp32/tools/esp-x32').glob(
            '*/bin/xtensa-esp32s3-elf-g++.exe'))
        compiler = str(compilers[-1]) if compilers else None
    if not compiler:
        pytest.skip('A C++14 compiler is required for native demo checks')
    animations = re.findall(r'\{(\d+),"[^"]+",\d+,\d+,\d+,\d+\}',(SKETCH/'device_art.h').read_text())
    counts = [animations.count(character) for character in sorted(set(animations))]
    code = f'''#include "{(SKETCH/'demo_viewer.h').as_posix()}"
constexpr bool navigation(unsigned count) {{
  DemoViewer viewer;
  viewer.begin(100);
  if (viewer.index != 0 || viewer.started != 100) return false;
  viewer.step(-1, count, 150);
  if (viewer.index != count - 1 || viewer.started != 150) return false;
  viewer.step(0, count, 200);
  if (viewer.index != count - 1 || viewer.started != 200) return false;
  viewer.step(1, count, 250);
  if (viewer.index != 0) return false;
  for (unsigned i = 1; i < count; ++i) {{
    viewer.step(1, count, 250 + i);
    if (viewer.index != i) return false;
  }}
  viewer.step(1, count, 500);
  if (viewer.index != 0) return false;
  viewer.begin(0xfffffff0u);
  viewer.step(0, count, 10);
  return viewer.index == 0 && viewer.started == 10;
}}
constexpr bool layout() {{
  constexpr DemoRect buttons[] = {{DemoLayout::previous, DemoLayout::replay, DemoLayout::next, DemoLayout::exit}};
  for (unsigned i = 0; i < 4; ++i) {{
    const auto& a = buttons[i];
    if (a.x < 0 || a.y < 0 || a.x + a.width > 480 || a.y + a.height > 320) return false;
    if (a.y < 263 && a.y + a.height > 64) return false;
    for (unsigned j = i + 1; j < 4; ++j) {{
      const auto& b = buttons[j];
      if (a.x < b.x + b.width && b.x < a.x + a.width &&
          a.y < b.y + b.height && b.y < a.y + a.height) return false;
    }}
  }}
  return true;
}}
static_assert(layout(), "Demo controls overlap or cover the pet");
static_assert(DemoLayout::previous.contains(16, 270), "Previous edge");
static_assert(!DemoLayout::previous.contains(152, 270), "Gap is not a button");
static_assert(DemoLayout::next.contains(463, 307), "Next edge");
static_assert(!DemoLayout::next.contains(464, 308), "Outside button");
'''
    for count in counts:
        code += f'static_assert(navigation({count}), "Every animation must be reachable and replayable");\n'
    source = tmp_path/'demo.cpp'
    source.write_text(code)
    subprocess.run([compiler,'-std=c++14','-c',str(source),'-o',str(tmp_path/'demo.o')],
                   check=True,capture_output=True,text=True)
