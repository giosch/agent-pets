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
let launcher = "";
let sawFirstUse = false;
async function copyCommand(command) {
  try {
    await navigator.clipboard.writeText(command);
    el("feedback").textContent = "Copied. Run the command in your terminal.";
  } catch {
    const field = el("maintenance-command");
    el("companion-maintenance").hidden = false;
    el("companion-maintenance").open = true;
    field.hidden = false; field.value = command; field.focus(); field.select();
    el("feedback").textContent = "Command selected. Copy it and run it in your terminal.";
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
  const details = document.createElement("details");
  const summary = document.createElement("summary");
  summary.textContent = "Details";
  details.append(summary,path,check,remove);
  actions.append(install);
  row.append(title,state,actions,details);
  el("agents").append(row);
  rows[source] = {state,path,install,check,remove,details,actions};
}
async function refresh() {
  if (stopped) return;
  const res = await fetch("/v1/connections", {cache:"no-store"});
  if (!res.ok) throw Error("Connections are unavailable.");
  const data = await res.json();
  onDemand = !!data.on_demand;
  el("status").textContent = "Agent Pets is running" + (data.version ? " · v" + data.version : "");
  if (data.on_demand) {
    el("status").textContent = "Starts with your coding agents · rests when you’re done" + (data.version ? " · v" + data.version : "");
    el("hint").textContent = "Open Connections with the installed Agent Pets settings command to make changes.";
    el("updates").hidden = false;
    el("updates").textContent = "Check companion updates";
    el("companion-maintenance").hidden = false;
    el("web-settings").hidden = false;
    el("web-settings-hint").hidden = false;
    el("stop").textContent = "Pause Agent Pets";
  }
  launcher = data.control_command || "";
  const installedAgents = Object.entries(data.agents).filter(([,agent]) => agent.state === "installed");
  const pending = !!data.first_use_pending;
  const device = data.device || {};
  sawFirstUse ||= pending;
  let instruction = "";
  if (pending) {
    if (!installedAgents.length) instruction = "Which coding agent do you use? Choose one to get started.";
    else if (device.state === "web_setup") instruction = "On your pet, tap Use this pet (or Done on earlier displays). Leave USB connected.";
    else if (device.state === "connected" && installedAgents.every(([source]) => source === "codex") && ["review","disabled"].includes(trust))
      instruction = "Review the habitat hooks in Codex Settings → Hooks or /hooks.";
    else if (device.state !== "connected") instruction = device.message || "Plug in your pet with a USB data cable.";
    else instruction = installedAgents.length === 1 ? "Send a prompt in a new " + names[installedAgents[0][0]] + " chat. Watch your pet react." : "Send a prompt in a new chat with either connected agent.";
  } else if (sawFirstUse && data.first_live_agent) {
    instruction = "Your " + names[data.first_live_agent] + " pet is live. Tap it to see which chat it belongs to. You can close the setup windows.";
  }
  el("journey").textContent = instruction;
  el("journey").hidden = !instruction;
  el("reopen-settings").hidden = true;
  el("finish").hidden = onDemand && (pending || !data.settings_open);
  el("device-pair").hidden = pending;
  el("pairing-help").hidden = device.state !== "pairing";
  setupComplete = !!data.setup_complete;
  el("updates").hidden = !onDemand;
  el("finish").textContent = onDemand ? "Finish settings" : setupComplete ? "Open habitat" : "Finish setup";
  el("device-status").textContent = (device.message || "Connect your pet with USB") + (device.state === "updating" ? " · " + (device.progress || 0) + "%" : "") + (device.firmware ? " · firmware " + device.firmware : "");
  el("device-find").hidden = ["connected", "web_setup", "pairing"].includes(device.state);
  el("device-find").disabled = !key;
  el("device-pair").hidden ||= ["Bluetooth", "HID", "GATT"].includes(device.transport) || device.state === "pairing";
  el("device-pair").disabled = !key || device.transport !== "USB" || device.state !== "connected";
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
    row.install.textContent = a.state === "available" ? "Connect " + names[source] : "Repair";
    if (installed && row.install.parentNode !== row.details) row.details.append(row.install);
    if (!installed && row.install.parentNode !== row.actions) row.actions.append(row.install);
    row.details.hidden = a.state === "available";
    row.install.hidden = a.state === "invalid";
    if (a.state === "invalid") row.details.open = true;
    row.check.hidden = !installed;
    row.remove.hidden = a.state === "available";
    if (a.state === "available") row.state.textContent = "Available to connect";
    else if (a.state === "invalid") row.state.textContent = "Settings file needs attention. Correct its JSON before connecting.";
    else if (!installed) row.state.textContent = "Hook needs repair";
    else if (source === "codex" && trust === "review") row.state.textContent = "Review the habitat hooks in Codex Settings → Hooks or /hooks.";
    else if (source === "codex" && trust === "disabled") row.state.textContent = "Habitat hooks are disabled in Codex. Check Settings → Hooks or /hooks.";
    else if (!a.last) row.state.textContent = "Waiting for first event. Send a prompt in a new local session.";
    else row.state.textContent = "Last active at " + new Date(a.last.time * 1000).toLocaleTimeString([], {hour:"numeric", minute:"2-digit"});
  }
}
el("stop").disabled = !key;
el("updates").disabled = !key;
el("updates").onclick = async () => {
  updateCommand = "";
  el("copy-update").hidden = true;
  try {
    const update = await action("updates");
    el("copy-update").hidden = !onDemand || !update.available;
    updateCommand = update.available ? update.command : "";
    el("feedback").textContent = update.available ? "Version " + update.version + " is available." : "Your companion is up to date (installed " + update.current + ").";
  } catch (err) { el("feedback").textContent = "Could not check for updates. " + err.message; }
};
el("copy-update").onclick = () => updateCommand && copyCommand(updateCommand);
for (const button of document.querySelectorAll("[data-companion-command]")) {
  button.onclick = () => launcher && copyCommand(launcher + " " + button.dataset.companionCommand);
}
el("hint").hidden = !!key;
el("finish").onclick = async () => {
  try {
    if (onDemand) {
      await action("finish");
      el("feedback").textContent = "Settings closed. You can close this tab.";
      await refresh();
      return;
    }
    if (key && !setupComplete) {
      el("finish").disabled = true;
      await action("finish");
      el("feedback").textContent = "Saving setup on your pet…";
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
  try { await action("stop"); stopped = true; el("status").textContent = onDemand ? "Agent Pets is paused. Use Copy Resume command under Companion maintenance to start it again." : "Host stopped. Open Agent Pets to start it again."; }
  catch(e) { el("feedback").textContent = e.message; }
};
async function poll() {
  try { await refresh(); } catch(e) {
    el("status").textContent = onDemand ? "This tab has lost contact. Reopen Connections using the settings command." : "Host unavailable. Open Agent Pets to reconnect.";
    if (onDemand && launcher) {
      el("companion-maintenance").hidden = false;
      el("reopen-settings").hidden = false;
    }
  }
  if (!stopped) setTimeout(poll, 3000);
}
poll();

for (const name of ["device-pair", "device-find"]) {
  el(name).onclick = async () => {
    try { await action(name); await refresh(); }
    catch(e) { el("feedback").textContent = e.message; }
  };
}
