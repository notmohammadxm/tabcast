const BACKEND_URL = "ws://127.0.0.1:8765";
const MAX_BUFFERED_BYTES = 8 * 1024 * 1024;

let socket = null;
let pairingCode = null;
let isPaired = false;
let reconnectTimer = null;
let reconnectDelay = 1500;
let mediaStream = null;
let recorder = null;
let audioContext = null;
let isStarting = false;
let isStreaming = false;
let currentTabTitle = "";
let lastError = "";
let chunkQueue = Promise.resolve();
let stopNotifyBackend = false;
let stoppingPromise = null;
let captureGeneration = 0;

function publishStatus(extra = {}) {
  chrome.runtime.sendMessage({
    type: "TABCAST_STATUS",
    status: {
      connected: isPaired,
      streaming: isStreaming,
      starting: isStarting,
      tabTitle: currentTabTitle,
      error: lastError,
      ...extra
    }
  }).catch(() => {});
}

function sendControl(payload) {
  if (!socket || socket.readyState !== WebSocket.OPEN) return false;
  socket.send(JSON.stringify(payload));
  return true;
}

function connectSocket() {
  clearTimeout(reconnectTimer);
  reconnectTimer = null;
  if (!pairingCode) return;

  let ws;
  try {
    ws = new WebSocket(BACKEND_URL);
    ws.binaryType = "arraybuffer";
    socket = ws;
  } catch (error) {
    lastError = error.message || String(error);
    scheduleReconnect();
    publishStatus();
    return;
  }

  ws.addEventListener("open", () => {
    if (socket !== ws) return;
    reconnectDelay = 1500;
    ws.send(JSON.stringify({ type: "PAIR", code: pairingCode }));
  });

  ws.addEventListener("message", (event) => {
    if (socket !== ws || typeof event.data !== "string") return;
    let message;
    try { message = JSON.parse(event.data); } catch { return; }
    if (message.type === "READY") {
      isPaired = true;
      lastError = "";
      publishStatus();
    } else if (message.type === "PAIR_FAILED") {
      isPaired = false;
      lastError = message.message || "Pairing code was not accepted.";
      pairingCode = null;
      publishStatus();
      ws.close();
    } else if (message.type === "ERROR") {
      lastError = message.message || "Backend error";
      publishStatus();
    } else if (message.type === "STREAMING") {
      isStreaming = true;
      isStarting = false;
      publishStatus();
    } else if (message.type === "STOPPED") {
      isStreaming = false;
      publishStatus();
    }
  });

  ws.addEventListener("close", () => {
    if (socket !== ws) return;
    socket = null;
    isPaired = false;
    if (isStreaming || isStarting) stopCapture(false).catch(() => {});
    publishStatus({ connected: false });
    scheduleReconnect();
  });

  ws.addEventListener("error", () => {
    if (socket !== ws) return;
    lastError = "Could not reach the local TabCast backend.";
    publishStatus();
  });
}

function scheduleReconnect() {
  if (!pairingCode || reconnectTimer) return;
  reconnectTimer = setTimeout(() => {
    reconnectTimer = null;
    reconnectDelay = Math.min(reconnectDelay * 1.7, 10000);
    connectSocket();
  }, reconnectDelay);
}

async function connectBackend(code) {
  if (!/^\d{6}$/.test(String(code || ""))) {
    throw new Error("Enter the six-digit Pairing Code shown by the backend.");
  }
  pairingCode = String(code);
  isPaired = false;
  lastError = "";
  if (socket && socket.readyState !== WebSocket.CLOSED) {
    const oldSocket = socket;
    socket = null;
    oldSocket.close();
  }
  connectSocket();
  publishStatus();
  return { ok: true };
}

async function startCapture(streamId, tabTitle) {
  if (isStreaming || isStarting || recorder?.state === "recording") {
    throw new Error("A tab is already being streamed.");
  }
  if (!isPaired || !socket || socket.readyState !== WebSocket.OPEN) {
    throw new Error("Connect to the backend first.");
  }

  isStarting = true;
  const generation = ++captureGeneration;
  let backendStartSent = false;
  lastError = "";
  currentTabTitle = tabTitle || "Chrome tab";
  publishStatus();

  try {
    const constraints = {
      audio: {
        mandatory: {
          chromeMediaSource: "tab",
          chromeMediaSourceId: streamId
        }
      },
      video: {
        mandatory: {
          chromeMediaSource: "tab",
          chromeMediaSourceId: streamId,
          maxWidth: 3840,
          maxHeight: 2160,
          maxFrameRate: 60
        }
      }
    };
    const capturedStream = await navigator.mediaDevices.getUserMedia(constraints);
    if (generation !== captureGeneration || !isStarting) {
      for (const track of capturedStream.getTracks()) track.stop();
      throw new Error("Capture start was cancelled.");
    }
    mediaStream = capturedStream;

    // tabCapture takes over the tab's audio; route it back to the speakers as well.
    audioContext = new AudioContext();
    const source = audioContext.createMediaStreamSource(mediaStream);
    source.connect(audioContext.destination);
    try {
      await audioContext.resume();
    } catch (error) {
      lastError = "Audio is being captured, but local tab-audio playback could not be resumed: " + (error.message || String(error));
    }

    const mimeType = ["video/webm;codecs=vp8,opus", "video/webm"].find(type => MediaRecorder.isTypeSupported(type));
    if (!mimeType) throw new Error("This Chrome build does not support WebM MediaRecorder capture.");

    recorder = new MediaRecorder(mediaStream, {
      mimeType,
      videoBitsPerSecond: 5_000_000,
      audioBitsPerSecond: 160_000
    });

    chunkQueue = Promise.resolve();
    stopNotifyBackend = true;
    recorder.addEventListener("dataavailable", (event) => {
      if (!event.data || event.data.size === 0) return;
      const blob = event.data;
      chunkQueue = chunkQueue.then(async () => {
        if (!socket || socket.readyState !== WebSocket.OPEN) return;
        if (socket.bufferedAmount > MAX_BUFFERED_BYTES) {
          lastError = "Network backpressure exceeded 8 MiB; capture was stopped to avoid unbounded memory use.";
          queueMicrotask(() => stopCapture(true).catch(() => {}));
          publishStatus();
          return;
        }
        socket.send(await blob.arrayBuffer());
      }).catch((error) => {
        lastError = error.message || String(error);
        publishStatus();
      });
    });

    recorder.addEventListener("error", (event) => {
      lastError = event.error?.message || "MediaRecorder failed.";
      stopCapture(true).catch(() => {});
    });

    recorder.addEventListener("stop", async () => {
      await chunkQueue;
      if (stopNotifyBackend && socket?.readyState === WebSocket.OPEN) {
        sendControl({ type: "STOP" });
      }
      stopNotifyBackend = false;
    });

    for (const track of mediaStream.getTracks()) {
      track.addEventListener("ended", () => stopCapture(true).catch(() => {}), { once: true });
    }

    backendStartSent = sendControl({ type: "STREAM_START", mimeType, tabTitle: currentTabTitle });
    if (!backendStartSent) throw new Error("The backend connection was lost before streaming could start.");
    recorder.start(250);
    isStarting = false;
    isStreaming = true;
    publishStatus();
    return { ok: true };
  } catch (error) {
    isStarting = false;
    isStreaming = false;
    stopNotifyBackend = false;
    if (backendStartSent) sendControl({ type: "STOP" });
    await releaseCaptureResources();
    lastError = error.message || String(error);
    publishStatus();
    throw error;
  }
}

async function releaseCaptureResources() {
  if (recorder && recorder.state !== "inactive") {
    try { recorder.stop(); } catch {}
  }
  recorder = null;
  if (mediaStream) {
    for (const track of mediaStream.getTracks()) track.stop();
    mediaStream = null;
  }
  if (audioContext) {
    try { await audioContext.close(); } catch {}
    audioContext = null;
  }
}

async function stopCapture(notifyBackend = true) {
  if (stoppingPromise) return stoppingPromise;
  stoppingPromise = (async () => {
    captureGeneration += 1;
    const wasActive = isStreaming || isStarting || recorder?.state === "recording";
    isStarting = false;
    isStreaming = false;
    stopNotifyBackend = Boolean(notifyBackend && wasActive);

    if (stopNotifyBackend && socket?.readyState === WebSocket.OPEN) {
      if (recorder && recorder.state !== "inactive") {
        await new Promise(resolve => {
          recorder.addEventListener("stop", resolve, { once: true });
          recorder.stop();
        });
      } else {
        sendControl({ type: "STOP" });
      }
    } else {
      stopNotifyBackend = false;
    }

    await releaseCaptureResources();
    currentTabTitle = "";
    publishStatus();
    return { ok: true };
  })();

  try {
    return await stoppingPromise;
  } finally {
    stoppingPromise = null;
  }
}

chrome.runtime.onMessage.addListener((message, sender, sendResponse) => {
  if (message?.target !== "tabcast-offscreen") return false;
  (async () => {
    try {
      let result;
      switch (message.type) {
        case "CONNECT": result = await connectBackend(message.code); break;
        case "START": result = await startCapture(message.streamId, message.tabTitle); break;
        case "STOP": result = await stopCapture(true); break;
        case "GET_STATUS":
          result = {
            ok: true,
            status: {
              connected: isPaired,
              streaming: isStreaming,
              starting: isStarting,
              tabTitle: currentTabTitle,
              error: lastError
            }
          };
          break;
        default: throw new Error("Unknown offscreen command.");
      }
      sendResponse(result);
    } catch (error) {
      sendResponse({ ok: false, error: error.message || String(error) });
    }
  })();
  return true;
});
