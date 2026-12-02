// Audience question page (design-plan §10.4). Never shows results. Never opens or targets other tabs.
// When the presenter moves to another question, this tab follows by itself (Samson, 2026-12-02).

// ---------- shared helpers (kept inline: one JS module per page) ----------
const DID = "ars_did";
const getDevice = () => { try { return localStorage.getItem(DID); } catch { return null; } };
const saveDevice = (id) => { try { localStorage.setItem(DID, id); } catch {} };
function headers(extra = {}) {
  const h = { ...extra };
  const d = getDevice();
  if (d) h["X-ARS-Device"] = d;
  return h;
}
let UI = {};
function say(node, key) {
  const ls = UI[key] || [key];
  node.textContent = "";
  node.append(document.createTextNode(ls[0]));
  if (ls[1]) { const s = document.createElement("span"); s.className = "sub"; s.textContent = ls[1]; node.append(s); }
  return node;
}
function el(tag, cls, text) {
  const n = document.createElement(tag);
  if (cls) n.className = cls;
  if (text != null) n.textContent = text;
  return n;
}
// Poll while visible; no timers at all while hidden.
function visiblePoll(fn, ms) {
  let timer = null, running = false, again = false;
  async function tick() {
    clearTimeout(timer); timer = null;
    if (document.hidden) return;
    if (running) { again = true; return; }
    running = true;
    try { await fn(); } catch {}
    running = false;
    if (again) { again = false; return tick(); }
    if (!document.hidden) timer = setTimeout(tick, ms);
  }
  document.addEventListener("visibilitychange", () => {
    if (document.hidden) { clearTimeout(timer); timer = null; } else tick();
  });
  tick();
  return tick;
}

// ---------- page ----------
const token = location.pathname.split("/").filter(Boolean).pop();
const $ = (id) => document.getElementById(id);
const content = $("content"), note = $("note");

let S = null, etag = null, viewKey = null, sending = false, selected = null, haveUI = false, lastSession, pendingNote = null;

async function refresh() {
  const h = headers();
  if (etag && haveUI) h["If-None-Match"] = etag;
  const r = await fetch(`/api/q/${token}/state${haveUI ? "" : "?ui=1"}`, { headers: h, cache: "no-store", credentials: "same-origin" });
  if (r.status === 304) return;
  const data = await r.json();
  if (data.ui) { UI = data.ui; haveUI = true; }
  if (r.status === 404) { $("title").textContent = ""; showOnly("unknown_question"); return; }
  if (data.device) saveDevice(data.device);
  etag = r.headers.get("ETag");
  S = data;
  render();
}

function showOnly(key, cls = "") {
  content.textContent = "";
  content.append(say(el("div", "msg " + cls), key));
}

function setNote(key) {
  if (!key) { note.hidden = true; return; }
  note.hidden = false;
  say(note, key);
}

function render() {
  // The presenter is on another question: follow (same tab, no history entry). This one is closed anyway;
  // an unsent answer is dropped. On the title page there is nowhere to go, so stay.
  if (S.current && S.current.token) { location.replace(`/q/${S.current.token}`); return; }
  const q = S.question;
  $("title").textContent = q.title;
  document.title = q.title;
  const sub = $("subtitle");
  sub.hidden = !q.subtitle;
  sub.textContent = q.subtitle || "";


  // Rebuild only when the view really changes, so typing and selection survive polls.
  const k = [S.status, S.session_id, S.has_voted, q.type, q.options.join("\u0001")].join("|");
  if (k === viewKey) return;
  if (S.session_id !== lastSession) { lastSession = S.session_id; selected = null; setNote(pendingNote); pendingNote = null; }
  viewKey = k;

  if (S.status === "voting" && !S.has_voted) return renderForm(q);
  if (S.status === "voting" && S.has_voted) return showOnly("voted", "ok");
  if (S.status === "stopped") return showOnly("closed");
  if (S.status === "not_current") return showOnly("not_current");
  // idle: question visible, options greyed out
  content.textContent = "";
  if (q.type === "choice") {
    const list = el("div", "opts");
    q.options.forEach((o) => { const b = el("button", "opt", o); b.disabled = true; list.append(b); });
    content.append(list);
  }
  content.append(say(el("div", "msg"), "waiting"));
}

function renderForm(q) {
  content.textContent = "";
  const send = el("button", "btn");
  send.type = "button";
  if (q.type === "choice") {
    say(send, "send_vote");
    const list = el("div", "opts");
    const btns = q.options.map((o, i) => {
      const b = el("button", "opt", o);
      b.type = "button";
      b.setAttribute("aria-pressed", String(selected === i));
      b.onclick = () => { selected = i; btns.forEach((x, j) => x.setAttribute("aria-pressed", String(j === i))); send.disabled = false; };
      list.append(b);
      return b;
    });
    send.disabled = selected === null;
    send.onclick = () => submit({ option: selected }, send);
    content.append(list, send);
  } else {
    say(send, "send");
    const ta = el("textarea");
    ta.maxLength = 280; // server enforces 140 after trimming; counter shows the limit
    ta.placeholder = (UI.text_placeholder || [""])[0];
    const counter = el("div", "counter", "0/140");
    const upd = () => {
      const n = ta.value.trim().length;
      counter.textContent = `${n}/140`;
      counter.classList.toggle("over", n > 140);
      send.disabled = n === 0 || n > 140;
    };
    ta.oninput = upd;
    upd();
    send.onclick = () => submit({ text: ta.value }, send);
    content.append(ta, counter, send);
  }
}

async function submit(payload, btn) {
  if (sending) return;
  sending = true;
  btn.disabled = true;
  setNote(null);
  let note = null, refreshView = true;
  try {
    const r = await fetch(`/api/q/${token}/vote`, {
      method: "POST",
      headers: headers({ "Content-Type": "application/json" }),
      credentials: "same-origin",
      body: JSON.stringify({ session_id: S.session_id, ...payload }),
    });
    const data = await r.json().catch(() => ({}));
    if (r.ok) selected = null;
    else if (data.error === "stale_session") pendingNote = "round_changed"; // shown when the new round renders
    else if (data.error === "no_device") { note = "cookies_needed"; refreshView = false; }
    else if (data.error === "invalid" || data.error === "rate_limited") { note = "send_failed"; refreshView = false; }
    // already_voted / not_open: the refreshed state shows the right view.
  } catch {
    note = "send_failed";
    refreshView = false;
  }
  sending = false;
  if (refreshView) { etag = null; viewKey = null; await poll(); }
  else btn.disabled = false; // keep the typed answer / selection
  if (note) setNote(note);
}

const poll = visiblePoll(refresh, 2000);
