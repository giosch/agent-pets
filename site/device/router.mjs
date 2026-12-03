import {publishedRelease} from '../release.mjs';
try {
  const release = await publishedRelease();
  location.replace(release.web_url);
} catch (error) {
  document.getElementById('routing-status').textContent = error.message;
}
