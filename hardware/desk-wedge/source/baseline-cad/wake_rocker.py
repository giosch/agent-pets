"""Generate the left-USB desk wedge and the two-PLA-rocker corner plate.

Python 3.12, build123d 0.13.0. Keep desk_wedge.py in the same directory.
World axes are the same as the main shell. In the switch profiles, R points
out of the PCB and U points up along its plane. The origin is the released
BOOT plunger surface in LCDWIKI's ES3C35P board STEP, after the 180° turn.
"""
from math import cos, radians, sin
from pathlib import Path

from build123d import (Align, Color, Compound, Cone, Cylinder, Plane, Polygon,
                       Pos, RectangleRounded, Rot, SlotOverall, export_step,
                       extrude, loft)

import desk_wedge as w


OUT = Path(__file__).resolve().parent / "left-usb"
BOOT_X, BOOT_V, BOOT_D = -50.114, -13.70, 11.35
boot = w.face.from_local_coords((BOOT_X, BOOT_V, BOOT_D))
switch_frame = Pos(0, boot.Y, boot.Z) * Rot(X=-w.TILT)
PIVOT_U = 18.90
pivot = switch_frame * Pos(0, 0, PIVOT_U)
PY, PZ = pivot.position.Y, pivot.position.Z
KEY_X, KEY_Y = -50.10, 45.0
LEFT, RIGHT = -56.70, -43.50
SPRING_WIDTH = 2.80
ROOF = w.HEIGHT - w.TOP_WALL
GAP, NOSE_RADIUS = 0.25, 0.82
STOP_ANGLE = 1.65
HEEL_R, HEEL_U, HEEL_RADIUS = 4.38, 0.0, 1.25
PRELOAD = 0.16
variants = (("Light", 1.15, 1), ("Firm", 1.80, 2))


def journal(x1, x2, y, z, radius):
    return Pos(x1, y, z) * Rot(Y=90) * Cylinder(
        radius, x2-x1, align=(Align.CENTER, Align.CENTER, Align.MIN))


def rotated_point(r, u, degrees):
    angle = radians(degrees)
    return (r*cos(angle)+(u-PIVOT_U)*sin(angle),
            PIVOT_U-r*sin(angle)+(u-PIVOT_U)*cos(angle))


def moving_pose(degrees):
    return Pos(0, PY, PZ)*Rot(X=-degrees)*Pos(0, -PY, -PZ)


def installed_deflection(degrees):
    angle = radians(degrees)
    # The flat wear pad spans U=4.65 to 5.15. Seat its least deflected edge
    # against the wall throughout the stroke. The beam is relaxed on the bed.
    needed = []
    for u in (4.65,5.15):
        fraction = (16.35-u)/(16.35-4.65)
        shape = fraction*fraction*(3-fraction)/2
        needed.append(((3.72+PRELOAD-(u-PIVOT_U)*sin(angle))/cos(angle)-3.72)/shape)
    return max(needed)


def spring(thickness, deflection=0.0):
    # Printed relaxed. In service the fixed pad deflects the tip rearward.
    # The cubic is the small-deflection shape of an end-loaded cantilever.
    ends = [(4.35, 3.90, .80), (4.65, 3.72, 1.06), (5.15, 3.72, 1.0),
            (6.15, 3.84, 1.0), (9.50, 3.55, 1.0), (12.50, 3.20, 1.0),
            (14.10, 3.18, 1.04), (15.40, 3.15, 1.26), (16.35, 2.95, 1.40)]
    front, back = [], []
    for u, r, taper in ends:
        fraction = min(1, max(0, (16.35-u)/(16.35-4.65)))
        r += deflection*fraction*fraction*(3-fraction)/2
        front.append((r, u))
        back.append((r+thickness*taper, u))
    return switch_frame * w.y_z_prism(LEFT, SPRING_WIDTH, front + back[::-1])


def nose():
    # Gradually bring the foot forward across the print layers. Only the
    # narrow, rounded center lands on the moving part of the tactile switch.
    sections = []
    for x, gap in [(LEFT,3.80), (-54.0,3.30), (-51.0,.45),
                   (BOOT_X-.66,GAP), (BOOT_X+.66,GAP), (-48.30,1.48)]:
        a = gap+NOSE_RADIUS
        outline = [(5.6, -.85), (a, -NOSE_RADIUS)]
        for i in range(1, 16):
            ang = radians(-90 - i*180/16)
            outline.append((a+NOSE_RADIUS*cos(ang), NOSE_RADIUS*sin(ang)))
        outline += [(a,NOSE_RADIUS), (5.6,.85)]
        sections.append(Pos(x,0,0) * (Plane.YZ * Polygon(*outline, align=None)))
    return switch_frame * loft(sections, ruled=True)


def rocker(thickness, marks, deflection=0.0):
    profile = [(3.6,-1.08),(8.9,-1.08),(12.95,1.30),(13.05,6.28),
               (5.5,15.65),(1.13,19.75),(-.85,18.16),(3.6,14.03),
               (10.68,5.55),(10.72,3.55),(9.43,2.48),(4.05,1.08),(3.6,.92)]
    leg = switch_frame * w.y_z_prism(LEFT, -48.30-LEFT, profile)
    heel = switch_frame * journal(LEFT, -54.05, HEEL_R, HEEL_U, HEEL_RADIUS)
    hub = journal(LEFT, RIGHT, PY, PZ, 2.48)
    # Both the saddle and cap start on the outward cheek for side-down printing.
    saddle = w.y_z_prism(LEFT, RIGHT-LEFT, [
        (PY-.72, PZ-.45),(PY+.10,PZ-1.36),(38.8,62.07),(44.6,63.93),
        (48.9,64.06),(48.9,65.06),(43.4,65.06),(38.2,64.11),(PY+.3,PZ+.96)])
    # A low oval pad with a broad base. The opening passes the complete cap.
    cap_sections = [Pos(KEY_X,KEY_Y,z)*RectangleRounded(width,depth,r) for
                    z,width,depth,r in [(64.82,13.20,10.20,3.0),
                    (67.95,13.20,10.20,3.0),(68.65,12.4,9.4,2.85)]]
    cap = loft(cap_sections, ruled=True)
    # The rear tongue seats gently against the roof in the released position.
    seat = w.y_z_prism(LEFT+.5, RIGHT-LEFT-1.0, [
        (47.5,64.25),(50.75,64.32),(51.55,64.82),
        (51.55,ROOF),(50.55,ROOF),(49.25,65.12),(47.5,65.09)])
    part = leg.fuse(nose(), heel, hub, saddle, cap, seat, spring(thickness,deflection))
    # Relieve the middle of the hub where it passes the already-installed
    # upper screen screw. The two outer bearing surfaces retain the full bore.
    screw_x = -w.BOARD_X-w.HOLE_X
    screw_relief = w.y_z_prism(screw_x-3.25,6.50,[
        (PY-4.8,PZ-4.5),(PY-.80,PZ-4.5),(PY-.80,PZ-1.7),
        (PY-1.62,PZ-.65),(PY-4.8,PZ-.65)])
    cut = [journal(LEFT-.3,RIGHT+.3,PY,PZ,1.64),screw_relief]
    for index in range(marks):
        x = KEY_X + (index-(marks-1)/2)*2.05
        cut.append(Pos(x,KEY_Y,68.35) * extrude(SlotOverall(3.6,.77,rotation=90),amount=1))
    return part.cut(*cut).clean()


def receiver_features():
    cheeks = []
    # Blind at the outside and accessible from the center of the enclosure.
    for x1, x2 in [(-59.8,LEFT-.24), (RIGHT+.24,-40.64)]:
        cheek = journal(x1,x2,PY,PZ,2.58).fuse(
            w.block(x1,x2,PY-2.53,PY+2.53,PZ,ROOF+.60))
        cheeks.append(cheek.cut(journal(max(x1-.1,-59.18),x2+.1,PY,PZ,1.60)))
    # Both stops are outside the PCB's left edge. One supports the return
    # spring and the other catches a rigid shoulder at the end of a press.
    rest_pad = switch_frame*w.block(-61.,-53.97,1.70,3.72+PRELOAD,4.55,5.85)
    stop_face = rotated_point(HEEL_R,HEEL_U,STOP_ANGLE)[0]-HEEL_RADIUS
    end_stop = switch_frame*w.block(-61.,-54.05,.90,stop_face,-1.35,1.10)
    cap_slot = Pos(KEY_X,KEY_Y,ROOF-.4)*extrude(
        RectangleRounded(14.14,11.38,3.35), amount=w.TOP_WALL+1.1)
    # The cap moves rearward a fraction as it rotates downward.
    return cheeks+[rest_pad,end_stop], cap_slot


def pivot_pin():
    # A common, flat-sided printed pin. A slight taper at the handle seats in
    # the fixed inner cheek. The rocker turns on the smaller parallel shank.
    shank = journal(-58.92,-40.52,PY,PZ,1.45)
    shank = shank.fuse(Pos(-59.12,PY,PZ)*Rot(Y=90)*Cone(
        1.18,1.45,.85,align=(Align.CENTER, Align.CENTER, Align.MIN)))
    collar = Pos(-41.97,PY,PZ)*Rot(Y=90)*Cone(
        1.46,1.64,1.45,align=(Align.CENTER, Align.CENTER, Align.MIN))
    handle = w.y_z_prism(-40.59,5.80,[
        (PY-2.15,PZ-1.08),(PY+7.9,PZ-1.08),(PY+8.55,PZ-.42),
        (PY+8.55,PZ+.52),(PY+7.85,PZ+1.18),(PY+1.8,PZ+1.85),(PY-.7,PZ+1.85),
        (PY-1.65,PZ+.95)])
    return shank.fuse(collar,handle).cut(
        w.block(-61,-33,PY-3,PY+9,PZ-4,PZ-1.08)).clean()


def corner_sample(body):
    # Two proven screw seats index the real PCB. A thin front strip connects
    # them. The left edge is open at the USB socket for a powered test.
    strip = w.face*w.block(-62,-46.50,-28.9,27.95,-4.5,w.PCB_FRONT+.04)
    roof = w.block(-62,-39.45,7,53,59.63,69.4)
    cheek = w.block(-62,-53.55,5.3,40.3,41.2,65.)
    patch = body & strip.fuse(roof,cheek)
    # Side-down, the wide end of each wedge supports the standoff as it grows.
    for v in (-w.HOLE_V,w.HOLE_V):
        ramp = Pos(0,v+1.35,0)*(Plane.XZ*extrude(Polygon(
            (-58.2,1.80),(-51.58,1.80),(-51.58,w.PCB_FRONT-.16),
            (-52.4,w.PCB_FRONT-.20),(-58.2,2.57),align=None),amount=2.70))
        patch = patch.fuse(w.face*ramp)
    return patch.clean()


def assembly(blanks=None, usb_edge=1.0):
    body, cover, _ = w.desk_wedge(usb_left=True, blanks=blanks, usb_edge=usb_edge)
    body = w.square_latch_keeper(body)
    fixed, aperture = receiver_features()
    body = body.fuse(*fixed).cut(aperture, journal(-59.18,-40.55,PY,PZ,1.60)).clean()
    body.label, cover.label = "Left USB housing", "Rear cover and speaker cradle"
    return body, cover


def build():
    OUT.mkdir(exist_ok=True)
    body, cover = assembly()
    fixture, axle = corner_sample(body), pivot_pin()
    receiver = w.updated_latch_receiver(body, cover)
    fixture.label, axle.label = "Corner fixture - two screen screws", "Shared pivot pin"
    keys = []
    for name,thickness,marks in variants:
        key = rocker(thickness,marks)
        key.label = f"{name} rocker - {marks} groove" + ("s" if marks>1 else "")
        keys.append(key)
    for part in (body,cover,fixture,*keys,axle,receiver):
        print(part.label, len(part.solids()), round(part.volume/1000,3),'cm3',flush=True)
        if not part.is_valid or len(part.solids()) != 1:
            raise ValueError(f"Invalid or disconnected part: {part.label}")
    side_down = Rot(Y=-90)
    base = w.on_bed(fixture,side_down,3,3)
    row_y = base.bounding_box().max.Y+4
    a = w.on_bed(keys[0],side_down,3,row_y)
    b = w.on_bed(keys[1],side_down,a.bounding_box().max.X+4,row_y)
    pin = w.on_bed(axle,Pos(0,0,0),b.bounding_box().max.X+4,row_y)
    w.write_plate(OUT/'wake-corner-test.3mf',[base,a,b,pin])
    # The angled front arch starts on the bed, matching the full housing.
    w.write_plate(OUT/'latch-receiver-v2.3mf',[w.on_bed(receiver,w.face.location.inverse(),3,3)])
    housing = w.on_bed(body,w.face.location.inverse(),5,5)
    rear = w.on_bed(cover,Rot(X=-90),5,housing.bounding_box().max.Y+6)
    w.write_plate(OUT/'left-usb-enclosure.3mf',[housing,rear])
    installed = rocker(variants[0][1],1,installed_deflection(0))
    installed.label, axle.label = "Light wake rocker (installed)", "Wake rocker pivot"
    installed.color, axle.color = Color(.20,.49,.43),Color(.43,.45,.43)
    export_step(Compound(children=[body,cover,installed,axle],label="Left USB desk wedge"),
                OUT/'left-usb-enclosure.step')
    return body,cover,fixture,axle,keys


if __name__ == "__main__":
    build()
