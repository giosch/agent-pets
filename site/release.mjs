export const control = '"$(uv tool dir)/agent-pets-habitat/bin/agent-pets"';
export const windowsControl = "& (Join-Path (uv tool dir) 'agent-pets-habitat/Scripts/python.exe') -I -m agent_pets_habitat.cli";
export const targets = {'macos-arm64':'macos-arm64', windows:'windows-x64', linux:'ubuntu-26.04-x64'};
export function setupCommand(release) {
  const version = release.version;
  if (release.schema !== 1 || !/^\d+\.\d+\.\d+(?:(?:a|b|rc)\d+)?$/.test(version) ||
      !Object.values(targets).includes(release.platform) || release.python !== '3.14' ||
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
  const install = `uv tool install --force --python 3.14 --no-python-downloads 'agent-pets-habitat @ ${url}#sha256=${wheel.sha256}'`;
  return release.platform === 'windows-x64'
    ? `${install}; if ($LASTEXITCODE -eq 0) { ${windowsControl} setup --sha256 ${wheel.sha256} }`
    : `${install} && ${control} setup --sha256 ${wheel.sha256}`;
}
export async function publishedRelease(platform = 'macos-arm64') {
  if (!Object.values(targets).includes(platform)) throw Error('Choose a supported platform.');
  const preview = new URLSearchParams(location.search).has('preview');
  const base = platform === 'macos-arm64' ? '' : '/platforms/' + platform;
  const feeds = preview ? ['/candidate.json', '/release.json'] :
    (base ? ['/release.json'] : ['/release.json', '/candidate.json']);
  for (const feed of feeds) {
    try {
      const response = await fetch(base + feed, {cache:'no-store'});
      if (!response.ok) continue;
      const value = await response.json();
      setupCommand(value);
      if (value.platform !== platform) continue;
      if (feed === '/release.json' && value.preview) continue;
      return value;
    } catch { /* Try the explicit preview feed if no accepted release exists. */ }
  }
  throw Error('The next companion release is being prepared. Please check back soon.');
}
