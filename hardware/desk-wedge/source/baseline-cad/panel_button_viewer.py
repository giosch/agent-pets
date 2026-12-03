"""Build the USB-right ES3C35P viewer and geometry-only 3MF files.

Requires Python 3.12 and build123d 0.13.0. Dimensions are millimetres.
"""
import argparse
from pathlib import Path

from build123d import Align, Compound, Cone, Plane, Polygon, Pos, RectangleRounded, Rot, Text, export_step, extrude

import desk_wedge as w
import mk4s_picture_viewer as mk4s
import picture_viewer as pv


OUT = w.OUT / "panel-button"
POSTS = tuple((-x, -v) for x, v in pv.POSTS)
BUTTON_X, BUTTON_Y = -38.0, 40.0
FLANGE_Z, BACKER_Z = 0.85, 1.60
ROOF_UNDERSIDE = w.HEIGHT - w.TOP_WALL
FIT_HOLES = tuple(tuple(round(n + offset, 2) for offset in (0, 0.3, 0.6))
                  for n in (12, 16, 19, 22))
DEFAULT_DIAMETER = 16.3
KEEPER_FRONT = 50.68


def roof_opening():
    """A recessed top seat indexes the insert. Its backer bears below the roof."""
    seat = w.round_pad(BUTTON_X, BUTTON_Y, w.HEIGHT - FLANGE_Z, 31.0, 29.4, 3.3, 2)
    opening = w.round_pad(BUTTON_X, BUTTON_Y, ROOF_UNDERSIDE - 1, 27.8, 26.6, 2.5, 4.6)
    return seat.fuse(opening)


def button_bore(diameter, thickness):
    # Flat printing gives this mouth and the fit gauge the same first-layer edge.
    chamfer = Cone(diameter / 2 + 0.25, diameter / 2, 0.25, align=w.MIN_Z)
    return w.pin(0, 0, -0.15, diameter, thickness + 0.30).fuse(chamfer)


def button_blanks():
    """The top insert's outside face is at Z=0."""
    flange = w.round_pad(0, 0, 0, 30.4, 28.8, 3.0, FLANGE_Z)
    pilot = w.round_pad(0, 0, FLANGE_Z - .08, 27.2, 26.0, 2.2, w.TOP_WALL - FLANGE_Z + .08)
    # Clip all four corners so the backing plate can be installed either way
    # and still clears the nearest detent at its maximum inward deflection.
    backer = extrude(Polygon((-15.7, -5.3), (-6.0, -15.0), (6.0, -15.0),
        (15.7, -5.3), (15.7, 5.3), (6.0, 15.0), (-6.0, 15.0),
        (-15.7, 5.3), align=None), amount=BACKER_Z)
    return flange.fuse(pilot).clean(), backer


def button_parts(diameter):
    """Both parts print flat. The insert's outside face is at Z=0."""
    insert, backer = button_blanks()
    insert = insert.cut(button_bore(diameter, w.TOP_WALL)).clean()
    backer = backer.cut(button_bore(diameter + .25, BACKER_Z)).clean()
    insert.label, backer.label = f"Top insert Ø{diameter:g}", f"Backing plate Ø{diameter:g}"
    return insert, backer


def installed_button_parts(diameter):
    insert, backer = button_parts(diameter)
    insert = Pos(BUTTON_X, BUTTON_Y, w.HEIGHT) * Rot(X=180) * insert
    backer = Pos(BUTTON_X, BUTTON_Y, ROOF_UNDERSIDE - BACKER_Z) * backer
    return insert, backer


def closing_features():
    """Return fixed keepers, rigid lip segments and two compliant detents."""
    lip = [w.y_z_prism(-49.8, 99.6, [(57.2, 63.80), (66.35, 63.80),
            (66.35, 65.08), (58.05, 65.08), (57.2, 64.30)])]
    keepers, detents = [], []
    for side in (-1, 1):
        mirror = Plane.YZ if side == -1 else None

        floor = w.y_z_prism(17.0, 30.7, [(57.6, 3.75), (58.4, 3.14),
            (66.35, 3.14), (66.35, 4.60), (57.6, 4.60)])
        wall = Pos(0, 0, 11.0) * extrude(Polygon((56.65, 57.55), (57.30, 57.55),
            (58.10, 58.55), (58.10, 66.2), (56.65, 66.2), align=None), amount=50.1)
        top_stop = w.block(36.0, 42.0, w.SPLIT, 62.4, 64.85, 66.70)
        beam = Pos(0, 0, 62.95) * extrude(Polygon(
            (53.05, 47.2), (54.62, 47.2), (54.85, 47.6), (55.90, 49.2),
            (54.85, 51.2), (54.85, 61.35), (55.55, 64.0), (55.55, 66.35),
            (52.35, 66.35), (52.35, 64.0), (53.05, 61.35), align=None), amount=1.85)

        # The working edge is square down to the nose. A separate outboard web
        # extends forward and ramps down from the roof for face-down printing.
        working_edge = w.y_z_prism(55.15, 2.20, [(KEEPER_FRONT, 62.80),
            (55.0, 62.80), (58.2, 65.55), (58.2, 66.0), (KEEPER_FRONT, 66.0)])
        web = w.y_z_prism(56.15, 1.20, [(47.1, 65.68), (KEEPER_FRONT + 0.4, 62.80),
            (KEEPER_FRONT + 0.4, 66.0), (47.1, 66.0)])
        stop = working_edge.fuse(web).clean()
        if mirror is not None:
            floor, wall, top_stop, beam, stop = [item.mirror(mirror) for item in
                                                (floor, wall, top_stop, beam, stop)]
        lip.extend((floor, wall, top_stop))
        keepers.append(stop)
        detents.append(beam)
    return keepers, lip, detents


def assemble(diameter):
    outer, cavity = mk4s.print_blanks()
    body, rear, _ = w.desk_wedge(blanks=(outer, cavity), usb_edge=.45, rear_guides=False)
    trim, seat = pv.bezel_and_seat(POSTS)
    keepers, lip, detents = closing_features()
    body = ((w.square_latch_keeper(body).fuse(*keepers).cut(w.face * seat, roof_opening())) & outer).clean()
    rear = (rear.fuse(*lip, *detents) & outer).clean()
    insert, backer = installed_button_parts(diameter)
    sleeves = [w.face * Pos(x, v, pv.FLANGE_BACK) * pv.retainer_sleeve() for x, v in POSTS]
    parts = [body, rear, w.face * trim, *sleeves, insert, backer]
    names = ['Front housing - right USB', 'Rear cover - thumb latch and speaker cradle',
             'Display bezel', 'Bezel retainer A', 'Bezel retainer B', insert.label, backer.label]
    for part, name, color in zip(parts, names, (pv.PUTTY, pv.PUTTY, pv.GRAPHITE,
                                 pv.GRAPHITE, pv.GRAPHITE, pv.GRAPHITE, pv.GRAPHITE)):
        part.label, part.color = name, color
        if not part.is_valid or len(part.solids()) != 1:
            raise ValueError(f"Invalid or disconnected solid: {name}")
        print(name, round(part.volume / 1000, 2), 'cm3', flush=True)
    return parts


def fit_gauges():
    gauges = []
    for row in FIT_HOLES:
        pitch = row[-1] + 6.0
        gauge = w.round_pad(pitch, -3, 0, 3 * pitch, row[-1] + 11.0, 2.8, w.TOP_WALL)
        for i, diameter in enumerate(row):
            x = i * pitch
            text = Pos(x, -(row[-1] / 2 + 3.3), w.TOP_WALL - .48) * extrude(
                Text(f'{diameter:.1f}', 3.2, font='Arial', align=(Align.CENTER, Align.CENTER)), amount=.65)
            gauge = gauge.cut(Pos(x, 0, 0) * button_bore(diameter, w.TOP_WALL), text)
        gauge = gauge.clean()
        gauge.label = f"Button gauge {row[0]:g} mm nominal"
        gauges.append(gauge)
    return gauges


def write_button_pair(destination, diameter):
    insert, backing = button_parts(diameter)
    w.write_plate(destination, [w.on_bed(insert, Pos(), 6, 6), w.on_bed(backing, Pos(), 43, 6)])


def build(destination, diameter):
    destination.mkdir(parents=True, exist_ok=True)
    body, rear, trim, sleeve_a, sleeve_b, insert, backer = assemble(diameter)
    parts = [body, rear, trim, sleeve_a, sleeve_b, insert, backer]
    export_step(Compound(children=parts, label="ES3C35P viewer - USB right - panel button"),
                destination / 'picture-viewer-panel-button.step')
    front = w.on_bed(body, mk4s.FRONT_DOWN, 0, 0)
    lid = w.on_bed(rear, Rot(Z=180) * mk4s.REAR_DOWN, 0, front.bounding_box().max.Y + 9)
    w.write_plate(destination / '01-front-and-rear.3mf', mk4s.center([front, lid]))

    bezel = w.on_bed(trim, Rot(Y=180) * mk4s.FRONT_DOWN, 0, 0)
    sleeve_orientation = Rot(Z=90) * mk4s.FRONT_DOWN
    hardware = [w.on_bed(part, sleeve_orientation, bezel.bounding_box().max.X + 8, 8 + 17 * index)
                for index, part in enumerate((sleeve_a, sleeve_b))]
    w.write_plate(destination / '02-bezel-and-retainers.3mf', mk4s.center([bezel, *hardware]))

    gauges = []
    y = 0
    for gauge in fit_gauges():
        gauge = w.on_bed(gauge, Pos(), 0, y)
        gauges.append(gauge)
        y = gauge.bounding_box().max.Y + 4
    w.write_plate(destination / '03-button-hole-gauges.3mf', mk4s.center(gauges))

    inserts = destination / 'button-inserts'
    inserts.mkdir(exist_ok=True)
    for size in sorted({diameter, *(size for row in FIT_HOLES for size in row)}):
        write_button_pair(inserts / f'button-{size:.2f}mm.3mf', size)
    blank_insert, blank_backer = button_blanks()
    blank_backer = Pos(40,0,0) * blank_backer
    blank_insert.label, blank_backer.label = 'Undrilled top insert', 'Undrilled backing plate'
    export_step(Compound(children=[blank_insert, blank_backer], label='Button mount blanks in mm'),
                destination / 'button-mount-blanks.step')


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--diameter', type=float, default=DEFAULT_DIAMETER,
                        help='Actual bore to draw in millimetres, including fit allowance')
    parser.add_argument('--output', type=Path, default=OUT)
    parser.add_argument('--insert-only', action='store_true', help='Export only one insert and backing pair')
    args = parser.parse_args()
    if not 8 <= args.diameter <= 23:
        parser.error('--diameter must be between 8.0 and 23.0 mm')
    if args.insert_only:
        args.output.mkdir(parents=True, exist_ok=True)
        write_button_pair(args.output / f'button-{args.diameter:.2f}mm.3mf', args.diameter)
    else:
        build(args.output, args.diameter)


if __name__ == '__main__':
    main()
