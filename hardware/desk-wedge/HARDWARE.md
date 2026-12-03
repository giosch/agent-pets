# Hardware specifications

Dimensions are in millimetres. Left and right refer to the view from the desk, facing the display.

## LCDWIKI ES3C35P display board

| Item | Specification |
| --- | --- |
| PCB, in landscape | 101.50 wide × 54.50 high × 1.60 thick |
| Mounting pattern | Four Ø3.20 PCB holes on a 94.50 × 47.90 rectangle, dimensions between centres |
| Front glass assembly | 83.00 × 54.50. Visible pixel area 73.44 × 48.96. |
| Maximum board stack in vendor drawing | 10.50 from front glass to tallest rear component |
| Display and MCU | 3.5-inch capacitive touchscreen, ST77922 QSPI, 320 × 480 native, 480 × 320 landscape. ESP32-S3 with 16 MB flash and 8 MB OPI PSRAM. |
| Case datums | USB-C on the right, microphone at upper left. The model shifts the PCB 2.63 along the horizontal screen axis to centre the visible image. |
| USB cable | The shell passage was checked with a 15.4 × 8.4 rounded plug-body envelope. Actual overmolds vary. |

[LCDWIKI mechanical drawing](https://www.lcdwiki.com/res/ES3C35P/3.5inch_ESP32-S3_touch_Size.pdf) · [LCDWIKI product specification and interfaces](https://www.lcdwiki.com/res/ES3C35P/3.5inch_IPS_ESP32-S3_Specification_V1.0.pdf) · [Board product page and vendor data package](https://www.lcdwiki.com/3.5inch_ESP32-S3_Display)

For pin assignments, USB, power, and firmware provisioning, see the repository's [ES3C35P guide](../../docs/es3c35p.md). If a firmware build shows an upside-down image in this shell, the display mapping and touch mapping must be rotated together.

## Shin Chin R13-507 wake button

| Item | Specification |
| --- | --- |
| Switch type | Two-terminal, normally open momentary SPST, marked OFF–(ON) |
| Nominal panel cutout | Ø16.00. The R13-507A-05 drawing shows M16 × 1.0 threads and a Ø19 bezel. |
| Panel thickness | R13-507A-05 drawing specifies 6 mm maximum. The printed mount stacks to 4.2 mm before any supplied washer or gasket. |
| Print fit | Start with the Ø16.30 insert pair. The 16 mm gauge strip has Ø16.00, Ø16.30 and Ø16.60 holes. Check barrel fit and nut engagement with the actual switch. |
| Body and terminals | A centred Ø22.6 × 25 deep envelope under the backing plate was checked against the board, shell and speaker in the prior panel-button model. Check the actual soldered terminals and wire bend with the cover installed. |

[SCI switch series](https://www.sci.com.tw/product/r13-507-series-push-swith/) · [Manufacturer's Ø16 panel cutout listing](https://sci.en.taiwantrade.com/product/2303721) · [R13-507A-05 mounting drawing](https://datasheet.octopart.com/R13-507A-05-BR-Shin-Chin-datasheet-160425.pdf)

Wire one terminal to **BOOT (`GPIO0`)** and the other to **board ground**. This places the new switch in parallel with the board button. Verify the signal and ground pads with power and battery disconnected. A normal press uses the firmware's BOOT gestures, including deep-sleep wake. Holding the button during power-up or hard reset can select the flashing bootloader. [LCDWIKI board schematic](https://www.lcdwiki.com/res/ES3C35P/ESP32-S3%E5%8E%9F%E7%90%86%E5%9B%BE.pdf) · [Espressif boot-mode behaviour](https://docs.espressif.com/projects/esptool/en/latest/esp32s3/advanced-topics/boot-mode-selection.html)

## Speaker and fasteners

| Part | Quantity and fit |
| --- | --- |
| Kit speaker | One boxed speaker, approximately 40.5 × 28.5 × 10.0. Use the matching two-pin speaker plug and aim its opening toward the grille. Leave enough wire slack to tip out the cover and unplug it. |
| Screen screws | Four M3 × 6 button-head screws, as used in the fit check. Screw pilots are Ø2.50 in the printed posts. A long 2 mm hex key can reach the lower pair through the underside access holes. |
| Zip ties | Four mini ties, 2.5 wide. Two secure the speaker, and two secure the spring ends in the front housing. The original speaker build used 100–120 mm ties. |
| Button mounting | Switch's own nut and any supplied washer or gasket. |

The closure mesh was checked with the speaker envelope and the installed tie returns. The geometry has no dedicated battery cradle. Verify any fitted battery and its lead separately before using a battery-equipped build as a reference.
