// What the sidebar shows, worked out from what Dreamer reports. No DOM
// here, so tests/model.test.mjs can run it under node.

/** A pane whose program has drawn within this long is busy. */
export const BUSY_MS = 3000;

const SHELLS = new Set(["zsh", "bash", "fish", "sh", "dash", "ksh", "tcsh", "nu", "xonsh", "login"]);
const AGENTS = new Set(["claude", "codex", "pi", "opencode", "gemini", "aider"]);

/** The program's name, without a login shell's leading dash or a path. */
function program(command) {
  return (command || "").replace(/^-/, "").split("/").pop();
}

export function isShell(command) {
  return SHELLS.has(program(command));
}

/** Dreamer's own app panes: they are never the work in a window. */
export function isAppPane(command) {
  return program(command).startsWith("dreamer-");
}

/** An agent CLI, also Claude Code from its native installer, whose
 * program is named after its version (2.1.346). */
export function isAgent(command, title) {
  const p = program(command);
  return AGENTS.has(p) || /^\d+\.\d+\.\d+/.test(p) || (title || "").startsWith("✳");
}

/** A window's key: stable across daemon restarts, unlike its id. */
export function windowKey(host, session, window) {
  return JSON.stringify([host, session, window]);
}

/**
 * Follow each pane's program between two reads: a program that ended
 * and left its shell behind is done. Returns the new memory.
 */
export function track(memory, terminals, now) {
  const cmds = {};
  const done = {};
  for (const t of terminals) {
    const before = memory.cmds[t.pane];
    cmds[t.pane] = t.command;
    if (isShell(t.command)) {
      if (before !== undefined && !isShell(before) && !isAppPane(before)) done[t.pane] = now;
      else if (memory.done[t.pane] !== undefined) done[t.pane] = memory.done[t.pane];
    }
  }
  return { cmds, done };
}

/** How long ago, in a few characters. */
export function ago(ms) {
  const s = Math.max(0, Math.round(ms / 1000));
  if (s < 60) return s + "s";
  if (s < 3600) return Math.floor(s / 60) + "m";
  if (s < 86400) return Math.floor(s / 3600) + "h";
  return Math.floor(s / 86400) + "d";
}

/**
 * One window's state: "attention" (it needs you), "busy", or "idle",
 * with the words for it and the pane it is about.
 */
export function windowState({ panes, notes, seenAt, done, now }) {
  const ids = new Set(panes.map((p) => p.pane));
  const mine = notes.filter((n) => n.pane !== undefined && ids.has(n.pane));
  const asks = mine.find((n) => n.kind === "permission");
  if (asks) return { level: "attention", why: "asks permission", pane: asks.pane, since: asks.time_unix_ms };
  const unseen = mine.filter((n) => n.time_unix_ms > seenAt && n.kind !== "ended");
  const said = unseen.find((n) => n.kind === "turn_end" || n.kind === "notification" || n.kind === "stale");
  if (said) {
    const why = said.kind === "turn_end" ? "waiting for you" : said.kind === "stale" ? "went quiet" : "says something";
    return { level: "attention", why, pane: said.pane, since: said.time_unix_ms };
  }
  const finished = panes.find((p) => done[p.pane] !== undefined && done[p.pane] > seenAt);
  if (finished) return { level: "attention", why: "finished", pane: finished.pane, since: done[finished.pane] };
  const busy = panes.find((p) => !p.dead && !isShell(p.command) && !isAppPane(p.command) && p.quiet_ms < BUSY_MS);
  if (busy) {
    const why = isAgent(busy.command, busy.title) ? "working" : "running " + program(busy.command);
    return { level: "busy", why, pane: busy.pane };
  }
  return { level: "idle", why: "", pane: undefined };
}

/** The folder a window works in: its active pane's, as a last name. */
export function folderOf(panes, activePane) {
  const p = panes.find((x) => x.pane === activePane && !isAppPane(x.command))
    || panes.find((x) => !isAppPane(x.command));
  if (!p || !p.cwd) return "";
  const path = decodeURIComponent(p.cwd.replace(/^file:\/\/[^/]*/, ""));
  return path.split("/").filter(Boolean).pop() || "/";
}

/**
 * The rows of the sidebar, from one read of Dreamer.
 * Returns { pinned: [row], hosts: [{ name, state, detail, local, sessions: [{ name, rows }] }] }.
 */
export function build({ host, topology, terminals, notes, hosts, store, memory, now }) {
  const panesOf = {};
  for (const t of terminals) (panesOf[t.window] ||= []).push(t);
  const sessions = topology.sessions.filter((s) => !s.holding);
  const windows = Object.fromEntries(topology.windows.map((w) => [w.id, w]));
  const all = [];
  const local = { name: host, state: "live", detail: "", local: true, sessions: [] };
  for (const s of sessions) {
    const rows = [];
    for (const wid of s.windows) {
      const w = windows[wid];
      if (!w) continue;
      const key = windowKey(host, s.name, w.name);
      const panes = panesOf[w.id] || [];
      const state = windowState({ panes, notes, seenAt: store.seen[key] || 0, done: memory.done, now });
      const row = {
        key, window: w.id, index: w.index, name: w.name, session: s.name,
        active: s.active_window === w.id, folder: folderOf(panes, w.active_pane),
        agent: panes.some((p) => isAgent(p.command, p.title)),
        pinned: store.pinned.includes(key), ...state,
      };
      rows.push(row);
      all.push(row);
    }
    rows.sort((a, b) => a.index - b.index);
    local.sessions.push({ name: s.name, rows });
  }
  const others = hosts
    .filter((h) => h.name !== host)
    .map((h) => ({ name: h.name, state: h.state, detail: h.detail || "", local: false, sessions: [] }));
  const pinned = store.pinned.map((k) => all.find((r) => r.key === k)).filter(Boolean);
  return { pinned, hosts: [local, ...others] };
}
