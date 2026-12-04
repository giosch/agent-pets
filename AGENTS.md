# Contributor instructions

Agent Pets is the ES3C35P ESP32-S3 touchscreen, its on-demand Python companion, the setup website, and a retained browser renderer. Read README.md and docs/architecture.md first. Hardware/build details are in docs/es3c35p.md; the remaining acceptance work is in docs/acceptance.md.

- Firmware: Arduino-ESP32, LovyanGFX and NimBLE-Arduino; not the retired C6 ESP-IDF/LVGL product. Build with tools/build_firmware.py. Do not flash attached hardware as an incidental test.
- Use “computer” in on-device setup and pairing instructions. Keep all display text and spoken prompts independent of the computer’s operating system.
- Python: host/agent_pets_habitat; host/habitat.py becomes the packaged cli.py. Install test dependencies with `python -m pip install -e '.[dev,usb,bluetooth]'`; run `python -m pytest host/tests`.
- Website: source in site; Node protocol/release tests and host/tests/companion_release_browser.cjs. Release and deployment procedure: docs/companion-release.md.
- Browser: host/tests/habitat_browser.cjs covers foreground operation. Do not imply it proves native demand-worker restart recovery. Browser improvements are deferred in docs/architecture.md.
- Preserve existing installed identity: ~/.agent-pets/gift, AgentPetsGift, io.agentpets.gift, ownership markers, stable launcher paths, and current transaction-journal fields. These are current data contracts despite their historical names.
- Preserve the exact bytes hashed by Monke approval packets, including tools/monke/plate_review.py and REVIEW.md. See docs/artwork.md before touching artwork. Do not regenerate reviewed outputs as a formatting operation.
- A/B updater, management ownership and offline bundle validation are maintained behavior. Chrome owns recipient firmware updates. Preserve the verified recovery baseline and upstream license notices.
- Never replace release bytes under an existing version or label CI/foreground execution as physical Mac acceptance. Record tests and limitations honestly; no normal release promotion until the acceptance checklist passes.
- Keep requirements and current limitations in the maintained docs. Do not add completed-work diaries or duplicate prototype plans.
