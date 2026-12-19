/* Clicker for Chrome: connects to the local Clicker bridge on 127.0.0.1:32123 and runs page commands. */
const BRIDGE = "http://127.0.0.1:32123";
const POLL_MS = 700;
let polling = false;

function sleep(ms) {
  return new Promise((resolve) => setTimeout(resolve, ms));
}

async function bridgeFetch(path, options) {
  const res = await fetch(BRIDGE + path, Object.assign({cache: "no-store"}, options || {}));
  const text = await res.text();
  let data = {};
  try {
    data = text ? JSON.parse(text) : {};
  } catch (err) {
    throw new Error("Clicker bridge sent an unexpected reply.");
  }
  if (!res.ok || data.ok === false) {
    throw new Error(data.error || "Clicker bridge returned an error.");
  }
  return data;
}

async function postResult(id, ok, result, error) {
  try {
    await bridgeFetch("/extension/result", {
      method: "POST",
      headers: {"Content-Type": "text/plain;charset=UTF-8"},
      body: JSON.stringify({id: id, ok: !!ok, result: result || null, error: error || ""})
    });
  } catch (err) {
    /* Clicker may be closed or restarting. The next poll will connect again. */
  }
}

async function getActiveTab() {
  const tabs = await chrome.tabs.query({active: true, lastFocusedWindow: true});
  return tabs && tabs.length ? tabs[0] : null;
}

async function runScript(tabId, func, args) {
  const results = await chrome.scripting.executeScript({
    target: {tabId: tabId},
    func: func,
    args: args || []
  });
  if (!results || !results.length) {
    throw new Error("Chrome did not run the page script.");
  }
  const value = results[0].result;
  if (value && value.error) {
    throw new Error(value.error);
  }
  return value || {};
}

function normalizeUrl(rawUrl) {
  let url = String(rawUrl || "").trim();
  if (!url) {
    throw new Error("No web address was given.");
  }
  if (!/^[a-z][a-z0-9+.-]*:/i.test(url)) {
    url = "https://" + url;
  }
  let parsed;
  try {
    parsed = new URL(url);
  } catch (err) {
    throw new Error("That web address is not valid: " + url);
  }
  if (parsed.protocol !== "http:" && parsed.protocol !== "https:") {
    throw new Error("Clicker can open only http and https web pages.");
  }
  return parsed.toString();
}

async function executeCommand(command) {
  const action = String(command.action || "").toLowerCase();
  const p = command.params || {};
  if (action === "get_page") {
    const tab = await getActiveTab();
    if (!tab || !tab.id) {
      throw new Error("No active Chrome tab was found.");
    }
    const data = await runScript(tab.id, function () {
      const clean = (value) => String(value || "").replace(/[ \t\r\f\v]+/g, " ").replace(/\n\s*\n+/g, "\n").trim();
      const selection = window.getSelection ? String(window.getSelection().toString() || "") : "";
      const text = clean(document.body ? document.body.innerText : document.documentElement.innerText);
      return {title: document.title || "", url: location.href, text: text.slice(0, 40000), selection: selection.slice(0, 20000)};
    });
    data.tabId = tab.id;
    data.title = data.title || tab.title || "";
    data.url = data.url || tab.url || "";
    data.message = "Read the current Chrome tab: " + (data.title || data.url);
    return data;
  }
  if (action === "list_tabs") {
    const tabs = await chrome.tabs.query({});
    const rows = tabs.map((tab) => ({
      id: tab.id, title: tab.title || "", url: tab.url || "", active: !!tab.active,
      windowId: tab.windowId, index: tab.index
    }));
    return {tabs: rows, message: rows.length + " Chrome tab(s) found."};
  }
  if (action === "open_url") {
    const url = normalizeUrl(p.url);
    let newTab = !!p.new_tab;
    const tab = await getActiveTab();
    if (newTab || !tab || !tab.id) {
      const created = await chrome.tabs.create({url: url, active: true});
      return {tabId: created.id, url: url, message: "Opened a new Chrome tab: " + url};
    }
    await chrome.tabs.update(tab.id, {url: url});
    await sleep(350);
    return {tabId: tab.id, url: url, message: "Opened in Chrome: " + url};
  }
  if (action === "switch_tab") {
    let tab = null;
    const tabs = await chrome.tabs.query({});
    if (p.tab_id !== undefined && p.tab_id !== null) {
      tab = tabs.find((t) => Number(t.id) === Number(p.tab_id)) || (await chrome.tabs.get(Number(p.tab_id)).catch(() => null));
    }
    if (!tab && p.index !== undefined && p.index !== null) {
      const ordered = tabs.slice().sort((a, b) => (a.windowId - b.windowId) || (a.index - b.index));
      tab = ordered[Number(p.index)] || null;
    }
    if (!tab) {
      const q = String(p.title || p.query || p.url || p.text || "").trim().toLowerCase();
      if (q) {
        tab = tabs.find((t) => String(t.title || "").toLowerCase().includes(q))
          || tabs.find((t) => String(t.url || "").toLowerCase().includes(q)) || null;
      }
    }
    if (!tab || !tab.id) {
      throw new Error("No matching Chrome tab was found.");
    }
    await chrome.tabs.update(tab.id, {active: true});
    if (tab.windowId) {
      await chrome.windows.update(tab.windowId, {focused: true}).catch(() => {});
    }
    return {tabId: tab.id, message: "Switched to Chrome tab: " + (tab.title || tab.url || tab.id)};
  }
  if (action === "close_tab") {
    let targetId = p.tab_id !== undefined && p.tab_id !== null ? Number(p.tab_id) : null;
    let label = "";
    if (!targetId) {
      const tab = await getActiveTab();
      if (!tab || !tab.id) {
        throw new Error("No active Chrome tab was found.");
      }
      targetId = tab.id;
      label = tab.title || tab.url || "";
    }
    await chrome.tabs.remove(targetId);
    return {message: "Closed Chrome tab" + (label ? ": " + label : ".")};
  }
  if (action === "back" || action === "forward" || action === "reload") {
    const tab = await getActiveTab();
    if (!tab || !tab.id) {
      throw new Error("No active Chrome tab was found.");
    }
    if (action === "back") {
      await chrome.tabs.goBack(tab.id);
      return {message: "Went back in Chrome."};
    }
    if (action === "forward") {
      await chrome.tabs.goForward(tab.id);
      return {message: "Went forward in Chrome."};
    }
    await chrome.tabs.reload(tab.id);
    return {message: "Reloaded the Chrome tab."};
  }
  const tab = await getActiveTab();
  if (!tab || !tab.id) {
    throw new Error("No active Chrome tab was found.");
  }
  if (action === "click") {
    const data = await runScript(tab.id, function (selector, wanted) {
      const textOf = (el) => String(el.innerText || el.textContent || el.getAttribute("aria-label") || el.value || el.title || "").replace(/\s+/g, " ").trim();
      const visible = (el) => {
        const rect = el.getBoundingClientRect();
        const style = window.getComputedStyle(el);
        return rect.width > 0 && rect.height > 0 && style.visibility !== "hidden" && style.display !== "none";
      };
      let el = null;
      if (selector) {
        try { el = document.querySelector(selector); } catch (err) { return {error: "Bad selector: " + selector}; }
        if (!el) return {error: "No page element matches selector " + selector};
      } else {
        const target = String(wanted || "").replace(/\s+/g, " ").trim().toLowerCase();
        if (!target) return {error: "Say what text or button to click."};
        const nodes = Array.from(document.querySelectorAll("a,button,input[type=button],input[type=submit],[role=button],[onclick],summary,label,td,li,span,div"));
        const good = nodes.filter(visible).map((node) => ({node: node, text: textOf(node).toLowerCase()})).filter((item) => item.text);
        const exact = good.filter((item) => item.text === target).sort((a, b) => a.text.length - b.text.length)[0];
        const contains = good.filter((item) => item.text.includes(target)).sort((a, b) => a.text.length - b.text.length)[0];
        const clickable = (exact || contains || good.filter((item) => item.node.matches("a,button,input,[role=button],[onclick],summary,label") && item.text.includes(target)).sort((a, b) => a.text.length - b.text.length)[0]);
        el = clickable ? clickable.node : null;
        if (!el) return {error: "No visible button, link or element found with text: " + target};
      }
      if (!visible(el)) return {error: "That element is not visible on the page."};
      el.scrollIntoView({block: "center", inline: "center"});
      const info = {tag: el.tagName.toLowerCase(), text: textOf(el).slice(0, 120)};
      try { el.focus({preventScroll: true}); } catch (err) {}
      const rect = el.getBoundingClientRect();
      const opts = {bubbles: true, cancelable: true, view: window, clientX: rect.left + rect.width / 2, clientY: rect.top + rect.height / 2};
      try { el.dispatchEvent(new PointerEvent("pointerdown", opts)); } catch (err) {}
      try { el.dispatchEvent(new MouseEvent("mousedown", opts)); } catch (err) {}
      try { el.dispatchEvent(new PointerEvent("pointerup", opts)); } catch (err) {}
      try { el.dispatchEvent(new MouseEvent("mouseup", opts)); } catch (err) {}
      el.click();
      return info;
    }, [p.selector || "", p.text || ""]);
    return {message: "Clicked " + data.tag + " on the page: " + (data.text || "(no text)"), result: data};
  }
  if (action === "fill") {
    const data = await runScript(tab.id, function (selector, field, text, submit) {
      const clean = (v) => String(v || "").replace(/\s+/g, " ").trim().toLowerCase();
      const visible = (el) => {
        const rect = el.getBoundingClientRect();
        const style = window.getComputedStyle(el);
        return rect.width > 0 && rect.height > 0 && style.visibility !== "hidden" && style.display !== "none";
      };
      const labelText = (el) => {
        const parts = [];
        if (el.getAttribute("aria-label")) parts.push(el.getAttribute("aria-label"));
        if (el.getAttribute("placeholder")) parts.push(el.getAttribute("placeholder"));
        if (el.getAttribute("name")) parts.push(el.getAttribute("name"));
        if (el.id) parts.push(el.id);
        if (el.id) {
          document.querySelectorAll("label[for]").forEach((lab) => {
            if (lab.getAttribute("for") === el.id) parts.push(lab.textContent || "");
          });
        }
        const parentLabel = el.closest ? el.closest("label") : null;
        if (parentLabel) parts.push(parentLabel.textContent || "");
        return clean(parts.join(" "));
      };
      let el = null;
      if (selector) {
        try { el = document.querySelector(selector); } catch (err) { return {error: "Bad selector: " + selector}; }
        if (!el) return {error: "No page field matches selector " + selector};
      } else {
        const fields = Array.from(document.querySelectorAll("input:not([type=hidden]):not([type=submit]):not([type=button]):not([type=checkbox]):not([type=radio]),textarea,[contenteditable=true]")).filter(visible);
        const target = clean(field);
        if (target) {
          let best = null;
          let bestScore = 0;
          fields.forEach((candidate) => {
            const hay = labelText(candidate);
            if (!hay) return;
            const words = target.split(" ").filter(Boolean);
            const hits = words.filter((w) => hay.includes(w)).length;
            const score = (hay === target ? 100 : 0) + (hay.includes(target) ? 50 : 0) + hits * 10;
            if (score > bestScore) { best = candidate; bestScore = score; }
          });
          el = best;
          if (!el) return {error: "No page field matches: " + field};
        } else {
          el = fields[0] || null;
          if (!el) return {error: "No visible input field was found on the page."};
        }
      }
      el.scrollIntoView({block: "center"});
      try { el.focus(); } catch (err) {}
      const value = String(text === undefined || text === null ? "" : text);
      const tag = el.tagName.toLowerCase();
      if (tag === "input" || tag === "textarea") {
        const holder = Object.getOwnPropertyDescriptor(tag === "input" ? HTMLInputElement.prototype : HTMLTextAreaElement.prototype, "value");
        const setter = holder && holder.set;
        if (setter) { setter.call(el, value); } else { el.value = value; }
      } else {
        el.textContent = value;
      }
      try { el.dispatchEvent(new InputEvent("input", {bubbles: true, inputType: "insertText", data: value})); }
      catch (err) { el.dispatchEvent(new Event("input", {bubbles: true})); }
      el.dispatchEvent(new Event("change", {bubbles: true}));
      if (submit) {
        const enter = {key: "Enter", code: "Enter", keyCode: 13, which: 13, bubbles: true, cancelable: true};
        el.dispatchEvent(new KeyboardEvent("keydown", enter));
        el.dispatchEvent(new KeyboardEvent("keypress", enter));
        el.dispatchEvent(new KeyboardEvent("keyup", enter));
        const form = el.closest ? el.closest("form") : null;
        if (form && typeof form.requestSubmit === "function") {
          try { form.requestSubmit(); } catch (err) {}
        }
      }
      return {tag: tag, label: labelText(el).slice(0, 100)};
    }, [p.selector || "", p.field || "", p.text === undefined ? "" : String(p.text), !!p.submit]);
    return {message: "Filled the page field" + (data.label ? " (" + data.label + ")" : "") + " with: " + String(p.text || "").slice(0, 120), result: data};
  }
  if (action === "press_key") {
    const raw = String(p.key || "").trim();
    if (!raw) throw new Error("No key was given.");
    const data = await runScript(tab.id, function (combo) {
      const parts = String(combo || "").split("+").map((part) => part.trim()).filter(Boolean);
      const key = parts.length ? parts[parts.length - 1] : "";
      if (!key) return {error: "No key was given."};
      const mods = new Set(parts.slice(0, -1).map((part) => part.toLowerCase()));
      const codeKey = key.length === 1 ? key.toUpperCase() : key;
      const opts = {key: key, code: codeKey, bubbles: true, cancelable: true,
        ctrlKey: mods.has("ctrl") || mods.has("control"), altKey: mods.has("alt"),
        shiftKey: mods.has("shift"), metaKey: mods.has("meta") || mods.has("win") || mods.has("cmd")};
      const target = document.activeElement || document.body || document.documentElement;
      target.dispatchEvent(new KeyboardEvent("keydown", opts));
      target.dispatchEvent(new KeyboardEvent("keypress", opts));
      target.dispatchEvent(new KeyboardEvent("keyup", opts));
      return {key: key, target: target.tagName ? target.tagName.toLowerCase() : "page"};
    }, [raw]);
    return {message: "Pressed key " + raw + " on the page.", result: data};
  }
  if (action === "scroll") {
    const data = await runScript(tab.id, function (direction, amount, y) {
      const step = Number(amount) > 0 ? Number(amount) : 600;
      let dy = Number(y) || 0;
      const dir = String(direction || "").toLowerCase();
      if (dir === "up") dy = -Math.abs(step);
      else if (dir === "down") dy = Math.abs(step);
      else if (dir === "top") dy = -document.documentElement.scrollHeight;
      else if (dir === "bottom") dy = document.documentElement.scrollHeight;
      else if (!dy) dy = Math.abs(step);
      window.scrollBy({top: dy, behavior: "smooth"});
      return {x: window.scrollX || 0, y: window.scrollY || 0};
    }, [p.direction || (Number(p.y) < 0 ? "up" : "down"), Number(p.amount) || 0, Number(p.y) || 0]);
    return {message: "Scrolled the page to " + Math.round(data.y) + " pixels.", result: data};
  }
  if (action === "find") {
    const wanted = String(p.text || p.query || "").trim();
    if (!wanted) throw new Error("Say what text to find on the page.");
    const data = await runScript(tab.id, function (wanted) {
      const found = window.find(wanted, false, false, true, false, true, false);
      return {found: !!found, text: wanted};
    }, [wanted]);
    return {message: data.found ? "Found text on the page: " + wanted : "Text was not found on the page: " + wanted, result: data};
  }
  if (action === "select_text") {
    const wanted = String(p.text || p.query || "").trim();
    if (!wanted) throw new Error("Say what text to select on the page.");
    const data = await runScript(tab.id, function (wanted) {
      const lower = wanted.toLowerCase();
      const walker = document.createTreeWalker(document.body || document.documentElement, NodeFilter.SHOW_TEXT);
      let node;
      let count = 0;
      while ((node = walker.nextNode())) {
        const value = node.nodeValue || "";
        const index = value.toLowerCase().indexOf(lower);
        if (index >= 0) {
          const range = document.createRange();
          range.setStart(node, index);
          range.setEnd(node, index + wanted.length);
          const sel = window.getSelection();
          sel.removeAllRanges();
          sel.addRange(range);
          const parent = node.parentElement;
          if (parent && parent.scrollIntoView) parent.scrollIntoView({block: "center"});
          count = 1;
          break;
        }
      }
      return {selected: !!count, text: String(window.getSelection ? window.getSelection().toString() : "")};
    }, [wanted]);
    return {message: data.selected ? "Selected text on the page: " + data.text : "Text was not found on the page: " + wanted, result: data};
  }
  throw new Error("Unknown Clicker browser action: " + action);
}

async function pollBridge() {
  if (polling) return;
  polling = true;
  try {
    const data = await bridgeFetch("/extension/next");
    const command = data.command;
    if (command && command.id) {
      try {
        const result = await executeCommand(command);
        await postResult(command.id, true, result, "");
      } catch (err) {
        await postResult(command.id, false, null, String(err && err.message ? err.message : err));
      }
      setTimeout(pollBridge, 120);
      return;
    }
  } catch (err) {
    /* Clicker is closed or the local bridge is not running. Try again on the next tick. */
  } finally {
    polling = false;
  }
}

setInterval(pollBridge, POLL_MS);
chrome.alarms.create("clickerPoll", {periodInMinutes: 1});
chrome.alarms.onAlarm.addListener((alarm) => {
  if (alarm && alarm.name === "clickerPoll") pollBridge();
});
chrome.runtime.onStartup.addListener(() => pollBridge());
chrome.runtime.onInstalled.addListener(() => pollBridge());
chrome.runtime.onMessage.addListener((message, sender, sendResponse) => {
  if (message && message.type === "pollNow") {
    pollBridge().then(() => sendResponse({ok: true})).catch(() => sendResponse({ok: false}));
    return true;
  }
  return false;
});
pollBridge();
