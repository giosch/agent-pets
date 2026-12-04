import {publishedRelease, targets} from '../release.mjs';
try {
  const os = navigator.userAgentData?.platform || navigator.platform || '';
  const desktop = /^win/i.test(os) ? targets.windows : /linux/i.test(os) ? targets.linux : null;
  const release = desktop ? await publishedRelease(desktop).catch(() => publishedRelease()) : await publishedRelease();
  location.replace(release.web_url);
} catch (error) {
  document.getElementById('routing-status').textContent = error.message;
}
