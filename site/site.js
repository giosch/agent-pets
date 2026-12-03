async function release() {
  const status = document.getElementById('release');
  try {
    const response = await fetch('release.json', {cache: 'no-store'});
    if (!response.ok) throw new Error('No published gift release');
    const data = await response.json();
    const url = new URL(data.url);
    if (url.protocol !== 'https:' || url.hostname !== 'github.com' || !url.pathname.startsWith('/giosch/agent-pets/releases/download/gift-v')) throw new Error('Invalid release');
    const button = document.getElementById('download');
    button.href = url.href;
    button.hidden = false;
    status.textContent = 'Version ' + data.version + ' · includes display firmware';
  } catch {
    status.textContent = 'The Mac download is being prepared. Check back here when your gift is ready.';
  }
}
release();
