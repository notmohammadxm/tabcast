const $ = (id) => document.getElementById(id);
const codeInput = $("pairing-code");
const connectButton = $("connect-button");
const startButton = $("start-button");
const stopButton = $("stop-button");
const message = $("message");

function showMessage(text, success = false) {
  message.textContent = text || "";
  message.className = success ? "success" : "";
}

function render(status = {}) {
  const connected = Boolean(status.connected);
  const streaming = Boolean(status.streaming);
  $("connection-dot").classList.toggle("online", connected);
  $("backend-status").textContent = connected ? "Connected" : "Disconnected";
  $("backend-status").style.color = connected ? "#4ade80" : "#fda4af";
  $("stream-status").textContent = streaming ? "LIVE" : status.starting ? "Starting…" : "Idle";
  $("stream-status").style.color = streaming ? "#4ade80" : "#e5eaf2";
  $("tab-title").textContent = status.tabTitle || "—";
  startButton.disabled = !connected || streaming || Boolean(status.starting);
  stopButton.disabled = !streaming && !status.starting;
  if (status.error) showMessage(status.error);
}

async function command(type, extra = {}) {
  const response = await chrome.runtime.sendMessage({ target: "tabcast-background", type, ...extra });
  if (!response?.ok) throw new Error(response?.error || "The command failed.");
  return response;
}

connectButton.addEventListener("click", async () => {
  connectButton.disabled = true;
  try {
    await command("CONNECT", { code: codeInput.value.trim() });
    showMessage("Pairing request sent. Waiting for backend…", true);
  } catch (error) { showMessage(error.message); }
  finally { connectButton.disabled = false; }
});

startButton.addEventListener("click", async () => {
  startButton.disabled = true;
  try {
    const [tab] = await chrome.tabs.query({ active: true, currentWindow: true });
    if (!tab?.id) throw new Error("No active tab is available.");
    // The service worker creates the stream ID so it is valid in the offscreen
    // document's renderer process (Chrome 116+ tabCapture stream-ID rules).
    const responseToStart = await command("START", { tabId: tab.id, tabTitle: tab.title || "Chrome tab" });
    if (!responseToStart?.ok) throw new Error(responseToStart?.error || "Could not start capture.");
    showMessage("Capture started.", true);
    const response = await command("GET_STATUS");
    render(response.status);
  } catch (error) { showMessage(error.message); }
  finally {
    try { render((await command("GET_STATUS")).status); } catch {}
  }
});

stopButton.addEventListener("click", async () => {
  stopButton.disabled = true;
  try {
    await command("STOP");
    showMessage("Stream stopped.", true);
    const response = await command("GET_STATUS");
    render(response.status);
  } catch (error) { showMessage(error.message); }
});

chrome.runtime.onMessage.addListener((incoming) => {
  if (incoming?.type === "TABCAST_STATUS") render(incoming.status);
});

(async () => {
  try {
    const response = await command("GET_STATUS");
    render(response.status);
  } catch (error) { showMessage(error.message); }
})();
