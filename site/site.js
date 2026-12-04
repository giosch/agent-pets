import {publishedRelease, setupCommand, control, windowsControl, targets} from './release.mjs';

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
  const available = !!release && release.platform === targets[platform.value];
  const requirements = {'macos-arm64':'Apple-silicon macOS 15+', windows:'Windows 11 x64', linux:'Ubuntu Desktop 26.04 LTS x64'};
  element('requirements').textContent = `Requires ${requirements[platform.value]}, Chrome, uv and Python 3.14. Copy the command, paste it into ${platform.value === 'windows' ? 'PowerShell' : 'your terminal'} and press Enter. Setup opens Connections in your browser.`;
  element('install').hidden = !available;
  element('ubuntu-access').hidden = !available || platform.value !== 'linux';
  element('ubuntu-permissions').hidden = platform.value !== 'linux' && location.hash !== '#ubuntu-permissions';
  element('desktop-preview-installed').hidden = !available || release.version !== '0.3.3' || platform.value === 'macos-arm64';
  const legacy = available && release.onboarding !== 'live-pet';
  element('previous-version').hidden = !legacy;
  element('legacy-finish').hidden = !legacy;
  element('journey-steps').hidden = legacy;
  element('copy-install').disabled = !available;
  element('copy-install').textContent = release?.preview ? 'Copy preview setup command' : 'Copy setup command';
  element('command').value = available ? setupCommand(release) : '';
  for (const button of commands) button.disabled = !targets[platform.value];
  const preview = release?.preview ? 'Preview for testing · ' : '';
  element('release').textContent = available ? preview + 'Companion ' + release.version + ' · matching display firmware included' :
    releaseError || (!platform.value ? 'Choose your platform for installation instructions.' : 'Checking available releases…');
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
async function selectPlatform() {
  const selected = platform.value;
  release = null;
  releaseError = '';
  element('copy-feedback').textContent = '';
  element('controls-feedback').textContent = '';
  element('controls-command').value = '';
  render();
  for (const link of deviceLinks) link.setAttribute('href','device/');
  if (targets[selected]) {
    try {
      const current = await publishedRelease(targets[selected]);
      if (platform.value !== selected) return;
      release = current;
      for (const link of deviceLinks) link.href = current.web_url;
    } catch {
      if (platform.value !== selected) return;
      releaseError = 'The installer listing is unavailable. Try again later. If you already installed the companion, you can still use Help and maintenance below.';
    }
  }
  render();
}
platform.onchange = selectPlatform;
element('copy-install').onclick = () => copy(element('command').value,'command','command-details','copy-feedback');
for (const button of commands) {
  button.onclick = () => copy((platform.value === 'windows' ? windowsControl : control)+' '+button.dataset.command,'controls-command','controls-command-details','controls-feedback');
}
await selectPlatform();
