// node --test tests/
import test from "node:test";
import assert from "node:assert/strict";
import {
  isShell, isAgent, isAppPane, track, windowState, folderOf, ago, build, windowKey, BUSY_MS,
} from "../session-sidebar/web/model.js";

const NOW = 1_800_000_000_000;
const pane = (pane, command, extra = {}) => ({ pane, command, quiet_ms: 60_000, dead: false, title: "", ...extra });

test("shells, agents and app panes are told apart", () => {
  assert.ok(isShell("zsh") && isShell("-zsh") && isShell("/bin/bash"));
  assert.ok(!isShell("cargo"));
  assert.ok(isAgent("claude") && isAgent("codex") && isAgent("2.1.346"));
  assert.ok(isAgent("node", "✳ Fix the build"));
  assert.ok(!isAgent("cargo", "build"));
  assert.ok(isAppPane("dreamer-termapp") && !isAppPane("zsh"));
});

test("a program that ends and leaves its shell is done", () => {
  let m = { cmds: {}, done: {} };
  m = track(m, [pane(1, "cargo"), pane(2, "zsh")], NOW);
  assert.deepEqual(m.done, {});
  m = track(m, [pane(1, "zsh"), pane(2, "zsh")], NOW + 1);
  assert.deepEqual(m.done, { 1: NOW + 1 });
  // It stays done while the shell waits, and is forgotten once
  // something runs again.
  m = track(m, [pane(1, "zsh")], NOW + 2);
  assert.deepEqual(m.done, { 1: NOW + 1 });
  m = track(m, [pane(1, "vim")], NOW + 3);
  assert.deepEqual(m.done, {});
});

test("the first read never reports a program as done", () => {
  const m = track({ cmds: {}, done: {} }, [pane(1, "zsh")], NOW);
  assert.deepEqual(m.done, {});
});

test("an app pane closing is not work finishing", () => {
  let m = track({ cmds: {}, done: {} }, [pane(1, "dreamer-termapp")], NOW);
  m = track(m, [pane(1, "zsh")], NOW + 1);
  assert.deepEqual(m.done, {});
});

test("a request for permission comes first, seen or not", () => {
  const s = windowState({
    panes: [pane(1, "2.1.346")],
    notes: [
      { pane: 1, kind: "turn_end", time_unix_ms: NOW - 10 },
      { pane: 1, kind: "permission", time_unix_ms: NOW - 20 },
    ],
    seenAt: NOW, done: {}, now: NOW,
  });
  assert.equal(s.level, "attention");
  assert.equal(s.why, "asks permission");
});

test("a finished turn needs you until you have seen the window", () => {
  const args = { panes: [pane(1, "claude")], notes: [{ pane: 1, kind: "turn_end", time_unix_ms: NOW - 5 }], done: {}, now: NOW };
  assert.equal(windowState({ ...args, seenAt: NOW - 100 }).why, "waiting for you");
  assert.equal(windowState({ ...args, seenAt: NOW }).level, "idle");
});

test("notes about other panes or about no pane are ignored", () => {
  const s = windowState({
    panes: [pane(1, "claude")],
    notes: [{ kind: "turn_end", time_unix_ms: NOW }, { pane: 9, kind: "permission", time_unix_ms: NOW }],
    seenAt: 0, done: {}, now: NOW,
  });
  assert.equal(s.level, "idle");
});

test("an ended run is not something to answer", () => {
  const s = windowState({ panes: [pane(1, "zsh")], notes: [{ pane: 1, kind: "ended", time_unix_ms: NOW }], seenAt: 0, done: {}, now: NOW });
  assert.equal(s.level, "idle");
});

test("a finished script needs you until seen", () => {
  const args = { panes: [pane(1, "zsh")], notes: [], done: { 1: NOW - 5 }, now: NOW };
  assert.equal(windowState({ ...args, seenAt: NOW - 100 }).why, "finished");
  assert.equal(windowState({ ...args, seenAt: NOW }).level, "idle");
});

test("a program drawing is busy; a quiet one or a shell is idle", () => {
  const busy = (p) => windowState({ panes: [p], notes: [], seenAt: 0, done: {}, now: NOW });
  assert.deepEqual(busy(pane(1, "claude", { quiet_ms: 100 })), { level: "busy", why: "working", pane: 1 });
  assert.equal(busy(pane(1, "cargo", { quiet_ms: 100 })).why, "running cargo");
  assert.equal(busy(pane(1, "cargo", { quiet_ms: BUSY_MS + 1 })).level, "idle");
  assert.equal(busy(pane(1, "zsh", { quiet_ms: 0 })).level, "idle");
  assert.equal(busy(pane(1, "dreamer-termapp", { quiet_ms: 0 })).level, "idle");
});

test("the folder is the active pane's last name", () => {
  const panes = [
    pane(1, "zsh", { cwd: "file://m3max.local/Users/u/Documents/_code/orbz" }),
    pane(2, "dreamer-termapp"),
  ];
  assert.equal(folderOf(panes, 1), "orbz");
  assert.equal(folderOf(panes, 2), "orbz");
  assert.equal(folderOf([pane(1, "zsh", { cwd: "file://h/a%20b" })], 1), "a b");
  assert.equal(folderOf([], 1), "");
});

test("ago is short", () => {
  assert.equal(ago(5_000), "5s");
  assert.equal(ago(125_000), "2m");
  assert.equal(ago(7_200_000), "2h");
  assert.equal(ago(2 * 86_400_000), "2d");
});

test("build groups windows by session, pins first, in pin order", () => {
  const topology = {
    sessions: [
      { id: 0, name: "Mac", windows: [14, 3], active_window: 3, holding: false },
      { id: 1, name: "_dreamer_drawers", windows: [9], active_window: 9, holding: true },
    ],
    windows: [
      { id: 3, name: "dreamer", index: 1, active_pane: 3 },
      { id: 14, name: "prism-toy", index: 0, active_pane: 24 },
      { id: 9, name: "drawer", index: 0, active_pane: 90 },
    ],
  };
  const terminals = [
    pane(3, "2.1.346", { window: 3, quiet_ms: 10, cwd: "file://h/x/dreamer" }),
    pane(24, "zsh", { window: 14, cwd: "file://h/x/prism-toy" }),
  ];
  const store = { pinned: [windowKey("Here", "Mac", "prism-toy")], colours: {}, seen: {} };
  const view = build({
    host: "Here", topology, terminals, notes: [],
    hosts: [{ name: "devbox", state: "failed", detail: "unreachable" }],
    store, memory: { cmds: {}, done: {} }, now: NOW,
  });
  assert.deepEqual(view.pinned.map((r) => r.name), ["prism-toy"]);
  assert.equal(view.hosts.length, 2);
  const [here, devbox] = view.hosts;
  assert.equal(here.sessions.length, 1, "the holding session is left out");
  assert.deepEqual(here.sessions[0].rows.map((r) => [r.name, r.level, r.folder, r.active]), [
    ["prism-toy", "idle", "prism-toy", false],
    ["dreamer", "busy", "dreamer", true],
  ]);
  assert.deepEqual([devbox.name, devbox.state, devbox.detail], ["devbox", "failed", "unreachable"]);
});
