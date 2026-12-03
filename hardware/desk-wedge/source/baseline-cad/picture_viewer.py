"""Build the two PLA print plates and the assembled picture-viewer STEP.

Python 3.12, build123d 0.13.0. Run this file alongside desk_wedge.py and
wake_rocker.py. Dimensions are in mm. The bezel is modelled in the LCD's
coordinate system: X right, V down, D from the face into the housing.
"""
from math import cos, hypot, sqrt, tan
from pathlib import Path

from OCP.BRepFilletAPI import BRepFilletAPI_MakeFillet
from build123d import (Color, Compound, Cone, Edge, Face, Plane, Polygon, Pos,
                       RectangleRounded, Rot, SlotOverall, Solid, Sphere, Wire,
                       export_step, extrude, loft)

import desk_wedge as w
import wake_rocker as wake


OUT = Path(__file__).resolve().parent / "picture-viewer"
PUTTY = Color(.73, .69, .62)
GRAPHITE = Color(.205, .21, .20)
FRONT_RADIUS, INNER_FRONT_RADIUS = 9.0, 6.45
FLANGE_FRONT, FLANGE_BACK = 1.33, 2.55
FLANGE_WIDTH, FLANGE_HEIGHT = 82.4, 57.8
POSTS = ((-w.BOARD_X-w.HOLE_X, w.HOLE_V), (-w.BOARD_X+w.HOLE_X, -w.HOLE_V))
SLEEVE_HEIGHT = w.PCB_FRONT - FLANGE_BACK - .24


def front_blend(half_width, floor, roof, rear, face_depth, radius, front_radius):
    def front(z):
        return z*tan(w.angle) + face_depth/cos(w.angle)

    profile = Plane.YZ * Polygon((front(floor),floor), (rear,floor),
                                 (rear,roof), (front(roof),roof), align=None)
    prism = Pos(-half_width,0,0) * extrude(profile, amount=2*half_width)
    blend = BRepFilletAPI_MakeFillet(prism.solids()[0].wrapped)
    for edge in prism.edges():
        size = edge.bounding_box().size
        upright = size.Z > roof-floor-.01 and size.Y > 5
        blend.Add(front_radius if upright else radius, edge.wrapped)
    blend.Build()
    if not blend.IsDone():
        raise ValueError("Front corner blend failed")
    return Solid.cast(blend.Shape())


def heel_section(z, inside):
    # A common rounded plan corner wraps the two sides into the rear face.
    # Both ends of each side spline are tangent to the adjacent plan edges.
    u = max(0, 1-z/10)
    profile = u**1.8
    gradient = .18*u**.8
    side = 61.65 - 6.85*profile
    rear = 68.65 - 3.60*profile
    radius = 5.2 + 3.1*profile
    toe = 62.25
    if inside:
        side -= w.SIDE_WALL*hypot(1, 6.85*gradient)
        rear -= w.BACK_WALL*hypot(1, 3.60*gradient)
        # At the heel the side and back both slope outwards. Tightening
        # the inner corner by a full wall would leave a thin diagonal.
        radius += 2.2*profile - w.SIDE_WALL
        toe -= w.SIDE_WALL
    tangent = rear-radius
    quarter = radius/sqrt(2)
    low_y, start = -12.0, 9.0
    def line(a,b):
        return Edge.make_line((*a,z),(*b,z))
    def bezier(*p):
        return Edge.make_bezier(*[(*v,z) for v in p])
    def arc(a,b,c):
        return Edge.make_three_point_arc((*a,z),(*b,z),(*c,z))
    edges = [
        line((-toe,low_y),(toe,low_y)), line((toe,low_y),(toe,start)),
        bezier((toe,start),(toe,start+17),(side,tangent-13),(side,tangent)),
        arc((side,tangent),(side-radius+quarter,tangent+quarter),(side-radius,rear)),
        line((side-radius,rear),(-side+radius,rear)),
        arc((-side+radius,rear),(-side+radius-quarter,tangent+quarter),(-side,tangent)),
        bezier((-side,tangent),(-side,tangent-13),(-toe,start+17),(-toe,start)),
        line((-toe,start),(-toe,low_y)),
    ]
    return Face(Wire(edges))


def heel_envelope(inside):
    # Above the return the limit is outside the ordinary shell. A generous
    # upper block avoids extrapolating the surface through the tall walls.
    sections = [heel_section(z,inside) for z in (-.35,1.5,3.5,5.7,7.9,10)]
    return loft(sections).fuse(w.block(-70,70,-16,76,9.98,73))


def blanks():
    outer = front_blend(61,0,w.HEIGHT,w.DEPTH,0,5,FRONT_RADIUS)
    cavity = front_blend(61-w.SIDE_WALL,w.FLOOR,w.HEIGHT-w.TOP_WALL,
                         w.DEPTH-w.BACK_WALL,w.FACE_WALL,2.2,INNER_FRONT_RADIUS)
    hollow = cavity & heel_envelope(True)
    # Preserve the tested leaf up to its root datum. Only the two outer
    # heel corners need the deeper interior return.
    spring_root = cavity & w.block(-15.4,15.4,60.8,63.8,w.FLOOR,9.1)
    return (outer & heel_envelope(False)).clean(), hollow.fuse(spring_root).clean()


def rounded(wid, height, radius, d, depth):
    return Pos(0,0,d)*extrude(RectangleRounded(wid,height,radius),amount=depth)


def flange_outline(grow, d, thickness, posts=POSTS):
    # Most of the retaining land is above and below the display.
    plate = rounded(FLANGE_WIDTH+2*grow,FLANGE_HEIGHT+2*grow,5.05+grow,d,thickness)
    # Two diagonal ears register the trim on the existing screen posts.
    for x,v in posts:
        inner = 39 if x>0 else -39
        width = 9.0+2*grow
        outline = Pos((x+inner)/2,v,d)*extrude(
            SlotOverall(abs(x-inner)+width,width),amount=thickness)
        plate = plate.fuse(outline)
    return plate


def bezel_and_seat(posts=POSTS):
    # The narrow front land surrounds a shallower chamfer. The flange is
    # wider than the front opening and can't pass through it.
    front = rounded(79.9,55.4,3.45,.08,FLANGE_FRONT-.08+.10)
    trim = front.fuse(flange_outline(0,FLANGE_FRONT,FLANGE_BACK-FLANGE_FRONT,posts))
    sightline = loft([Pos(0,0,d)*RectangleRounded(width,height,r) for d,width,height,r in (
        (-.4,78.15,53.65,2.575),(.18,78.15,53.65,2.575),
        (1.26,76,51.5,1.50),(3.3,76,51.5,1.50))],ruled=True)
    trim = trim.cut(sightline)
    for i,(x,v) in enumerate(posts):
        # One round datum, one slot for lateral shrink over the ~95 mm span.
        hole = w.pin(x,v,1,6.15,3) if i==0 else Pos(x,v,1)*extrude(
            SlotOverall(6.95,6.15),amount=3)
        trim = trim.cut(hole)
    through = rounded(80.4,55.9,3.70,-1,5)
    pocket = flange_outline(.25,FLANGE_FRONT,2.15,posts)
    for x,v in posts:
        pocket = pocket.cut(w.pin(x,v,0,5.60,5))
    return trim.clean(), through.fuse(pocket).clean()


def retainer_sleeve():
    # Small compliant flats grip the post with 0.04 mm nominal squeeze per
    # side. A split allows the sleeve to relax and the board traps it in use.
    shell = w.pin(0,0,0,8.4,SLEEVE_HEIGHT)
    bore = w.pin(0,0,-.1,6.1,SLEEVE_HEIGHT+.2) & w.block(
        -4,4,-2.76,2.76,-.2,SLEEVE_HEIGHT+.3)
    lead = Cone(3.15,2.70,.60,align=w.MIN_Z)
    split = w.block(0,5,-.48,.48,-.2,SLEEVE_HEIGHT+.3)
    return shell.cut(bore,lead,split).clean()


def firm_key(deflection):
    thickness = next(thick for name,thick,_ in wake.variants if name=="Firm")
    key = wake.rocker(thickness,0,deflection)
    dish = Pos(wake.KEY_X,wake.KEY_Y,68.65+24-.36)*Sphere(24)
    return key.cut(dish).clean()


def assemble(outer,cavity):
    body,cover = wake.assembly((outer,cavity),usb_edge=.45)
    trim,seat = bezel_and_seat()
    body = ((body.cut(w.face*seat)) & outer).clean()
    cover = (cover & outer).clean()
    installed = firm_key(wake.installed_deflection(0))
    pin = wake.pivot_pin()
    spacers = [w.face*Pos(x,v,FLANGE_BACK)*retainer_sleeve() for x,v in POSTS]
    parts = [body,cover,installed,pin,w.face*trim,*spacers]
    names = ["Front housing", "Rear cover with thumb latch and speaker cradle",
             "II wake rocker", "Wake rocker pivot", "Graphite display bezel",
             "Bezel retainer A", "Bezel retainer B"]
    for i,(name,part) in enumerate(zip(names,parts)):
        part.label,part.color = name,(PUTTY if i<4 else GRAPHITE)
        if not part.is_valid or len(part.solids())!=1:
            raise ValueError(f"Invalid or disconnected solid: {name}")
        print(name,round(part.volume/1000,2),"cm3",flush=True)
    return parts


def build():
    OUT.mkdir(exist_ok=True)
    parts = assemble(*blanks())
    body,cover,_,pin,installed_trim,_,_ = parts
    trim = w.face.location.inverse()*installed_trim
    free_key,sleeve = firm_key(0),retainer_sleeve()
    names = [part.label for part in parts]
    export_step(Compound(children=parts,label="Picture viewer - left USB - rocker II"),
                OUT/"picture-viewer.step")
    free_key.label, trim.label = names[2], names[4]
    housing = w.on_bed(body,w.face.location.inverse(),5,5)
    rear = w.on_bed(cover,Rot(X=-90),5,housing.bounding_box().max.Y+6)
    key = w.on_bed(free_key,Rot(Y=-90),134,8)
    axle = w.on_bed(pin,Pos(0,0,0),134,key.bounding_box().max.Y+6)
    w.write_plate(OUT/"01-housing-and-rocker-II.3mf",[housing,rear,key,axle])
    bezel = w.on_bed(trim,Rot(X=180),5,5)
    bushings = []
    for i in range(2):
        sleeve.label = names[5+i]
        bushings.append(w.on_bed(sleeve,Pos(0,0,0),bezel.bounding_box().max.X+6,8+15*i))
    w.write_plate(OUT/"02-display-bezel.3mf",[bezel,*bushings])
    return parts


if __name__ == "__main__":
    build()
