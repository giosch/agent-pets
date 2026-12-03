# Printing and assembly

## Print

1. Import [the case plate](print/01-case-and-thumb-latch.3mf) into your slicer. The front lies on the display face and the rear lies on the outer back. Both fit on an MK4S bed. The models are geometry-only 3MFs.
2. The shells, bezel, and switch mount can be printed in PLA. Use the latch on the case plate for an all-PLA print. For PETG, deselect that object and use [the separate latch plate](print/03-thumb-latch-only.3mf). Keep its broad face on the bed so the spring arms run along the layers. Inspect the two short square shoulders on the rear strikers in the slicer preview and use local supports if needed. Keep the engagement faces square when cleaning the print.
3. Print [the bezel and retainers](print/02-bezel-and-retainers.3mf) and the [Ø16.30 switch pair](print/button-inserts/button-16.30mm.3mf), or reuse prints that fit from the earlier USB-right case. If the switch feels tight or loose, use the [16 mm gauge strip](print/04-button-hole-gauges.3mf). Pass the barrel through from the smooth bed side and choose the smallest opening it passes through without force.

## Install the latch and electronics

1. Dry-fit the empty shells. Set the latch across the rear floor of the **front housing**, with its pad pointing rearward and its tooth pointing up. Seat both ends on the saddles. Loop a 2.5 mm zip tie through each saddle and over its latch end. Keep the tie heads forward of the saddles and trim the tails. The pad should move down and return freely. The raised shelf underneath stops excess travel.
2. Feed the bezel through the back onto the posts. Viewed from the front, the round ear is at upper right and the slotted ear is at lower left. Seat the two retainers, then mount the board with USB-C on the right using the four display screws. Reach the lower pair through the underside access holes. Make sure a USB plug can seat fully and the mic opening is clear.
3. Drop the switch insert into the top-left roof recess from outside. Put the matching backing plate flat underneath with its long edge across the housing. Fit the R13-507 and tighten its original nut against the plate. Check thread engagement across the **4.2 mm printed stack** and wire its two contacts to BOOT and ground as described in [Hardware specifications](HARDWARE.md).
4. Put the speaker in the rear cover with its outlet facing the top grille. Run the two remaining ties through the tray slots and around the speaker body. Put their heads below the shelf. Leave enough lead slack to tip the cover and unplug it. Keep the speaker and switch wires out of the hook and latch paths.

## Close and open

**Close.** Hold the rear cover with the bottom tipped out about 30°. Bring the top hooks in slightly low, raise them behind their ledges, then swing the bottom in until the thumb latch clicks. Check that both upper corners seat.

**Open.** Press the recessed rear pad **down** and swing the bottom out. When it is about 30° out, lower the tilted cover about 2 mm to clear the hooks and pull it back. Support it while disconnecting the speaker.

The released meshes were checked for closure and the opening path with the speaker and latch tie returns in place. Actual switch fit, release force, and seam tightness depend on the print. Check them with the empty case before installing the board.
