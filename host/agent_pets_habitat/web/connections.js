const el = id => document.getElementById(id);
const fragment = new URLSearchParams(location.hash.slice(1)).get("manage");
if (fragment) {
  sessionStorage.setItem("habitat-management", fragment);
  history.replaceState(null, "", location.pathname);
}
const key = sessionStorage.getItem("habitat-management");
const names = {claude:"Claude Code", codex:"Codex"};
const rows = {};
let trust = "unknown";
let stopped = false;
let setupComplete = false;
let onDemand = false;
let lastTrustCheck = 0;
let checkingTrust = false;
let updateCommand = "";
async function copyCommand(command) {
  try {
    await navigator.clipboard.writeText(command);
    el("feedback").textContent = "Copied. Paste into Terminal and press Return.";
  } catch {
    const field = el("maintenance-command");
    el("companion-maintenance").hidden = false;
    el("companion-maintenance").open = true;
    field.hidden = false; field.value = command; field.focus(); field.select();
    el("feedback").textContent = "Command selected. Copy it, then paste into Terminal.";
  }
}
async function action(action, fields = {}) {
  const res = await fetch("/manage", {method:"POST", headers:{"Content-Type":"application/json",
    Authorization:"Bearer " + key}, body:JSON.stringify({action,...fields})});
  if (res.status === 403) throw Error("Reopen Connections using the Agent Pets settings command to make changes.");
  const result = await res.json();
  if (!res.ok) throw Error(result.error || "The action could not finish.");
  return result;
}
function button(label, fn) {
  const b = document.createElement("button");
  b.textContent = label;
  b.disabled = !key;
  b.onclick = async () => {
    b.disabled = true;
    try { await fn(); await refresh(); }
    catch (err) { el("feedback").textContent = err.message; }
    finally { b.disabled = !key; }
  };
  return b;
}
for (const [source, name] of Object.entries(names)) {
  const row = document.createElement("article");
  const title = document.createElement("h2");
  title.textContent = name;
  const state = document.createElement("p"), path = document.createElement("code");
  const actions = document.createElement("div");
  actions.className = "actions";
  const install = button("Connect", async () => {
    const r = await action("install",{source});
    el("feedback").textContent = r.verified ? name + " hook command verified." : name + " hook command needs attention.";
    lastTrustCheck = 0;
  });
  const check = button("Check command", async () => {
    const r = await action("probe",{source});
    el("feedback").textContent = r.verified ? name + " command reached the host." : "Repair this integration and retry.";
    lastTrustCheck = 0;
  });
  const remove = button("Disconnect", async () => { await action("remove",{source}); el("feedback").textContent = name + " disconnected."; });
  actions.append(install,check,remove);
  row.append(title,state,path,actions);
  el("agents").append(row);
  rows[source] = {state,path,install,check,remove};
}
async function refresh() {
  if (stopped) return;
  const res = await fetch("/v1/connections", {cache:"no-store"});
  if (!res.ok) throw Error("Connections are unavailable.");
  const data = await res.json();
  onDemand = !!data.on_demand;
  if (data.preflight) {
    el("login").closest("label").hidden = true;
    for (const id of ["finish", "updates", "download", "uninstaller", "device-update"]) el(id).hidden = true;
    el("status").textContent = "Managed-Mac feasibility test · stops after 15 minutes";
  }
  el("status").textContent = "Agent Pets is running" + (data.version ? " · v" + data.version : "");
  if (data.preflight) el("status").textContent = "Managed-Mac feasibility test · stops after 15 minutes";
  if (data.on_demand) {
    el("status").textContent = "Starts with your coding agents · rests when you’re done" + (data.version ? " · v" + data.version : "");
    el("hint").textContent = "Open Connections with the installed Agent Pets settings command to make changes.";
    el("login").closest("label").hidden = true;
    for (const id of ["download","uninstaller","device-update"]) el(id).hidden = true;
    el("updates").hidden = false;
    el("updates").textContent = "Check companion updates";
    el("companion-maintenance").hidden = false;
    el("web-settings").hidden = false;
    el("web-settings-hint").hidden = false;
    el("stop").textContent = "Pause Agent Pets";
  }
  setupComplete = !!data.setup_complete;
  el("finish").textContent = onDemand ? "Done" : setupComplete ? "Open habitat" : "Finish setup";
  const device = data.device || {};
  el("device-status").textContent = (device.message || "Connect your pet with USB") + (device.state === "updating" ? " · " + (device.progress || 0) + "%" : "") + (device.firmware ? " · firmware " + device.firmware : "");
  el("device-find").hidden = device.state === "connected";
  el("device-find").disabled = !key;
  el("device-pair").disabled = !key || device.transport !== "USB" || device.state !== "connected";
  el("device-update").hidden = data.preflight || data.on_demand || !device.can_update;
  el("device-update").disabled = !key;
  el("login").checked = data.login;
  el("uninstaller").hidden = data.preflight || data.on_demand || !key || !data.version;
  if (key && !checkingTrust && data.agents.codex.state === "installed" && Date.now() - lastTrustCheck > 30000) {
    lastTrustCheck = Date.now();
    checkingTrust = true;
    action("trust").then(result => { trust = result.trust; })
      .catch(error => { el("feedback").textContent = error.message; })
      .finally(() => { checkingTrust = false; });
  }
  for (const [source,a] of Object.entries(data.agents)) {
    const row = rows[source], installed = a.state === "installed";
    row.path.textContent = a.profile;
    row.install.textContent = a.state === "available" ? "Connect" : "Repair";
    row.check.hidden = !installed;
    row.remove.hidden = a.state === "available";
    if (a.state === "available") row.state.textContent = "Available to connect";
    else if (a.state === "invalid") row.state.textContent = "Settings file needs attention. Correct its JSON before connecting.";
    else if (!installed) row.state.textContent = "Hook needs repair";
    else if (source === "codex" && trust === "review") row.state.textContent = "Review the habitat hooks in Codex Settings → Hooks or /hooks.";
    else if (source === "codex" && trust === "disabled") row.state.textContent = "Habitat hooks are disabled in Codex. Check Settings → Hooks or /hooks.";
    else if (!a.last) row.state.textContent = "Waiting for first event. Send a prompt in a new local session.";
    else row.state.textContent = "Last activity · " + new Date(a.last.time * 1000).toLocaleString() + " · " + a.last.kind;
  }
}
el("login").disabled = !key;
el("stop").disabled = !key;
el("uninstall").onclick = async () => {
  const purge = el("purge").checked;
  if (!confirm(purge ? "Uninstall and permanently erase your saved sessions and installed artwork?" : "Uninstall Agent Pets and keep your habitat data?")) return;
  try {
    await action("uninstall",{purge});
    stopped = true;
    el("status").textContent = "Uninstalling Agent Pets…";
  } catch (err) { el("feedback").textContent = err.message; }
};
el("updates").disabled = !key;
el("updates").onclick = async () => {
  updateCommand = "";
  el("copy-update").hidden = true;
  el("download").hidden = true;
  try {
    const update = await action("updates");
    el("download").hidden = onDemand || !update.available;
    el("copy-update").hidden = !onDemand || !update.available;
    updateCommand = onDemand && update.available ? update.command : "";
    if (!onDemand && update.available) el("download").href = update.url;
    el("feedback").textContent = update.available ? "Version " + update.version + " is available." :
      update.version ? (onDemand ? "Your companion is up to date (installed " + update.current + ")." : "You have the current desktop release.") : "No desktop release is published for this platform yet.";
  } catch (err) { el("feedback").textContent = "Could not check for updates. " + err.message; }
};
el("copy-update").onclick = () => updateCommand && copyCommand(updateCommand);
for (const button of document.querySelectorAll("[data-companion-command]")) {
  button.onclick = () => copyCommand('"$(uv tool dir)/agent-pets-habitat/bin/agent-pets" ' + button.dataset.companionCommand);
}
el("hint").hidden = !!key;
el("login").onchange = async () => {
  try { await action("login",{enabled:el("login").checked}); }
  catch(e) { el("feedback").textContent = e.message; await refresh(); }
};
el("finish").onclick = async () => {
  try {
    if (key && (!setupComplete || onDemand)) {
      el("finish").disabled = true;
      await action("finish");
      el("feedback").textContent = onDemand ? "Settings finished." : "Saving setup on your pet…";
      for (let attempt = 0; attempt < 30 && !setupComplete; attempt++) {
        await new Promise(resolve => setTimeout(resolve, 500));
        await refresh();
      }
      if (!setupComplete) throw Error("Setup was not saved. Check the display connection and retry.");
    }
    location.assign("/");
  }
  catch (error) { el("feedback").textContent = error.message; }
  finally { el("finish").disabled = !key; }
};
el("stop").onclick = async () => {
  try { await action("stop"); stopped = true; el("status").textContent = onDemand ? "Agent Pets paused. Use the Resume command on the Mac setup page." : "Host stopped. Open Agent Pets to start it again."; }
  catch(e) { el("feedback").textContent = e.message; }
};
async function poll() {
  try { await refresh(); } catch(e) {
    el("status").textContent = onDemand ? "Companion resting. New coding activity will reconnect it." : "Host unavailable. Open Agent Pets to reconnect.";
    el("feedback").textContent = e.message;
  }
  if (!stopped) setTimeout(poll, 3000);
}
poll();

for (const name of ["device-pair", "device-update", "device-find"]) {
  el(name).onclick = async () => {
    try { await action(name); await refresh(); }
    catch(e) { el("feedback").textContent = e.message; }
  };
}
