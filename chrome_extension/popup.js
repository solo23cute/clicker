const BRIDGE = "http://127.0.0.1:32123";
let pageData = {title: "", url: "", text: "", selection: "", tabId: 0};

function $(id) {
  return document.getElementById(id);
}

function setMsg(text) {
  $("msg").textContent = text || "";
}

async function bridge(path, options) {
  const res = await fetch(BRIDGE + path, Object.assign({cache: "no-store"}, options || {}));
  const raw = await res.text();
  let data = {};
  try {
    data = raw ? JSON.parse(raw) : {};
  } catch (err) {
    throw new Error("Clicker bridge sent an unexpected reply.");
  }
  if (!res.ok || data.ok === false) {
    throw new Error(data.error || "Clicker is not answering.");
  }
  return data;
}

async function post(path, payload) {
  return bridge(path, {
    method: "POST",
    headers: {"Content-Type": "text/plain;charset=UTF-8"},
    body: JSON.stringify(payload || {})
  });
}

async function refreshPage() {
  setMsg("");
  try {
    const tabs = await chrome.tabs.query({active: true, currentWindow: true});
    const tab = tabs && tabs.length ? tabs[0] : null;
    if (!tab || !tab.id) {
      throw new Error("No active Chrome tab was found.");
    }
    const results = await chrome.scripting.executeScript({
      target: {tabId: tab.id},
      func: function () {
        const clean = (value) => String(value || "").replace(/[ \t\r\f\v]+/g, " ").replace(/\n\s*\n+/g, "\n").trim();
        const selection = window.getSelection ? String(window.getSelection().toString() || "") : "";
        return {
          title: document.title || "",
          url: location.href,
          text: clean(document.body ? document.body.innerText : document.documentElement.innerText).slice(0, 40000),
          selection: selection.slice(0, 20000)
        };
      }
    });
    const info = results && results.length ? results[0].result || {} : {};
    pageData = {
      tabId: tab.id,
      title: info.title || tab.title || "",
      url: info.url || tab.url || "",
      text: info.text || "",
      selection: info.selection || ""
    };
    $("tabTitle").textContent = pageData.title || "(no title)";
    $("tabUrl").textContent = pageData.url || "";
    const words = pageData.text ? pageData.text.split(/\s+/).filter(Boolean).length : 0;
    $("pageInfo").textContent = words + " words on page" + (pageData.selection ? " - " + pageData.selection.length + " selected characters" : "");
    $("selPreview").textContent = pageData.selection ? "Selected: " + pageData.selection.slice(0, 600) : "No text is selected. Select text on the page, then click Refresh.";
  } catch (err) {
    $("tabTitle").textContent = "This page cannot be read.";
    $("tabUrl").textContent = "";
    $("pageInfo").textContent = "Chrome blocks extensions on some browser pages like chrome://settings and the Chrome Web Store. Open a normal web page and click Refresh.";
    pageData = {title: "", url: "", text: "", selection: "", tabId: 0};
    setMsg(String(err && err.message ? err.message : err));
  }
  checkConnection();
}

async function checkConnection() {
  try {
    await chrome.runtime.sendMessage({type: "pollNow"});
  } catch (err) {}
  try {
    const data = await bridge("/extension/status");
    const dot = $("dot");
    dot.className = "dot" + (data.connected ? " on" : " off");
    $("conn").textContent = data.connected ? "connected to Clicker" : "Clicker not connected";
  } catch (err) {
    $("dot").className = "dot off";
    $("conn").textContent = "Clicker is closed";
  }
}

$("sendTab").addEventListener("click", async () => {
  const btn = $("sendTab");
  if (!pageData.url && !pageData.text) {
    setMsg("Open a normal web page and click Refresh first.");
    return;
  }
  btn.disabled = true;
  setMsg("Sending tab to Clicker...");
  try {
    const data = await post("/extension/send", {action: "tab", tab: pageData});
    setMsg(data.message || "Tab sent to Clicker.");
  } catch (err) {
    setMsg("Problem: " + (err && err.message ? err.message : err));
  } finally {
    btn.disabled = false;
  }
});

$("sendSel").addEventListener("click", async () => {
  if (!pageData.selection) {
    setMsg("Select some text on the page first, then click Refresh.");
    return;
  }
  setMsg("Sending selected text to Clicker...");
  try {
    const data = await post("/extension/send", {action: "selection", tab: pageData, selection: pageData.selection});
    setMsg(data.message || "Selected text sent to Clicker.");
  } catch (err) {
    setMsg("Problem: " + (err && err.message ? err.message : err));
  }
});

$("ask").addEventListener("click", async () => {
  const prompt = $("prompt").value.trim();
  if (!prompt) {
    setMsg("Type a question or a task for Clicker first.");
    return;
  }
  if (!pageData.url && !pageData.text) {
    setMsg("Open a normal web page and click Refresh first.");
    return;
  }
  setMsg("Sending to Clicker...");
  try {
    const data = await post("/extension/send", {action: "ask", prompt: prompt, tab: pageData});
    setMsg(data.message || "Sent to Clicker.");
  } catch (err) {
    setMsg("Problem: " + (err && err.message ? err.message : err));
  }
});

$("refresh").addEventListener("click", refreshPage);
$("panel").addEventListener("click", async () => {
  setMsg("Opening Clicker panel...");
  try {
    await post("/panel", {});
    setMsg("Clicker panel opened on the PC.");
  } catch (err) {
    setMsg("Problem: " + (err && err.message ? err.message : err));
  }
});

refreshPage();
