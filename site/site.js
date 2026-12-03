import {publishedRelease, setupCommand, control} from './release.mjs';
async function copy(command, fieldId, detailsId, feedbackId) {
  const field = document.getElementById(fieldId);
  field.value = command;
  try {
    await navigator.clipboard.writeText(command);
    document.getElementById(feedbackId).textContent = 'Copied. Paste into Terminal and press Return.';
  } catch {
    document.getElementById(detailsId).open = true;
    field.focus();field.select();
    document.getElementById(feedbackId).textContent = 'Command selected. Copy it, then paste into Terminal.';
  }
}
try {
  const release = await publishedRelease();
  const command = setupCommand(release);
  document.getElementById('release').textContent = `${release.preview ? 'Preview for testing · ' : ''}Companion ${release.version} · matching display firmware included`;
  document.getElementById('command').value = command;
  const button = document.getElementById('copy-install');
  button.disabled = false;
  button.textContent = release.preview ? 'Copy preview setup command' : 'Copy setup command';
  button.onclick = () => copy(command,'command','command-details','copy-feedback');
  for (const link of document.querySelectorAll('a[href="device/"]')) link.href = release.web_url;
} catch (error) {
  document.getElementById('release').textContent = error.message;
}
for (const button of document.querySelectorAll('[data-command]')) {
  button.onclick = () => copy(control+' '+button.dataset.command,'controls-command','controls-command-details','controls-feedback');
}
