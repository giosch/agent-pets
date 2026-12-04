"""Regressions for authored exposure timing on the native display."""
import importlib.util
import json
from pathlib import Path
import re
import shutil
import subprocess

import pytest

ROOT = Path(__file__).resolve().parents[2]
spec = importlib.util.spec_from_file_location('device_art_export', ROOT/'tools/export_device_art.py')
pytest.importorskip('PIL')
pytest.importorskip('playwright')
exporter = importlib.util.module_from_spec(spec)
spec.loader.exec_module(exporter)


def plate(pose):
    folder = ROOT/'assets/monke/production/cuts'/pose
    if pose == 'approval':
        folder = ROOT/'assets/monke/plate-study/approval-v3'
    candidate = json.loads((folder/'candidate.json').read_text())
    return (folder/candidate['svg']).read_text(), json.loads((folder/candidate['timing']).read_text())


POSES = list(json.loads((ROOT/'assets/monke/production/status.json').read_text()))


@pytest.mark.parametrize('pose', POSES)
def test_every_authored_exposure_has_an_exact_device_timestamp(pose):
    svg, timing = plate(pose)
    times, period, intro = exporter.animation_timeline(svg)
    expected, elapsed = [], 0
    for _, ms in timing['intro'] + timing['waiting']:
        expected.append(elapsed)
        elapsed += ms
    assert times == expected
    assert period == elapsed
    assert intro == sum(ms for _, ms in timing['intro'])


def test_cloud_repeats_the_entire_action():
    svg, timing = plate('external')
    assert timing['intro'] == []
    assert [key for key, _ in timing['waiting']] == ['0','1','2','3','4','file','5','clap','5']
    assert exporter.animation_timeline(svg) == ([0,270,500,830,1090,1450,1660,1860,1990],2330,0)


def test_checked_in_header_contains_the_authored_clocks():
    header = (ROOT/'firmware/AgentPets_ES3C35P/device_art.h').read_text()
    clocks = [int(value) for value in re.findall(r'\d+',re.search(
        r'artFrameTimes\[\] = \{(.*?)\};',header,re.S)[1])]
    animations = re.findall(r'\{2,"([^"]+)",(\d+),(\d+),(\d+),(\d+)\}',header)
    assert {row[0] for row in animations} == set(POSES)
    for pose,first,count,period,intro in animations:
        first,count,period,intro = map(int,(first,count,period,intro))
        expected,expected_period,expected_intro = exporter.animation_timeline(plate(pose)[0])
        assert clocks[first:first+count] == expected, pose
        assert (period,intro) == (expected_period,expected_intro), pose


def test_mixed_continuous_art_keeps_intro_boundary_and_sampling_budget():
    svg = '<svg><animate begin="1.66s" dur="670ms" repeatCount="indefinite"/></svg>'
    times, period, intro = exporter.animation_timeline(svg, 2000)
    assert (period,intro) == (2330,1660)
    assert 1660 in times
    assert times[0] == 0 and times[-1] < period
    assert len(times) <= 21


def test_static_art_and_css_animation_keep_their_clocks():
    assert exporter.animation_timeline('<svg/>') == ([0],125,0)
    assert exporter.animation_timeline('<svg/>', 1000) == (list(range(0,1000,125)),1000,0)


def test_native_selector_against_authored_exposures_over_repeated_cycles(tmp_path):
    compiler = shutil.which('g++') or shutil.which('clang++')
    if not compiler:
        compilers = sorted((Path.home()/'AppData/Local/Arduino15/packages/esp32/tools/esp-x32').glob(
            '*/bin/xtensa-esp32s3-elf-g++.exe'))
        compiler = str(compilers[-1]) if compilers else None
    if not compiler:
        pytest.skip('A C++14 compiler is required for native constexpr playback checks')
    header = (ROOT/'firmware/AgentPets_ES3C35P/animation_timing.h').as_posix()
    lines = [f'#include "{header}"']
    for number, pose in enumerate(POSES):
        svg, timing = plate(pose)
        times, period, intro = exporter.animation_timeline(svg)
        exposures = timing['intro'] + timing['waiting']
        lines.append(f'constexpr uint32_t times{number}[] = {{{",".join(map(str,times))}}};')
        # Expected frame is taken from the authored phases, not the native
        # modulo/index formula. Test both sides of every boundary over 4 loops.
        elapsed = 0
        for index, (_, ms) in enumerate(exposures):
            for tick in (elapsed, elapsed + ms//2, elapsed + ms - 1):
                lines.append(f'static_assert(animationFrameIndex({tick},{period},{intro},times{number},{len(times)}) == {index}, "{pose} initial");')
            elapsed += ms
        loop_period = sum(ms for _,ms in timing['waiting'])
        elapsed = period
        for cycle in range(4):
            for loop_index, (_,ms) in enumerate(timing['waiting']):
                index = len(timing['intro']) + loop_index
                for tick in (elapsed, elapsed + ms//2, elapsed + ms - 1):
                    lines.append(f'static_assert(animationFrameIndex({tick},{period},{intro},times{number},{len(times)}) == {index}, "{pose} repeat");')
                elapsed += ms
        assert elapsed == period + loop_period*4
    # Long-running clocks, non-looping held frames and empty tables remain safe.
    lines += ['constexpr uint32_t simple[] = {0, 100, 200};',
              'static_assert(animationFrameIndex(0xffffffffu,300,0,simple,3) == 1, "long clock");',
              'static_assert(animationFrameIndex(9999,300,300,simple,3) == 2, "hold");',
              'static_assert(animationFrameIndex(9999,0,0,nullptr,0) == 0, "empty");']
    source = tmp_path/'timing.cpp'
    source.write_text('\n'.join(lines))
    subprocess.run([compiler,'-std=c++14','-c',str(source),'-o',str(tmp_path/'timing.o')],
                   check=True,capture_output=True,text=True)
