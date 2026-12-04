import {SerialRPC, validateManifest, validateImage, requireWeb, streamFirmware, verifyUpdate, sleep} from './protocol.mjs';

const $ = id => document.getElementById(id);
let link, info, manifest, image, busy=false, verifying=false, setting=false, connecting=false, done=false, aborter, selectedPort, expectedUnit;
const intentKey='agent-pets-update-intent-v1';
const say = (id, text, error=false) => { $(id).textContent=text; $(id).classList.toggle('error',error); };
const savedIntent = unit => { try { return JSON.parse(localStorage.getItem(intentKey+'-'+unit) || 'null'); } catch (_) { return null; } };
const persist = intent => { localStorage.setItem(intentKey+'-'+intent.unit, JSON.stringify(intent)); };
const clearIntent = unit => localStorage.removeItem(intentKey+'-'+unit);
function controls() {
  $('connect').disabled=busy || verifying || setting || connecting || !!link;
  $('disconnect').hidden=!link; $('disconnect').disabled=busy || verifying || setting;
  $('settings').disabled=!link || busy || verifying || setting || done;
  $('done').disabled=!link || busy || verifying || setting || done;
  $('update').disabled=!link || !image || busy || verifying || setting || done || info?.updating || info?.reboot_pending;
  $('abort').hidden=!busy || verifying; $('abort').disabled=!!aborter?.signal.aborted;
}
async function disconnect() {
  const previous=link; link=null; info=null;
  await previous?.close();
  $('connection').textContent='Not connected'; controls();
}
function showSettings(settings) {
  for (const [name, values] of [['character',settings.characters],['scenery',settings.sceneries]]) {
    const select=document.querySelector(`[name=${name}]`); select.replaceChildren();
    values.forEach((value,i) => { const option=document.createElement('option'); option.value=i; option.textContent=value; select.append(option); });
  }
  document.querySelectorAll('#settings [name]').forEach(input => {
    if (input.type==='checkbox') input.checked=settings[input.name]; else input.value=settings[input.name];
  });
  for (const key of ['volume','brightness']) $(key+'-value').textContent=settings[key]+'%';
  $('settings').hidden=false;
}
async function attach(port, expectedUnit) {
  const candidate=await new SerialRPC(port).open();
  try {
    const found=requireWeb(await candidate.command({type:'device_info'}),expectedUnit);
    if (found.updating || found.reboot_pending) throw new Error('The pet is finishing an update or restart. Wait, then connect again.');
    link=candidate; info=found; done=false;
    $('connection').textContent='Connected';
    $('identity').textContent=`Pet ${info.unit} · firmware ${info.firmware} · ${info.build}`;
    showSettings(await link.command({type:'settings_get'}));
    say('status','Connected. Your coding companion will wait while you’re here.');
  } catch (error) { if(link===candidate) link=null; await candidate.close(); throw error; }
}
async function checkIntent() {
  const intent=savedIntent(info?.unit);
  if (!intent || !link) return;
  if (intent.unit!==info.unit) { say('update-status','An earlier update belongs to another pet. Its result has not been confirmed.'); return; }
  if (verifyUpdate(info,intent)) { clearIntent(intent.unit); say('update-status','Update confirmed. Your pet is running the expected firmware.'); }
  else say('update-status',intent.phase==='verifying' ?
    'The expected firmware is not running. The previous firmware may have been restored. No update was retried.' :
    'The previous transfer was interrupted. Your current firmware is running. You can start a fresh update.',true);
}
async function reconnectAndVerify(intent) {
  verifying=true; expectedUnit=intent.unit; controls();
  await disconnect();
  const until=Date.now()+45000;
  while (Date.now()<until) {
    await sleep(900);
      try {
        // Retry only the port the user selected. Never touch other serial grants.
        await attach(selectedPort,intent.unit);
        if (verifyUpdate(info,intent)) {
          clearIntent(intent.unit); expectedUnit=null; say('update-status','Update confirmed. Your pet restarted successfully.'); return;
        }
        await disconnect();
      } catch (_) { /* Wrong unit, ROM, old build or reboot: reads only, never reflash. */ }
  }
  throw new Error('The expected firmware could not be confirmed. Reconnect to check. No update will restart automatically.');
}
$('connect').onclick=async () => {
  if(connecting || link || busy || verifying) return;
  connecting=true; controls();
  try {
    if (!navigator.serial) throw new Error('Open this page in Chrome on your computer.');
    const port=await navigator.serial.requestPort({filters:[{usbVendorId:0x303a,usbProductId:0x1001}]});
    selectedPort=port; await attach(port,expectedUnit); expectedUnit=null; await checkIntent();
  } catch (error) { say('status',error.name==='NotFoundError'?'No port selected. You can try again.':error.message,true); }
  finally { connecting=false; controls(); }
};
$('disconnect').onclick=async () => { await disconnect(); say('status','Disconnected. Web setup stays open on the pet; use its touchscreen to return to the habitat.'); };
document.querySelectorAll('#settings [name]').forEach(input => {
  if(input.type==='range') input.oninput=() => $(input.name+'-value').textContent=input.value+'%';
  input.onchange=async () => {
    setting=true; controls();
    const value=input.type==='checkbox'?input.checked:Number(input.value);
    try { showSettings(await link.command({type:'settings_set',field:input.name,value})); say('settings-status','Saved on your pet.'); }
    catch(error) { say('settings-status',error.message+' Reconnect to reload the saved values.',true); }
    finally { setting=false; controls(); }
  };
});
$('update').onclick=async () => {
  busy=true; aborter=new AbortController(); controls(); $('progress').hidden=false;
  say('update-status','Updating. Keep USB connected and this page open.');
  try {
    const result=await streamFirmware(link,manifest,image,info,{persist,signal:aborter.signal,
      progress:value => { $('progress').value=value; if(value===100) { verifying=true; controls(); } }});
    if(result.alreadyCurrent) say('update-status','Your pet already has this firmware.');
    else {
      verifying=true; controls();
      say('update-status','Checking the same pet after restart… Keep USB connected.');
      await reconnectAndVerify(result.intent);
    }
  } catch(error) {
    say('update-status',error.message,true);
    if(link) { try { info=requireWeb(await link.command({type:'device_info'}),info.unit); } catch(_) { await disconnect(); } }
  } finally { busy=false; verifying=false; aborter=null; controls(); }
};
$('abort').onclick=() => { aborter?.abort(new Error('Transfer cancelled. Reconnect before trying again.')); $('abort').disabled=true; };
$('done').onclick=async () => {
  setting=true; controls();
  try {
    await link.command({type:'setup_complete'});
    done=true; await disconnect();
    say('done-status','All set. Your pet is returning to your coding agents. You can close this page.');
    say('status','Web setup finished. The welcome banner is cleared.');
    $('settings').hidden=true;
  } catch(error) { say('done-status',error.message+' Check the pet; use its touchscreen to return to the habitat if the acknowledgement was lost.',true); }
  finally { setting=false; controls(); }
};
$('offline').onclick=async () => {
  $('offline').disabled=true;
  try {
    if(!('serviceWorker' in navigator)) throw new Error('Offline saving requires HTTPS or the bundled local page.');
    const registration=await navigator.serviceWorker.register('./sw.mjs',{type:'module'});
    await navigator.serviceWorker.ready;
    const worker=registration.active || registration.waiting || registration.installing;
    const channel=new MessageChannel();
    const result=new Promise((resolve,reject) => {
      const timer=setTimeout(()=>reject(new Error('Offline saving timed out. Stay online and try again.')),60000);
      channel.port1.onmessage=event => { clearTimeout(timer); channel.port1.close(); event.data.ok?resolve():reject(new Error(event.data.error)); };
    });
    worker.postMessage({type:'cache-release'},[channel.port2]); await result;
    say('offline-status','Saved: this page and its verified firmware are ready offline. Bookmark this address.');
  } catch(error) { say('offline-status',error.message,true); }
  finally { $('offline').disabled=false; }
};
navigator.serial?.addEventListener('disconnect',event => {
  if(link && event.target===link.port && !busy && !verifying) {
    disconnect(); say('status','USB disconnected. Web setup remains on the pet. Reconnect when ready.',true);
  }
});
window.addEventListener('beforeunload',event => { if(busy || verifying) { event.preventDefault(); event.returnValue=''; } });
try {
  manifest=validateManifest(await (await fetch('./firmware/release.json')).json());
  image=await (await fetch('./firmware/firmware.bin')).arrayBuffer();
  await validateImage(manifest,image);
  say('release',`Display firmware ${manifest.version} · ${manifest.build}. Your preferences and Bluetooth pairings stay on the pet.`);
} catch(error) { image=null; say('release',error.message+' Settings are still available.',true); }
controls();
