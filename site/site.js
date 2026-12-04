import {publishedRelease, setupCommand, control} from './release.mjs';

const element = id => document.getElementById(id);
const platform = element('platform');
const commands = [...document.querySelectorAll('[data-command]')];
const deviceLinks = [...document.querySelectorAll('a[href="device/"]')];
let release;
let releaseError = '';

async function copy(command, fieldId, detailsId, feedbackId) {
  const field = element(fieldId);
  field.value = command;
  try {
    await navigator.clipboard.writeText(command);
    element(feedbackId).textContent = 'Copied. Run the command in your terminal.';
  } catch {
    element(detailsId).open = true;
    field.focus();
    field.select();
    element(feedbackId).textContent = 'Command selected. Copy it and run it in your terminal.';
  }
}

function render() {
  const available = !!release && release.platform === platform.value;
  element('install').hidden = !available;
  const legacy = available && release.onboarding !== 'live-pet';
  element('previous-version').hidden = !legacy;
  element('journey-steps').hidden = legacy;
  element('copy-install').disabled = !available;
  element('command').value = available ? setupCommand(release) : '';
  element('controls-command').value = '';
  for (const id of ['copy-feedback','controls-feedback']) element(id).textContent = '';
  for (const button of commands) button.disabled = !available;
  const preview = release?.preview ? 'Preview for testing · ' : '';
  element('release').textContent = available ? preview + 'Companion ' + release.version :
    releaseError || (!platform.value ? 'Choose your platform for installation instructions.' :
    release ? 'A companion installer for this platform is not available yet.' : 'Checking available releases…');
}

const detected = navigator.userAgentData?.platform || navigator.platform || '';
platform.value = /win/i.test(detected) ? 'windows' : /linux/i.test(detected) ? 'linux' : '';
// Browsers can hide the processor architecture. Let the owner choose on ambiguous systems.
if (/mac/i.test(detected) && navigator.userAgentData?.getHighEntropyValues) {
  try {
    const {architecture} = await navigator.userAgentData.getHighEntropyValues(['architecture']);
    if (architecture === 'arm' && !platform.value) platform.value = 'macos-arm64';
  } catch { /* The platform selector also works without client hints. */ }
}
platform.onchange = render;
element('copy-install').onclick = () => copy(element('command').value,'command','command-details','copy-feedback');
for (const button of commands) {
  button.onclick = () => copy(control+' '+button.dataset.command,'controls-command','controls-command-details','controls-feedback');
}
try {
  release = await publishedRelease();
  for (const link of deviceLinks) link.href = release.web_url;
} catch (error) {
  releaseError = error.message;
}
render();
