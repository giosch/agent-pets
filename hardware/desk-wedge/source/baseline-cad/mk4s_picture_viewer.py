"""Generate the complete MK4S picture viewer and its two centered PLA plates.

Run with Python 3.12 and build123d 0.13.0 alongside desk_wedge.py,
wake_rocker.py and picture_viewer.py. All distances are in mm.
"""
from pathlib import Path
import sys

from OCP.BRepBuilderAPI import BRepBuilderAPI_NurbsConvert
from build123d import Compound, Keep, Plane, Pos, Rot, Solid, export_step, section

import desk_wedge as w
import picture_viewer as pv


BED_CENTER = (125,105)
REAR_DOWN = Pos(0,0,w.DEPTH)*Rot(X=-90)
FRONT_DOWN = w.face.location.inverse()


def print_blanks():
    outer,cavity = pv.blanks()
    # Where a show face meets the bed, a circular fillet initially grows
    # almost horizontally. Use the actual silhouette at each transition
    # and draft that outline back to the plate. The original 9 and 5 mm
    # rounds approach 45 degrees at depths of 2.64 and 1.46 mm.
    for orientation,height in ((FRONT_DOWN,2.64),(REAR_DOWN,1.46)):
        stock = orientation*outer
        join = Plane.XY.offset(height)
        outline = section(stock,join).faces()[0]
        land = Solid.extrude_taper(outline,(0,0,-height),41)
        # Convert the offset boundary curves before joining. This keeps
        # the drafted faces sewn to the shell on STEP export and reimport.
        land = Solid.cast(BRepBuilderAPI_NurbsConvert(land.wrapped,True).Shape())
        upper = stock.split(join,keep=Keep.TOP)
        outer = orientation.inverse()*upper.fuse(land).clean()
    return outer,cavity


def center(parts):
    box=Compound(children=parts).bounding_box()
    shift=Pos(BED_CENTER[0]-box.center().X,BED_CENTER[1]-box.center().Y,0)
    result=[]
    for part in parts:
        item=shift*part
        item.label=part.label
        result.append(item)
    return result


def build(destination):
    destination.mkdir(parents=True,exist_ok=True)
    parts=pv.assemble(*print_blanks())
    body,rear,key,pin,trim,sleeve_a,sleeve_b=parts
    export_step(Compound(children=parts,label="Picture viewer - MK4S - rocker II"),
                destination/'picture-viewer-MK4S.step')
    free=pv.firm_key(0)
    free.label=key.label
    main=w.on_bed(body,FRONT_DOWN,0,0)
    # Both desk undersides point to +Y on the plate, where PrusaSlicer's
    # Rear perimeter seam can run out of sight when the case is on a desk.
    lid=w.on_bed(rear,Rot(Z=180)*REAR_DOWN,0,main.bounding_box().max.Y+9)
    rocker=w.on_bed(free,Rot(Y=-90),main.bounding_box().max.X+9,0)
    axle=w.on_bed(pin,Pos(0,0,0),main.bounding_box().max.X+9,
                  rocker.bounding_box().max.Y+8)
    w.write_plate(destination/'01-case-and-rocker.3mf',center([main,lid,rocker,axle]))

    frame=w.on_bed(trim,Rot(Y=180)*FRONT_DOWN,0,0)
    bushes=[]
    for i,item in enumerate((sleeve_a,sleeve_b)):
        # Turn the longitudinal split toward the seam side of the plate.
        bushes.append(w.on_bed(item,Rot(Z=90)*FRONT_DOWN,
                               frame.bounding_box().max.X+8,8+i*17))
    w.write_plate(destination/'02-display-bezel.3mf',center([frame,*bushes]))


if __name__=="__main__":
    default=Path(__file__).resolve().parent/'mk4s-geometry'
    build(Path(sys.argv[1]) if len(sys.argv)>1 else default)
