# Rework the desk wedge

All source dimensions use millimetres. In assembled coordinates X points right, Y points rearward, and Z points up. Release files live in [print/](../print/) and [reference/](../reference/).

## Rear closure and shell

`hook_latch_viewer.mjs` modifies the two shell meshes from `closure-input.3mf`. That input is the previous USB-right panel-button case and exists to make regeneration independent of an external download. Use the current generated files for printing.

| Change | Edit in the generator |
| --- | --- |
| Upper hooks, fixed ledges, seating stops and side alignment | `hinge()` |
| Replaceable spring, zip-tie saddles, stop, strikers and access pocket | `bottomLatch()` |
| Opening pose and clearance checks | `pivot`, `releaseAngle`, `unhookDrop`, `latchTravel`, and `assertMotion()` |

Run the following from the `desk-wedge` directory with Node.js 24 and Python 3.10 or later. The build uses Manifold 3.5.5 and the Python standard library.

```sh
npm install --prefix source --no-save --package-lock=false manifold-3d@3.5.5
python source/build_closure.py --output /path/to/your/build-folder
```

The build produces the geometry-only case plate, separate latch plate, and assembled closure reference. It checks mesh topology, closure engagement, and the sampled swing and removal path with the speaker envelope and the latch ties. The other print files are unchanged derivatives of the baseline CAD.

For upstream changes to the shell or bezel, the [baseline build123d source](baseline-cad/) and [baseline STEP assembly](../reference/panel-button-baseline.step) provide editable solids. Run `panel_button_viewer.py --output /path/to/baseline-build` with Python 3.12 and `build123d==0.13.0`. Its first plate supplies the input for the closure generator. Recheck the swing after upstream changes that affect the rear seam or any of the internal components. Edit the final hook-and-swing closure in the generator and use the assembled mesh as the fit reference.

## Change the button bore

The shell recess is shared by all insert sizes. To drill the two [STEP blanks](../reference/button-mount-blanks.step) in CAD, put a through-hole at XY `(0, 0)` in the insert and at `(40, 0)` in the backing plate. The backing bore is 0.25 mm wider. The top part is 2.60 mm thick and the backing plate is 1.60 mm thick.

For a custom printable pair from 8.00 to 23.00 mm bore diameter, use the same Python 3.12 and build123d environment:

```sh
python source/baseline-cad/panel_button_viewer.py --insert-only --diameter 17.4 --output /path/to/custom-button
```

The diameter is the modeled bore, including any clearance you choose. Changing just the bore allows the two small parts to be reprinted on their own.
