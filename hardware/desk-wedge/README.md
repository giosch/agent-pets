# ES3C35P desk wedge

This is the USB-right enclosure with two rigid upper hooks, a replaceable lower thumb latch, and a top-left R13-507 wake button. The nominal shell is **122 × 66.9 × 68 mm** (width × depth × height), with the display tilted 15° back from vertical. The button projects above the shell.

## Print files

| File | Parts |
| --- | --- |
| [01 Case and thumb latch](print/01-case-and-thumb-latch.3mf) | Matched front housing and rear cover, plus the flat latch. Print both shell halves for this closure. |
| [02 Display bezel and retainers](print/02-bezel-and-retainers.3mf) | Bezel and the two split sleeves that hold it to the display posts. |
| [03 Thumb latch only](print/03-thumb-latch-only.3mf) | Identical latch for separate printing in PETG or for service. Use one latch per case. |
| [R13-507 insert and backing plate](print/button-inserts/button-16.30mm.3mf) | The Ø16.30 mm pair is the starting size for the R13-507. The switch's own nut holds the two pieces. |
| [04 Optional button hole gauges](print/04-button-hole-gauges.3mf) | Four individually selectable strips for Ø12, 16, 19, and 22 mm switch families. [Matching insert pairs](print/button-inserts/) are supplied. |

The 3MFs contain geometry in print orientation. Use the [assembly guide](ASSEMBLY.md) for material choices, how to install the spring and speaker, and the cover's opening motion.

## Reference and source

- [Hardware specifications](HARDWARE.md) lists the board, mounting and port dimensions, speaker, R13-507, and fasteners, with original drawings and the wiring reference.
- [Assembled closure](reference/assembled-closure.3mf) shows the front, back, and thumb latch in their closed positions. Use the oriented files above for printing.
- [Undrilled switch mount STEP](reference/button-mount-blanks.step) has separate editable insert and backing bodies. The [source guide](source/README.md) covers custom bores, rear catch dimensions, and regenerating the print files.
- [Panel-button baseline STEP](reference/panel-button-baseline.step) is editable reference geometry for the shell, bezel, and switch mount. It predates the rigid hooks and carries the old closure. The assembled closure and generator document the current rear mechanism.
