// The sidebar: reads Dreamer through sidebar.py every second and draws
// what model.js makes of it. What you choose (pins, colours) and which
// windows you have seen are kept in this app's own storage.
import { build, ago, track, windowKey } from "./model.js";

const LOCAL = "This machine";
const POLL_MS = 1000;
const HOSTS_EVERY = 5;

// Tokyo Night's accents, for telling sessions apart.
const COLOURS = ["#7aa2f7", "#7dcfff", "#9ece6a", "#bb9af7", "#ff9e64", "#f7768e", "#e0af68", "#1abc9c"];

const list = document.getElementById("list");
const problem = document.getElementById("problem");
const summary = document.getElementById("summary");

const store = load();
let memory = { cmds: {}, done: {} };
let hosts = [];
let ticks = 0;
let view = null;
let drawn = "";
let menu = null;

function load() {
  try {
    const s = JSON.parse(localStorage.getItem("sidebar") || "{}");
    return { pinned: s.pinned || [], colours: s.colours || {}, seen: s.seen || {} };
  } catch {
    return { pinned: [], colours: {}, seen: {} };
  }
}

function save() {
  localStorage.setItem("sidebar", JSON.stringify(store));
}

// sidebar.py makes the calls: a pinned app's page has no window.dreamer.
async function call(method, params = {}) {
  const r = await fetch("/call", {
    method: "POST",
    headers: { "Content-Type": "application/json", "X-Sidebar": "1" },
    body: JSON.stringify({ method, params }),
  });
  if (!r.ok) throw new Error("the sidebar's server answered " + r.status);
  const body = await r.json();
  if (body.error) throw Object.assign(new Error(body.error.message), { code: body.error.code });
  return body.result;
}

function colourOf(row) {
  const chosen = store.colours[row.key];
  if (chosen !== undefined) return COLOURS[chosen % COLOURS.length];
  let h = 0;
  for (const c of row.name) h = (h * 31 + c.charCodeAt(0)) >>> 0;
  return COLOURS[h % COLOURS.length];
}

function say(text) {
  problem.hidden = !text;
  problem.textContent = text || "";
}

async function poll() {
  try {
    const wantHosts = ticks++ % HOSTS_EVERY === 0;
    const [topology, terms, notes, hostList] = await Promise.all([
      call("tmux.topology"),
      call("terminal.list"),
      call("agents.notifications"),
      wantHosts ? call("hosts.list").catch(() => null) : Promise.resolve(null),
    ]);
    if (hostList) hosts = hostList.hosts || [];
    const now = Date.now();
    const terminals = terms.terminals || [];
    memory = track(memory, terminals, now);
    // The window each session shows is seen now: what happens there
    // happens in front of you.
    for (const s of topology.sessions || []) {
      const w = (topology.windows || []).find((x) => x.id === s.active_window);
      if (w) store.seen[keyOf(s.name, w.name)] = now;
    }
    save();
    view = build({
      host: LOCAL, topology, terminals, notes: notes.notifications || [],
      hosts, store, memory, now,
    });
    say("");
    draw(now);
  } catch (e) {
    say("Cannot read Dreamer: " + (e && e.message ? e.message : String(e)));
  }
}

function keyOf(session, window) {
  return windowKey(LOCAL, session, window);
}

function esc(s) {
  return String(s).replace(/[&<>"']/g, (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" }[c]));
}

/** The name in two parts, so a narrow pane cuts the middle and keeps
 * the end, where names differ most. */
function nameHtml(name) {
  if (name.length <= 16) return `<span class="head">${esc(name)}</span>`;
  const tail = name.slice(-6);
  return `<span class="head">${esc(name.slice(0, -6))}</span><span class="tail">${esc(tail)}</span>`;
}

function rowHtml(r, now) {
  const why = r.why ? `<span class="why">${esc(r.why)}</span>` : "";
  const since = r.level === "attention" && r.since ? ` · ${now - r.since < 60000 ? "now" : ago(now - r.since)}` : "";
  const parts = [why + since, esc(r.folder)].filter(Boolean);
  const classes = ["row", r.level, r.active ? "active" : "", r.pinned ? "pinned" : "", r.why === "asks permission" ? "asks" : ""].join(" ");
  const label = `${r.name}${r.why ? ", " + r.why : ""}${r.pinned ? ", pinned" : ""}`;
  return `<div class="${classes}" tabindex="0" role="button" data-key="${esc(r.key)}" aria-label="${esc(label)}">
    <span class="swatch" style="background:${colourOf(r)}"></span>
    <span class="name">${nameHtml(r.name)}</span>
    <span class="side"><button class="pin" title="${r.pinned ? "Unpin" : "Pin to top"}" aria-label="${r.pinned ? "Unpin" : "Pin to top"}">${r.pinned ? "★" : "☆"}</button><span class="dot"></span></span>
    <span class="detail">${parts.join(" · ") || "&nbsp;"}</span>
  </div>`;
}

function draw(now) {
  if (!view || menu) return;
  const rows = [];
  let html = "";
  if (view.pinned.length) {
    html += `<section><h2>Pinned</h2>${view.pinned.map((r) => rowHtml(r, now)).join("")}</section>`;
  }
  for (const h of view.hosts) {
    const state = h.local ? "" : `<span class="state ${esc(h.state)}">${esc(h.state)}</span>`;
    html += `<section><h2>${esc(h.name)}${state}</h2>`;
    if (h.local) {
      const many = h.sessions.length > 1;
      for (const s of h.sessions) {
        const unpinned = s.rows.filter((r) => !r.pinned);
        rows.push(...s.rows);
        if (many) html += `<h3>${esc(s.name)}</h3>`;
        html += unpinned.map((r) => rowHtml(r, now)).join("");
        if (!s.rows.length) html += `<div class="note">No windows</div>`;
      }
      if (!h.sessions.length) html += `<div class="note">No sessions</div>`;
    } else {
      const why = h.state === "live"
        ? "Open it from the strip at the top to see its sessions."
        : h.detail || "Not connected.";
      html += `<div class="note">${esc(why)}</div>`;
    }
    html += `</section>`;
  }
  const need = rows.filter((r) => r.level === "attention").length;
  const busy = rows.filter((r) => r.level === "busy").length;
  const sum = [need ? `<span class="attention">${need} need${need === 1 ? "s" : ""} you</span>` : "", busy ? `${busy} busy` : ""]
    .filter(Boolean).join(" · ");
  if (html === drawn && sum === summary.innerHTML) return;
  const focused = document.activeElement && document.activeElement.closest(".row");
  const focusKey = focused && focused.dataset.key;
  list.innerHTML = html;
  summary.innerHTML = sum;
  drawn = html;
  if (focusKey) {
    const again = list.querySelector(`.row[data-key="${CSS.escape(focusKey)}"]`);
    if (again) again.focus();
  }
}

function rowFor(key) {
  if (!view) return null;
  for (const h of view.hosts) for (const s of h.sessions) for (const r of s.rows) if (r.key === key) return r;
  return null;
}

async function go(key) {
  const r = rowFor(key);
  if (!r) return;
  store.seen[key] = Date.now();
  save();
  try {
    await call("actions.submit", { action: { kind: { select_window: { window: r.window } } } });
    if (r.pane !== undefined) await call("actions.submit", { action: { kind: { select_pane: { pane: r.pane } } } });
  } catch (e) {
    say("Could not go to " + r.name + ": " + (e.message || e));
  }
  poll();
}

function togglePin(key) {
  const i = store.pinned.indexOf(key);
  if (i >= 0) store.pinned.splice(i, 1);
  else store.pinned.push(key);
  save();
  redraw();
}

function movePin(key, by) {
  const i = store.pinned.indexOf(key);
  const j = i + by;
  if (i < 0 || j < 0 || j >= store.pinned.length) return;
  [store.pinned[i], store.pinned[j]] = [store.pinned[j], store.pinned[i]];
  save();
  redraw();
}

function redraw() {
  drawn = "";
  poll();
}

function closeMenu() {
  if (!menu) return;
  menu.remove();
  menu = null;
  redraw();
}

function openMenu(key, x, y) {
  closeMenu();
  const r = rowFor(key);
  if (!r) return;
  menu = document.createElement("div");
  menu.className = "menu";
  menu.setAttribute("role", "menu");
  const chosen = store.colours[key];
  const at = store.pinned.indexOf(key);
  menu.innerHTML = `
    <button data-do="go">Go to ${esc(r.name)}</button>
    <button data-do="pin">${r.pinned ? "Unpin" : "Pin to Top"}</button>
    ${at > 0 ? `<button data-do="up">Move Up</button>` : ""}
    ${at >= 0 && at < store.pinned.length - 1 ? `<button data-do="down">Move Down</button>` : ""}
    <div class="colours" aria-label="Colour">${COLOURS.map((c, i) =>
      `<button data-colour="${i}" style="background:${c}" aria-label="Colour ${i + 1}" aria-pressed="${chosen === i}"></button>`).join("")}</div>
    ${chosen !== undefined ? `<button data-do="reset">Default Colour</button>` : ""}`;
  document.body.append(menu);
  const w = menu.offsetWidth, h = menu.offsetHeight;
  menu.style.left = Math.max(4, Math.min(x, innerWidth - w - 4)) + "px";
  menu.style.top = Math.max(4, Math.min(y, innerHeight - h - 4)) + "px";
  menu.addEventListener("click", (e) => {
    const b = e.target.closest("button");
    if (!b) return;
    e.stopPropagation();
    if (b.dataset.colour !== undefined) store.colours[key] = Number(b.dataset.colour);
    else if (b.dataset.do === "reset") delete store.colours[key];
    else if (b.dataset.do === "pin") togglePin(key);
    else if (b.dataset.do === "up") movePin(key, -1);
    else if (b.dataset.do === "down") movePin(key, 1);
    else if (b.dataset.do === "go") go(key);
    save();
    closeMenu();
  });
}

list.addEventListener("click", (e) => {
  const row = e.target.closest(".row");
  if (!row) return;
  if (e.target.closest(".pin")) {
    e.stopPropagation();
    togglePin(row.dataset.key);
    return;
  }
  go(row.dataset.key);
});

list.addEventListener("contextmenu", (e) => {
  const row = e.target.closest(".row");
  if (!row) return;
  e.preventDefault();
  openMenu(row.dataset.key, e.clientX, e.clientY);
});

document.addEventListener("click", (e) => {
  if (menu && !menu.contains(e.target)) closeMenu();
});

document.addEventListener("keydown", (e) => {
  if (e.key === "Escape") { closeMenu(); return; }
  const row = document.activeElement && document.activeElement.closest(".row");
  const rows = [...list.querySelectorAll(".row")];
  if (e.key === "ArrowDown" || e.key === "ArrowUp") {
    e.preventDefault();
    const i = rows.indexOf(row);
    const next = rows[e.key === "ArrowDown" ? Math.min(rows.length - 1, i + 1) : Math.max(0, i - 1)];
    if (next) next.focus();
  } else if (row && (e.key === "Enter" || e.key === " ")) {
    e.preventDefault();
    go(row.dataset.key);
  } else if (row && e.key === "p") {
    togglePin(row.dataset.key);
  }
});

poll();
setInterval(poll, POLL_MS);
