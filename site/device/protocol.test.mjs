import test from 'node:test';
import assert from 'node:assert/strict';
import {validateImage, requireWeb, streamFirmware, SerialRPC, TimeoutError, DisconnectedError, verifyUpdate} from './protocol.mjs';

const info={board:'es3c35p',layout:'ab4m-v1',unit:'ECD61B3B2B88',firmware:'0.1.6',build:'old',
  protocol:1,usb_role:'web',capabilities:{web_setup:1}};
async function release() {
  const image=new Uint8Array(2400); image[0]=0xe9;
  for(const [offset,value] of [[288,'APGIFT1'],[296,'es3c35p'],[320,'ab4m-v1'],[344,'0.2.0']])
    image.set(new TextEncoder().encode(value),offset);
  const sha256=Buffer.from(await crypto.subtle.digest('SHA-256',image)).toString('hex');
  return {image,manifest:{file:'firmware.bin',board:'es3c35p',layout:'ab4m-v1',version:'0.2.0',build:'web-test',size:image.length,sha256}};
}
test('complete image, identity, size and digest are validated before any flash command',async () => {
  const {image,manifest}=await release(); const calls=[];
  const link={command:async r=>calls.push(r)};
  const bad=image.slice(); bad[1000]^=1;
  await assert.rejects(streamFirmware(link,manifest,bad,info,{persist:()=>{}}),/checksum/);
  await assert.rejects(streamFirmware(link,{...manifest,layout:'other'},image,info,{persist:()=>{}}),/different/);
  await assert.rejects(streamFirmware(link,manifest,image.slice(0,-1),info,{persist:()=>{}}),/incomplete/);
  await assert.rejects(validateImage({...manifest,version:'0.3.0'},image,info),/identity/);
  for(const build of [undefined,null,12,''])
    await assert.rejects(streamFirmware(link,{...manifest,build},image,info,{persist:()=>{}}),/incomplete/);
  assert.deepEqual(calls,[]);
});
test('live role, wrong pet, busy device and unavailable intent storage cannot begin',async () => {
  const {image,manifest}=await release(); const calls=[];
  const link={command:async r=>calls.push(r)};
  assert.throws(()=>requireWeb({...info,usb_role:'live'}),/Web setup/);
  assert.throws(()=>requireWeb(info,'AAAAAAAAAAAA'),/different pet/);
  await assert.rejects(streamFirmware(link,manifest,image,{...info,updating:true},{persist:()=>{}}),/current update/);
  await assert.rejects(streamFirmware(link,manifest,image,info,{persist:()=>{throw new Error('quota');}}),/quota/);
  assert.deepEqual(calls,[]);
});
test('lost chunk ACK retries the identical chunk; lost finish ACK only requests verification',async () => {
  const {image,manifest}=await release(); const calls=[],states=[]; let dropped=false;
  const link={command:async r=>{
    calls.push(r);
    if(r.type==='fw_chunk'&&!dropped){dropped=true;throw new TimeoutError();}
    if(r.type==='fw_finish')throw new DisconnectedError();
  }};
  const result=await streamFirmware(link,manifest,image,info,{persist:s=>states.push(s)});
  assert.deepEqual(calls[1],calls[2]);
  assert.deepEqual(states.map(s=>s.phase),['streaming','verifying']);
  assert.equal(calls.at(-1).type,'fw_finish'); assert.equal(result.needsVerification,true);
  assert.equal(verifyUpdate(info,states[1]),false);
  assert.equal(verifyUpdate({...info,firmware:manifest.version,build:manifest.build},states[1]),true);
  assert.throws(()=>verifyUpdate({...info,unit:'AAAAAAAAAAAA'},states[1]),/different pet/);
});
test('negative chunk ACK, cancellation and lost begin ACK never finish or auto-reflash',async () => {
  const {image,manifest}=await release();
  for(const failure of ['chunk','begin','cancel']) {
    const calls=[];
    const link={command:async r=>{calls.push(r);if(r.type===`fw_${failure==='begin'?'begin':'chunk'}`)throw new Error(failure);}};
    await assert.rejects(streamFirmware(link,manifest,image,info,{persist:()=>{}}));
    assert.equal(calls.at(-1).type,'fw_abort');
    assert.equal(calls.filter(r=>r.type==='fw_begin').length,1);
    assert(!calls.some(r=>r.type==='fw_finish'));
  }
});
test('final explicit rejection is an error, never successful verification',async () => {
  const {image,manifest}=await release();
  const link={command:async r=>{if(r.type==='fw_finish')throw new Error('checksum failed');}};
  await assert.rejects(streamFirmware(link,manifest,image,info,{persist:()=>{}}),/checksum/);
});
test('RPC waiter exists before write and ignores stale ACKs while preserving rejection',async () => {
  const rpc=new SerialRPC({});
  rpc.writer={write:async data=>{
    const r=JSON.parse(new TextDecoder().decode(data));
    rpc.deliver({event:r.type,transfer:'wrong',offset:2048,ok:true});
    rpc.deliver({event:r.type,transfer:r.transfer,offset:1024,ok:true});
    rpc.deliver({event:r.type,transfer:r.transfer,offset:2048,ok:true});
  }};
  assert.equal((await rpc.command({type:'fw_chunk',transfer:'x'},{offset:2048})).offset,2048);
  rpc.writer.write=async data=>{const r=JSON.parse(new TextDecoder().decode(data));rpc.deliver({event:r.type,transfer:r.transfer,offset:0,ok:false,error:'bad offset'});};
  await assert.rejects(rpc.command({type:'fw_chunk',transfer:'x'},{offset:2048}),/bad offset/);
});
test('management commands correlate request IDs; unrelated boot/status replies are ignored',async () => {
  const rpc=new SerialRPC({});
  rpc.writer={write:async data=>{
    const r=JSON.parse(new TextDecoder().decode(data));
    rpc.deliver({event:'device_info',request_id:'stale',unit:'WRONG'});
    rpc.deliver({event:'device_info',request_id:r.request_id,unit:info.unit});
  }};
  assert.equal((await rpc.command({type:'device_info'})).unit,info.unit);
});
test('fragmented serial input is decoded and every stream lock closes',async () => {
  let incoming,closed=false;
  const readable=new ReadableStream({start(controller){incoming=controller;}});
  const port={open:async()=>{},setSignals:async()=>{},readable,close:async()=>{closed=true;},
    writable:new WritableStream({write(data){
      const request=JSON.parse(new TextDecoder().decode(data));
      const ack=JSON.stringify({event:request.type,request_id:request.request_id,unit:info.unit})+'\n';
      incoming.enqueue(new TextEncoder().encode('boot log\n{bad json}\n'+ack.slice(0,20)));
      incoming.enqueue(new TextEncoder().encode(ack.slice(20)));
    }})};
  const rpc=await new SerialRPC(port).open();
  assert.equal((await rpc.command({type:'device_info'})).unit,info.unit);
  await rpc.close();
  assert.equal(readable.locked,false); assert.equal(port.writable.locked,false); assert(closed);
});
