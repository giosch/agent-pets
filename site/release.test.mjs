import test from 'node:test';
import assert from 'node:assert/strict';
import {readFileSync} from 'node:fs';
import {setupCommand, publishedRelease, control} from './release.mjs';
const fixture=()=>JSON.parse(readFileSync(new URL('../host/tests/fixtures/companion-release.json',import.meta.url)));
test('Windows setup uses PowerShell and the selected desktop has its own channel', async()=>{
  const release={...fixture(),platform:'windows-x64'};
  const command=setupCommand(release);
  assert.ok(command.includes("Scripts/python.exe") && command.includes('if ($LASTEXITCODE -eq 0)'));
  globalThis.location={search:''};
  const urls=[];
  globalThis.fetch=async url=>{urls.push(url);return {ok:true,json:async()=>release};};
  assert.equal((await publishedRelease('windows-x64')).platform,'windows-x64');
  assert.deepEqual(urls,['/platforms/windows-x64/release.json']);
  await assert.rejects(publishedRelease('ubuntu-26.04-x64'));
});
test('setup command pins the matching wheel and invokes ordinary setup',()=>{
  const release=fixture(),command=setupCommand(release);
  assert.ok(command.includes("'agent-pets-habitat @ "+release.wheel.url+'#sha256='+release.wheel.sha256+"'"));
  assert.ok(command.endsWith(control+' setup --sha256 '+release.wheel.sha256));
  assert.ok(!command.includes('curl') && !command.includes('--gift'));
});
test('website refuses a different download host or firmware layout',()=>{
  for(const change of [r=>r.wheel.url='https://example.com/bad',r=>r.firmware.layout='other',r=>r.wheel.sha256="'; echo bad"]){
    const release=fixture();change(release);assert.throws(()=>setupCommand(release));
  }
});
test('accepted feed wins and preview is used only when requested or no stable release exists',async()=>{
  globalThis.location={search:''};
  const stable=fixture(),preview={...fixture(),preview:true};
  const called=[];
  globalThis.fetch=async url=>{called.push(url);return {ok:true,json:async()=>url==='/release.json'?stable:preview};};
  assert.equal((await publishedRelease()).preview,undefined);assert.deepEqual(called,['/release.json']);
  location.search='?preview=1';called.length=0;
  assert.equal((await publishedRelease()).preview,true);assert.deepEqual(called,['/candidate.json']);
  location.search='';called.length=0;
  globalThis.fetch=async url=>{called.push(url);return {ok:url!=='/release.json',json:async()=>preview};};
  assert.equal((await publishedRelease()).preview,true);assert.deepEqual(called,['/release.json','/candidate.json']);
});
test('preview link falls back to the accepted release after promotion',async()=>{
  globalThis.location={search:'?preview=1'};
  const called=[];
  globalThis.fetch=async url=>{called.push(url);return {ok:url==='/release.json',json:async()=>fixture()};};
  assert.equal((await publishedRelease()).version,'0.3.0');
  assert.deepEqual(called,['/candidate.json','/release.json']);
});
