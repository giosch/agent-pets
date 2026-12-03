import {validateManifest, validateImage} from './protocol.mjs';

const base=new URL('./',import.meta.url);
const cacheName='agent-pets-web-'+base.pathname;
const indexName='agent-pets-offline-index';
const files=['./','./app.css','./app.mjs','./protocol.mjs','./sw.mjs','./firmware/release.json','./firmware/firmware.bin'];
const url=path => new URL(path,base).href;
// Published under an immutable release directory. Never replace a running updater.
self.addEventListener('install',event => event.waitUntil(Promise.resolve()));
self.addEventListener('activate',event => event.waitUntil(self.clients.claim()));
self.addEventListener('message',event => {
  if(event.data?.type!=='cache-release') return;
  event.waitUntil((async () => {
    let staging;
    try {
      const responses=await Promise.all(files.map(async file => {
        const response=await fetch(url(file),{cache:'no-store'});
        if(!response.ok) throw new Error('Part of this release is unavailable. Nothing was saved.');
        return response;
      }));
      const manifest=validateManifest(await responses[5].clone().json());
      await validateImage(manifest,await responses[6].clone().arrayBuffer());
      // Fetch and validate the entire release before creating a usable cache.
      staging=cacheName+'-'+crypto.randomUUID();
      const cache=await caches.open(staging);
      await Promise.all(responses.map((response,index)=>cache.put(url(files[index]),response)));
      await cache.put(url('./complete'),new Response(manifest.sha256));
      const index=await caches.open(indexName);
      const previous=await (await index.match(base.href))?.text();
      // One pointer swap publishes the complete cache. A failed resave retains the old one.
      await index.put(base.href,new Response(staging));
      const active=staging; staging=null;
      try {
        for(const name of await caches.keys())
          if(name.startsWith(cacheName+'-') && name!==active && name!==previous) await caches.delete(name);
      } catch(_) { /* Cleanup cannot invalidate a complete, published cache. */ }
      event.ports[0]?.postMessage({ok:true});
    } catch(error) { if(staging) await caches.delete(staging); event.ports[0]?.postMessage({ok:false,error:error.message}); }
  })());
});
self.addEventListener('fetch',event => {
  if(!event.request.url.startsWith(base.href) || event.request.method!=='GET') return;
  event.respondWith((async () => {
    const index=await caches.open(indexName);
    const active=await (await index.match(base.href))?.text();
    if(!active) return fetch(event.request);
    const cache=await caches.open(active);
    if(await cache.match(url('./complete'))) {
      const cached=await cache.match(event.request);
      if(cached) return cached;
      if(event.request.mode==='navigate') return cache.match(url('./'));
    }
    return fetch(event.request);
  })());
});
