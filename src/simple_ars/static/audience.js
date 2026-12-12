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
const fill = (ls, vars = {}) => ls.map((l) => l.replace(/\{(\w+)\}/g, (m, k) => (k in vars ? vars[k] : m)));
function say(node, key, vars) {
  const ls = fill(UI[key] || [key], vars);
  node.textContent = "";
  node.append(document.createTextNode(ls[0]));
  if (ls[1]) { const s = document.createElement("span"); s.className = "sub"; s.textContent = ls[1]; node.append(s); }
  return node;
}
// Every request gives up after 10s, so a frozen laptop or tunnel is noticed quickly and retried.
function fetchT(url, opts = {}, ms = 10000) {
  const c = new AbortController();
  const t = setTimeout(() => c.abort(), ms);
  return fetch(url, { ...opts, signal: c.signal }).finally(() => clearTimeout(t));
}
// Wait ms, then (if the tab is hidden) until it is visible again: no work while hidden.
const pause = (ms) => new Promise((res) => setTimeout(res, ms)).then(() => document.hidden && new Promise((res) => {
  const f = () => { if (!document.hidden) { document.removeEventListener("visibilitychange", f); res(); } };
  document.addEventListener("visibilitychange", f);
}));
function el(tag, cls, text) {
  const n = document.createElement(tag);
  if (cls) n.className = cls;
  if (text != null) n.textContent = text;
  return n;
}
// Question-file text with LaTeX formulas (`math: true`, decisions.md Q41): `<key>_rich` is a list of {t: text}
// and {m: MathML tree} segments, built node by node (never parsed as HTML).
function mathNode(n) {
  if (typeof n === "string") return document.createTextNode(n);
  const e = document.createElementNS("http://www.w3.org/1998/Math/MathML", n[0]);
  for (const [k, v] of Object.entries(n[1])) e.setAttribute(k, v);
  for (const c of n[2]) e.append(mathNode(c));
  return e;
}
const richNodes = (segs) => segs.map((x) => ("m" in x ? mathNode(x.m) : document.createTextNode(x.t)));
function richInto(node, plain, segs) {
  node.textContent = segs ? "" : plain;
  if (segs) node.append(...richNodes(segs));
  return node;
}
// Replace each `mark` in node's text with the segments (for {answer} inside a UI sentence).
function swapIn(node, mark, segs) {
  const w = document.createTreeWalker(node, NodeFilter.SHOW_TEXT);
  const hits = [];
  while (w.nextNode()) if (w.currentNode.data.includes(mark)) hits.push(w.currentNode);
  for (const t of hits) {
    const parts = t.data.split(mark);
    const out = [document.createTextNode(parts[0])];
    for (const p of parts.slice(1)) out.push(...richNodes(segs), document.createTextNode(p));
    t.replaceWith(...out);
  }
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
// Theme logo (only when the question file sets one): first thing on the page, above the title.
const logoMeta = document.querySelector('meta[name="ars-logo"]');
if (logoMeta) { const img = document.createElement("img"); img.className = "logo"; img.alt = ""; img.src = logoMeta.content; document.querySelector("main").prepend(img); }
const token = location.pathname.split("/").filter(Boolean).pop();
const $ = (id) => document.getElementById(id);
const content = $("content"), note = $("note");

let S = null, etag = null, viewKey = null, sending = false, selected = null, haveUI = false, lastSession, pendingNote = null;
let noteKey = null, failedPolls = 0, editingName = false, needName = false, meKey = null, titleKey = null;

// Problems that fix themselves are handled here, without asking the audience to do anything:
// after 2 failed polls in a row a small "Reconnecting…" note shows, and it goes away on the next good poll.
async function refreshSafe() {
  try {
    await refresh();
    failedPolls = 0;
    if (noteKey === "reconnecting") setNote(null);
  } catch {
    failedPolls++;
    if (failedPolls >= 2 && !sending && (!noteKey || noteKey === "reconnecting")) setNote("reconnecting");
  }
}

// Countdown line: counts down on performance.now() (half the round trip taken off); redraws the one text
// node every 200 ms and not at all while the tab is hidden. It never triggers a re-render.
let localDeadline = null, countdownTimer = null, extraPollFor = null;
function syncDeadline(ms, rtt) {
  localDeadline = typeof ms === "number" ? performance.now() + ms - rtt / 2 : null;
  extraPollFor = null;
  startCountdown();
}
function startCountdown() {
  clearInterval(countdownTimer); countdownTimer = null;
  const t = $("timer");
  if (localDeadline === null) {
    // Before Start, a timed question says so: "Time limit: 20 seconds" (quick-fire: both times).
    const q = S && S.status === "idle" && S.question;
    const n = q && q.time_limit;
    if (n) {
      if (q.read_time === 0) say(t, "speed_round_rule", { a: n });
      else if (q.read_time) say(t, "quick_fire_rule", { r: q.read_time, a: n });
      else say(t, "time_limit_short", { n });
    }
    t.hidden = !n;
    return;
  }
  if (document.hidden) return;
  drawCountdown();
  countdownTimer = setInterval(drawCountdown, 200);
}
function drawCountdown() {
  const s = Math.max(0, Math.ceil((localDeadline - performance.now()) / 1000));
  if (s === 0 && S && !extraPollFor && !document.hidden) {
    // One extra poll just after the countdown ends (the server waits 1 s of grace before it stops), so the change shows promptly.
    extraPollFor = S.status;
    setTimeout(() => { if (!document.hidden) poll(); }, (S.status === "reading" ? 300 : 1300) + Math.random() * 200);
  }
  const t = $("timer");
  const shown = s < 60 ? String(s) : `${Math.floor(s / 60)}:${String(s % 60).padStart(2, "0")}`;
  if (S && S.status === "reading") say(t, "reading_in", { t: shown });
  else say(t, s < 60 ? "time_left_s" : "time_left_m", { t: shown });
  t.hidden = false;
}
document.addEventListener("visibilitychange", () => { if (!document.hidden) startCountdown(); else { clearInterval(countdownTimer); countdownTimer = null; } });

async function refresh() {
  const h = headers();
  if (etag && haveUI) h["If-None-Match"] = etag;
  const sent = performance.now();
  const r = await fetchT(`/api/q/${token}/state${haveUI ? "" : "?ui=1"}`, { headers: h, cache: "no-store", credentials: "same-origin" });
  if (r.status === 304) return;
  if (!r.ok && r.status !== 404) throw new Error(`HTTP ${r.status}`); // e.g. a Cloudflare 429/5xx page: try again next poll
  const data = await r.json();
  if (data.ui) { UI = data.ui; haveUI = true; }
  if (r.status === 404) { $("title").textContent = ""; titleKey = null; S = null; syncDeadline(null, 0); showOnly("unknown_question"); return; }
  if (data.device) saveDevice(data.device);
  etag = r.headers.get("ETag");
  S = data;
  syncDeadline(data.status === "reading" ? data.read_left_ms : data.time_left_ms, performance.now() - sent);
  render();
}

function showOnly(key, cls = "") {
  content.textContent = "";
  content.append(say(el("div", "msg " + cls), key));
}

// Quiz question, after Stop: this guest's own result (nothing about other guests).
function showResult(you) {
  content.textContent = "";
  const key = you.correct ? "you_correct" : you.answered ? "you_wrong" : "you_none";
  const mark = "\u0001";
  const card = say(el("div", "msg " + (you.correct ? "ok" : "warn")), key, { s: you.seconds == null ? "" : you.seconds.toFixed(1), answer: you.answer_rich ? mark : you.answer });
  if (you.answer_rich) swapIn(card, mark, you.answer_rich);
  content.append(card);
  if (S.named && you.place != null) {
    const k = you.points === 1 ? "you_place_1" : "you_place";
    content.append(say(el("div", "msg"), k, { place: you.place, points: you.points }));
  }
}

function setNote(key) {
  noteKey = key || null;
  if (!key) { note.hidden = true; return; }
  note.hidden = false;
  say(note, key);
}

function render() {
  // The presenter is on another question: follow (same tab, no history entry). This one is closed anyway;
  // an unsent answer is dropped. On the title page there is nowhere to go, so stay.
  if (S.current && S.current.token) { location.replace(`/q/${S.current.token}`); return; }
  const q = S.question;
  const tk = [q.title, q.subtitle, !!q.title_rich].join("\u0001");
  if (tk !== titleKey) {
    titleKey = tk;
    richInto($("title"), q.title, q.title_rich);
    document.title = q.title;
    const sub = $("subtitle");
    sub.hidden = !q.subtitle;
    richInto(sub, q.subtitle || "", q.subtitle_rich);
  }
  const named = !!S.named && q.type !== "scoreboard";
  const me = S.me || null;
  needName = named && (!me || me.rejected);
  if (!(me && me.can_change)) editingName = false; // names stay put during the questions
  const showBox = named && (needName || editingName);

  // Rebuild only when the view really changes, so typing and selection survive polls.
  // The name area has its own key, so a half-typed name survives the start of a new round.
  const mk = [named, me && me.name, me && me.rejected, me && me.can_change, showBox].join("|");
  if (mk !== meKey) { meKey = mk; renderMe(named, me, showBox); }
  const k = [S.status, S.session_id, S.has_voted, JSON.stringify(S.you || null), q.type, q.options.join("\u0001"), !!q.options_rich, needName].join("|");
  if (k === viewKey) return;
  if (S.session_id !== lastSession) { lastSession = S.session_id; selected = null; setNote(pendingNote); pendingNote = null; }
  viewKey = k;

  if (q.type === "scoreboard") return showOnly("waiting"); // nothing to answer on a scoreboard
  if (S.status === "voting" && !S.has_voted) return renderForm(q);
  if (S.status === "voting" && S.has_voted) return showOnly("voted", "ok");
  if (S.status === "stopped" && S.you) return showResult(S.you);
  if (S.status === "stopped") return showOnly("closed");
  if (S.status === "not_current") return showOnly("not_current");
  // idle or reading: question visible, options greyed out (reading: the timer line counts down)
  content.textContent = "";
  if (q.type === "choice") {
    const list = el("div", "opts");
    q.options.forEach((o, i) => { const b = richInto(el("button", "opt"), o, q.options_rich && q.options_rich[i]); b.disabled = true; list.append(b); });
    content.append(list);
  }
  if (S.status !== "reading") content.append(say(el("div", "msg"), "waiting"));
}

// Named runs: "You: Amy · change" ("change" only on the title page), or the name box when there is no usable
// name (or "change" was tapped).
function renderMe(named, me, showBox) {
  const area = $("me");
  area.textContent = "";
  if (!named) return;
  if (showBox) {
    area.append(nameBox(() => { editingName = false; etag = null; viewKey = null; meKey = null; poll(); }, "save_name", me && !me.rejected ? me.name : "", !!(me && me.rejected)));
    return;
  }
  const line = el("div", "me-line");
  line.append(say(el("span"), "you_are", { name: me.name }));
  if (me.can_change) { // only on the title page (the server says so)
    const ch = say(el("button"), "change");
    ch.type = "button";
    ch.onclick = () => { editingName = true; meKey = null; render(); };
    line.append(" \u00b7 ", ch);
  }
  area.append(line);
}

function nameBox(onSaved, btnKey, preset = "", rejected = false) {
  const box = el("form", "namebox");
  const lbl = say(el("label", "lbl"), "your_name");
  lbl.htmlFor = "nm";
  const inp = el("input");
  inp.id = "nm"; inp.type = "text"; inp.maxLength = 20; inp.autocomplete = "nickname"; inp.value = preset;
  const btn = say(el("button", "btn"), btnKey);
  btn.type = "submit";
  const info = say(el("div", "hint"), "name_shown");
  const err = el("div", "note");
  err.hidden = true;
  box.append(lbl, inp, btn, info, err);
  if (rejected) { err.hidden = false; say(err, "choose_another"); } // the AI turned the name down
  box.onsubmit = async (e) => {
    e.preventDefault();
    const name = inp.value.trim();
    if (!name || btn.disabled) return;
    btn.disabled = true; err.hidden = true;
    let r = null, d = {};
    try {
      r = await fetchT("/api/name", {
        method: "POST", headers: headers({ "Content-Type": "application/json" }),
        credentials: "same-origin", body: JSON.stringify({ name }),
      });
      d = await r.json().catch(() => ({}));
    } catch {}
    btn.disabled = false;
    if (r && r.ok) { if (d.device) saveDevice(d.device); onSaved(); return; }
    if (d.error === "name_locked") { onSaved(); return; } // the presenter moved on meanwhile: keep the old name
    err.hidden = false;
    say(err, d.error === "invalid" ? "choose_another" : "send_failed");
  };
  return box;
}

function renderForm(q) {
  content.textContent = "";
  const send = el("button", "btn");
  send.type = "button";
  if (q.type === "choice") {
    say(send, "send_vote");
    const list = el("div", "opts");
    const btns = q.options.map((o, i) => {
      const b = richInto(el("button", "opt"), o, q.options_rich && q.options_rich[i]);
      b.type = "button";
      b.setAttribute("aria-pressed", String(selected === i));
      b.onclick = () => { selected = i; btns.forEach((x, j) => x.setAttribute("aria-pressed", String(j === i))); send.disabled = false; };
      list.append(b);
      return b;
    });
    send.disabled = selected === null || needName;
    if (needName) btns.forEach((b) => { b.disabled = true; });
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
      send.disabled = n === 0 || n > 140 || needName;
    };
    ta.disabled = needName;
    ta.oninput = upd;
    upd();
    send.onclick = () => submit({ text: ta.value }, send);
    content.append(ta, counter, send);
  }
  if (needName) content.append(say(el("div", "msg warn"), "name_first"));
}

// Send the answer. A temporary failure (no signal, timeout, Cloudflare 429/5xx, our rate limit) keeps the
// answer on screen and sends it again by itself until it gets through or the round moves on. A vote that
// did arrive before a lost response comes back as already_voted, so retrying never counts twice.
async function submit(payload, btn) {
  if (sending) return;
  sending = true;
  btn.disabled = true;
  setNote(null);
  const sid = S.session_id;
  let note = null, refreshView = true, delay = 2000;
  for (;;) {
    let r = null, data = {};
    try {
      r = await fetchT(`/api/q/${token}/vote`, {
        method: "POST",
        headers: headers({ "Content-Type": "application/json" }),
        credentials: "same-origin",
        body: JSON.stringify({ session_id: sid, ...payload }),
      });
      data = await r.json().catch(() => ({}));
    } catch {}
    if (r && r.ok) { selected = null; break; }
    if (data.error === "stale_session") { pendingNote = "round_changed"; break; } // shown when the new round renders
    if (data.error === "name_required") break; // the refreshed state has me = null: the name box shows
    if (data.error === "already_voted" || data.error === "not_open") break; // the refreshed state shows the right view
    if (data.error === "no_device") { note = "cookies_needed"; refreshView = false; break; }
    if (data.error === "invalid") { note = "send_failed"; refreshView = false; break; }
    // Temporary: say so, wait, and try again.
    setNote("sending_retry");
    await pause(delay);
    delay = Math.min(delay * 2, 10000); // stays under the server's 10 votes a minute per phone
    if (!S || S.session_id !== sid || S.status !== "voting" || S.has_voted) break; // round moved on
  }
  sending = false;
  if (noteKey === "sending_retry") setNote(null);
  if (refreshView) { etag = null; viewKey = null; meKey = null; await poll(); }
  else btn.disabled = false; // keep the typed answer / selection
  if (note) setNote(note);
}

const poll = visiblePoll(refreshSafe, 2000);
