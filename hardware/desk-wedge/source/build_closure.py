"""Regenerate and check the three hook-and-swing 3MF files."""

import argparse
from collections import Counter
from pathlib import Path
import subprocess
from tempfile import TemporaryDirectory
import xml.etree.ElementTree as ET
from zipfile import ZIP_DEFLATED, ZipFile


NS = {'m': 'http://schemas.microsoft.com/3dmanufacturing/core/2015/02'}
TYPES = '''<?xml version="1.0" encoding="UTF-8"?>
<Types xmlns="http://schemas.openxmlformats.org/package/2006/content-types">
  <Default Extension="rels" ContentType="application/vnd.openxmlformats-package.relationships+xml"/>
  <Default Extension="model" ContentType="application/vnd.ms-package.3dmanufacturing-3dmodel+xml"/>
</Types>'''
RELS = '''<?xml version="1.0" encoding="UTF-8"?>
<Relationships xmlns="http://schemas.openxmlformats.org/package/2006/relationships">
  <Relationship Id="model" Target="/3D/3dmodel.model" Type="http://schemas.microsoft.com/3dmanufacturing/2013/01/3dmodel"/>
</Relationships>'''


def write_3mf(model_path, output):
    with ZipFile(output, 'w', compression=ZIP_DEFLATED) as archive:
        archive.writestr('[Content_Types].xml', TYPES)
        archive.writestr('_rels/.rels', RELS)
        archive.write(model_path, '3D/3dmodel.model')


def verify_3mf(path, expected_count, bed=False):
    with ZipFile(path) as archive:
        if archive.testzip() is not None:
            raise ValueError(f'Corrupt 3MF package: {path.name}')
        model = ET.fromstring(archive.read('3D/3dmodel.model'))
    objects = model.findall('./m:resources/m:object[m:mesh]', NS)
    items = model.findall('./m:build/m:item', NS)
    assert model.get('unit') == 'millimeter'
    assert len(objects) == len(items) == expected_count
    assert {item.get('objectid') for item in items} == {obj.get('id') for obj in objects}
    plate_bounds = []
    for obj in objects:
        verts = [tuple(float(v.get(a)) for a in 'xyz') for v in obj.findall('.//m:vertex', NS)]
        tris = [tuple(int(t.get(k)) for k in ('v1', 'v2', 'v3')) for t in obj.findall('.//m:triangle', NS)]
        edge_count = Counter()
        volume6 = 0
        for i, j, k in tris:
            a, b, c = verts[i], verts[j], verts[k]
            volume6 += (a[0]*(b[1]*c[2]-b[2]*c[1]) + a[1]*(b[2]*c[0]-b[0]*c[2])
                        + a[2]*(b[0]*c[1]-b[1]*c[0]))
            for edge in ((i, j), (j, k), (k, i)):
                edge_count[edge] += 1
        assert all(i != j and count == edge_count.get((j, i)) == 1 for (i, j), count in edge_count.items())
        assert volume6 > 0, (path.name, obj.get('name'), volume6)
        bounds = tuple((min(axis), max(axis)) for axis in zip(*verts))
        if bed:
            assert abs(bounds[2][0]) < .002
            assert 0 < bounds[0][0] < bounds[0][1] < 250 and 0 < bounds[1][0] < bounds[1][1] < 210
            for other in plate_bounds:
                assert any(bounds[axis][0] > other[axis][1]+3 or other[axis][0] > bounds[axis][1]+3 for axis in (0,1))
        plate_bounds.append(bounds)
        print(path.name, obj.get('name'), f'{len(tris):,} triangles',
              f'{volume6/6:.2f} mm³', tuple(round(hi-lo, 2) for lo, hi in bounds))


def build_closure(destination):
    source = Path(__file__).resolve().parent
    destination = destination.resolve()
    destination.mkdir(parents=True, exist_ok=True)
    outputs = [
        ('01-case-and-thumb-latch.model', destination / '01-case-and-thumb-latch.3mf', 3, True),
        ('replaceable-thumb-latch.model', destination / '03-thumb-latch-only.3mf', 1, True),
        ('closure-assembly.model', destination / 'assembled-closure.3mf', 3, False),
    ]
    with TemporaryDirectory(prefix='desk-wedge-', dir=destination) as scratch:
        build_dir = Path(scratch)
        base_model = build_dir / 'base.model'
        with ZipFile(source / 'closure-input.3mf') as old_case:
            base_model.write_bytes(old_case.read('3D/3dmodel.model'))
        subprocess.run(['node', str(source / 'hook_latch_viewer.mjs'), str(base_model), str(build_dir)], check=True)
        for model, path, parts, bed in outputs:
            write_3mf(build_dir / model, path)
            verify_3mf(path, parts, bed)


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--output', type=Path, required=True)
    args = parser.parse_args()
    build_closure(args.output)
