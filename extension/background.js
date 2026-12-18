let port;

const tag = (tabId, workspace) =>
  browser.sessions.setTabValue(tabId, "workspace", workspace);

async function restoreWindow(saved, workspace, skipped) {
  const win = await browser.windows.create();
  const blankId = win.tabs[0].id;
  const created = [];
  for (const tab of saved) {
    const options = { windowId: win.id, pinned: tab.pinned, active: tab.active };
    if (tab.url !== "about:newtab") options.url = tab.url;
    // Leave background tabs unloaded. Firefox disallows this for pinned tabs.
    if (!tab.active && !tab.pinned && tab.url.startsWith("http")) {
      options.discarded = true;
      options.title = tab.title;
    }
    try {
      const opened = await browser.tabs.create(options);
      await tag(opened.id, workspace);
      created.push(opened);
    } catch (error) {
      console.warn("tabws skipped", tab.url, error.message);
      skipped.push(tab.url);
    }
  }
  if (created.length === 0) {
    await browser.windows.remove(win.id);
  } else {
    if (!saved.some((t) => t.active)) {
      await browser.tabs.update(created[0].id, { active: true });
    }
    await browser.tabs.remove(blankId);
  }
  return created.length;
}

const commands = {
  async list_tabs() {
    return { tabs: await browser.tabs.query({}) };
  },
  async tag({ workspace, tabIds }) {
    await Promise.all(tabIds.map((id) => tag(id, workspace)));
    return {};
  },
  async restore({ workspace, tabs }) {
    const skipped = [];
    let opened = 0;
    for (const number of new Set(tabs.map((t) => t.windowId))) {
      const saved = tabs.filter((t) => t.windowId === number);
      opened += await restoreWindow(saved, workspace, skipped);
    }
    return { opened, skipped };
  },
};

async function handle(message) {
  try {
    const command = commands[message.cmd];
    if (!command) throw new Error(`Unknown command: ${message.cmd}`);
    port.postMessage({ id: message.id, ok: true, ...(await command(message)) });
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
