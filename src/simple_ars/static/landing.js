// Landing page: 4-digit code box (design-plan §10.5). Moves to the presenter's question by itself
// as soon as the presenter is on one; on the title page it waits here.
const $ = (id) => document.getElementById(id);
let UI = {};
function say(node, key) {
  const ls = UI[key] || [key];
  node.textContent = "";
  node.append(document.createTextNode(ls[0]));
  if (ls[1]) { const s = document.createElement("span"); s.className = "sub"; s.textContent = ls[1]; node.append(s); }
}

const code = $("code"), form = $("form");
code.addEventListener("input", () => {
  code.value = code.value.replace(/\D/g, "").slice(0, 4);
  if (code.value.length === 4) form.submit(); // auto-submit on the 4th digit
});


async function loadMeta() {
  const r = await fetch("/api/meta", { cache: "no-store" });
  const m = await r.json();
  UI = m.ui || {};
  $("title").textContent = m.title || "";
  if (m.title) document.title = m.title;
  say($("lbl"), "enter_code");
  if (new URLSearchParams(location.search).get("joined") === "1") {
    $("form").hidden = true; // session code accepted: nothing more to type
    $("joined").hidden = false;
    say($("joined"), "joined");
  }
  if (new URLSearchParams(location.search).get("err") === "unknown_code") {
    $("err").hidden = false;
    say($("err"), "unknown_code");
  }
}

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

loadMeta().catch(() => {}).finally(tick);
