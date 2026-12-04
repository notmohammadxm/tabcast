const OFFSCREEN_URL = chrome.runtime.getURL("capture/offscreen.html");

async function ensureOffscreenDocument() {
  const contexts = await chrome.runtime.getContexts({
    contextTypes: ["OFFSCREEN_DOCUMENT"],
    documentUrls: [OFFSCREEN_URL]
  });
  if (contexts.length === 0) {
    await chrome.offscreen.createDocument({
      url: "capture/offscreen.html",
      reasons: ["USER_MEDIA"],
      justification: "Capture the selected tab's media and forward it to the local TabCast backend."
    });
  }
}

async function sendToOffscreen(message) {
  await ensureOffscreenDocument();
  return chrome.runtime.sendMessage({ ...message, target: "tabcast-offscreen" });
}

chrome.runtime.onMessage.addListener((message, sender, sendResponse) => {
  if (message?.target === "tabcast-background") {
    (async () => {
      try {
        switch (message.type) {
          case "CONNECT":
            sendResponse(await sendToOffscreen({ type: "CONNECT", code: message.code }));
            break;
          case "START": {
            if (!Number.isInteger(message.tabId)) throw new Error("The active tab could not be identified.");
            // Create the stream ID in the service worker. Chrome 116+ explicitly
            // allows this ID to be consumed by an Offscreen Document in the same
            // extension process; IDs created by the popup aren't guaranteed to
            // be consumable from the offscreen renderer process.
            const streamId = await chrome.tabCapture.getMediaStreamId({ targetTabId: message.tabId });
            sendResponse(await sendToOffscreen({
              type: "START",
              streamId,
              tabTitle: message.tabTitle || "Chrome tab"
            }));
            break;
          }
          case "STOP":
            sendResponse(await sendToOffscreen({ type: "STOP" }));
            break;
          case "GET_STATUS":
            sendResponse(await sendToOffscreen({ type: "GET_STATUS" }));
            break;
          default:
            throw new Error("Unknown background command.");
        }
      } catch (error) {
        sendResponse({ ok: false, error: error?.message || String(error) });
      }
    })();
    return true;
  }
  return false;
});
