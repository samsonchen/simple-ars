// Landing page: 4-digit code box (design-plan §10.5). Moves to the presenter's question by itself
// as soon as the presenter is on one; on the title page it waits here.
const $ = (id) => document.getElementById(id);
let UI = {};
const DID = "ars_did"; // same key as audience.js (kept inline: one JS module per page)
const getDevice = () => { try { return localStorage.getItem(DID); } catch { return null; } };
const saveDevice = (id) => { try { localStorage.setItem(DID, id); } catch {} };
const fill = (ls, vars = {}) => ls.map((l) => l.replace(/\{(\w+)\}/g, (m, k) => (k in vars ? vars[k] : m)));
function say(node, key, vars) {
  const ls = fill(UI[key] || [key], vars);
  node.textContent = "";
  node.append(document.createTextNode(ls[0]));
  if (ls[1]) { const s = document.createElement("span"); s.className = "sub"; s.textContent = ls[1]; node.append(s); }
  return node;
}

// Theme logo (only when the question file sets one): first thing on the page, above the title.
const logoMeta = document.querySelector('meta[name="ars-logo"]');
if (logoMeta) { const img = document.createElement("img"); img.className = "logo"; img.alt = ""; img.src = logoMeta.content; document.querySelector("main").prepend(img); }

const code = $("code"), form = $("form");
code.addEventListener("input", () => {
  code.value = code.value.replace(/\D/g, "").slice(0, 4);
  if (code.value.length === 4) form.submit(); // auto-submit on the 4th digit
});


// Name box (named runs): label, input, button, notice, error line.
function nameBox(onSaved, btnKey, preset = "", rejected = false) {
  const box = document.createElement("form");
  box.className = "namebox";
  const lbl = say(document.createElement("label"), "your_name");
  lbl.className = "lbl"; lbl.htmlFor = "nm";
  const inp = document.createElement("input");
  inp.id = "nm"; inp.type = "text"; inp.maxLength = 20; inp.autocomplete = "nickname"; inp.value = preset;
  const btn = say(document.createElement("button"), btnKey);
  btn.type = "submit"; btn.className = "btn";
  const info = say(document.createElement("div"), "name_shown");
  info.className = "hint";
  const err = document.createElement("div");
  err.className = "note"; err.hidden = true;
  box.append(lbl, inp, btn, info, err);
  if (rejected) { err.hidden = false; say(err, "choose_another"); } // the AI turned the name down
  box.onsubmit = async (e) => {
    e.preventDefault();
    const name = inp.value.trim();
    if (!name || btn.disabled) return;
    btn.disabled = true; err.hidden = true;
    let r = null, d = {};
    try {
      const h = { "Content-Type": "application/json" };
      const dv = getDevice(); if (dv) h["X-ARS-Device"] = dv;
      r = await fetch("/api/name", { method: "POST", headers: h, credentials: "same-origin", body: JSON.stringify({ name }) });
      d = await r.json().catch(() => ({}));
    } catch {}
    btn.disabled = false;
    if (r && r.ok) { if (d.device) saveDevice(d.device); onSaved(); return; }
    err.hidden = false;
    say(err, d.error === "invalid" ? "choose_another" : "send_failed");
  };
  return box;
}

async function loadMeta() {
  const r = await fetch("/api/meta", { cache: "no-store", credentials: "same-origin", headers: getDevice() ? { "X-ARS-Device": getDevice() } : {} });
  const m = await r.json();
  UI = m.ui || {};
  $("title").textContent = m.title || "";
  if (m.title) document.title = m.title;
  say($("lbl"), "enter_code");
  if (new URLSearchParams(location.search).get("joined") === "1") {
    $("form").hidden = true; // session code accepted: nothing more to type
    if (m.named && (!m.me || m.me.rejected)) {
      // Named run: ask for a name first; start following the presenter only after it is saved.
      const box = nameBox(() => { box.remove(); showJoined(); tick(); }, "join_btn", "", !!(m.me && m.me.rejected));
      $("joined").before(box);
      return true;
    }
    showJoined();
  }
  if (new URLSearchParams(location.search).get("err") === "unknown_code") {
    $("err").hidden = false;
    say($("err"), "unknown_code");
  }
  return false;
}
function showJoined() { $("joined").hidden = false; say($("joined"), "joined"); }

async function pollCurrent() {
  try {
    const c0 = new AbortController();
    const t = setTimeout(() => c0.abort(), 10000); // give up after 10s; the next poll tries again
    const r = await fetch("/api/current", { cache: "no-store", signal: c0.signal }).finally(() => clearTimeout(t));
    const c = await r.json();
    if (c.token) location.replace(`/q/${c.token}`);
  } catch {}
}

let timer = null;
function tick() {
  clearTimeout(timer); timer = null;
  if (document.hidden) return;
  pollCurrent().finally(() => { if (!document.hidden) timer = setTimeout(tick, 2000); });
}
document.addEventListener("visibilitychange", () => { if (document.hidden) { clearTimeout(timer); timer = null; } else tick(); });

loadMeta().catch(() => false).then((needName) => { if (!needName) tick(); });
