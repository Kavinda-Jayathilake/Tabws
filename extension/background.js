let port;

async function handle(message) {
  try {
    if (message.cmd !== "list_tabs") {
      throw new Error(`Unknown command: ${message.cmd}`);
    }
    const tabs = await browser.tabs.query({});
    port.postMessage({ id: message.id, ok: true, tabs });
  } catch (error) {
    port.postMessage({ id: message.id, ok: false, error: error.message });
  }
}

function connect() {
  port = browser.runtime.connectNative("tabws"); // Firefox starts the host
  port.onMessage.addListener(handle);
  port.onDisconnect.addListener((p) => {
    console.error("tabws host disconnected:", p.error?.message);
    setTimeout(connect, 5000);
  });
}

connect();
