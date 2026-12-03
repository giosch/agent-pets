"""Rebuild the Agent Pets desk wedge using Python 3.12 and build123d 0.13.0.

Run this file to write the STEP assembly and four print-oriented 3MF files.
All dimensions are millimetres. World X is right, Y is rearward, Z is up.
The screen coordinate system is X right, V down, D into the case.
"""

from math import cos, radians, sin, tan
from pathlib import Path

from build123d import (
    Align, Box, Color, Compound, Cone, Cylinder, Mesher, Plane, Polygon, Pos,
    RectangleRounded, Rot, SlotOverall, export_step, extrude, fillet, loft,
)

OUT = Path(__file__).resolve().parent
WIDTH, DEPTH, HEIGHT = 122.0, 68.0, 68.0
TILT = 15.0
OUTER_RADIUS = 5.0
SIDE_WALL, TOP_WALL, FLOOR, BACK_WALL, FACE_WALL = 2.6, 2.6, 2.8, 2.8, 2.5
SPLIT, SEAM = 61.0, 0.35

# ES3C35P touch drawing. Shift the PCB so the visible image is centered.
BOARD_X = 2.63
HOLE_X, HOLE_V = 94.50 / 2, 47.90 / 2
GLASS_GAP = 0.55
GLASS_STACK = 4.20          # Glass face to the LCD side of the PCB
PCB_FRONT = FACE_WALL + GLASS_GAP + GLASS_STACK
PCB_THICKNESS = 1.60
USB_D = PCB_FRONT + PCB_THICKNESS + 1.625
MIC_X, MIC_V = BOARD_X - 50.75 + 3.94, -27.25 + 9.82
BEZEL_W, BEZEL_H = 76.0, 51.5

# The molded speaker's dimensions can be changed independently of the screen.
SPEAKER_W, SPEAKER_D, SPEAKER_H = 40.5, 28.5, 10.0
SPEAKER_Y = 46.8
SHELF_Z = HEIGHT - TOP_WALL - 2.55 - SPEAKER_H
TRAY_W = SPEAKER_W + 8.0
TRAY_FRONT = SPEAKER_Y - SPEAKER_D / 2 - 3.4
TRAY_BACK = DEPTH - BACK_WALL + 0.7
PILOT = 2.50

# The spring is printed with the rear cover. The button catches the inside
# edge of the floor window. A pair of fixed ledges limits thumb travel.
BUTTON_FRONT, BUTTON_BACK = 21.5, 36.8
BUTTON_WIDTH, BUTTON_Z = 16.0, 1.45
CATCH_CLEARANCE = 0.30
LEAF_BOTTOM, GUARD_BOTTOM, GUARD_TOP = 3.20, 3.18, 11.60
RUNNER_X = (-5.9, 0.0, 5.9)

angle = radians(TILT)
face_center_z = HEIGHT / 2
face = Plane(
    origin=(0, face_center_z * tan(angle), face_center_z),
    x_dir=(1, 0, 0), z_dir=(0, cos(angle), -sin(angle)),
)
MIN_Z = (Align.CENTER, Align.CENTER, Align.MIN)


def block(x1, x2, y1, y2, z1, z2):
    return Pos(x1, y1, z1) * Box(x2-x1, y2-y1, z2-z1, align=(Align.MIN,) * 3)


def round_pad(x, y, z, w, h, r, thickness):
    return Pos(x, y, z) * extrude(RectangleRounded(w, h, r), amount=thickness)


def pin(x, y, z, diameter, length):
    return Pos(x, y, z) * Cylinder(diameter / 2, length, align=MIN_Z)


def wedge_blank(half_width, floor_z, roof_z, depth_y, face_offset, radius):
    """Prism bounded by the inclined front, desk, roof and vertical rear."""
    def front_y(z):
        return z * tan(angle) + face_offset / cos(angle)

    profile = Plane.YZ * Polygon(
        (front_y(floor_z), floor_z), (depth_y, floor_z),
        (depth_y, roof_z), (front_y(roof_z), roof_z), align=None,
    )
    raw = Pos(-half_width, 0, 0) * extrude(profile, amount=2 * half_width)
    return fillet(raw.edges(), radius)


def face_features(usb_left=False, usb_edge=1.0):
    # Each standoff lands on the mounting pad and sets the glass clearance.
    side = -1 if usb_left else 1
    posts, holes = [], []
    for x in (side*BOARD_X - HOLE_X, side*BOARD_X + HOLE_X):
        for v in (-HOLE_V, HOLE_V):
            posts.append(pin(x, v, FACE_WALL-0.3, 5.60, PCB_FRONT-FACE_WALL+0.3))
            holes.append(pin(x, v, 1.50, PILOT, PCB_FRONT))
            holes.append(Pos(x, v, PCB_FRONT-0.35) * Cone(PILOT/2, 1.58, 0.38, align=MIN_Z))
        # The inclined lower screw axes meet the desk plane before reaching the
        # rear opening. A concealed hole passes the long arm of a 2 mm hex key.
        holes.append(pin(x, HOLE_V, PCB_FRONT+PCB_THICKNESS+0.5, 3.8, DEPTH))

    # An acoustic duct bridges the air behind the face, stopping short of the PCB.
    posts.append(pin(side*MIC_X, side*MIC_V, FACE_WALL-0.3, 4.6, PCB_FRONT-FACE_WALL-0.15))
    holes.append(pin(side*MIC_X, side*MIC_V, -0.5, 1.8, PCB_FRONT+1.0))
    holes.append(Pos(side*MIC_X, side*MIC_V, FACE_WALL-0.1) * Cone(0.90, 1.30, PCB_FRONT-FACE_WALL, align=MIN_Z))

    # A soft lead-in leaves the entire pixel rectangle visible at the corners.
    sections = [
        Pos(0, 0, d) * RectangleRounded(w, h, r)
        for d, w, h, r in (
            (-0.5, BEZEL_W+4.0, BEZEL_H+4.0, 3.5),
            (0.05, BEZEL_W+4.0, BEZEL_H+4.0, 3.5),
            (2.05, BEZEL_W, BEZEL_H, 1.5),
            (3.3, BEZEL_W, BEZEL_H, 1.5),
        )
    ]
    holes.append(loft(sections, ruled=True))

    # USB port, along the actual board's short edge. The overmold can pass
    # through the wall to meet the socket. Width here runs down the screen.
    usb_sections = [
        Pos(side*x, 0, USB_D) * (Plane.YZ * RectangleRounded(w, h, r))
        for x, w, h, r in (
            (51, 16.4, 9.4, 2.5), (WIDTH/2-1.2*usb_edge, 16.4, 9.4, 2.5),
            (WIDTH/2, 16.4+2*usb_edge, 9.4+2*usb_edge, 2.5+usb_edge),
            (WIDTH/2+2, 16.4+2*usb_edge, 9.4+2*usb_edge, 2.5+usb_edge),
        )
    ]
    holes.append(loft(usb_sections, ruled=True))
    return [face * p for p in posts], [face * h for h in holes]


def speaker_tray():
    """Open-ended stops and adjustable ties retain the speaker by its body."""
    tray = round_pad(0, (TRAY_BACK+TRAY_FRONT)/2, SHELF_Z-2.4,
                    TRAY_W, TRAY_BACK-TRAY_FRONT, 1.7, 2.4)
    # Four interrupted side stops and a pair of front stops leave a wire exit.
    for x in (-1, 1):
        for y in (-1, 1):
            tray = tray.fuse(round_pad(
                x*(SPEAKER_W/2+2.1), SPEAKER_Y+y*(SPEAKER_D/2-4),
                SHELF_Z-0.2, 2.0, 6.4, 0.75, 2.0,
            ))
            tray = tray.fuse(round_pad(
                x*(SPEAKER_W/2-2.1), SPEAKER_Y+y*(SPEAKER_D/2+1.75),
                SHELF_Z-0.2, 4.0, 1.8, 0.65, 2.0,
            ))
    for x in (-(SPEAKER_W/2-5.5), SPEAKER_W/2-5.5):
        for y in (SPEAKER_Y-SPEAKER_D/2-1.8, SPEAKER_Y+SPEAKER_D/2+1.8):
            tray = tray.cut(round_pad(x, y, SHELF_Z-3, 3.6, 1.55, 0.40, 3.5))
    return tray.clean()


def y_z_prism(x0, width, points):
    """Extrude a Y/Z side profile across the width of the enclosure."""
    return Pos(x0, 0, 0) * extrude(Plane.YZ * Polygon(*points, align=None),
                                   amount=width, dir=(1, 0, 0))


def thumb_spring():
    """Return the flexible leaf, including the ramped button and its runners."""
    # Thick, widened root blends into the back wall. The working portion is
    # free on all sides, including when the cover is fully closed.
    stations = (
        (20.9, 15.6, LEAF_BOTTOM, 5.03), (24.5, 18.2, LEAF_BOTTOM, 5.06),
        (43.0, 18.2, LEAF_BOTTOM, 5.17), (58.0, 19.8, LEAF_BOTTOM, 5.45),
        (62.0, 21.0, LEAF_BOTTOM, 5.75), (64.2, 22.6, 3.15, 6.35),
        (66.6, 24.0, 2.98, 7.70),
    )
    sections = [Pos(0, y, (bottom+top)/2) * (Plane.XZ * RectangleRounded(
        width, top-bottom, 0.55)) for y, width, bottom, top in stations]
    leaf = loft(sections, ruled=True)

    profile = [(BUTTON_FRONT, LEAF_BOTTOM+0.18), (26.3, BUTTON_Z),
               (BUTTON_BACK, BUTTON_Z), (BUTTON_BACK, LEAF_BOTTOM+0.44),
               (BUTTON_FRONT, LEAF_BOTTOM+0.44)]
    pad = y_z_prism(-BUTTON_WIDTH/2, BUTTON_WIDTH, profile)
    footprint = round_pad(0, (BUTTON_FRONT+BUTTON_BACK)/2, 1.0, BUTTON_WIDTH,
                          BUTTON_BACK-BUTTON_FRONT, 1.7, 3)
    pad = pad & footprint
    for y in (29.2, 31.8, 34.4):
        groove = Pos(0, y, BUTTON_Z-0.2) * extrude(SlotOverall(8.6, 0.95), amount=0.55)
        pad = pad.cut(groove)
    # These runners support the square locking face as it prints. Their blind
    # grooves in the housing leave the outside of the floor continuous.
    runner_profile = [(BUTTON_BACK-0.6, BUTTON_Z), (BUTTON_BACK+1.0, BUTTON_Z),
                      (48.4, LEAF_BOTTOM+0.03), (48.4, LEAF_BOTTOM+0.32),
                      (BUTTON_BACK-0.6, LEAF_BOTTOM+0.32)]
    runners = [y_z_prism(x-0.85, 1.7, runner_profile) for x in RUNNER_X]
    return leaf.fuse(pad, *runners).clean()


def latch_guards():
    guards = []
    front, back = 31.15, 66.40
    for side in (-1, 1):
        # Both ribs are anchored to the back wall. The gradual expansion of
        # each inward ledge prints from the back face without support.
        rib = round_pad(side*13.48, (front+back)/2, GUARD_BOTTOM, 2.70,
                        back-front, 0.95, GUARD_TOP-GUARD_BOTTOM)
        outline = [(12.9, 48.5), (13.6, 48.5), (13.6, 31.7),
                   (6.5, 31.7), (6.5, 40.3)]
        lip = Pos(0, 0, 8.15) * extrude(Polygon(
            *[(side*x, y) for x, y in outline], align=None), amount=2.8, dir=(0, 0, 1))
        guards.append(rib.fuse(lip).clean())
    return guards


def thumb_opening():
    front, rear = BUTTON_FRONT-0.80, BUTTON_BACK+CATCH_CLEARANCE
    mid, length = (front+rear)/2, rear-front
    sections = [Pos(0, mid, z) * RectangleRounded(w, h, r) for z, w, h, r in (
        (-0.5, 23.2, length+4.6, 4.2), (0.02, 23.2, length+4.6, 4.2),
        (1.12, 18.2, length, 1.75), (FLOOR+0.55, 18.2, length, 1.75))]
    return loft(sections, ruled=True)


KEEPER_Y = BUTTON_BACK + 0.68
KEEPER_TOP = 3.10


def square_latch_keeper(body):
    """Let the old press tab seat fully against two wider, square lands."""
    # Set the catching face back so a slightly fat print can pass the edge
    # and drop. The thumb-side bevel ends below the button's working face.
    relief = block(-8.68,8.68,BUTTON_BACK-.10,KEEPER_Y,.78,KEEPER_TOP+.14)
    body = body.cut(relief)
    keeper = y_z_prism(-8.42,16.84,[
        (KEEPER_Y,.77),(KEEPER_Y+3.9,.77),(KEEPER_Y+3.9,FLOOR-.04),
        (KEEPER_Y+1.10,KEEPER_TOP),(KEEPER_Y,KEEPER_TOP)])
    body = body.fuse(keeper)
    # The three skids on the original spring pass through these channels.
    # The ramp is on the insertion side of the raised lands.
    for x in RUNNER_X:
        body = body.cut(block(x-1.18,x+1.18,KEEPER_Y-.05,KEEPER_Y+4.0,
                              .86,KEEPER_TOP+.22))
    return body.clean()


def updated_latch_receiver(body, cover):
    """Compact receiver for either first-generation thumb-latch test slider."""
    receiver, _ = quick_latch_samples(body,cover)
    for sign in (-1,1):
        x=sign*13.48
        # Both old sliders have the same front tips on their two rigid ribs.
        # These stops give the long slider the same seating datum as the short one.
        receiver=receiver.fuse(block(x-.90,x+.90,29.45,31.14,2.52,6.40))
        # A short wear surface controls lift as the slider is pulled. Ease
        # both ends so the original ribs can enter the tighter guide.
        lo,hi=sorted((sign*13.08,sign*15.33))
        lip=y_z_prism(lo,hi-lo,[(32.0,GUARD_TOP+.38),(33.0,GUARD_TOP+.20),
                (40.4,GUARD_TOP+.20),(41.5,GUARD_TOP+.38),
                (41.5,GUARD_TOP+.65),(32.0,GUARD_TOP+.65)])
        receiver=receiver.fuse(lip)
    receiver=receiver.clean()
    receiver.label="Square latch receiver - reuse existing spring"
    return receiver


def desk_wedge(usb_left=False, blanks=None, usb_edge=1.0, *, rear_guides=True):
    if blanks is None:
        outer = wedge_blank(WIDTH/2, 0, HEIGHT, DEPTH, 0, OUTER_RADIUS)
        cavity = wedge_blank(WIDTH/2-SIDE_WALL, FLOOR, HEIGHT-TOP_WALL,
                             DEPTH-BACK_WALL, FACE_WALL, 2.2)
    else:
        outer, cavity = blanks
    skin = outer.cut(cavity)
    body = skin & block(-WIDTH, WIDTH, -4, SPLIT, -2, HEIGHT+2)
    cover = skin & block(-WIDTH, WIDTH, SPLIT+SEAM, DEPTH+2, -2, HEIGHT+2)

    posts, cuts = face_features(usb_left=usb_left, usb_edge=usb_edge)
    body = body.fuse(*posts).cut(*cuts)

    # Eleven rounded slots follow the speaker footprint. The ribs are 1.8 mm.
    for i in range(-5, 6):
        length = 21.4 - 6.4*(abs(i)/5)**2
        grille = Pos(i*3.7, SPEAKER_Y, HEIGHT-TOP_WALL-0.4) * extrude(
            SlotOverall(length, 1.9, rotation=90), amount=TOP_WALL+1.0,
        )
        body = body.cut(grille)

    tracks = [block(x-1.33, x+1.33, BUTTON_BACK-1.0, SPLIT+1, 1.10, FLOOR+0.4)
              for x in RUNNER_X]
    body = body.cut(thumb_opening(), *tracks)
    cover = cover.fuse(thumb_spring(), *latch_guards())

    for x in (-47, 47):
        for y in (12, 56):
            body = body.cut(pin(x, y, -0.2, 8.4, 0.75))

    # Short registration tongues guide the rear cover and support the seam.
    # Side tongues have 0.30 mm radial clearance in the front body.
    for sign in (-1, 1):
        if rear_guides:
            x = sign*(WIDTH/2 - SIDE_WALL - 1.1)
            rail = block(x-0.8, x+0.8, SPLIT-10.0, TRAY_BACK, 15, HEIGHT-15)
            cover = cover.fuse(rail)
            x = sign*39
            rail = block(x-8, x+8, SPLIT-9.0, TRAY_BACK, HEIGHT-TOP_WALL-1.65, HEIGHT-TOP_WALL-0.30)
            cover = cover.fuse(rail)
            guide = round_pad(x, 60.0, FLOOR+0.34, 12.0, 13.4, 1.6, 2.05)
            cover = cover.fuse(guide)
        # Inside-edge stops preserve the shallow shadow line at closure.
        x = sign*(WIDTH/2-1.75)
        cover = cover.fuse(block(x-0.45, x+0.45, SPLIT, SPLIT+SEAM+0.4, 20, 43))

    tray = speaker_tray()
    cover = cover.fuse(tray).clean()
    body = body.clean()
    body.label, cover.label = "Front housing with latch catch", "Thumb-latch cover and speaker cradle"
    body.color, cover.color = Color(0.24, 0.26, 0.25), Color(0.21, 0.23, 0.22)
    return body, cover, tray


def fit_samples(body, tray):
    # An actual section of the finished part includes the bezel, bosses, and USB.
    front = block(-WIDTH, WIDTH, -HEIGHT, HEIGHT, -0.5, PCB_FRONT+0.7)
    usb_wing = block(BOARD_X+45, WIDTH, -14, 14, -0.5, USB_D+5.8)
    gauge = body & (face * front.fuse(usb_wing))
    gauge.label, tray.label = "Screen and USB fit check", "Speaker fit check"
    return gauge, tray


def latch_samples(body, cover):
    """True latch, catch and travel stops. Short guide rails stand in for the shell."""
    width, height = 34.8, 14.0
    # The leading surface of the receiver foot is parallel to the screen. This
    # gives the sample a flat bed contact in the production print orientation.
    def front(z):
        return (14.0 + z*sin(angle)) / cos(angle)

    sample_region = y_z_prism(-width/2, width, [
        (front(0), 0), (SPLIT, 0), (SPLIT, height), (front(height), height)])
    floor = body & sample_region
    foot = y_z_prism(-width/2, width, [
        (front(0), 0), (front(0)+2.8, 0), (front(height)+2.8, height),
        (front(height), height)])
    receiver = floor.fuse(foot)
    for side in (-1, 1):
        wall_x = side*16.35
        wall = block(wall_x-1.02, wall_x+1.02, 16, SPLIT, 2.5, height)
        lip_x = side*15.08
        lip = block(lip_x-2.18, lip_x+2.18, 16, SPLIT, GUARD_TOP+0.38, height)
        receiver = receiver.fuse(wall & sample_region, lip & sample_region)
    back = cover & block(-width/2, width/2, 18, DEPTH+1, -0.1, height)
    # The extra back-face area is a grip and a print foot for this narrow slice.
    grip = Pos(0, DEPTH, 16.5) * (Plane.XZ * extrude(
        RectangleRounded(width, 22.0, 2.0), amount=1.6))
    back = back.fuse(grip)
    for side in (-1, 1):
        # Match the longitudinal stop on the full cover's side guides.
        x = side*16.35
        back = back.fuse(block(x-1, x+1, SPLIT, SPLIT+SEAM+0.6, 1.0, 2.2))
    receiver, back = receiver.clean(), back.clean()
    receiver.label, back.label = 'Latch sample - receiver', 'Latch sample - press tab'
    return receiver, back


def quick_latch_samples(body, cover):
    """Short bench fixture for the same spring, catch and release travel."""
    width, rear = 32.9, 44.8
    half = width/2

    def leading(z):
        return (23.2 + z*sin(angle))/cos(angle)

    region = y_z_prism(-half, width, [(leading(0), 0), (rear, 0),
                        (rear, 18.0), (leading(18.0), 18.0)])
    receiver = body & region
    wall = block(15.20, half, 23, rear, 1.9, 13.5)
    lip = block(12.95, half, 23, rear, GUARD_TOP+0.38, 13.5)
    rail = wall.fuse(lip) & region
    receiver = receiver.fuse(rail, rail.mirror(Plane.YZ))
    # A shallow arch is both a grip and a flat printing foot. The spring nose
    # can move through the opening underneath it.
    foot = y_z_prism(-half,width,[(leading(10.8),10.8),(leading(10.8)+1.4,10.8),
                                  (leading(18)+1.4,18),(leading(18),18)])
    receiver = receiver.fuse(foot).clean()

    # Retain the production attachment around the root and the two overtravel
    # stops. The shell and the broad grip of the longer test are unnecessary.
    socket = cover & block(-15,15,63.45,66.55,2.0,GUARD_TOP)
    foot = Pos(0,66.7,9.65) * (Plane.XZ * extrude(
        RectangleRounded(30.6,18.4,1.25),amount=1.0))
    slider = socket.fuse(foot,thumb_spring(),*latch_guards())
    for sign in (-1,1):
        # These ears stop against the rear edge of the shorter receiver.
        x=sign*15.05
        slider=slider.fuse(block(x-0.95,x+0.95,rear,rear+2,5.0,9.0))
    slider = slider.clean()
    receiver.label, slider.label = 'Quick test - catch', 'Quick test - spring'
    return receiver, slider


def on_bed(part, orientation, x0, y0):
    item = orientation * part
    low = item.bounding_box().min
    item = Pos(x0-low.X, y0-low.Y, -low.Z) * item
    item.label = part.label
    return item


def write_plate(path, parts):
    mesh = Mesher()
    for part in parts:
        mesh.add_shape(part, linear_deflection=0.045, angular_deflection=0.12)
    mesh.write(path)


def write_latch_plate(filename, receiver, latch):
    for part in receiver,latch:
        if not part.is_valid or len(part.solids()) != 1:
            raise ValueError(f'Invalid or disconnected latch part: {part.label}')
    front = on_bed(receiver, face.location.inverse(), 5, 5)
    back = on_bed(latch, Rot(X=-90), 5, front.bounding_box().max.Y+5)
    write_plate(OUT / filename, [front,back])


def main():
    body, cover, tray = desk_wedge()
    gauge, speaker_gauge = fit_samples(body, tray)
    receiver, latch = latch_samples(body, cover)
    for part in (body, cover, gauge, speaker_gauge, receiver, latch):
        if not part.is_valid or len(part.solids()) != 1:
            raise ValueError(f"Invalid or disconnected part: {part.label}")
    assembled = Compound(children=[body, cover], label="Agent Pets thumb-latch desk wedge")
    export_step(assembled, OUT / "desk-wedge.step")
    housing = on_bed(body, face.location.inverse(), 5, 5)
    back = on_bed(cover, Rot(X=-90), 5, housing.bounding_box().max.Y+6)
    write_plate(OUT / "desk-wedge.3mf", [housing, back])
    front_gauge = on_bed(gauge, face.location.inverse(), 5, 5)
    # The speaker sample fits in the open window of the front sample.
    gauge_min = (face.location.inverse() * gauge).bounding_box().min
    tray_size = speaker_gauge.bounding_box().size
    tray_gauge = on_bed(speaker_gauge, Pos(0, 0, 0),
                        5-gauge_min.X-tray_size.X/2, 5-gauge_min.Y-tray_size.Y/2)
    write_plate(OUT / "fit-check.3mf", [front_gauge, tray_gauge])
    write_latch_plate('thumb-latch-fit-check.3mf', receiver, latch)
    write_latch_plate('thumb-latch-quick-test.3mf', *quick_latch_samples(body, cover))
    for part in (body, cover, gauge, speaker_gauge, receiver, latch):
        print(f"{part.label}: {part.volume/1000:.1f} cm3 of CAD solid")


if __name__ == "__main__":
    main()
