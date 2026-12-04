export const control = '"$(uv tool dir)/agent-pets-habitat/bin/agent-pets"';
export function setupCommand(release) {
  const version = release.version;
  if (release.schema !== 1 || !/^\d+\.\d+\.\d+(?:(?:a|b|rc)\d+)?$/.test(version) ||
      release.platform !== 'macos-arm64' || release.python !== '3.14' ||
      release.tag !== 'companion-v' + version || !/^[a-f0-9]{40}$/.test(release.source)) throw Error('Invalid companion release');
  const name = `agent_pets_habitat-${version}-py3-none-any.whl`;
  const url = `https://github.com/giosch/agent-pets/releases/download/companion-v${version}/${name}`;
  const wheel = release.wheel || {}, firmware = release.firmware || {};
  if (wheel.file !== name || wheel.url !== url || !/^[a-f0-9]{64}$/.test(wheel.sha256) ||
      !Number.isInteger(wheel.size) || wheel.size <= 0 || wheel.size > 50*1024*1024 ||
      release.web_url !== `https://pets.giosch.com/device/releases/${version}/` ||
      firmware.version !== version || firmware.build !== release.source || firmware.board !== 'es3c35p' ||
      firmware.layout !== 'ab4m-v1' || !Number.isInteger(firmware.size) || firmware.size <= 0 || firmware.size > 0x400000 ||
      !/^[a-f0-9]{64}$/.test(firmware.sha256)) throw Error('Release files do not match');
  return `uv tool install --force --python 3.14 --no-python-downloads 'agent-pets-habitat @ ${url}#sha256=${wheel.sha256}' && ${control} setup --sha256 ${wheel.sha256}`;
}
export async function publishedRelease() {
  const preview = new URLSearchParams(location.search).has('preview');
  const feeds = preview ? ['/candidate.json', '/release.json'] : ['/release.json', '/candidate.json'];
  for (const feed of feeds) {
    try {
      const response = await fetch(feed, {cache:'no-store'});
      if (!response.ok) continue;
      const value = await response.json();
      setupCommand(value);
      if (feed === '/release.json' && value.preview) continue;
      return value;
    } catch { /* Try the explicit preview feed if no accepted release exists. */ }
  }
  throw Error('The next companion release is being prepared. Please check back soon.');
}
