// Shared by the hosted page, the bundled offline page, and Node protocol tests.
export class TimeoutError extends Error {}
export class DisconnectedError extends Error {}
export const sleep = ms => new Promise(resolve => setTimeout(resolve, ms));
const hex = bytes => [...bytes].map(x => x.toString(16).padStart(2, '0')).join('');
export const nonce = () => hex(crypto.getRandomValues(new Uint8Array(16)));

export function validateManifest(m) {
  if (!m || m.file !== 'firmware.bin' || m.board !== 'es3c35p' || m.layout !== 'ab4m-v1' ||
      typeof m.version !== 'string' || typeof m.build !== 'string' ||
      !/^\d+\.\d+\.\d+$/.test(m.version) || !/^[\w.-]{1,40}$/.test(m.build) ||
      !Number.isInteger(m.size) || m.size < 400 || m.size > 0x400000 || !/^[a-f0-9]{64}$/.test(m.sha256))
    throw new Error('This firmware package is incomplete or belongs to a different display.');
  return Object.freeze({...m});
}

export async function validateImage(manifest, input, info) {
  const m = validateManifest(manifest), bytes = new Uint8Array(input);
  if (info && (info.board !== m.board || info.layout !== m.layout))
    throw new Error('This firmware belongs to a different display or flash layout.');
  if (bytes.length !== m.size || bytes[0] !== 0xe9)
    throw new Error('The firmware download is incomplete. Download it again.');
  const field = (start, width) => {
    const data = bytes.slice(start, start + width), end = data.indexOf(0);
    if (end < 0 || data.slice(end).some(x => x !== 0)) throw new Error('Invalid firmware identity.');
    return new TextDecoder('ascii', {fatal:true}).decode(data.slice(0, end));
  };
  if (field(288, 8) !== 'APGIFT1' || field(296, 24) !== m.board ||
      field(320, 24) !== m.layout || field(344, 24) !== m.version)
    throw new Error('The firmware identity does not match its release.');
  if (hex(new Uint8Array(await crypto.subtle.digest('SHA-256', bytes))) !== m.sha256)
    throw new Error('The firmware checksum failed. Download it again.');
  return bytes;
}

export function requireWeb(info, unit) {
  if (!info || info.board !== 'es3c35p' || info.protocol !== 1 || !/^[A-F0-9]{12}$/.test(info.unit) ||
      info.usb_role !== 'web' || info.capabilities?.web_setup !== 1)
    throw new Error('On the pet, open Settings → Web setup, then connect again.');
  if (unit && info.unit !== unit) throw new Error('A different pet was connected. Reconnect the original pet.');
  return info;
}

export class SerialRPC {
  constructor(port) { this.port = port; this.queue = Promise.resolve(); this.closed = false; this.pending = null; }
  async open() {
    await this.port.open({baudRate:115200, bufferSize:8192});
    try {
      await this.port.setSignals({dataTerminalReady:true, requestToSend:true});
      this.writer = this.port.writable.getWriter();
      this.reader = this.port.readable.getReader();
      this.reading = this.readLoop();
    } catch (error) { await this.close(); throw error; }
    return this;
  }
  async readLoop() {
    let buffer = '', discard = false;
    const decoder = new TextDecoder();
    try {
      while (!this.closed) {
        const {value, done} = await this.reader.read();
        if (done) throw new DisconnectedError('USB disconnected. Reconnect the pet to check its firmware.');
        for (const char of decoder.decode(value, {stream:true})) {
          if (char === '\n') {
            if (!discard) {
              try { this.deliver(JSON.parse(buffer)); } catch (_) { /* Boot logs are not protocol replies. */ }
            }
            buffer = ''; discard = false;
          } else if (char !== '\r' && !discard) {
            if (buffer.length < 4095) buffer += char;
            else { buffer = ''; discard = true; }
          }
        }
      }
    } catch (error) {
      this.failure = new DisconnectedError(error.message || 'USB disconnected.');
      this.pending?.reject(this.failure);
    } finally { this.reader?.releaseLock(); this.reader = null; }
  }
  deliver(reply) {
    const pending = this.pending;
    if (pending && pending.matches(reply)) {
      if (reply.ok === false) pending.reject(new Error(reply.error || 'The pet rejected this command.'));
      else pending.resolve(reply);
    }
  }
  command(record, {event=record.type, offset, timeout=2500, signal} = {}) {
    const run = () => this.exchange(record, {event, offset, timeout, signal});
    const result = this.queue.then(run);
    this.queue = result.catch(() => {});
    return result;
  }
  async exchange(record, {event, offset, timeout, signal}) {
    if (this.closed || this.failure) throw this.failure || new DisconnectedError('USB is closed.');
    if (signal?.aborted) throw signal.reason;
    const request = record.type.startsWith('fw_') ? record : {...record, request_id:nonce()};
    const wire = new TextEncoder().encode(JSON.stringify(request) + '\n');
    if (wire.length > 4096) throw new Error('USB command is too large.');
    let timer, abort, current;
    try {
      return await new Promise((resolve, reject) => {
        current = this.pending = {resolve, reject, matches: reply =>
          reply?.event === event &&
          (request.transfer ? reply.transfer === request.transfer :
            (reply.request_id ?? reply.transfer) === request.request_id) &&
          (reply.ok === false || offset === undefined || reply.offset === offset)};
        timer = setTimeout(() => reject(new TimeoutError('No USB acknowledgement.')), timeout);
        abort = () => reject(signal.reason || new Error('Cancelled.'));
        signal?.addEventListener('abort', abort, {once:true});
        // Install the waiter first: fast acknowledgements must not be lost.
        Promise.resolve(this.writer.write(wire)).catch(error => reject(new DisconnectedError(error.message)));
      });
    } finally {
      clearTimeout(timer); signal?.removeEventListener('abort', abort);
      if (this.pending === current) this.pending = null;
    }
  }
  async close() {
    this.closed = true;
    this.pending?.reject(new DisconnectedError('USB closed.'));
    try { await this.reader?.cancel(); } catch (_) {}
    await this.reading;
    try { await this.writer?.abort(); } catch (_) {}
    this.writer?.releaseLock(); this.writer = null;
    try { await this.port.close(); } catch (_) {}
  }
}

export async function streamFirmware(link, manifest, input, info, {persist, progress=()=>{}, signal} = {}) {
  // A complete, immutable release and image are checked before any flash command.
  const m = validateManifest(manifest), data = await validateImage(m, input, requireWeb(info));
  if (info.updating || info.reboot_pending) throw new Error('Wait for the current update or restart to finish.');
  if (info.firmware === m.version && info.build === m.build) return {alreadyCurrent:true};
  const transfer = nonce();
  const intent = {unit:info.unit, version:m.version, build:m.build, sha256:m.sha256, phase:'streaming'};
  if (!persist) throw new Error('Update recovery storage is unavailable.');
  persist(intent); // A quota/privacy error must stop before fw_begin.
  let started = false, finishSent = false;
  try {
    started = true; // A lost begin ACK may still have allocated the spare slot.
    await link.command({type:'fw_begin', transfer, board:m.board, layout:m.layout,
      version:m.version, size:m.size, sha256:m.sha256}, {offset:0, signal});
    for (let offset=0; offset<data.length; offset+=1024) {
      const chunk = data.subarray(offset, offset+1024);
      const record = {type:'fw_chunk', transfer, offset, data:btoa(String.fromCharCode(...chunk))};
      for (let attempt=0;;attempt++) {
        try { await link.command(record, {offset:offset+chunk.length, signal}); break; }
        catch (error) { if (!(error instanceof TimeoutError) || attempt>=2) throw error; }
      }
      progress(Math.round(100*(offset+chunk.length)/data.length));
    }
    // This durable state is written BEFORE selection/reboot. Reopening only verifies.
    persist({...intent, phase:'verifying'});
    finishSent = true;
    try { await link.command({type:'fw_finish', transfer}, {offset:data.length, signal}); }
    catch (error) {
      if (!(error instanceof TimeoutError || error instanceof DisconnectedError)) throw error;
    }
    return {needsVerification:true, intent:{...intent, phase:'verifying'}};
  } catch (error) {
    if (started && !finishSent) {
      try { await link.command({type:'fw_abort', transfer}, {timeout:1000}); } catch (_) {}
    }
    throw error;
  }
}

export function verifyUpdate(info, intent) {
  requireWeb(info, intent.unit);
  return !info.reboot_pending && !info.updating && info.firmware === intent.version && info.build === intent.build;
}
