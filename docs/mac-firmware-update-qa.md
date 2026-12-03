# Mac browser firmware check

**Passed by user report, 2026-12-03:** all five steps below worked, explicitly
including the offline update and Bluetooth reconnect without re-pairing.

The Windows background tests passed rejection/interruption cases, both A/B slots,
lost acknowledgements and current-image failed-startup rollback. Both slots then
booted the known-good **0.2.2 / web-prototype-3** baseline, with preferences retained.
See [hardware evidence](firmware-update-qa.md). This checklist covers the remaining
real Chrome USB/offline update and post-update Bluetooth check.

Do this when convenient; Windows does not need foreground browser control.

1. Move the pet's USB cable to the Mac. Use the existing companion and its enrolled
   pet. In Connections, confirm USB and keep a coding session open. If installing
   the latest companion is needed, use the Copy install command on the
   [Mac test page](https://pets.giosch.com/test/?v=0.2.0a5). Connect any requested
   hooks and follow the agent's approval instructions.
2. On the pet, choose **Settings → Web setup**. In Chrome, open the
   [firmware update test page](https://pets.giosch.com/device/releases/web-update-qa-2/)
   and choose **Connect with USB**, then the Agent Pets port. The page should show
   installed firmware **0.2.2** and offered firmware **0.2.4 / web-update-qa-2**.
3. Choose **Save for offline use** and wait for the Saved confirmation. Temporarily
   disconnect **the Mac only** from the internet, reload this exact page, and check
   that the offered 0.2.4 firmware still appears. Choose **Connect with USB** again
   after reload. Keep USB connected.
4. Choose **Update display**. Wait for the confirmation that the same pet restarted
   successfully on **0.2.4 / web-update-qa-2**. A progress bar reaching 100% alone
   is not confirmation. If the reconnect needs help, choose Connect again and the
   same pet; report the message. Do not start another transfer automatically.
5. Restore the Mac's internet connection and choose **Done**. Confirm that the
   normal screen returns, saved preferences remain, and a fresh coding prompt
   reaches the pet. Unplug USB and send another prompt to check Bluetooth
   reconnection **without pairing again**.

Report which steps passed, the Mac model/chip, macOS version and Chrome version.
The subsequent physical tab-closure test also passed by maker report: firmware
stayed at 0.2.4 with no automatic transfer restart. Battery-fitted case recovery
remains a separate maker check. The intentionally unhealthy rollback probe is not
part of this page.
