let port;

const tag = (tabId, workspace) =>
  browser.sessions.setTabValue(tabId, "workspace", workspace);

// Open saved tabs in a window. Returns the tabs that were created.
async function openTabs(windowId, saved, workspace, skipped, honorActive) {
  const created = [];
  for (const tab of saved) {
    const active = honorActive && tab.active;
    const options = { windowId, pinned: tab.pinned, active };
    if (tab.url !== "about:newtab") options.url = tab.url;
    // Leave background tabs unloaded. Firefox disallows this for pinned tabs.
    if (!active && !tab.pinned && tab.url.startsWith("http")) {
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
  return created;
}

async function openInNewWindow(saved, workspace, skipped) {
  const win = await browser.windows.create();
  const blankId = win.tabs[0].id; // windows.create() always adds a blank tab
  const created = await openTabs(win.id, saved, workspace, skipped, true);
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

// Never put tabs into a private window: they would be exposed there.
async function existingWindow() {
  const windows = await browser.windows.getAll({ windowTypes: ["normal"] });
  const usable = windows.filter((w) => !w.incognito);
  return usable.find((w) => w.focused) || usable[0];
}

const commands = {
  async list_tabs() {
    return { tabs: await browser.tabs.query({}) };
  },
  async tag({ workspace, tabIds }) {
    await Promise.all(tabIds.map((id) => tag(id, workspace)));
    return {};
  },
  async restore({ workspace, tabs, existing }) {
    const skipped = [];
    const target = existing ? await existingWindow() : null;
    const numbers = [...new Set(tabs.map((t) => t.windowId))];
    let opened = 0;
    for (const [n, number] of numbers.entries()) {
      const saved = tabs.filter((t) => t.windowId === number);
      if (target) {
        // all saved windows merge into one: only the first keeps its active tab
        const created = await openTabs(target.id, saved, workspace, skipped, n === 0);
        opened += created.length;
      } else {
        opened += await openInNewWindow(saved, workspace, skipped);
      }
    }
    return { opened, skipped };
  },
  async close_tabs({ tabIds }) {
    const results = await Promise.allSettled(tabIds.map((id) => browser.tabs.remove(id)));
    return { closed: results.filter((r) => r.status === "fulfilled").length };
  },
  async close({ workspace, urls, dryRun }) {
    const known = new Set(urls);
    const closing = [];
    const kept = [];
    const all = await browser.tabs.query({});
    for (const tab of all) {
      if ((await browser.sessions.getTabValue(tab.id, "workspace")) !== workspace) continue;
      (known.has(tab.url) ? closing : kept).push(tab);
    }
    if (!dryRun && closing.length > 0) {
      if (closing.length === all.length) {
        await browser.tabs.create({}); // never close the last tab: Firefox would quit
      }
      await browser.tabs.remove(closing.map((t) => t.id));
    }
    const brief = (t) => ({ title: t.title, url: t.url });
    return { closing: closing.map(brief), kept: kept.map(brief) };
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
