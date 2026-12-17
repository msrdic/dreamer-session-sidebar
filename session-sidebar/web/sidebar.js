// The sidebar: draws the state sidebar.py works out (GET /state) and
// asks it to go to a window (POST /go). What you choose, pins and
// colours, sidebar.py keeps (POST /prefs): every window shows its own
// copy of this page, and all of them show the same pins.

const POLL_MS = 700;

// Accents for telling windows apart: Tokyo Night's until sidebar.py says
// which theme Dreamer has (dreamer_theme.py), then that theme's.
let COLOURS = ["#7aa2f7", "#7dcfff", "#9ece6a", "#bb9af7", "#ff9e64", "#f7768e", "#e0af68", "#1abc9c"];
const ACCENTS = ["blue", "cyan", "green", "magenta", "orange", "red", "yellow", "teal"];
// The page's colours, by what dreamer_theme.palette names them.
const PAINT = {
  "--bg": "bg", "--bg-row": "surface", "--bg-hover": "hover", "--bg-active": "active",
  "--fg": "fg", "--fg-dim": "dim", "--fg-faint": "faint", "--line": "line",
  "--blue": "blue", "--green": "green", "--orange": "orange", "--red": "red", "--yellow": "yellow",
};
let painted = "";

// The terminal's text size, followed: Dreamer's font (JetBrains Mono) is 0.6
// of its size wide, and the sidebar's pane is `columns` characters wide, so
// the page's width says the size Cmd-= and Cmd-- have set. The page is
// scaled so its 12 px text is drawn at that size.
const ADVANCE = 0.6;
const BASE_PX = 12;
let columns = null;
function fit() {
  if (!columns || !innerWidth) return;
  const size = innerWidth / columns / ADVANCE;
  const zoom = Math.min(4, Math.max(0.5, size / BASE_PX));
  if (Math.abs((parseFloat(document.body.style.zoom) || 1) - zoom) > 0.01) document.body.style.zoom = zoom.toFixed(3);
}
addEventListener("resize", fit);

/** Paint the page in Dreamer's theme; a theme change repaints it. */
function paint(theme) {
  if (!theme || !theme.bg) return;
  const key = JSON.stringify(theme);
  if (key === painted) return;
  painted = key;
  const root = document.documentElement.style;
  for (const [name, from] of Object.entries(PAINT)) if (theme[from]) root.setProperty(name, theme[from]);
  root.setProperty("color-scheme", theme.scheme === "light" ? "light" : "dark");
  COLOURS = ACCENTS.map((n, i) => theme[n] || COLOURS[i]);
  drawn = "";  // the window colours come from COLOURS: draw them again
}

const list = document.getElementById("list");
const problem = document.getElementById("problem");
const summary = document.getElementById("summary");

const store = { pinned: [], colours: {} };  // as sidebar.py last said
let view = null;
let drawn = "";
let menu = null;

function take(prefs) {
  if (!prefs) return;
  store.pinned = prefs.pinned || [];
  store.colours = prefs.colours || {};
}

/** One change of pins or colours, kept by sidebar.py; then drawn. */
async function change(asked) {
  try {
    take(await ask("/prefs", asked));
  } catch (e) {
    say("Cannot keep that: " + (e.message || e));
  }
  redraw();
}

/** Pins and colours this page kept in its own storage before sidebar.py
 * kept them: handed over once, then dropped here. */
async function handOver() {
  let old = null;
  try {
    old = JSON.parse(localStorage.getItem("sidebar") || "null");
  } catch {}
  if (!old) return;
  try {
    take(await ask("/prefs", { op: "import", pinned: old.pinned || [], colours: old.colours || {} }));
    localStorage.removeItem("sidebar");
  } catch {}
}

async function ask(path, body) {
  const r = await fetch(path, {
    method: body ? "POST" : "GET",
    headers: { "Content-Type": "application/json", "X-Sidebar": "1" },
    body: body ? JSON.stringify(body) : undefined,
  });
  if (!r.ok) throw new Error("the sidebar's server answered " + r.status);
  return r.json();
}

function say(text) {
  problem.hidden = !text;
  problem.textContent = text || "";
}

// The version this page was loaded for (?v= in its address).
const LOADED = new URLSearchParams(location.search).get("v");

async function poll() {
  try {
    const s = await ask("/state");
    // A newer sidebar.py serves a newer page: load it.
    if (s.version && LOADED && s.version !== LOADED) {
      location.replace("/?v=" + encodeURIComponent(s.version));
      return;
    }
    if (s.error) {
      say(s.error);
      return;
    }
    take(s.prefs);
    paint(s.theme);
    if (s.columns && s.columns !== columns) {
      columns = s.columns;
      fit();
    }
    view = s;
    say("");
    draw();
  } catch (e) {
    say("Cannot reach the sidebar's server: " + (e.message || e));
  }
}

function colourOf(row) {
  const chosen = store.colours[row.key];
  if (chosen !== undefined) return COLOURS[chosen % COLOURS.length];
  let h = 0;
  for (const c of row.name) h = (h * 31 + c.charCodeAt(0)) >>> 0;
  return COLOURS[h % COLOURS.length];
}

function esc(s) {
  return String(s).replace(/[&<>"']/g, (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" }[c]));
}

function ago(ms) {
  const s = Math.round(ms / 1000);
  if (s < 60) return "now";
  if (s < 3600) return Math.floor(s / 60) + "m";
  if (s < 86400) return Math.floor(s / 3600) + "h";
  return Math.floor(s / 86400) + "d";
}

/** The name in two parts, so a narrow pane cuts the middle and keeps
 * the end, where names differ most. */
function nameHtml(name) {
  if (name.length <= 16) return `<span class="head">${esc(name)}</span>`;
  return `<span class="head">${esc(name.slice(0, -6))}</span><span class="tail">${esc(name.slice(-6))}</span>`;
}

const NEEDS = new Set(["blocked", "done"]);

function rowHtml(r) {
  const pinned = store.pinned.includes(r.key);
  const when = NEEDS.has(r.level) && r.since ? " · " + ago(view.now - r.since) : "";
  const why = r.why ? `<span class="why">${esc(r.why)}</span>${when}` : "";
  const detail = [why, esc(r.folder)].filter(Boolean).join(" · ") || "&nbsp;";
  const classes = ["row", r.level, r.active ? "active" : "", pinned ? "pinned" : ""].join(" ");
  const label = `${r.name}${r.why ? ", " + r.why : ""}${pinned ? ", pinned" : ""}`;
  return `<div class="${classes}" tabindex="0" role="button" data-key="${esc(r.key)}" aria-label="${esc(label)}">
    <span class="swatch" style="background:${colourOf(r)}"></span>
    <span class="name">${nameHtml(r.name)}</span>
    <span class="side"><button class="pin" title="${pinned ? "Unpin" : "Pin"}" aria-label="${pinned ? "Unpin" : "Pin"}">${pinned ? "★" : "☆"}</button><span class="dot"></span></span>
    <span class="detail">${detail}</span>
  </div>`;
}

function allRows() {
  const rows = [];
  for (const h of view.hosts) for (const s of h.sessions) rows.push(...s.rows);
  return rows;
}

function draw() {
  if (!view || menu) return;
  const rows = allRows();
  // What needs you: an agent asking first, then finished work, the
  // longest waiting first.
  const needs = rows.filter((r) => NEEDS.has(r.level))
    .sort((a, b) => (a.level === b.level ? a.since - b.since : a.level === "blocked" ? -1 : 1));
  const pinned = store.pinned.map((k) => rows.find((r) => r.key === k)).filter((r) => r && !NEEDS.has(r.level));
  const placed = new Set([...needs, ...pinned].map((r) => r.key));
  let html = `<section class="needs"><h2>Needs you</h2>${
    needs.length ? needs.map(rowHtml).join("") : `<div class="note">Nothing waits for you.</div>`}</section>`;
  if (pinned.length) html += `<section><h2>Pinned</h2>${pinned.map(rowHtml).join("")}</section>`;
  for (const h of view.hosts) {
    const state = h.local ? "" : `<span class="state ${esc(h.state)}">${esc(h.state)}</span>`;
    html += `<section><h2>${esc(h.name)}${state}</h2>`;
    if (h.local) {
      const many = h.sessions.length > 1;
      for (const s of h.sessions) {
        const rest = s.rows.filter((r) => !placed.has(r.key));
        if (many) html += `<h3>${esc(s.name)}</h3>`;
        html += rest.map(rowHtml).join("");
        if (!s.rows.length) html += `<div class="note">No windows</div>`;
      }
      if (!h.sessions.length) html += `<div class="note">No sessions</div>`;
    } else {
      const why = h.state === "live" ? "Open it from the strip at the top to see its sessions." : h.detail || "Not connected.";
      html += `<div class="note">${esc(why)}</div>`;
    }
    html += `</section>`;
  }
  const busy = rows.filter((r) => r.level === "working").length;
  const sum = [needs.length ? `<span class="attention">${needs.length} need${needs.length === 1 ? "s" : ""} you</span>` : "",
    busy ? `${busy} working` : ""].filter(Boolean).join(" · ");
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
  return view ? allRows().find((r) => r.key === key) : null;
}

async function go(key) {
  const r = rowFor(key);
  if (!r) return;
  try {
    const answer = await ask("/go", { window: r.window, pane: r.focus ?? r.pane });
    if (answer.error) say("Could not go to " + r.name + ": " + answer.error);
  } catch (e) {
    say("Could not go to " + r.name + ": " + (e.message || e));
  }
  poll();
}

function redraw() {
  drawn = "";
  draw();
}

function togglePin(key) {
  change({ op: store.pinned.includes(key) ? "unpin" : "pin", key });
}

function movePin(key, by) {
  change({ op: by < 0 ? "up" : "down", key });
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
    <button data-do="pin">${at >= 0 ? "Unpin" : "Pin"}</button>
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
    if (b.dataset.colour !== undefined) change({ op: "colour", key, colour: Number(b.dataset.colour) });
    else if (b.dataset.do === "reset") change({ op: "colour", key, colour: null });
    else if (b.dataset.do === "pin") togglePin(key);
    else if (b.dataset.do === "up") movePin(key, -1);
    else if (b.dataset.do === "down") movePin(key, 1);
    else if (b.dataset.do === "go") go(key);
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

handOver().then(poll);
setInterval(poll, POLL_MS);
